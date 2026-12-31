"""UTC <-> Asia/Kolkata timezone helpers and dashboard date-range resolution."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def today_ist() -> date:
    return datetime.now(IST).date()


def to_ist_iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).isoformat()


def ist_day_bounds_utc(d: date) -> tuple[datetime, datetime]:
    """Return inclusive start and end UTC datetimes for an IST calendar day."""
    start_ist = datetime.combine(d, time.min, tzinfo=IST)
    end_ist = datetime.combine(d, time.max, tzinfo=IST)
    return start_ist.astimezone(timezone.utc), end_ist.astimezone(timezone.utc)


def resolve_date_range(
    preset: str = "last_30_days",
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[date, date]:
    today = today_ist()
    if preset == "today":
        return today, today
    if preset == "yesterday":
        y = today - timedelta(days=1)
        return y, y
    if preset == "last_7_days":
        return today - timedelta(days=6), today
    if preset == "last_30_days":
        return today - timedelta(days=29), today
    if preset == "current_month":
        return today.replace(day=1), today
    if preset == "previous_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if preset == "current_year":
        return today.replace(month=1, day=1), today
    if preset == "custom" and start_date and end_date:
        if start_date > end_date:
            return end_date, start_date
        return start_date, end_date
    return today - timedelta(days=29), today
