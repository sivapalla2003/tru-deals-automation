"""Deals Management routes: list, search, filter, manual create, edit, approve/reject/publish/schedule/retry/bulk."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.automation.pipeline import (
    enqueue_publish_job,
    execute_publish_job,
    process_deal_event,
)
from app.core.database import get_db
from app.integrations.gemini_captions import generate_caption
from app.models.entities import AdminUser, Deal, Marketplace, SourceChannel
from app.security.auth import get_current_admin
from app.services.audit import get_setting, log_audit

router = APIRouter(prefix="/api/deals", tags=["deals"])


def _serialize_deal(d: Deal, source_name: str | None = None, mp_code: str = "amazon_in") -> dict[str, Any]:
    return {
        "id": d.id,
        "asin": d.asin,
        "title": d.title,
        "category": d.category,
        "marketplace": mp_code,
        "source_id": d.source_id,
        "source_name": source_name or "Manual Submission",
        "affiliate_url": d.affiliate_url,
        "image_url": d.image_url if d.image_authorized else None,
        "image_authorized": d.image_authorized,
        "verified_price": str(d.verified_price) if d.verified_price is not None else None,
        "verified_mrp": str(d.verified_mrp) if d.verified_mrp is not None else None,
        "verified_discount_pct": str(d.verified_discount_pct) if d.verified_discount_pct is not None else None,
        "price_verified": d.price_verified,
        "status": d.status,
        "caption_text": d.caption_text,
        "caption_language": d.caption_language,
        "caption_provider": d.caption_provider,
        "telegram_message_id": d.telegram_message_id,
        "telegram_post_url": d.telegram_post_url,
        "error_reason": d.error_reason,
        "scheduled_for": d.scheduled_for.isoformat() if d.scheduled_for else None,
        "discovered_at": d.discovered_at.isoformat() if d.discovered_at else None,
        "approved_at": d.approved_at.isoformat() if d.approved_at else None,
        "approved_by": d.approved_by,
        "published_at": d.published_at.isoformat() if d.published_at else None,
    }


@router.get("")
def list_deals(
    search: str = Query(default=""),
    status: str = Query(default=""),
    category: str = Query(default=""),
    sort_by: str = Query(default="discovered_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Deal, SourceChannel.name, Marketplace.code).outerjoin(
        SourceChannel, Deal.source_id == SourceChannel.id
    ).outerjoin(
        Marketplace, Deal.marketplace_id == Marketplace.id
    )

    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Deal.title.ilike(like), Deal.asin.ilike(like), Deal.category.ilike(like)))
    if status.strip():
        stmt = stmt.where(Deal.status == status.strip())
    if category.strip():
        stmt = stmt.where(Deal.category == category.strip())

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.execute(count_stmt).scalar_one()

    sort_col = {
        "discovered_at": Deal.discovered_at,
        "published_at": Deal.published_at,
        "title": Deal.title,
        "asin": Deal.asin,
        "status": Deal.status,
        "verified_price": Deal.verified_price,
    }.get(sort_by, Deal.discovered_at)
    order_fn = asc if sort_dir.lower() == "asc" else desc

    rows = db.execute(
        stmt.order_by(order_fn(sort_col)).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "items": [_serialize_deal(d, src_name, mp_code or "amazon_in") for d, src_name, mp_code in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


class ManualDealCreate(BaseModel):
    url_or_asin: str = Field(min_length=5, max_length=2000)
    title: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=120)
    verified_price: Decimal | None = Field(default=None, gt=0)
    verified_mrp: Decimal | None = Field(default=None, gt=0)
    image_url: str | None = Field(default=None, max_length=1000)
    image_authorized: bool = False


@router.post("", status_code=201)
def create_manual_deal(
    body: ManualDealCreate,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    manual_source = db.execute(
        select(SourceChannel).where(SourceChannel.source_type == "manual").limit(1)
    ).scalar_one_or_none()

    outcome = process_deal_event(
        db,
        raw_text=body.url_or_asin,
        source=manual_source,
        event_type="manual_submission",
        override_title=body.title,
        override_category=body.category,
        override_price=body.verified_price,
        override_mrp=body.verified_mrp,
        override_image_url=body.image_url,
        image_authorized=body.image_authorized,
        actor=user.email,
    )
    if not outcome.deals_created:
        detail = "; ".join(outcome.errors) if outcome.errors else "Could not create deal from input."
        raise HTTPException(status_code=400, detail=detail)

    deal = outcome.deals_created[0]
    return _serialize_deal(deal, manual_source.name if manual_source else "Manual Submission")


class DealUpdateBody(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=120)
    verified_price: Decimal | None = Field(default=None, gt=0)
    verified_mrp: Decimal | None = Field(default=None, gt=0)
    caption_text: str | None = None
    image_url: str | None = None
    image_authorized: bool | None = None


@router.patch("/{deal_id}")
def update_deal(
    deal_id: str,
    body: DealUpdateBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    if body.title is not None:
        deal.title = body.title.strip()
    if body.category is not None:
        deal.category = body.category.strip() or None
    if body.verified_price is not None:
        deal.verified_price = body.verified_price
        deal.price_verified = True
    if body.verified_mrp is not None:
        deal.verified_mrp = body.verified_mrp
    if body.caption_text is not None:
        deal.caption_text = body.caption_text
        deal.caption_provider = "manual"
    if body.image_url is not None:
        deal.image_url = body.image_url.strip() or None
    if body.image_authorized is not None:
        deal.image_authorized = body.image_authorized

    log_audit(
        db,
        category="admin",
        action="deal_updated",
        actor=user.email,
        entity_type="deal",
        entity_id=deal.id,
        message=f"Updated draft deal {deal.asin}.",
    )
    db.commit()
    db.refresh(deal)
    return _serialize_deal(deal)


@router.post("/{deal_id}/regenerate-caption")
def regenerate_caption(
    deal_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    disclosure = str(
        get_setting(db, "affiliate_disclosure", "As an Amazon Associate I earn from qualifying purchases.")
    )
    template = get_setting(db, "caption_template", None)
    cap = generate_caption(
        title=deal.title,
        affiliate_url=deal.affiliate_url,
        category=deal.category,
        verified_price=deal.verified_price,
        price_verified=deal.price_verified,
        verified_discount_pct=deal.verified_discount_pct,
        disclosure=disclosure,
        template=template,
    )
    deal.caption_text = cap.caption_text
    deal.caption_provider = cap.provider
    db.commit()
    db.refresh(deal)
    return {"deal": _serialize_deal(deal), "provider": cap.provider, "fallback_reason": cap.fallback_reason}


class ScheduleBody(BaseModel):
    scheduled_for: datetime


@router.post("/{deal_id}/approve")
def approve_deal(
    deal_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    deal.status = "approved"
    deal.approved_at = datetime.now(timezone.utc)
    deal.approved_by = user.email
    deal.error_reason = None
    enqueue_publish_job(db, deal)
    log_audit(
        db,
        category="admin",
        action="deal_approved",
        actor=user.email,
        entity_type="deal",
        entity_id=deal.id,
        message=f"Approved deal {deal.asin}.",
    )
    db.commit()
    db.refresh(deal)
    return _serialize_deal(deal)


@router.post("/{deal_id}/reject")
def reject_deal(
    deal_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    deal.status = "rejected"
    log_audit(
        db,
        category="admin",
        action="deal_rejected",
        actor=user.email,
        entity_type="deal",
        entity_id=deal.id,
        message=f"Rejected deal {deal.asin}.",
    )
    db.commit()
    db.refresh(deal)
    return _serialize_deal(deal)


@router.post("/{deal_id}/archive")
def archive_deal(
    deal_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    deal.status = "archived"
    db.commit()
    db.refresh(deal)
    return _serialize_deal(deal)


@router.post("/{deal_id}/schedule")
def schedule_deal(
    deal_id: str,
    body: ScheduleBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    sched = body.scheduled_for
    if sched.tzinfo is None:
        sched = sched.replace(tzinfo=timezone.utc)
    deal.status = "scheduled"
    deal.scheduled_for = sched
    deal.approved_at = datetime.now(timezone.utc)
    deal.approved_by = user.email
    enqueue_publish_job(db, deal, scheduled_for=sched)
    db.commit()
    db.refresh(deal)
    return _serialize_deal(deal)


@router.post("/{deal_id}/publish")
def publish_now(
    deal_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    job = enqueue_publish_job(db, deal)
    ok, msg = execute_publish_job(db, job, is_manual_publish=True, actor=user.email)
    db.refresh(deal)
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"ok": True, "message": msg, "deal": _serialize_deal(deal)}


@router.post("/{deal_id}/retry")
def retry_deal(
    deal_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deal = db.get(Deal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found.")
    deal.status = "approved"
    deal.error_reason = None
    job = enqueue_publish_job(db, deal)
    ok, msg = execute_publish_job(db, job, is_manual_publish=True, actor=user.email)
    db.refresh(deal)
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"ok": True, "message": msg, "deal": _serialize_deal(deal)}


class BulkActionBody(BaseModel):
    deal_ids: list[str] = Field(min_length=1, max_length=100)
    action: str  # approve, reject, archive


@router.post("/bulk-action")
def bulk_action(
    body: BulkActionBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if body.action not in ("approve", "reject", "archive"):
        raise HTTPException(status_code=400, detail="Unsupported bulk action.")
    updated = 0
    for did in body.deal_ids:
        deal = db.get(Deal, did)
        if not deal:
            continue
        if body.action == "approve":
            deal.status = "approved"
            deal.approved_at = datetime.now(timezone.utc)
            deal.approved_by = user.email
            enqueue_publish_job(db, deal)
        elif body.action == "reject":
            deal.status = "rejected"
        elif body.action == "archive":
            deal.status = "archived"
        updated += 1
    log_audit(
        db,
        category="admin",
        action=f"bulk_{body.action}",
        actor=user.email,
        message=f"Bulk action '{body.action}' applied to {updated} deal(s).",
    )
    db.commit()
    return {"ok": True, "updated": updated}
