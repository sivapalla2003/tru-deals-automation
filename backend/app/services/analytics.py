"""Authoritative financial analytics & Amazon.in payment reconciliation service.

Rules:
- ALL calculations use Decimal (never floating-point!).
- Net commission = Gross commission + signed adjustments (NO double subtraction!).
- Conversion rate = Ordered items / reported clicks * 100 (None when clicks == 0).
- Earnings per click = Net commission / reported clicks (None when clicks == 0).
- Cancelled orders remain None unless explicitly present in imported reports.
- Never fabricates earnings, clicks, or buyer identities.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.core.timezone import ist_day_bounds_utc
from app.models.entities import (
    DailyMetric,
    Deal,
    EarningsRecord,
    OrderRecord,
    PaymentRecord,
    ReportImport,
    ReturnAdjustment,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

ZERO = Decimal("0.00")
NEFT_MIN_THRESHOLD = Decimal("1000.00")


def _d(val: Any) -> Decimal:
    if val is None:
        return ZERO
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _calc_conversion_rate(ordered: int, clicks: int) -> Decimal | None:
    if clicks <= 0:
        return None
    return ((Decimal(ordered) / Decimal(clicks)) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _calc_epc(net_commission: Decimal, clicks: int) -> Decimal | None:
    if clicks <= 0:
        return None
    return (net_commission / Decimal(clicks)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _estimate_payout_date(year: int, month: int) -> date:
    if month == 12:
        month_end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(year, month + 1, 1) - timedelta(days=1)
    return month_end + timedelta(days=60)


def compute_financial_summary(db: Session, start_date: date, end_date: date) -> dict[str, Any]:
    """Aggregate authoritative Amazon-reported metrics without double counting."""
    earnings_rows = db.execute(
        select(EarningsRecord).where(
            EarningsRecord.report_date >= start_date,
            EarningsRecord.report_date <= end_date,
        )
    ).scalars().all()

    order_rows = db.execute(
        select(OrderRecord).where(
            OrderRecord.report_date >= start_date,
            OrderRecord.report_date <= end_date,
        )
    ).scalars().all()

    return_rows = db.execute(
        select(ReturnAdjustment).where(
            ReturnAdjustment.report_date >= start_date,
            ReturnAdjustment.report_date <= end_date,
        )
    ).scalars().all()

    daily_rows = db.execute(
        select(DailyMetric).where(
            DailyMetric.metric_date >= start_date,
            DailyMetric.metric_date <= end_date,
            DailyMetric.source_type == "daily_trends",
        )
    ).scalars().all()

    has_any_reports = db.execute(select(func.count(ReportImport.id))).scalar_one() > 0

    # Avoid double counting: prefer granular EarningsRecord/OrderRecord when present for range,
    # otherwise use DailyMetric daily_trends summary rows.
    gross_commission = ZERO
    adjustments = ZERO
    net_commission = ZERO
    revenue = ZERO
    items_shipped = 0

    if earnings_rows:
        for e in earnings_rows:
            gross_commission += _d(e.gross_commission)
            adjustments += _d(e.adjustment_amount)
            net_commission += _d(e.net_commission) if e.net_includes_adjustments else (_d(e.gross_commission) + _d(e.adjustment_amount))
            revenue += _d(e.revenue)
            items_shipped += int(e.items_shipped or 0)
    elif daily_rows:
        for dm in daily_rows:
            gross_commission += _d(dm.gross_commission)
            adjustments += _d(dm.adjustments)
            net_commission += _d(dm.net_commission)
            revenue += _d(dm.revenue)
            items_shipped += int(dm.items_shipped or 0)

    # Separate standalone returns ONLY when not already reflected in earnings!
    items_returned = 0
    for r in return_rows:
        items_returned += int(r.items_returned or 0)
        if not r.already_reflected_in_earnings:
            adj_val = _d(r.adjustment_amount)
            adjustments += adj_val
            net_commission += adj_val

    if not return_rows and not earnings_rows and daily_rows:
        items_returned = sum(int(dm.items_returned or 0) for dm in daily_rows)

    clicks = 0
    items_ordered = 0
    cancelled_values: list[int] = []

    if order_rows:
        for o in order_rows:
            clicks += int(o.clicks or 0)
            items_ordered += int(o.items_ordered or 0)
            if o.cancelled_items is not None:
                cancelled_values.append(int(o.cancelled_items))
    elif daily_rows:
        for dm in daily_rows:
            clicks += int(dm.clicks or 0)
            items_ordered += int(dm.items_ordered or 0)
            if dm.items_cancelled is not None:
                cancelled_values.append(int(dm.items_cancelled))

    cancelled_orders: int | None = sum(cancelled_values) if cancelled_values else None

    # Actual payments received vs estimated unpaid earnings
    payment_rows = db.execute(select(PaymentRecord)).scalars().all()
    actual_payments_received = sum(
        (_d(p.actual_payment_amount) for p in payment_rows if p.status == "paid" and p.actual_payment_amount is not None),
        ZERO,
    )
    total_reported_net = (
        sum((_d(e.net_commission) for e in db.execute(select(EarningsRecord)).scalars().all()), ZERO)
        + sum(
            (
                _d(r.adjustment_amount)
                for r in db.execute(
                    select(ReturnAdjustment).where(ReturnAdjustment.already_reflected_in_earnings.is_(False))
                ).scalars().all()
            ),
            ZERO,
        )
    )
    if total_reported_net == ZERO and not earnings_rows:
        total_reported_net = sum(
            (_d(dm.net_commission) for dm in db.execute(select(DailyMetric).where(DailyMetric.source_type == "daily_trends")).scalars().all()),
            ZERO,
        )
    estimated_unpaid = max(total_reported_net - actual_payments_received, ZERO)

    last_sync = db.execute(select(func.max(ReportImport.imported_at))).scalar_one()

    return {
        "has_reports": has_any_reports,
        "clicks": clicks if has_any_reports else None,
        "items_ordered": items_ordered if has_any_reports else None,
        "items_shipped": items_shipped if has_any_reports else None,
        "items_returned": items_returned if has_any_reports else None,
        "cancelled_orders": cancelled_orders,
        "revenue": str(_d(revenue)) if has_any_reports else None,
        "gross_commission": str(_d(gross_commission)) if has_any_reports else None,
        "return_adjustments": str(_d(adjustments)) if has_any_reports else None,
        "net_commission": str(_d(net_commission)) if has_any_reports else None,
        "estimated_unpaid_earnings": str(_d(estimated_unpaid)) if has_any_reports else None,
        "actual_payments_received": str(_d(actual_payments_received)) if payment_rows else None,
        "conversion_rate": str(_calc_conversion_rate(items_ordered, clicks)) if (has_any_reports and clicks > 0) else None,
        "earnings_per_click": str(_calc_epc(net_commission, clicks)) if (has_any_reports and clicks > 0) else None,
        "last_report_sync_at": last_sync.isoformat() if last_sync else None,
        "data_source": "Amazon Associates imported reports (manual upload)" if has_any_reports else "No reports imported",
        "reporting_delay_note": "Amazon.in reports are delayed by ~24–48 hrs for orders and ~60 days for payout settlement.",
    }


def compute_deal_counts(db: Session, start_date: date, end_date: date) -> dict[str, int]:
    start_utc, _ = ist_day_bounds_utc(start_date)
    _, end_utc = ist_day_bounds_utc(end_date)

    rows = db.execute(
        select(Deal.status, func.count(Deal.id))
        .where(Deal.discovered_at >= start_utc, Deal.discovered_at <= end_utc)
        .group_by(Deal.status)
    ).all()
    counts = {status: int(cnt) for status, cnt in rows}
    return {
        "total_discovered": sum(counts.values()),
        "published": counts.get("published", 0),
        "pending": counts.get("pending", 0) + counts.get("approved", 0) + counts.get("scheduled", 0),
        "rejected": counts.get("rejected", 0),
        "failed": counts.get("failed", 0),
        "duplicate": counts.get("duplicate", 0),
        "archived": counts.get("archived", 0),
    }


def compute_detailed_analytics(db: Session, start_date: date, end_date: date) -> dict[str, Any]:
    """Compute time series, ASIN-wise, category-wise, tracking-ID-wise, and MoM comparisons."""
    summary = compute_financial_summary(db, start_date, end_date)

    earnings_rows = db.execute(
        select(EarningsRecord).where(
            EarningsRecord.report_date >= start_date,
            EarningsRecord.report_date <= end_date,
        )
    ).scalars().all()
    daily_rows = db.execute(
        select(DailyMetric).where(
            DailyMetric.metric_date >= start_date,
            DailyMetric.metric_date <= end_date,
            DailyMetric.source_type == "daily_trends",
        ).order_by(DailyMetric.metric_date)
    ).scalars().all()
    return_rows = db.execute(
        select(ReturnAdjustment).where(
            ReturnAdjustment.report_date >= start_date,
            ReturnAdjustment.report_date <= end_date,
            ReturnAdjustment.already_reflected_in_earnings.is_(False),
        )
    ).scalars().all()

    # Daily trend series
    daily_map: dict[str, dict[str, Any]] = {}
    if daily_rows:
        for dm in daily_rows:
            k = dm.metric_date.isoformat()
            bucket = daily_map.setdefault(
                k,
                {"date": k, "clicks": 0, "orders": 0, "shipped": 0, "revenue": ZERO, "gross": ZERO, "adjustments": ZERO, "net": ZERO},
            )
            bucket["clicks"] += dm.clicks
            bucket["orders"] += dm.items_ordered
            bucket["shipped"] += dm.items_shipped
            bucket["revenue"] += _d(dm.revenue)
            bucket["gross"] += _d(dm.gross_commission)
            bucket["adjustments"] += _d(dm.adjustments)
            bucket["net"] += _d(dm.net_commission)
    else:
        for e in earnings_rows:
            k = e.report_date.isoformat()
            bucket = daily_map.setdefault(
                k,
                {"date": k, "clicks": 0, "orders": 0, "shipped": 0, "revenue": ZERO, "gross": ZERO, "adjustments": ZERO, "net": ZERO},
            )
            bucket["shipped"] += e.items_shipped
            bucket["revenue"] += _d(e.revenue)
            bucket["gross"] += _d(e.gross_commission)
            bucket["adjustments"] += _d(e.adjustment_amount)
            bucket["net"] += _d(e.net_commission)

    for r in return_rows:
        k = r.report_date.isoformat()
        bucket = daily_map.setdefault(
            k,
            {"date": k, "clicks": 0, "orders": 0, "shipped": 0, "revenue": ZERO, "gross": ZERO, "adjustments": ZERO, "net": ZERO},
        )
        bucket["adjustments"] += _d(r.adjustment_amount)
        bucket["net"] += _d(r.adjustment_amount)

    trend = [
        {
            "date": v["date"],
            "clicks": v["clicks"],
            "orders": v["orders"],
            "shipped": v["shipped"],
            "revenue": str(_d(v["revenue"])),
            "gross_commission": str(_d(v["gross"])),
            "adjustments": str(_d(v["adjustments"])),
            "net_commission": str(_d(v["net"])),
        }
        for _, v in sorted(daily_map.items())
    ]

    # Product / ASIN breakdown
    asin_map: dict[str, dict[str, Any]] = {}
    cat_map: dict[str, dict[str, Any]] = {}
    tag_map: dict[str, dict[str, Any]] = {}
    monthly_map: dict[str, dict[str, Any]] = {}

    for e in earnings_rows:
        ak = e.asin or e.product_title or "Unspecified"
        ab = asin_map.setdefault(
            ak,
            {"asin": e.asin or "—", "title": e.product_title or "Unspecified", "category": e.category or "Uncategorized", "shipped": 0, "revenue": ZERO, "gross": ZERO, "adjustments": ZERO, "net": ZERO},
        )
        ab["shipped"] += e.items_shipped
        ab["revenue"] += _d(e.revenue)
        ab["gross"] += _d(e.gross_commission)
        ab["adjustments"] += _d(e.adjustment_amount)
        ab["net"] += _d(e.net_commission)

        ck = e.category or "Uncategorized"
        cb = cat_map.setdefault(ck, {"category": ck, "shipped": 0, "revenue": ZERO, "net": ZERO})
        cb["shipped"] += e.items_shipped
        cb["revenue"] += _d(e.revenue)
        cb["net"] += _d(e.net_commission)

        tk = e.tracking_tag or "default"
        tb = tag_map.setdefault(tk, {"tracking_tag": tk, "shipped": 0, "revenue": ZERO, "net": ZERO})
        tb["shipped"] += e.items_shipped
        tb["revenue"] += _d(e.revenue)
        tb["net"] += _d(e.net_commission)

        mk = f"{e.report_date.year:04d}-{e.report_date.month:02d}"
        mb = monthly_map.setdefault(mk, {"month": mk, "gross": ZERO, "adjustments": ZERO, "net": ZERO, "shipped": 0})
        mb["gross"] += _d(e.gross_commission)
        mb["adjustments"] += _d(e.adjustment_amount)
        mb["net"] += _d(e.net_commission)
        mb["shipped"] += e.items_shipped

    # Include tracking_id reports if present
    tid_rows = db.execute(
        select(DailyMetric).where(
            DailyMetric.source_type == "tracking_id",
            DailyMetric.metric_date >= start_date,
            DailyMetric.metric_date <= end_date,
        )
    ).scalars().all()
    for tm in tid_rows:
        tb = tag_map.setdefault(tm.tracking_tag, {"tracking_tag": tm.tracking_tag, "shipped": 0, "revenue": ZERO, "net": ZERO})
        tb["shipped"] += tm.items_shipped
        tb["revenue"] += _d(tm.revenue)
        tb["net"] += _d(tm.net_commission)

    by_asin = [
        {**v, "revenue": str(_d(v["revenue"])), "gross_commission": str(_d(v["gross"])), "adjustments": str(_d(v["adjustments"])), "net_commission": str(_d(v["net"]))}
        for v in sorted(asin_map.values(), key=lambda x: x["net"], reverse=True)
    ]
    by_category = [
        {**v, "revenue": str(_d(v["revenue"])), "net_commission": str(_d(v["net"]))}
        for v in sorted(cat_map.values(), key=lambda x: x["net"], reverse=True)
    ]
    by_tracking_id = [
        {**v, "revenue": str(_d(v["revenue"])), "net_commission": str(_d(v["net"]))}
        for v in sorted(tag_map.values(), key=lambda x: x["net"], reverse=True)
    ]
    monthly = [
        {**v, "gross_commission": str(_d(v["gross"])), "adjustments": str(_d(v["adjustments"])), "net_commission": str(_d(v["net"]))}
        for _, v in sorted(monthly_map.items())
    ]

    return {
        "summary": summary,
        "daily_trend": trend,
        "by_asin": by_asin[:100],
        "by_category": by_category,
        "by_tracking_id": by_tracking_id,
        "monthly_comparison": monthly,
        "privacy_notice": (
            "Amazon does not share individual buyer identities, Telegram usernames, phone numbers, "
            "or personal purchase histories. All analytics reflect aggregate & product-level reports only."
        ),
    }


def reconcile_monthly_payments(db: Session) -> list[PaymentRecord]:
    """Compute monthly estimated payout summaries from imported earnings & return adjustments.

    Applies Amazon India NEFT rules: ₹1,000 minimum threshold with rollover, ~60-day schedule.
    Never overwrites confirmed 'paid' records.
    """
    earnings = db.execute(select(EarningsRecord)).scalars().all()
    returns = db.execute(
        select(ReturnAdjustment).where(ReturnAdjustment.already_reflected_in_earnings.is_(False))
    ).scalars().all()

    buckets: dict[tuple[int, int], dict[str, Decimal]] = {}
    for e in earnings:
        key = (e.report_date.year, e.report_date.month)
        b = buckets.setdefault(key, {"gross": ZERO, "adj": ZERO, "net": ZERO})
        b["gross"] += _d(e.gross_commission)
        b["adj"] += _d(e.adjustment_amount)
        b["net"] += _d(e.net_commission)
    for r in returns:
        key = (r.report_date.year, r.report_date.month)
        b = buckets.setdefault(key, {"gross": ZERO, "adj": ZERO, "net": ZERO})
        b["adj"] += _d(r.adjustment_amount)
        b["net"] += _d(r.adjustment_amount)

    rollover = ZERO
    results: list[PaymentRecord] = []
    for (year, month) in sorted(buckets.keys()):
        b = buckets[(year, month)]
        existing = db.execute(
            select(PaymentRecord).where(
                PaymentRecord.period_year == year,
                PaymentRecord.period_month == month,
                PaymentRecord.marketplace_code == "amazon_in",
            )
        ).scalar_one_or_none()

        available = b["net"] + rollover
        if existing and existing.status == "paid":
            # Keep confirmed payment immutable; rollover remaining balance if any
            rollover = max(available - _d(existing.actual_payment_amount) - _d(existing.tds_deducted), ZERO)
            results.append(existing)
            continue

        carry_out = available if available < NEFT_MIN_THRESHOLD else ZERO
        est_date = _estimate_payout_date(year, month) if available >= NEFT_MIN_THRESHOLD else None
        status_val = "pending" if available >= NEFT_MIN_THRESHOLD else "estimated"

        if not existing:
            existing = PaymentRecord(
                marketplace_code="amazon_in",
                period_year=year,
                period_month=month,
                gross_commission=_d(b["gross"]),
                returns_adjustments=_d(b["adj"]),
                net_earnings=_d(b["net"]),
                carried_forward_in=_d(rollover),
                carried_forward_out=_d(carry_out),
                estimated_payout_date=est_date,
                status=status_val,
            )
            db.add(existing)
        else:
            existing.gross_commission = _d(b["gross"])
            existing.returns_adjustments = _d(b["adj"])
            existing.net_earnings = _d(b["net"])
            existing.carried_forward_in = _d(rollover)
            existing.carried_forward_out = _d(carry_out)
            existing.estimated_payout_date = est_date
            if existing.status not in ("processing", "paid", "adjusted"):
                existing.status = status_val

        rollover = carry_out
        results.append(existing)

    db.commit()
    return results
