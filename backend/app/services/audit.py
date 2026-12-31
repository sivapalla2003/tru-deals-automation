"""Audit logging, redacted diagnostics, app settings accessors, and notifications."""

from __future__ import annotations

from typing import Any

from app.models.entities import AppSetting, AuditLog, NotificationRecord
from app.security.secrets import redact_mapping, redact_text
from sqlalchemy import select
from sqlalchemy.orm import Session


def log_audit(
    db: Session,
    *,
    category: str,
    action: str,
    message: str,
    actor: str = "system",
    level: str = "info",
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        category=category,
        level=level,
        action=action,
        actor=actor,
        entity_type=entity_type,
        entity_id=entity_id,
        message=redact_text(message),
        details_redacted=redact_mapping(details or {}),
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry


def notify(
    db: Session,
    *,
    title: str,
    message: str,
    severity: str = "info",
    commit: bool = False,
) -> NotificationRecord:
    rec = NotificationRecord(
        title=redact_text(title)[:200],
        message=redact_text(message),
        severity=severity,
    )
    db.add(rec)
    if commit:
        db.commit()
    return rec


def get_setting(db: Session, key: str, default: Any = None) -> Any:
    row = db.execute(select(AppSetting).where(AppSetting.key == key)).scalar_one_or_none()
    if row is None:
        return default
    return row.value


def set_setting(
    db: Session,
    key: str,
    value: Any,
    *,
    actor: str = "admin",
    description: str | None = None,
) -> AppSetting:
    row = db.execute(select(AppSetting).where(AppSetting.key == key)).scalar_one_or_none()
    if row is None:
        row = AppSetting(key=key, value=value, description=description, updated_by=actor)
        db.add(row)
    else:
        row.value = value
        row.updated_by = actor
        if description is not None:
            row.description = description
    db.flush()
    return row


def get_all_settings(db: Session) -> dict[str, Any]:
    rows = db.execute(select(AppSetting)).scalars().all()
    return {r.key: r.value for r in rows}
