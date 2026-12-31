"""Telegram Bot API webhook receiver with strict secret-token verification."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation.pipeline import process_deal_event
from app.core.config import get_settings
from app.core.database import get_db
from app.integrations.telegram_bot import verify_webhook_secret
from app.models.entities import SourceChannel
from app.services.audit import log_audit

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.telegram_webhook_secret.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook secret is not configured.",
        )

    if not verify_webhook_secret(
        x_telegram_bot_api_secret_token, settings.telegram_webhook_secret.strip()
    ):
        log_audit(
            db,
            category="security",
            level="warning",
            action="webhook_auth_failed",
            message="Rejected Telegram webhook request with invalid secret token.",
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid webhook secret token.",
        )

    try:
        update = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.") from exc

    post = update.get("channel_post") or update.get("edited_channel_post")
    if not post:
        return {"ok": True, "ignored": "no_channel_post"}

    chat = post.get("chat") or {}
    username = (chat.get("username") or "").strip().lower()
    chat_handle = f"@{username}" if username else str(chat.get("id", ""))
    text = post.get("text") or post.get("caption") or ""
    entities = (post.get("entities") or []) + (post.get("caption_entities") or [])
    ext_id = f"tg:{chat.get('id')}:{post.get('message_id')}"

    # Ignore posts from our own destination channel (prevent self-echo loops!)
    dest_handle = settings.telegram_destination_channel.strip().lower()
    if chat_handle.lower() == dest_handle:
        return {"ok": True, "ignored": "destination_channel_echo"}

    # Look up matching registered source channel — ONLY authorized & enabled sources proceed!
    source = db.execute(
        select(SourceChannel).where(SourceChannel.handle.ilike(chat_handle)).limit(1)
    ).scalar_one_or_none()
    if source is None:
        log_audit(
            db,
            category="deal_event",
            level="warning",
            action="unregistered_channel_ignored",
            message=f"Ignored webhook post from unregistered channel {chat_handle}.",
            commit=True,
        )
        return {"ok": True, "ignored": "unregistered_source"}

    outcome = process_deal_event(
        db,
        raw_text=text,
        source=source,
        event_type="telegram_webhook",
        external_event_id=ext_id,
        entities=entities,
        actor="telegram_webhook",
    )
    return {
        "ok": True,
        "status": outcome.status,
        "deals_created": len(outcome.deals_created),
    }
