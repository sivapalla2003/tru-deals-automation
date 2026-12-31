"""Persistent database-backed automation pipeline & publishing queue for Tru_deals.

Implements every safety gate:
- Source authorization enforcement (never processes unauthorized channels)
- Destination eligibility enforcement (never posts live before Amazon approval confirmed)
- Global automation toggle & Emergency Stop
- Posting mode: manual_approval (default) vs automatic
- Daily post limit, minimum post delay, IST quiet hours, category & verified-price filters
- Duplicate cooldown using DB history
- Idempotency keys & exponential backoff retry
- Ambiguous timeout protection (prevents blind duplicate posts)
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.core.config import Settings, get_settings
from app.core.timezone import IST, ist_day_bounds_utc, today_ist
from app.integrations.amazon_creators import AmazonCreatorsClient, CreatorsAPIError
from app.integrations.gemini_captions import generate_caption, validate_caption_compliance
from app.integrations.telegram_bot import TelegramAPIError, TelegramBotClient
from app.models.entities import (
    AffiliateLink,
    Deal,
    DestinationChannel,
    GeneratedCaption,
    IncomingEvent,
    Marketplace,
    Product,
    PublishedMessage,
    PublishingJob,
    SourceChannel,
)
from app.services.amazon_links import (
    InvalidAmazonInputError,
    extract_title_hint_from_url,
    extract_urls_from_text,
    generate_amazon_in_link,
)
from app.services.audit import get_setting, log_audit, notify
from sqlalchemy import func, select
from sqlalchemy.orm import Session


@dataclass
class PipelineOutcome:
    event_id: str | None
    status: str  # created, duplicate, skipped_unauthorized, skipped_filtered, failed, multiple
    deals_created: list[Deal]
    errors: list[str]


def _make_idempotency_key(*parts: str) -> str:
    joined = "|".join(p.strip() for p in parts if p)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:64]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _is_quiet_hours_ist(db: Session, now_utc: datetime) -> bool:
    if not get_setting(db, "quiet_hours_enabled", False):
        return False
    start_str = str(get_setting(db, "quiet_hours_start", "23:00"))
    end_str = str(get_setting(db, "quiet_hours_end", "07:00"))
    try:
        sh, sm = (int(x) for x in start_str.split(":")[:2])
        eh, em = (int(x) for x in end_str.split(":")[:2])
        start_t = time(sh, sm)
        end_t = time(eh, em)
    except ValueError:
        return False
    current_t = now_utc.astimezone(IST).time()
    if start_t <= end_t:
        return start_t <= current_t <= end_t
    # Wraps across midnight (e.g. 23:00 -> 07:00)
    return current_t >= start_t or current_t <= end_t


def check_live_publish_gates(db: Session, *, is_manual_publish: bool = False) -> tuple[bool, str | None]:
    """Return (allowed, blocking_reason) for publishing to Telegram."""
    if get_setting(db, "emergency_stop", False):
        return False, "Emergency stop is active. All publishing is halted."

    dest = db.execute(
        select(DestinationChannel).where(DestinationChannel.is_active.is_(True)).limit(1)
    ).scalar_one_or_none()
    if not dest:
        return False, "No active Telegram destination channel configured."

    dest_confirmed = bool(get_setting(db, "destination_approval_confirmed", False))
    if not dest_confirmed or dest.amazon_approval_status != "approved":
        return (
            False,
            "Destination channel Amazon approval is not yet confirmed. "
            "Complete Step 2 in the Integration Setup Wizard before live publishing.",
        )

    settings = get_settings()
    if not settings.telegram_bot_configured:
        return False, "TELEGRAM_BOT_TOKEN is not configured in environment variables."

    if not is_manual_publish:
        if not get_setting(db, "automation_enabled", False):
            return False, "Global automation is turned OFF."
        if get_setting(db, "posting_mode", "manual_approval") != "automatic":
            return False, "Posting mode is set to Manual Approval."
        if not dest.bot_admin_verified or not dest.bot_can_post_messages:
            return False, "Telegram bot admin permissions have not been verified yet."
        if _is_quiet_hours_ist(db, _now_utc()):
            return False, "Currently within configured IST quiet hours."

        # Daily limit check
        daily_limit = int(get_setting(db, "daily_post_limit", 20))
        day_start, day_end = ist_day_bounds_utc(today_ist())
        published_today = db.execute(
            select(func.count(Deal.id)).where(
                Deal.status == "published",
                Deal.published_at >= day_start,
                Deal.published_at <= day_end,
            )
        ).scalar_one()
        if published_today >= daily_limit:
            return False, f"Daily posting limit reached ({published_today}/{daily_limit})."

        # Minimum delay between posts
        min_delay = int(get_setting(db, "min_post_delay_seconds", 60))
        last_pub = db.execute(
            select(func.max(Deal.published_at)).where(Deal.status == "published")
        ).scalar_one()
        if last_pub is not None:
            if last_pub.tzinfo is None:
                last_pub = last_pub.replace(tzinfo=timezone.utc)
            elapsed = (_now_utc() - last_pub).total_seconds()
            if elapsed < min_delay:
                return False, f"Minimum delay between posts active ({int(min_delay - elapsed)}s remaining)."

    return True, None


def is_duplicate_asin(db: Session, asin: str, cooldown_hours: int | None = None) -> bool:
    hours = cooldown_hours if cooldown_hours is not None else int(get_setting(db, "duplicate_cooldown_hours", 72))
    cutoff = _now_utc() - timedelta(hours=max(hours, 0))
    existing = db.execute(
        select(Deal.id).where(
            Deal.asin == asin.upper(),
            Deal.status.in_(["pending", "approved", "scheduled", "publishing", "published"]),
            Deal.discovered_at >= cutoff,
        ).limit(1)
    ).scalar_one_or_none()
    return existing is not None


def _passes_filters(
    db: Session,
    *,
    category: str | None,
    verified_price: Decimal | None,
    price_verified: bool,
) -> tuple[bool, str | None]:
    whitelist = [str(c).strip().lower() for c in (get_setting(db, "category_whitelist", []) or []) if str(c).strip()]
    blacklist = [str(c).strip().lower() for c in (get_setting(db, "category_blacklist", []) or []) if str(c).strip()]
    cat_lower = (category or "").strip().lower()

    if cat_lower and cat_lower in blacklist:
        return False, f"Category '{category}' is blocked by blacklist filter."
    if whitelist and (not cat_lower or cat_lower not in whitelist):
        return False, f"Category '{category or 'Uncategorized'}' is not in allowed whitelist."

    if price_verified and verified_price is not None:
        min_p = get_setting(db, "min_verified_price_inr", None)
        max_p = get_setting(db, "max_verified_price_inr", None)
        if min_p is not None and verified_price < Decimal(str(min_p)):
            return False, f"Verified price ₹{verified_price} below minimum ₹{min_p}."
        if max_p is not None and verified_price > Decimal(str(max_p)):
            return False, f"Verified price ₹{verified_price} above maximum ₹{max_p}."

    return True, None


def process_deal_event(
    db: Session,
    *,
    raw_text: str,
    source: SourceChannel | None = None,
    event_type: str = "manual_submission",
    external_event_id: str | None = None,
    entities: list[dict[str, Any]] | None = None,
    override_title: str | None = None,
    override_category: str | None = None,
    override_price: Decimal | None = None,
    override_mrp: Decimal | None = None,
    override_image_url: str | None = None,
    image_authorized: bool = False,
    actor: str = "system",
    settings: Settings | None = None,
    creators_client: AmazonCreatorsClient | None = None,
    resolve_short_links: bool = True,
) -> PipelineOutcome:
    """Execute the full deal processing pipeline for an authorized source or manual submission."""
    cfg = settings or get_settings()
    idem_key = _make_idempotency_key(
        event_type,
        source.id if source else "none",
        external_event_id or raw_text[:200],
    )

    # Check incoming event idempotency for external webhook/event replays
    if external_event_id:
        existing_evt = db.execute(
            select(IncomingEvent).where(IncomingEvent.idempotency_key == idem_key)
        ).scalar_one_or_none()
        if existing_evt:
            return PipelineOutcome(
                event_id=existing_evt.id,
                status="duplicate",
                deals_created=[],
                errors=["Event already processed (idempotency check)."],
            )

    # Strictly enforce source authorization for non-manual sources!
    if source is not None and source.source_type != "manual":
        if source.authorization_status != "authorized" or not source.is_enabled:
            evt = IncomingEvent(
                source_id=source.id,
                event_type=event_type,
                external_event_id=external_event_id,
                idempotency_key=idem_key,
                raw_text=raw_text[:2000],
                extracted_urls=[],
                processing_status="skipped_unauthorized",
                error_reason=(
                    f"Source '{source.name}' is not authorized/enabled "
                    f"(status={source.authorization_status}, enabled={source.is_enabled})."
                ),
            )
            db.add(evt)
            log_audit(
                db,
                category="deal_event",
                level="warning",
                action="source_blocked",
                actor=actor,
                entity_type="source_channel",
                entity_id=source.id,
                message=f"Blocked event from unauthorized/disabled source {source.handle or source.name}.",
            )
            db.commit()
            return PipelineOutcome(
                event_id=evt.id,
                status="skipped_unauthorized",
                deals_created=[],
                errors=[evt.error_reason or "Unauthorized source."],
            )

    # Extract URLs (or accept direct ASIN in manual mode)
    urls = extract_urls_from_text(raw_text, entities)
    if not urls and event_type == "manual_submission" and raw_text.strip():
        urls = [raw_text.strip()]

    evt = IncomingEvent(
        source_id=source.id if source else None,
        event_type=event_type,
        external_event_id=external_event_id,
        idempotency_key=idem_key if external_event_id else f"{idem_key}-{_now_utc().timestamp()}",
        raw_text=raw_text[:4000],
        extracted_urls=urls,
        processing_status="received",
    )
    db.add(evt)
    db.flush()

    log_audit(
        db,
        category="url_extract",
        action="urls_extracted",
        actor=actor,
        entity_type="incoming_event",
        entity_id=evt.id,
        message=f"Extracted {len(urls)} candidate URL(s)/ASIN(s).",
        details={"count": len(urls)},
    )

    marketplace = db.execute(
        select(Marketplace).where(Marketplace.code == "amazon_in")
    ).scalar_one()
    tag = str(get_setting(db, "associate_tag", cfg.amazon_associate_tag))
    disclosure = str(
        get_setting(db, "affiliate_disclosure", "As an Amazon Associate I earn from qualifying purchases.")
    )
    template = get_setting(db, "caption_template", None)
    language_list = get_setting(db, "post_languages", ["en", "te"])
    language_str = ",".join(language_list) if isinstance(language_list, list) else str(language_list)

    api_client = creators_client or AmazonCreatorsClient(settings=cfg)
    created_deals: list[Deal] = []
    errors: list[str] = []
    seen_asins_in_msg: set[str] = set()

    for candidate in urls:
        try:
            link_res = generate_amazon_in_link(
                candidate,
                tracking_tag=tag,
                resolve_short_links=resolve_short_links,
                check_dns=not cfg.is_testing,
            )
        except InvalidAmazonInputError as exc:
            errors.append(f"{candidate[:80]}: {exc}")
            log_audit(
                db,
                category="asin_validation",
                level="warning",
                action="invalid_url_skipped",
                actor=actor,
                entity_type="incoming_event",
                entity_id=evt.id,
                message=f"Rejected candidate URL: {exc}",
            )
            continue

        asin = link_res.product_id
        if asin in seen_asins_in_msg:
            continue
        seen_asins_in_msg.add(asin)

        if source:
            source.deals_discovered += 1

        # Save affiliate link audit record
        aff_link = AffiliateLink(
            marketplace_id=marketplace.id,
            input_url=link_res.input_url[:2000],
            resolved_url=link_res.resolved_url[:2000],
            asin=asin,
            tracking_tag=link_res.tracking_tag,
            affiliate_url=link_res.affiliate_url,
            stripped_params=link_res.stripped_params,
            is_valid=True,
            validation_notes=link_res.validation_notes,
            created_by=actor,
        )
        db.add(aff_link)
        db.flush()

        # Duplicate check within cooldown window
        if is_duplicate_asin(db, asin):
            dup_deal = Deal(
                marketplace_id=marketplace.id,
                source_id=source.id if source else None,
                incoming_event_id=evt.id,
                affiliate_link_id=aff_link.id,
                asin=asin,
                title=override_title or f"Amazon Product ({asin})",
                category=override_category,
                affiliate_url=link_res.affiliate_url,
                status="duplicate",
                error_reason="Skipped: ASIN posted or pending within duplicate cooldown window.",
            )
            db.add(dup_deal)
            if source:
                source.deals_rejected += 1
            log_audit(
                db,
                category="duplicate",
                action="duplicate_skipped",
                actor=actor,
                entity_type="deal",
                entity_id=dup_deal.id,
                message=f"Skipped duplicate ASIN {asin} within cooldown window.",
            )
            errors.append(f"ASIN {asin} skipped as duplicate.")
            continue

        # Attempt official Amazon Creators API metadata (optional, graceful fallback)
        title = override_title
        category = override_category
        verified_price = override_price
        verified_mrp = override_mrp
        verified_discount_pct: Decimal | None = None
        price_verified = override_price is not None
        image_url = override_image_url if image_authorized else None
        img_auth = bool(override_image_url and image_authorized)
        img_source = "owner_supplied" if img_auth else "none"
        meta_source = "manual"

        if api_client.is_configured:
            try:
                meta = api_client.get_item_metadata(asin)
                if meta:
                    title = title or meta.title
                    category = category or meta.category
                    if meta.price_verified and meta.verified_price is not None:
                        verified_price = meta.verified_price
                        verified_mrp = meta.verified_mrp
                        verified_discount_pct = meta.verified_discount_pct
                        price_verified = True
                    if meta.image_authorized and meta.image_url:
                        image_url = meta.image_url
                        img_auth = True
                        img_source = "creators_api"
                    meta_source = "creators_api"
            except CreatorsAPIError as exc:
                log_audit(
                    db,
                    category="integration",
                    level="warning",
                    action="creators_api_fallback",
                    actor=actor,
                    message=f"Creators API unavailable for {asin}, using fallback metadata: {exc}",
                )

        if verified_price is not None and verified_mrp is not None and verified_mrp > verified_price:
            verified_discount_pct = (
                ((verified_mrp - verified_price) / verified_mrp) * Decimal("100")
            ).quantize(Decimal("0.01"))

        slug_hint = extract_title_hint_from_url(link_res.resolved_url)
        final_title = (title or slug_hint or f"Amazon India Product ({asin})").strip()[:500]

        # Apply category & price filters
        passes, filter_reason = _passes_filters(
            db, category=category, verified_price=verified_price, price_verified=price_verified
        )
        if not passes:
            if source:
                source.deals_rejected += 1
            errors.append(f"ASIN {asin} filtered out: {filter_reason}")
            log_audit(
                db,
                category="deal_event",
                level="info",
                action="deal_filtered",
                actor=actor,
                message=f"Filtered ASIN {asin}: {filter_reason}",
            )
            continue

        # Upsert normalized Product record
        product = db.execute(
            select(Product).where(
                Product.marketplace_id == marketplace.id,
                Product.external_id == asin,
            )
        ).scalar_one_or_none()
        if not product:
            product = Product(
                marketplace_id=marketplace.id,
                external_id=asin,
                title=final_title,
                category=category,
                canonical_url=f"https://www.amazon.in/dp/{asin}",
                image_url=image_url,
                image_authorized=img_auth,
                image_source=img_source,
                verified_price=verified_price,
                verified_mrp=verified_mrp,
                verified_discount_pct=verified_discount_pct,
                price_verified=price_verified,
                metadata_source=meta_source,
                last_verified_at=_now_utc() if meta_source == "creators_api" or price_verified else None,
            )
            db.add(product)
            db.flush()
        else:
            if title:
                product.title = final_title
            if category:
                product.category = category
            if price_verified:
                product.verified_price = verified_price
                product.verified_mrp = verified_mrp
                product.verified_discount_pct = verified_discount_pct
                product.price_verified = True
                product.last_verified_at = _now_utc()
            if img_auth and image_url:
                product.image_url = image_url
                product.image_authorized = True
                product.image_source = img_source

        aff_link.product_id = product.id

        # Generate bilingual original caption (Gemini optional + deterministic fallback)
        cap_res = generate_caption(
            title=final_title,
            affiliate_url=link_res.affiliate_url,
            category=category,
            verified_price=verified_price,
            price_verified=price_verified,
            verified_discount_pct=verified_discount_pct,
            disclosure=disclosure,
            template=template,
            language=language_str,
            settings=cfg,
        )

        # Decide initial status based on automation safety gates
        initial_status = "pending"
        auto_allowed, _ = check_live_publish_gates(db, is_manual_publish=False)
        if event_type != "manual_submission" and auto_allowed:
            initial_status = "approved"

        deal = Deal(
            product_id=product.id,
            marketplace_id=marketplace.id,
            source_id=source.id if source else None,
            incoming_event_id=evt.id,
            affiliate_link_id=aff_link.id,
            asin=asin,
            title=final_title,
            category=category,
            affiliate_url=link_res.affiliate_url,
            image_url=image_url,
            image_authorized=img_auth,
            verified_price=verified_price,
            verified_mrp=verified_mrp,
            verified_discount_pct=verified_discount_pct,
            price_verified=price_verified,
            status=initial_status,
            caption_text=cap_res.caption_text,
            caption_language=cap_res.language,
            caption_provider=cap_res.provider,
        )
        db.add(deal)
        db.flush()

        db.add(
            GeneratedCaption(
                deal_id=deal.id,
                provider=cap_res.provider,
                model_name=cap_res.model_name,
                language=cap_res.language,
                caption_text=cap_res.caption_text,
                disclosure_verified=cap_res.disclosure_verified,
                affiliate_url_verified=cap_res.affiliate_url_verified,
                fallback_reason=cap_res.fallback_reason,
            )
        )

        if source:
            source.deals_accepted += 1
            source.last_successful_event_at = _now_utc()

        log_audit(
            db,
            category="caption",
            action="caption_generated",
            actor=actor,
            entity_type="deal",
            entity_id=deal.id,
            message=f"Generated {cap_res.provider} caption for ASIN {asin}.",
            details={
                "provider": cap_res.provider,
                "disclosure_verified": cap_res.disclosure_verified,
                "affiliate_url_verified": cap_res.affiliate_url_verified,
                "fallback_reason": cap_res.fallback_reason,
            },
        )

        # Queue job if auto-approved
        if initial_status == "approved":
            enqueue_publish_job(db, deal)

        created_deals.append(deal)

    evt.processing_status = "processed" if created_deals else ("skipped_duplicate" if "duplicate" in " ".join(errors).lower() else "failed")
    if errors and not created_deals:
        evt.error_reason = "; ".join(errors)[:1000]
    db.commit()

    return PipelineOutcome(
        event_id=evt.id,
        status="created" if created_deals else ("duplicate" if "duplicate" in " ".join(errors).lower() else "failed"),
        deals_created=created_deals,
        errors=errors,
    )


def enqueue_publish_job(
    db: Session,
    deal: Deal,
    *,
    scheduled_for: datetime | None = None,
) -> PublishingJob:
    dest = db.execute(
        select(DestinationChannel).where(DestinationChannel.is_active.is_(True)).limit(1)
    ).scalar_one_or_none()
    idem = _make_idempotency_key("tg_publish", deal.id, dest.id if dest else "default")
    existing = db.execute(
        select(PublishingJob).where(PublishingJob.idempotency_key == idem)
    ).scalar_one_or_none()
    if existing:
        if existing.status in ("failed", "cancelled"):
            existing.status = "scheduled" if scheduled_for else "queued"
            existing.scheduled_for = scheduled_for
            existing.next_retry_at = scheduled_for
            existing.last_error = None
        return existing

    max_attempts = int(get_setting(db, "max_publish_retries", 3))
    job = PublishingJob(
        deal_id=deal.id,
        destination_id=dest.id if dest else None,
        idempotency_key=idem,
        status="scheduled" if scheduled_for else "queued",
        attempts=0,
        max_attempts=max_attempts,
        scheduled_for=scheduled_for,
        next_retry_at=scheduled_for,
    )
    db.add(job)
    db.flush()
    return job


def execute_publish_job(
    db: Session,
    job: PublishingJob,
    *,
    is_manual_publish: bool = False,
    actor: str = "system",
    tg_client: TelegramBotClient | None = None,
) -> tuple[bool, str]:
    """Execute one publishing job with strict safety gates, compliance checks & retry backoff."""
    allowed, reason = check_live_publish_gates(db, is_manual_publish=is_manual_publish)
    if not allowed:
        job.last_error = reason
        db.commit()
        return False, reason or "Publishing blocked by safety gate."

    deal = db.get(Deal, job.deal_id)
    if not deal:
        job.status = "cancelled"
        job.last_error = "Deal no longer exists."
        db.commit()
        return False, job.last_error

    if deal.status == "published" and deal.telegram_message_id:
        job.status = "completed"
        db.commit()
        return True, "Deal was already published."

    dest = db.get(DestinationChannel, job.destination_id) if job.destination_id else None
    chat_target = dest.handle if dest else str(get_setting(db, "destination_channel", "@tru_deals"))

    disclosure = str(
        get_setting(db, "affiliate_disclosure", "As an Amazon Associate I earn from qualifying purchases.")
    )
    caption = deal.caption_text or ""
    disc_ok, url_ok = validate_caption_compliance(caption, deal.affiliate_url, disclosure)
    if not (disc_ok and url_ok):
        err = "Caption failed compliance check (missing disclosure or exact affiliate URL)."
        job.status = "failed"
        job.last_error = err
        deal.status = "failed"
        deal.error_reason = err
        db.commit()
        return False, err

    job.status = "running"
    job.locked_at = _now_utc()
    job.attempts += 1
    deal.status = "publishing"
    db.commit()

    client = tg_client or TelegramBotClient()
    try:
        if deal.image_authorized and deal.image_url and len(caption) <= 1024:
            res = client.send_photo(chat_target, deal.image_url, caption)
            had_image = True
        else:
            res = client.send_message(chat_target, caption)
            had_image = False

        pub_time = _now_utc()
        deal.status = "published"
        deal.telegram_message_id = res.message_id
        deal.telegram_post_url = res.message_url
        deal.published_at = pub_time
        deal.error_reason = None

        job.status = "completed"
        job.last_error = None
        job.locked_at = None

        db.add(
            PublishedMessage(
                deal_id=deal.id,
                destination_id=dest.id if dest else None,
                job_id=job.id,
                telegram_chat=chat_target,
                telegram_message_id=res.message_id,
                message_url=res.message_url,
                caption_snapshot=caption,
                had_image=had_image,
                published_at=pub_time,
            )
        )
        log_audit(
            db,
            category="publish",
            action="deal_published",
            actor=actor,
            entity_type="deal",
            entity_id=deal.id,
            message=f"Published ASIN {deal.asin} to {chat_target} (msg {res.message_id}).",
            details={"chat": chat_target, "message_id": res.message_id, "had_image": had_image},
        )
        db.commit()
        return True, f"Published successfully (message ID {res.message_id})."

    except TelegramAPIError as exc:
        job.locked_at = None
        base_delay = int(get_setting(db, "retry_base_delay_seconds", 30))

        if exc.is_ambiguous:
            # Do NOT blindly retry — could create duplicate Telegram post!
            job.status = "ambiguous"
            job.last_error = f"Ambiguous network failure (verify channel before retry): {exc}"
            deal.status = "failed"
            deal.error_reason = job.last_error
        elif exc.is_rate_limited:
            wait_s = max(exc.retry_after or 30, 5)
            job.status = "queued" if job.attempts < job.max_attempts else "failed"
            job.next_retry_at = _now_utc() + timedelta(seconds=wait_s)
            job.last_error = str(exc)
            if job.status == "failed":
                deal.status = "failed"
                deal.error_reason = str(exc)
        else:
            if job.attempts < job.max_attempts:
                backoff = base_delay * (2 ** (job.attempts - 1))
                job.status = "queued"
                job.next_retry_at = _now_utc() + timedelta(seconds=backoff)
                job.last_error = str(exc)
                deal.status = "approved"
            else:
                job.status = "failed"
                job.last_error = str(exc)
                deal.status = "failed"
                deal.error_reason = str(exc)

        log_audit(
            db,
            category="telegram",
            level="error",
            action="publish_failed",
            actor=actor,
            entity_type="deal",
            entity_id=deal.id,
            message=f"Publish attempt {job.attempts} failed for {deal.asin}: {exc}",
            details={"is_rate_limited": exc.is_rate_limited, "is_ambiguous": exc.is_ambiguous},
        )
        if get_setting(db, "notifications_failed_posts", True) and job.status in ("failed", "ambiguous"):
            notify(
                db,
                title=f"Post failed: {deal.asin}",
                message=str(exc),
                severity="error",
            )
        db.commit()
        return False, str(exc)


def recover_interrupted_jobs(db: Session) -> int:
    """Safely mark jobs stuck in 'running' after a service restart as 'ambiguous' for review."""
    stuck = db.execute(
        select(PublishingJob).where(PublishingJob.status == "running")
    ).scalars().all()
    for job in stuck:
        job.status = "ambiguous"
        job.locked_at = None
        job.last_error = "Process restarted while job was running; verify Telegram channel before retrying."
        deal = db.get(Deal, job.deal_id)
        if deal and deal.status == "publishing":
            deal.status = "failed"
            deal.error_reason = job.last_error
    if stuck:
        log_audit(
            db,
            category="integration",
            level="warning",
            action="jobs_recovered",
            message=f"Recovered {len(stuck)} interrupted publishing job(s) after restart.",
        )
        db.commit()
    return len(stuck)
