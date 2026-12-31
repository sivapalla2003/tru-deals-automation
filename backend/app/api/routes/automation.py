"""Automation Control Center, Source Management, Destinations, and Job Queue routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation.pipeline import (
    check_live_publish_gates,
    execute_publish_job,
    process_deal_event,
)
from app.core.database import get_db
from app.integrations.feed_source import fetch_authorized_rss_feed
from app.models.entities import (
    AdminUser,
    AuditLog,
    Deal,
    DestinationChannel,
    IntegrationStatus,
    PublishingJob,
    SourceChannel,
    SourcePermission,
)
from app.security.auth import get_current_admin
from app.services.audit import get_all_settings, get_setting, log_audit, set_setting

router = APIRouter(prefix="/api", tags=["automation"])


def _serialize_source(s: SourceChannel) -> dict[str, Any]:
    return {
        "id": s.id,
        "name": s.name,
        "url": s.url,
        "handle": s.handle,
        "source_type": s.source_type,
        "authorization_status": s.authorization_status,
        "is_enabled": s.is_enabled,
        "notes": s.notes,
        "last_successful_event_at": s.last_successful_event_at.isoformat() if s.last_successful_event_at else None,
        "last_error": s.last_error,
        "deals_discovered": s.deals_discovered,
        "deals_accepted": s.deals_accepted,
        "deals_rejected": s.deals_rejected,
    }


@router.get("/automation/status")
def automation_status(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings_map = get_all_settings(db)
    allowed_auto, block_reason = check_live_publish_gates(db, is_manual_publish=False)
    allowed_manual, manual_block_reason = check_live_publish_gates(db, is_manual_publish=True)

    destinations = db.execute(select(DestinationChannel)).scalars().all()
    jobs = db.execute(
        select(PublishingJob).order_by(PublishingJob.created_at.desc()).limit(40)
    ).scalars().all()
    activity = db.execute(
        select(AuditLog)
        .where(AuditLog.category.in_(["deal_event", "publish", "telegram", "duplicate", "admin"]))
        .order_by(AuditLog.created_at.desc())
        .limit(25)
    ).scalars().all()

    return {
        "settings": {
            "automation_enabled": bool(settings_map.get("automation_enabled", False)),
            "emergency_stop": bool(settings_map.get("emergency_stop", False)),
            "posting_mode": settings_map.get("posting_mode", "manual_approval"),
            "source_permission_confirmed": bool(settings_map.get("source_permission_confirmed", False)),
            "destination_approval_confirmed": bool(settings_map.get("destination_approval_confirmed", False)),
            "daily_post_limit": int(settings_map.get("daily_post_limit", 20)),
            "min_post_delay_seconds": int(settings_map.get("min_post_delay_seconds", 60)),
            "quiet_hours_enabled": bool(settings_map.get("quiet_hours_enabled", False)),
            "quiet_hours_start": settings_map.get("quiet_hours_start", "23:00"),
            "quiet_hours_end": settings_map.get("quiet_hours_end", "07:00"),
            "duplicate_cooldown_hours": int(settings_map.get("duplicate_cooldown_hours", 72)),
            "max_publish_retries": int(settings_map.get("max_publish_retries", 3)),
            "retry_base_delay_seconds": int(settings_map.get("retry_base_delay_seconds", 30)),
            "category_whitelist": settings_map.get("category_whitelist", []),
            "category_blacklist": settings_map.get("category_blacklist", []),
            "min_verified_price_inr": settings_map.get("min_verified_price_inr"),
            "max_verified_price_inr": settings_map.get("max_verified_price_inr"),
        },
        "gates": {
            "auto_publish_ready": allowed_auto,
            "auto_block_reason": block_reason,
            "manual_publish_ready": allowed_manual,
            "manual_block_reason": manual_block_reason,
        },
        "destinations": [
            {
                "id": d.id,
                "name": d.name,
                "url": d.url,
                "handle": d.handle,
                "amazon_approval_status": d.amazon_approval_status,
                "bot_admin_verified": d.bot_admin_verified,
                "bot_can_post_messages": d.bot_can_post_messages,
                "is_active": d.is_active,
                "last_verified_at": d.last_verified_at.isoformat() if d.last_verified_at else None,
                "last_error": d.last_error,
            }
            for d in destinations
        ],
        "jobs": [
            {
                "id": j.id,
                "deal_id": j.deal_id,
                "status": j.status,
                "attempts": j.attempts,
                "max_attempts": j.max_attempts,
                "scheduled_for": j.scheduled_for.isoformat() if j.scheduled_for else None,
                "next_retry_at": j.next_retry_at.isoformat() if j.next_retry_at else None,
                "last_error": j.last_error,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in jobs
        ],
        "activity": [
            {
                "id": a.id,
                "category": a.category,
                "level": a.level,
                "action": a.action,
                "actor": a.actor,
                "message": a.message,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in activity
        ],
    }


class AutomationConfigBody(BaseModel):
    automation_enabled: bool | None = None
    posting_mode: str | None = None
    daily_post_limit: int | None = Field(default=None, ge=1, le=500)
    min_post_delay_seconds: int | None = Field(default=None, ge=0, le=86400)
    quiet_hours_enabled: bool | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    duplicate_cooldown_hours: int | None = Field(default=None, ge=0, le=720)
    max_publish_retries: int | None = Field(default=None, ge=1, le=10)
    retry_base_delay_seconds: int | None = Field(default=None, ge=5, le=3600)
    category_whitelist: list[str] | None = None
    category_blacklist: list[str] | None = None
    min_verified_price_inr: float | None = None
    max_verified_price_inr: float | None = None


@router.patch("/automation/config")
def update_automation_config(
    body: AutomationConfigBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if body.posting_mode is not None and body.posting_mode not in ("manual_approval", "automatic"):
        raise HTTPException(status_code=400, detail="posting_mode must be 'manual_approval' or 'automatic'.")

    # Block enabling live automation unless destination approval confirmed!
    if body.automation_enabled is True:
        if get_setting(db, "emergency_stop", False):
            raise HTTPException(
                status_code=409,
                detail="Clear Emergency Stop before enabling automation.",
            )
        if not get_setting(db, "destination_approval_confirmed", False):
            raise HTTPException(
                status_code=409,
                detail="Cannot enable live automation until Amazon destination approval for @tru_deals is confirmed.",
            )

    data = body.model_dump(exclude_none=True)
    for k, v in data.items():
        set_setting(db, k, v, actor=user.email)

    # Sync Step 12 Integration Setup Wizard status with live automation flag
    if "automation_enabled" in data:
        live_step = db.execute(
            select(IntegrationStatus).where(IntegrationStatus.key == "live_automation")
        ).scalar_one_or_none()
        if live_step:
            enabled_now = bool(data["automation_enabled"])
            live_step.status = "verified" if enabled_now else "disabled"
            live_step.last_checked_at = datetime.now(timezone.utc)
            live_step.summary = (
                f"Live automation ACTIVE ({get_setting(db, 'posting_mode', 'manual_approval')})."
                if enabled_now
                else "Paused by administrator."
            )

    log_audit(
        db,
        category="admin",
        action="automation_config_updated",
        actor=user.email,
        message=f"Updated automation configuration keys: {', '.join(data.keys())}.",
        details=data,
    )
    db.commit()
    return {"ok": True, "updated": data}


class EmergencyStopBody(BaseModel):
    active: bool


@router.post("/automation/emergency-stop")
def toggle_emergency_stop(
    body: EmergencyStopBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    set_setting(db, "emergency_stop", body.active, actor=user.email)
    if body.active:
        set_setting(db, "automation_enabled", False, actor=user.email)
        live_step = db.execute(
            select(IntegrationStatus).where(IntegrationStatus.key == "live_automation")
        ).scalar_one_or_none()
        if live_step:
            live_step.status = "disabled"
            live_step.last_checked_at = datetime.now(timezone.utc)
            live_step.summary = "Halted by Emergency Stop."
        queued = db.execute(
            select(PublishingJob).where(PublishingJob.status.in_(["queued", "scheduled"]))
        ).scalars().all()
        for j in queued:
            j.status = "cancelled"
            j.last_error = "Cancelled by Emergency Stop."
    log_audit(
        db,
        category="security",
        level="warning" if body.active else "info",
        action="emergency_stop_triggered" if body.active else "emergency_stop_cleared",
        actor=user.email,
        message="Emergency stop ACTIVATED — all publishing halted." if body.active else "Emergency stop cleared.",
    )
    db.commit()
    return {"ok": True, "emergency_stop": body.active}


@router.post("/automation/jobs/{job_id}/retry")
def retry_job(
    job_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(PublishingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Publishing job not found.")
    ok, msg = execute_publish_job(db, job, is_manual_publish=True, actor=user.email)
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"ok": True, "message": msg}


@router.post("/automation/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.get(PublishingJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Publishing job not found.")
    job.status = "cancelled"
    job.last_error = f"Cancelled by {user.email}."
    deal = db.get(Deal, job.deal_id)
    if deal and deal.status in ("scheduled", "approved"):
        deal.status = "pending"
    db.commit()
    return {"ok": True}


@router.post("/automation/poll-feeds")
def poll_authorized_feeds(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Poll all explicitly authorized & enabled RSS/Atom deal feeds and feed entries into the pipeline."""
    sources = db.execute(
        select(SourceChannel).where(
            SourceChannel.source_type == "rss",
            SourceChannel.authorization_status == "authorized",
            SourceChannel.is_enabled.is_(True),
        )
    ).scalars().all()
    if not sources:
        return {"ok": True, "sources_polled": 0, "deals_created": 0, "message": "No authorized RSS sources enabled."}

    total_created = 0
    errors: list[str] = []
    for src in sources:
        try:
            entries = fetch_authorized_rss_feed(src.url)
        except Exception as exc:
            src.last_error = str(exc)[:500]
            errors.append(f"{src.name}: {exc}")
            log_audit(
                db,
                category="deal_event",
                level="error",
                action="feed_poll_failed",
                actor=user.email,
                entity_type="source_channel",
                entity_id=src.id,
                message=f"Feed poll failed for {src.name}: {exc}",
            )
            continue

        src.last_error = None
        for entry in entries:
            combined_text = f"{entry.title}\n{entry.link}\n{entry.summary}"
            outcome = process_deal_event(
                db,
                raw_text=combined_text,
                source=src,
                event_type="rss",
                external_event_id=f"rss:{src.id}:{entry.external_id}",
                override_title=entry.title or None,
                actor="feed_poller",
            )
            total_created += len(outcome.deals_created)
            for deal in outcome.deals_created:
                if deal.status == "approved":
                    job = db.execute(
                        select(PublishingJob).where(
                            PublishingJob.deal_id == deal.id,
                            PublishingJob.status == "queued",
                        )
                    ).scalar_one_or_none()
                    if job:
                        execute_publish_job(db, job, is_manual_publish=False, actor="feed_poller")
        src.last_successful_event_at = datetime.now(timezone.utc)

    db.commit()
    return {"ok": True, "sources_polled": len(sources), "deals_created": total_created, "errors": errors}


# --- Sources Management ---


@router.get("/sources")
def list_sources(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(select(SourceChannel).order_by(SourceChannel.created_at)).scalars().all()
    return {"items": [_serialize_source(s) for s in rows]}


class SourceCreateBody(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=5, max_length=500)
    handle: str | None = Field(default=None, max_length=120)
    source_type: str = Field(default="telegram_channel")
    notes: str | None = None


@router.post("/sources", status_code=201)
def create_source(
    body: SourceCreateBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    existing = db.execute(select(SourceChannel).where(SourceChannel.url == body.url.strip())).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="A source with this URL already exists.")
    src = SourceChannel(
        name=body.name.strip(),
        url=body.url.strip(),
        handle=(body.handle or "").strip() or None,
        source_type=body.source_type,
        authorization_status="permission_pending",
        is_enabled=False,
        notes=body.notes,
    )
    db.add(src)
    db.flush()
    db.add(
        SourcePermission(
            source_id=src.id,
            status="permission_pending",
            granted_by_note="Added by owner — awaiting authorization confirmation.",
        )
    )
    log_audit(
        db,
        category="admin",
        action="source_added",
        actor=user.email,
        entity_type="source_channel",
        entity_id=src.id,
        message=f"Added source '{src.name}' (status=permission_pending, disabled).",
    )
    db.commit()
    db.refresh(src)
    return _serialize_source(src)


class SourceAuthUpdateBody(BaseModel):
    authorization_status: str  # permission_pending, authorized, denied, revoked
    is_enabled: bool = False
    evidence_reference: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)


@router.patch("/sources/{source_id}")
def update_source(
    source_id: str,
    body: SourceAuthUpdateBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    src = db.get(SourceChannel, source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Source not found.")
    if body.authorization_status not in ("permission_pending", "authorized", "denied", "revoked"):
        raise HTTPException(status_code=400, detail="Invalid authorization_status.")
    if body.is_enabled and body.authorization_status != "authorized":
        raise HTTPException(
            status_code=409,
            detail="Cannot enable a source channel until authorization_status is explicitly 'authorized'.",
        )

    src.authorization_status = body.authorization_status
    src.is_enabled = body.is_enabled
    db.add(
        SourcePermission(
            source_id=src.id,
            status=body.authorization_status,
            granted_by_note=body.note,
            evidence_reference=body.evidence_reference,
            confirmed_by_admin=user.email,
            confirmed_at=datetime.now(timezone.utc) if body.authorization_status == "authorized" else None,
        )
    )
    if src.source_type != "manual":
        any_auth = db.execute(
            select(SourceChannel).where(
                SourceChannel.source_type != "manual",
                SourceChannel.authorization_status == "authorized",
                SourceChannel.is_enabled.is_(True),
            )
        ).scalars().first()
        set_setting(db, "source_permission_confirmed", any_auth is not None, actor=user.email)

    log_audit(
        db,
        category="admin",
        action="source_authorization_updated",
        actor=user.email,
        entity_type="source_channel",
        entity_id=src.id,
        message=f"Updated source {src.handle or src.name}: status={body.authorization_status}, enabled={body.is_enabled}.",
    )
    db.commit()
    db.refresh(src)
    return _serialize_source(src)
