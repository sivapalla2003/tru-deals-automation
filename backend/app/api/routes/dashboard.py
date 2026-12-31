"""Dashboard Overview, Earnings Analytics, and Payment Tracker routes."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.timezone import resolve_date_range
from app.models.entities import AdminUser, IntegrationStatus, PaymentRecord
from app.security.auth import get_current_admin
from app.services.analytics import (
    compute_deal_counts,
    compute_detailed_analytics,
    compute_financial_summary,
    reconcile_monthly_payments,
)
from app.services.audit import get_setting, log_audit

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard/overview")
def dashboard_overview(
    preset: str = Query(default="last_30_days"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    s_date, e_date = resolve_date_range(preset, start_date, end_date)
    deals = compute_deal_counts(db, s_date, e_date)
    finance = compute_financial_summary(db, s_date, e_date)
    integrations = db.execute(
        select(IntegrationStatus).order_by(IntegrationStatus.step_order)
    ).scalars().all()
    settings = get_settings()

    status_counts: dict[str, int] = {}
    for item in integrations:
        status_counts[item.status] = status_counts.get(item.status, 0) + 1

    return {
        "range": {
            "preset": preset,
            "start_date": s_date.isoformat(),
            "end_date": e_date.isoformat(),
            "timezone": settings.app_timezone,
            "currency": settings.app_currency,
        },
        "deals": deals,
        "finance": finance,
        "automation": {
            "enabled": bool(get_setting(db, "automation_enabled", False)),
            "emergency_stop": bool(get_setting(db, "emergency_stop", False)),
            "posting_mode": str(get_setting(db, "posting_mode", "manual_approval")),
            "source_permission_confirmed": bool(get_setting(db, "source_permission_confirmed", False)),
            "destination_approval_confirmed": bool(get_setting(db, "destination_approval_confirmed", False)),
        },
        "integration_health": {
            "total": len(integrations),
            "counts": status_counts,
            "items": [
                {
                    "key": i.key,
                    "display_name": i.display_name,
                    "status": i.status,
                    "summary": i.summary,
                    "last_checked_at": i.last_checked_at.isoformat() if i.last_checked_at else None,
                }
                for i in integrations
            ],
        },
    }


@router.get("/analytics/earnings")
def earnings_analytics(
    preset: str = Query(default="last_30_days"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    s_date, e_date = resolve_date_range(preset, start_date, end_date)
    data = compute_detailed_analytics(db, s_date, e_date)
    data["range"] = {"preset": preset, "start_date": s_date.isoformat(), "end_date": e_date.isoformat()}
    return data


class PaymentUpdateBody(BaseModel):
    period_year: int = Field(ge=2020, le=2100)
    period_month: int = Field(ge=1, le=12)
    gross_commission: Decimal | None = None
    returns_adjustments: Decimal | None = None
    net_earnings: Decimal | None = None
    carried_forward_in: Decimal | None = None
    tds_deducted: Decimal | None = None
    carried_forward_out: Decimal | None = None
    estimated_payout_date: date | None = None
    actual_payment_date: date | None = None
    actual_payment_amount: Decimal | None = None
    status: str = Field(default="estimated")
    reference_note: str | None = Field(default=None, max_length=255)


ALLOWED_PAYMENT_STATUSES = {"estimated", "pending", "processing", "paid", "adjusted", "unknown"}


def _serialize_payment(p: PaymentRecord) -> dict[str, Any]:
    return {
        "id": p.id,
        "period_year": p.period_year,
        "period_month": p.period_month,
        "period_label": f"{p.period_year:04d}-{p.period_month:02d}",
        "marketplace_code": p.marketplace_code,
        "gross_commission": str(p.gross_commission),
        "returns_adjustments": str(p.returns_adjustments),
        "net_earnings": str(p.net_earnings),
        "carried_forward_in": str(p.carried_forward_in),
        "tds_deducted": str(p.tds_deducted),
        "carried_forward_out": str(p.carried_forward_out),
        "estimated_payout_date": p.estimated_payout_date.isoformat() if p.estimated_payout_date else None,
        "actual_payment_date": p.actual_payment_date.isoformat() if p.actual_payment_date else None,
        "actual_payment_amount": str(p.actual_payment_amount) if p.actual_payment_amount is not None else None,
        "status": p.status,
        "reference_note": p.reference_note,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


@router.get("/payments")
def list_payments(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(
        select(PaymentRecord).order_by(PaymentRecord.period_year.desc(), PaymentRecord.period_month.desc())
    ).scalars().all()
    total_paid = sum(
        (Decimal(str(r.actual_payment_amount)) for r in rows if r.status == "paid" and r.actual_payment_amount is not None),
        Decimal("0.00"),
    )
    total_pending = sum(
        (Decimal(str(r.net_earnings)) for r in rows if r.status in ("estimated", "pending", "processing")),
        Decimal("0.00"),
    )
    return {
        "items": [_serialize_payment(r) for r in rows],
        "summary": {
            "total_paid": str(total_paid),
            "total_pending_or_estimated": str(total_pending),
            "neft_minimum_threshold_inr": "1000.00",
            "payout_schedule_note": (
                "Amazon.in pays advertising fees ~60 days after the end of the calendar month "
                "when cumulative balance reaches ₹1,000 (NEFT) or ₹2,500 (Cheque). Subject to TDS."
            ),
        },
    }


@router.post("/payments/reconcile")
def trigger_reconcile(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = reconcile_monthly_payments(db)
    log_audit(
        db,
        category="admin",
        action="payments_reconciled",
        actor=user.email,
        message=f"Reconciled {len(rows)} monthly payout summary record(s).",
        commit=True,
    )
    return {"items": [_serialize_payment(r) for r in rows]}


@router.post("/payments")
def upsert_payment(
    body: PaymentUpdateBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if body.status not in ALLOWED_PAYMENT_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid payment status: {body.status}")

    rec = db.execute(
        select(PaymentRecord).where(
            PaymentRecord.period_year == body.period_year,
            PaymentRecord.period_month == body.period_month,
            PaymentRecord.marketplace_code == "amazon_in",
        )
    ).scalar_one_or_none()

    if not rec:
        rec = PaymentRecord(
            marketplace_code="amazon_in",
            period_year=body.period_year,
            period_month=body.period_month,
        )
        db.add(rec)

    for fld in (
        "gross_commission",
        "returns_adjustments",
        "net_earnings",
        "carried_forward_in",
        "tds_deducted",
        "carried_forward_out",
        "estimated_payout_date",
        "actual_payment_date",
        "actual_payment_amount",
        "reference_note",
    ):
        val = getattr(body, fld)
        if val is not None:
            setattr(rec, fld, val)
    rec.status = body.status

    log_audit(
        db,
        category="admin",
        action="payment_updated",
        actor=user.email,
        entity_type="payment_record",
        entity_id=rec.id,
        message=f"Updated payment record for {body.period_year:04d}-{body.period_month:02d} (status={body.status}).",
    )
    db.commit()
    db.refresh(rec)
    return _serialize_payment(rec)
