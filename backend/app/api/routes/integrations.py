"""Integration Setup Wizard, Telegram verification, Audit Logs, Notifications, and App Settings routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.integrations.gemini_captions import generate_caption
from app.integrations.telegram_bot import TelegramAPIError, TelegramBotClient
from app.models.entities import (
    AdminUser,
    AuditLog,
    DestinationChannel,
    IntegrationStatus,
    Marketplace,
    NotificationRecord,
)
from app.security.auth import get_current_admin
from app.services.audit import get_all_settings, get_setting, log_audit, set_setting

router = APIRouter(prefix="/api", tags=["integrations"])


@router.get("/integrations/wizard")
def get_wizard_statuses(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    items = db.execute(
        select(IntegrationStatus).order_by(IntegrationStatus.step_order)
    ).scalars().all()
    return {
        "env_flags": {
            "telegram_bot_configured": settings.telegram_bot_configured,
            "telegram_webhook_secret_configured": bool(settings.telegram_webhook_secret.strip()),
            "telegram_mtproto_configured": settings.telegram_mtproto_configured,
            "amazon_creators_configured": settings.amazon_creators_configured,
            "gemini_configured": settings.gemini_configured,
            "using_postgresql": settings.resolved_database_url.startswith("postgresql"),
            "app_env": settings.app_env,
        },
        "items": [
            {
                "key": i.key,
                "display_name": i.display_name,
                "step_order": i.step_order,
                "status": i.status,
                "summary": i.summary,
                "last_checked_at": i.last_checked_at.isoformat() if i.last_checked_at else None,
                "last_error": i.last_error,
                "docs_url": i.docs_url,
            }
            for i in items
        ],
    }


class ConfirmDestinationBody(BaseModel):
    confirmed: bool
    note: str | None = None


@router.post("/integrations/confirm-destination-approval")
def confirm_destination_approval(
    body: ConfirmDestinationBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    dest = db.execute(
        select(DestinationChannel).where(DestinationChannel.is_active.is_(True)).limit(1)
    ).scalar_one_or_none()
    if dest:
        dest.amazon_approval_status = "approved" if body.confirmed else "pending_confirmation"
        dest.last_verified_at = datetime.now(timezone.utc) if body.confirmed else None
    set_setting(db, "destination_approval_confirmed", body.confirmed, actor=user.email)

    step = db.execute(
        select(IntegrationStatus).where(IntegrationStatus.key == "amazon_destination_approval")
    ).scalar_one_or_none()
    if step:
        step.status = "verified" if body.confirmed else "permission_pending"
        step.last_checked_at = datetime.now(timezone.utc)
        step.summary = (
            f"Confirmed by {user.email}." + (f" Note: {body.note}" if body.note else "")
            if body.confirmed
            else "Awaiting Amazon Associates Central approval confirmation for @tru_deals."
        )

    log_audit(
        db,
        category="integration",
        action="destination_approval_updated",
        actor=user.email,
        message=f"Amazon destination approval for @tru_deals set to {body.confirmed}.",
    )
    db.commit()
    return {"ok": True, "destination_approval_confirmed": body.confirmed}


@router.post("/integrations/telegram/test-connection")
def test_telegram_connection(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.telegram_bot_configured:
        raise HTTPException(
            status_code=400,
            detail="TELEGRAM_BOT_TOKEN is not configured in environment variables.",
        )

    dest = db.execute(
        select(DestinationChannel).where(DestinationChannel.is_active.is_(True)).limit(1)
    ).scalar_one_or_none()
    chat_target = dest.handle if dest else str(get_setting(db, "destination_channel", "@tru_deals"))

    client = TelegramBotClient(settings=settings)
    now = datetime.now(timezone.utc)
    try:
        info = client.verify_channel_permissions(chat_target)
    except TelegramAPIError as exc:
        step = db.execute(
            select(IntegrationStatus).where(IntegrationStatus.key == "telegram_connection_test")
        ).scalar_one_or_none()
        if step:
            step.status = "failed"
            step.last_error = str(exc)
            step.last_checked_at = now
        if dest:
            dest.bot_admin_verified = False
            dest.last_error = str(exc)
        log_audit(
            db,
            category="telegram",
            level="error",
            action="connection_test_failed",
            actor=user.email,
            message=f"Telegram verification failed for {chat_target}: {exc}",
        )
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if dest:
        dest.bot_admin_verified = bool(info["is_admin"])
        dest.bot_can_post_messages = bool(info["can_post_messages"])
        dest.last_verified_at = now
        dest.last_error = None

    for key, ok, summary in [
        ("telegram_bot_token", True, f"Connected as @{info['bot_username']}."),
        (
            "telegram_destination_perms",
            bool(info["is_admin"] and info["can_post_messages"]),
            f"Status: {info['member_status']}, can_post={info['can_post_messages']}.",
        ),
        (
            "telegram_connection_test",
            bool(info["is_admin"] and info["can_post_messages"]),
            f"Verified @{info['bot_username']} on {chat_target}.",
        ),
    ]:
        step = db.execute(select(IntegrationStatus).where(IntegrationStatus.key == key)).scalar_one_or_none()
        if step:
            step.status = "verified" if ok else "failed"
            step.summary = summary
            step.last_checked_at = now
            step.last_error = None if ok else "Bot needs Admin + Post Messages permission in channel."

    log_audit(
        db,
        category="telegram",
        action="connection_test_passed",
        actor=user.email,
        message=f"Verified bot @{info['bot_username']} on {chat_target} (can_post={info['can_post_messages']}).",
    )
    db.commit()
    return {"ok": True, **info}


@router.post("/integrations/telegram/register-webhook")
def register_telegram_webhook(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.telegram_bot_configured:
        raise HTTPException(status_code=400, detail="TELEGRAM_BOT_TOKEN is not configured.")
    if not settings.telegram_webhook_secret.strip():
        raise HTTPException(status_code=400, detail="TELEGRAM_WEBHOOK_SECRET is not configured.")
    base_url = settings.public_base_url.rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(
            status_code=400,
            detail="PUBLIC_BASE_URL must use HTTPS to register a Telegram webhook.",
        )

    webhook_url = f"{base_url}/api/webhooks/telegram"
    client = TelegramBotClient(settings=settings)
    try:
        res = client.set_webhook(webhook_url, settings.telegram_webhook_secret.strip())
    except TelegramAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    log_audit(
        db,
        category="telegram",
        action="webhook_registered",
        actor=user.email,
        message=f"Registered Telegram webhook at {webhook_url}.",
    )
    db.commit()
    return {"ok": True, "webhook_url": webhook_url, "result": res}


@router.post("/integrations/gemini/test-caption")
def test_caption_generation(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tag = str(get_setting(db, "associate_tag", "genztrudeals-21"))
    disclosure = str(
        get_setting(db, "affiliate_disclosure", "As an Amazon Associate I earn from qualifying purchases.")
    )
    template = get_setting(db, "caption_template", None)
    cap = generate_caption(
        title="Sample Wireless Bluetooth Earbuds (Preview Only)",
        affiliate_url=f"https://www.amazon.in/dp/B09XS7JWHH?tag={tag}",
        category="Electronics",
        verified_price=None,
        price_verified=False,
        disclosure=disclosure,
        template=template,
    )
    step = db.execute(
        select(IntegrationStatus).where(IntegrationStatus.key == "gemini_api")
    ).scalar_one_or_none()
    if step:
        step.last_checked_at = datetime.now(timezone.utc)
        if cap.provider == "gemini":
            step.status = "verified"
            step.summary = f"Gemini verified ({cap.model_name})."
        else:
            step.status = "not_configured" if "not configured" in (cap.fallback_reason or "").lower() else "failed"
            step.summary = f"Using bilingual template fallback ({cap.fallback_reason})."
        db.commit()
    return {
        "provider": cap.provider,
        "model_name": cap.model_name,
        "caption_text": cap.caption_text,
        "disclosure_verified": cap.disclosure_verified,
        "affiliate_url_verified": cap.affiliate_url_verified,
        "fallback_reason": cap.fallback_reason,
    }


@router.post("/integrations/telegram/send-test-post")
def send_test_post(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    if not get_setting(db, "destination_approval_confirmed", False):
        raise HTTPException(
            status_code=409,
            detail="Confirm Amazon destination approval for @tru_deals before sending a test post.",
        )
    if not settings.telegram_bot_configured:
        raise HTTPException(status_code=400, detail="TELEGRAM_BOT_TOKEN is not configured.")

    chat_target = str(get_setting(db, "destination_channel", "@tru_deals"))
    disclosure = str(
        get_setting(db, "affiliate_disclosure", "As an Amazon Associate I earn from qualifying purchases.")
    )
    text = (
        "🧪 [TEST POST] Tru_deals integration verification.\n"
        "ఇది టెస్ట్ పోస్ట్ మాత్రమే.\n\n"
        f"{disclosure}"
    )
    client = TelegramBotClient(settings=settings)
    try:
        res = client.send_message(chat_target, text)
    except TelegramAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    step = db.execute(
        select(IntegrationStatus).where(IntegrationStatus.key == "test_post")
    ).scalar_one_or_none()
    if step:
        step.status = "verified"
        step.summary = f"Test post sent (message ID {res.message_id})."
        step.last_checked_at = datetime.now(timezone.utc)
    log_audit(
        db,
        category="telegram",
        action="test_post_sent",
        actor=user.email,
        message=f"Sent labeled test post to {chat_target} (msg {res.message_id}).",
    )
    db.commit()
    return {"ok": True, "message_id": res.message_id, "message_url": res.message_url}


# --- Audit Logs & Notifications ---


@router.get("/logs")
def list_logs(
    category: str = Query(default=""),
    level: str = Query(default=""),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, ge=1, le=200),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(AuditLog)
    if category.strip():
        stmt = stmt.where(AuditLog.category == category.strip())
    if level.strip():
        stmt = stmt.where(AuditLog.level == level.strip())
    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(AuditLog.message.ilike(like) | AuditLog.action.ilike(like))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {
        "items": [
            {
                "id": r.id,
                "category": r.category,
                "level": r.level,
                "action": r.action,
                "actor": r.actor,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "message": r.message,
                "details": r.details_redacted,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/notifications")
def list_notifications(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(
        select(NotificationRecord).order_by(NotificationRecord.created_at.desc()).limit(30)
    ).scalars().all()
    unread = sum(1 for r in rows if not r.is_read)
    return {
        "unread_count": unread,
        "items": [
            {
                "id": r.id,
                "title": r.title,
                "message": r.message,
                "severity": r.severity,
                "is_read": r.is_read,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/notifications/mark-read")
def mark_notifications_read(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(
        select(NotificationRecord).where(NotificationRecord.is_read.is_(False))
    ).scalars().all()
    for r in rows:
        r.is_read = True
    db.commit()
    return {"ok": True}


# --- Settings ---


@router.get("/settings")
def get_settings_endpoint(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    all_s = get_all_settings(db)
    marketplaces = db.execute(select(Marketplace).order_by(Marketplace.code)).scalars().all()
    return {
        "settings": all_s,
        "marketplaces": [
            {
                "code": m.code,
                "name": m.name,
                "domain": m.domain,
                "currency": m.currency,
                "is_enabled": m.is_enabled,
                "supports_api": m.supports_api,
                "compliance_notes": m.compliance_notes,
            }
            for m in marketplaces
        ],
        "secrets_note": (
            "Sensitive secrets (TELEGRAM_BOT_TOKEN, AMAZON_CREATORS_API_CREDENTIAL_SECRET, "
            "GEMINI_API_KEY, DATABASE_URL, SECRET_KEY) are strictly managed via environment variables "
            "and never stored in plaintext in the database."
        ),
    }


ALLOWED_SETTING_KEYS = {
    "app_name",
    "associate_tag",
    "destination_channel",
    "post_languages",
    "posting_mode",
    "daily_post_limit",
    "min_post_delay_seconds",
    "duplicate_cooldown_hours",
    "affiliate_disclosure",
    "caption_template",
    "timezone",
    "currency",
    "category_whitelist",
    "category_blacklist",
    "notifications_failed_posts",
    "notifications_report_imports",
    "notifications_integration_errors",
}


class SettingsPatchBody(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict)


@router.patch("/settings")
def patch_settings(
    body: SettingsPatchBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    applied: list[str] = []
    for k, v in body.updates.items():
        if k not in ALLOWED_SETTING_KEYS:
            raise HTTPException(
                status_code=400,
                detail=f"Setting '{k}' cannot be updated here (unknown or secret/gate-protected).",
            )
        set_setting(db, k, v, actor=user.email)
        applied.append(k)
    log_audit(
        db,
        category="admin",
        action="settings_updated",
        actor=user.email,
        message=f"Updated settings: {', '.join(applied)}.",
    )
    db.commit()
    return {"ok": True, "updated": applied}
