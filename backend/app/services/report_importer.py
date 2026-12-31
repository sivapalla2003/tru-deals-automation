"""Amazon Associates India report importer (CSV, TSV, XLSX).

Features:
- Strict file validation (extension, size cap)
- Auto header row & report type detection (earnings, orders, daily_trends, tracking_id, returns, payments)
- Auto column mapping + user override support
- Preview mode before committing
- SHA-256 file deduplication AND per-row fingerprinting (prevents overlapping-period double-counting!)
- Pure Decimal INR currency parsing (handles ₹, Rs., commas, signed negatives, accounting parentheses)
- Transactional DB writes with full ReportSourceRecord provenance
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
from app.models.entities import (
    DailyMetric,
    EarningsRecord,
    Marketplace,
    OrderRecord,
    PaymentRecord,
    ReportImport,
    ReportSourceRecord,
    ReturnAdjustment,
)
from app.services.audit import get_setting, log_audit, notify
from sqlalchemy import select
from sqlalchemy.orm import Session

MAX_REPORT_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = (".csv", ".tsv", ".txt", ".xlsx", ".xls")

# Canonical field aliases for Amazon.in CSV/TSV/XLSX exports
COLUMN_ALIASES: dict[str, list[str]] = {
    "report_date": [
        "date", "report date", "shipped date", "order date", "transaction date",
        "day", "period date", "date shipped", "payment date",
    ],
    "asin": ["asin", "product asin", "item asin", "asin/isbn"],
    "product_title": ["item name", "product title", "title", "product name", "name"],
    "category": ["category", "product category", "department", "product group"],
    "tracking_tag": ["tracking id", "tracking_id", "tracking tag", "associate tag", "tag"],
    "seller": ["seller", "merchant", "fulfilled by"],
    "unit_price": ["price", "unit price", "item price", "price (inr)"],
    "commission_rate_pct": [
        "referral-commission rate", "commission rate", "advertising fee rate",
        "fee rate", "rate (%)", "rate",
    ],
    "clicks": ["clicks", "direct link clicks", "total clicks", "click count"],
    "items_ordered": [
        "total items ordered", "items ordered", "ordered items", "orders",
        "direct-link items ordered", "ordered",
    ],
    "direct_items_ordered": ["items ordered through direct links", "direct items ordered"],
    "other_items_ordered": ["all other items ordered", "other items ordered"],
    "cancelled_items": ["cancelled items", "items cancelled", "canceled items", "cancellations"],
    "items_shipped": [
        "items dispatched", "items shipped", "shipped items", "dispatched items",
        "qty shipped", "shipped", "quantity",
    ],
    "items_returned": ["items returned", "returned items", "returns", "returned qty"],
    "revenue": [
        "revenue", "shipped revenue", "gross revenue", "sales",
        "total revenue", "revenue (inr)", "ordered revenue",
    ],
    "gross_commission": [
        "gross commission", "advertising fees", "commission income",
        "earnings", "total earnings", "commission", "fees", "earnings (inr)",
        "gross earnings",
    ],
    "adjustment_amount": [
        "adjustment", "adjustments", "return adjustment", "returns adjustment",
        "negative adjustment", "adjustment amount", "returns & adjustments",
        "clawback", "returns amount",
    ],
    "net_commission": [
        "net commission", "net earnings", "net advertising fees", "total net earnings",
        "net payout", "final earnings",
    ],
    "payment_amount": ["payment amount", "actual payment", "paid amount", "amount paid", "payout amount"],
    "carried_forward": ["carried forward", "carried forward balance", "opening balance"],
    "tds_deducted": ["tds", "tds deducted", "tax withheld", "withholding tax"],
    "payment_status": ["payment status", "status"],
    "period_month": ["month", "period", "billing period"],
    "reason": ["reason", "adjustment reason", "return reason", "notes", "description"],
}


def compute_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def parse_inr_decimal(value: Any) -> Decimal | None:
    """Parse INR currency strings strictly into Decimal (never float)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"))
    if isinstance(value, (int,)):
        return Decimal(value).quantize(Decimal("0.01"))
    s = str(value).strip()
    if not s or s.lower() in ("nan", "none", "null", "-", "n/a", "--"):
        return None

    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    if s.startswith("-"):
        negative = True
        s = s[1:].strip()
    # Remove currency symbols & commas
    s = re.sub(r"(?i)(?:inr|rs\.?|₹|\s|,|%)", "", s)
    if s.startswith("-"):
        negative = True
        s = s[1:]
    if not s:
        return None
    try:
        dec = Decimal(s).quantize(Decimal("0.01"))
        return -dec if negative else dec
    except InvalidOperation:
        return None


def parse_int(value: Any, default: int = 0) -> int:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    s = str(value).strip().replace(",", "")
    if not s or s.lower() in ("nan", "none", "null", "-", "n/a", "--"):
        return default
    try:
        return int(Decimal(s))
    except (InvalidOperation, ValueError):
        return default


def parse_date_value(value: Any) -> date | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s or s.lower() in ("nan", "none", "null", "-", "n/a"):
        return None

    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%Y/%m/%d",
        "%d-%b-%Y",
        "%d %b %Y",
        "%b %d, %Y",
        "%Y-%m",
    ):
        try:
            dt = datetime.strptime(s[:20], fmt)
            return dt.date()
        except ValueError:
            continue
    # Try pandas tolerant parser as last resort
    try:
        parsed = pd.to_datetime(s, dayfirst=True, errors="coerce")
        if pd.notna(parsed):
            return parsed.date()
    except Exception:
        pass
    return None


def _read_dataframe(raw_bytes: bytes, filename: str) -> tuple[pd.DataFrame, str]:
    lower = filename.lower()
    if not any(lower.endswith(ext) for ext in ALLOWED_EXTENSIONS):
        raise ValueError(
            f"Unsupported file format for '{filename}'. Upload CSV, TSV, TXT, or XLSX."
        )
    if len(raw_bytes) > MAX_REPORT_SIZE_BYTES:
        raise ValueError("Report file exceeds maximum size limit (10 MB).")
    if len(raw_bytes) == 0:
        raise ValueError("Uploaded file is empty.")

    if lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw_bytes), dtype=str)
        return df.fillna(""), "xlsx"

    # Decode text file safely
    text: str
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Could not decode report text encoding.")

    # Auto-detect delimiter (CSV vs TSV) and skip Amazon metadata preamble lines if present
    lines = text.splitlines()
    header_idx = 0
    best_score = -1
    delimiter = "\t" if lower.endswith(".tsv") else ","

    # Detect delimiter from first 10 non-empty lines
    sample_block = "\n".join(lines[:15])
    try:
        dialect = csv.Sniffer().sniff(sample_block, delimiters=",\t;")
        delimiter = dialect.delimiter
    except csv.Error:
        if sample_block.count("\t") > sample_block.count(","):
            delimiter = "\t"

    for i, line in enumerate(lines[:15]):
        cols = [c.strip().lower() for c in line.split(delimiter) if c.strip()]
        if len(cols) < 2:
            continue
        score = sum(
            1
            for c in cols
            if any(alias in c for aliases in COLUMN_ALIASES.values() for alias in aliases)
        )
        if score > best_score:
            best_score = score
            header_idx = i

    trimmed = "\n".join(lines[header_idx:])
    df = pd.read_csv(io.StringIO(trimmed), sep=delimiter, dtype=str).fillna("")
    fmt = "tsv" if delimiter == "\t" else "csv"
    return df, fmt


def auto_map_columns(headers: list[str]) -> dict[str, str]:
    """Return mapping of canonical_field -> actual_column_header."""
    mapping: dict[str, str] = {}
    used_headers: set[str] = set()
    normalized = {h: h.strip().lower() for h in headers}

    # Pass 1: exact matches
    for field_name, aliases in COLUMN_ALIASES.items():
        for h, hl in normalized.items():
            if h in used_headers:
                continue
            if hl in aliases:
                mapping[field_name] = h
                used_headers.add(h)
                break

    # Pass 2: substring matches for unmapped fields
    for field_name, aliases in COLUMN_ALIASES.items():
        if field_name in mapping:
            continue
        for h, hl in normalized.items():
            if h in used_headers:
                continue
            if any(alias in hl for alias in aliases if len(alias) >= 4):
                mapping[field_name] = h
                used_headers.add(h)
                break

    return mapping


def detect_report_type(mapping: dict[str, str], filename: str = "") -> str:
    fn = filename.lower()
    keys = set(mapping.keys())

    if "payment_amount" in keys or "tds_deducted" in keys or "payment" in fn:
        return "payments"
    if ("items_returned" in keys or "adjustment_amount" in keys) and "items_shipped" not in keys and "gross_commission" not in keys:
        return "returns"
    if "return" in fn and "earnings" not in fn:
        return "returns"
    if "tracking_tag" in keys and "asin" not in keys and "product_title" not in keys and "report_date" not in keys:
        return "tracking_id"
    if "report_date" in keys and "asin" not in keys and "product_title" not in keys and ("clicks" in keys or "gross_commission" in keys):
        return "daily_trends"
    if "items_shipped" in keys or "gross_commission" in keys or "net_commission" in keys or "commission_rate_pct" in keys:
        return "earnings"
    if "clicks" in keys or "items_ordered" in keys:
        return "orders"
    return "earnings"


def _row_fingerprint(report_type: str, key_fields: list[Any]) -> str:
    canonical = report_type + "|" + "|".join(str(x or "").strip().lower() for x in key_fields)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _estimate_payout_date(year: int, month: int) -> date:
    """Amazon.in pays ~60 days after end of calendar month (approximated as end of month + 60 days)."""
    if month == 12:
        month_end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(year, month + 1, 1) - timedelta(days=1)
    return month_end + timedelta(days=60)


@dataclass
class ReportPreviewResult:
    filename: str
    file_format: str
    file_sha256: str
    already_imported: bool
    detected_report_type: str
    headers: list[str]
    suggested_mapping: dict[str, str]
    total_rows: int
    sample_rows: list[dict[str, str]]
    warnings: list[str] = field(default_factory=list)


def preview_report(db: Session, raw_bytes: bytes, filename: str) -> ReportPreviewResult:
    sha = compute_sha256(raw_bytes)
    df, fmt = _read_dataframe(raw_bytes, filename)
    headers = [str(c).strip() for c in df.columns]
    df.columns = headers
    mapping = auto_map_columns(headers)
    detected_type = detect_report_type(mapping, filename)
    existing = db.execute(
        select(ReportImport).where(ReportImport.file_sha256 == sha)
    ).scalar_one_or_none()
    warnings: list[str] = []
    if existing:
        warnings.append(
            f"This exact file was already imported on {existing.imported_at.date().isoformat()} "
            f"(type: {existing.report_type}, {existing.imported_rows} rows)."
        )
    if "report_date" not in mapping and detected_type != "tracking_id":
        warnings.append("No date column automatically detected. You can map one manually before importing.")

    sample = df.head(8).to_dict(orient="records")
    return ReportPreviewResult(
        filename=filename,
        file_format=fmt,
        file_sha256=sha,
        already_imported=existing is not None,
        detected_report_type=detected_type,
        headers=headers,
        suggested_mapping=mapping,
        total_rows=len(df),
        sample_rows=sample,
        warnings=warnings,
    )


def import_report(
    db: Session,
    *,
    raw_bytes: bytes,
    filename: str,
    report_type: str | None = None,
    column_mapping: dict[str, str] | None = None,
    fallback_date: date | None = None,
    imported_by: str = "admin",
    allow_reprocess: bool = False,
) -> ReportImport:
    """Import an official Amazon Associates report transactionally with deduplication."""
    sha = compute_sha256(raw_bytes)
    existing = db.execute(
        select(ReportImport).where(ReportImport.file_sha256 == sha)
    ).scalar_one_or_none()
    if existing and not allow_reprocess:
        raise ValueError(
            f"Duplicate report upload blocked. '{existing.filename}' with the same SHA-256 "
            f"was already imported on {existing.imported_at.date().isoformat()}."
        )

    df, fmt = _read_dataframe(raw_bytes, filename)
    headers = [str(c).strip() for c in df.columns]
    df.columns = headers

    final_mapping = column_mapping if column_mapping else auto_map_columns(headers)
    final_type = report_type or detect_report_type(final_mapping, filename)
    default_tag = str(get_setting(db, "associate_tag", "genztrudeals-21"))
    marketplace = db.execute(
        select(Marketplace).where(Marketplace.code == "amazon_in")
    ).scalar_one_or_none()

    if existing and allow_reprocess:
        # Mark superseded hash so new record can be inserted cleanly inside transaction
        existing.status = "superseded"
        existing.file_sha256 = f"{sha[:48]}_sup_{existing.id[:10]}"
        db.flush()

    imp = ReportImport(
        marketplace_id=marketplace.id if marketplace else None,
        filename=filename[:255],
        file_format=fmt,
        file_sha256=sha,
        report_type=final_type,
        total_rows=len(df),
        column_mapping=final_mapping,
        imported_by=imported_by,
        status="completed",
    )
    db.add(imp)
    db.flush()

    imported_count = 0
    duplicate_count = 0
    error_details: list[dict[str, Any]] = []
    min_date: date | None = None
    max_date: date | None = None

    def _get(row: dict[str, str], field_name: str) -> str:
        col = final_mapping.get(field_name)
        if not col:
            return ""
        return str(row.get(col, "")).strip()

    for idx, raw_row in enumerate(df.to_dict(orient="records"), start=1):
        # Skip completely empty summary/blank rows
        if not any(str(v).strip() for v in raw_row.values()):
            continue
        # Skip "Total" / "Totals" footer rows common in Amazon spreadsheets
        first_vals = " ".join(str(v).strip().lower() for v in list(raw_row.values())[:2])
        if first_vals in ("total", "totals", "grand total", "summary"):
            continue

        try:
            r_date = parse_date_value(_get(raw_row, "report_date")) or fallback_date or date.today()
            if min_date is None or r_date < min_date:
                min_date = r_date
            if max_date is None or r_date > max_date:
                max_date = r_date

            tag = _get(raw_row, "tracking_tag") or default_tag
            asin = _get(raw_row, "asin").upper() or None
            title = _get(raw_row, "product_title") or None
            category = _get(raw_row, "category") or None

            # Record raw source provenance fingerprint
            if final_type == "earnings":
                items_shipped = parse_int(_get(raw_row, "items_shipped"), 0)
                revenue = parse_inr_decimal(_get(raw_row, "revenue")) or Decimal("0.00")
                gross_comm = parse_inr_decimal(_get(raw_row, "gross_commission")) or Decimal("0.00")
                adj_raw = parse_inr_decimal(_get(raw_row, "adjustment_amount"))
                adj = adj_raw if adj_raw is not None else Decimal("0.00")
                net_raw = parse_inr_decimal(_get(raw_row, "net_commission"))
                if net_raw is not None:
                    net_comm = net_raw
                    net_includes_adj = True
                else:
                    net_comm = gross_comm + adj
                    net_includes_adj = adj != Decimal("0.00")

                fp = _row_fingerprint("earnings", [r_date.isoformat(), tag, asin or title or idx, items_shipped, revenue, gross_comm, adj, net_comm])
                if db.execute(select(EarningsRecord.id).where(EarningsRecord.record_fingerprint == fp)).scalar_one_or_none():
                    duplicate_count += 1
                    continue

                db.add(
                    EarningsRecord(
                        report_import_id=imp.id,
                        record_fingerprint=fp,
                        report_date=r_date,
                        tracking_tag=tag,
                        asin=asin,
                        product_title=title,
                        category=category,
                        seller=_get(raw_row, "seller") or None,
                        unit_price=parse_inr_decimal(_get(raw_row, "unit_price")),
                        commission_rate_pct=parse_inr_decimal(_get(raw_row, "commission_rate_pct")),
                        items_shipped=items_shipped,
                        revenue=revenue,
                        gross_commission=gross_comm,
                        adjustment_amount=adj,
                        net_commission=net_comm,
                        net_includes_adjustments=net_includes_adj,
                    )
                )

            elif final_type == "orders":
                clicks = parse_int(_get(raw_row, "clicks"), 0)
                direct_ord = parse_int(_get(raw_row, "direct_items_ordered"), 0)
                other_ord = parse_int(_get(raw_row, "other_items_ordered"), 0)
                total_ord_raw = _get(raw_row, "items_ordered")
                items_ord = parse_int(total_ord_raw, direct_ord + other_ord) if total_ord_raw else (direct_ord + other_ord)
                cancelled_str = _get(raw_row, "cancelled_items")
                cancelled = parse_int(cancelled_str, 0) if cancelled_str != "" else None

                fp = _row_fingerprint("orders", [r_date.isoformat(), tag, asin or title or idx, clicks, items_ord])
                if db.execute(select(OrderRecord.id).where(OrderRecord.record_fingerprint == fp)).scalar_one_or_none():
                    duplicate_count += 1
                    continue

                db.add(
                    OrderRecord(
                        report_import_id=imp.id,
                        record_fingerprint=fp,
                        report_date=r_date,
                        tracking_tag=tag,
                        asin=asin,
                        product_title=title,
                        category=category,
                        clicks=clicks,
                        items_ordered=items_ord,
                        direct_items_ordered=direct_ord,
                        other_items_ordered=other_ord,
                        cancelled_items=cancelled,
                    )
                )

            elif final_type in ("daily_trends", "tracking_id"):
                clicks = parse_int(_get(raw_row, "clicks"), 0)
                items_ord = parse_int(_get(raw_row, "items_ordered"), 0)
                items_ship = parse_int(_get(raw_row, "items_shipped"), 0)
                items_ret = parse_int(_get(raw_row, "items_returned"), 0)
                cancelled_str = _get(raw_row, "cancelled_items")
                items_canc = parse_int(cancelled_str, 0) if cancelled_str != "" else None
                revenue = parse_inr_decimal(_get(raw_row, "revenue")) or Decimal("0.00")
                gross_comm = parse_inr_decimal(_get(raw_row, "gross_commission")) or Decimal("0.00")
                adj = parse_inr_decimal(_get(raw_row, "adjustment_amount")) or Decimal("0.00")
                net_raw = parse_inr_decimal(_get(raw_row, "net_commission"))
                net_comm = net_raw if net_raw is not None else (gross_comm + adj)

                fp = _row_fingerprint(final_type, [r_date.isoformat(), tag, clicks, items_ord, items_ship, gross_comm, adj])
                existing_dm = db.execute(
                    select(DailyMetric).where(
                        DailyMetric.metric_date == r_date,
                        DailyMetric.tracking_tag == tag,
                        DailyMetric.source_type == final_type,
                    )
                ).scalar_one_or_none()
                if existing_dm:
                    if not allow_reprocess:
                        duplicate_count += 1
                        continue
                    existing_dm.report_import_id = imp.id
                    existing_dm.clicks = clicks
                    existing_dm.items_ordered = items_ord
                    existing_dm.items_shipped = items_ship
                    existing_dm.items_returned = items_ret
                    existing_dm.items_cancelled = items_canc
                    existing_dm.revenue = revenue
                    existing_dm.gross_commission = gross_comm
                    existing_dm.adjustments = adj
                    existing_dm.net_commission = net_comm
                else:
                    db.add(
                        DailyMetric(
                            report_import_id=imp.id,
                            metric_date=r_date,
                            tracking_tag=tag,
                            source_type=final_type,
                            clicks=clicks,
                            items_ordered=items_ord,
                            items_shipped=items_ship,
                            items_returned=items_ret,
                            items_cancelled=items_canc,
                            revenue=revenue,
                            gross_commission=gross_comm,
                            adjustments=adj,
                            net_commission=net_comm,
                        )
                    )

            elif final_type == "returns":
                items_ret = parse_int(_get(raw_row, "items_returned"), 0)
                adj_raw = parse_inr_decimal(_get(raw_row, "adjustment_amount"))
                if adj_raw is None:
                    adj_raw = parse_inr_decimal(_get(raw_row, "gross_commission")) or Decimal("0.00")
                # Ensure clawback adjustments are signed negative unless explicitly positive refund reversal
                signed_adj = -abs(adj_raw) if adj_raw > 0 and "reversal" not in _get(raw_row, "reason").lower() else adj_raw
                fp = _row_fingerprint("returns", [r_date.isoformat(), tag, asin or title or idx, items_ret, signed_adj])
                if db.execute(select(ReturnAdjustment.id).where(ReturnAdjustment.record_fingerprint == fp)).scalar_one_or_none():
                    duplicate_count += 1
                    continue
                db.add(
                    ReturnAdjustment(
                        report_import_id=imp.id,
                        record_fingerprint=fp,
                        report_date=r_date,
                        tracking_tag=tag,
                        asin=asin,
                        product_title=title,
                        items_returned=items_ret,
                        adjustment_amount=signed_adj,
                        reason=_get(raw_row, "reason") or None,
                        already_reflected_in_earnings=False,
                    )
                )

            elif final_type == "payments":
                period_str = _get(raw_row, "period_month")
                p_date = parse_date_value(period_str) if period_str else r_date
                yr = p_date.year
                mo = p_date.month
                gross_c = parse_inr_decimal(_get(raw_row, "gross_commission")) or Decimal("0.00")
                adj_c = parse_inr_decimal(_get(raw_row, "adjustment_amount")) or Decimal("0.00")
                net_c = parse_inr_decimal(_get(raw_row, "net_commission"))
                if net_c is None:
                    net_c = gross_c + adj_c
                tds = parse_inr_decimal(_get(raw_row, "tds_deducted")) or Decimal("0.00")
                cf_in = parse_inr_decimal(_get(raw_row, "carried_forward")) or Decimal("0.00")
                paid_amt = parse_inr_decimal(_get(raw_row, "payment_amount"))
                raw_status = (_get(raw_row, "payment_status") or "").strip().lower()
                if raw_status in ("paid", "completed", "deposited"):
                    p_status = "paid"
                elif raw_status in ("processing", "initiated"):
                    p_status = "processing"
                elif raw_status in ("adjusted",):
                    p_status = "adjusted"
                elif paid_amt is not None and paid_amt > 0:
                    p_status = "paid"
                else:
                    p_status = "pending" if (net_c + cf_in) >= Decimal("1000.00") else "estimated"

                fp = _row_fingerprint("payments", [yr, mo, gross_c, adj_c, paid_amt])
                existing_pay = db.execute(
                    select(PaymentRecord).where(
                        PaymentRecord.period_year == yr,
                        PaymentRecord.period_month == mo,
                        PaymentRecord.marketplace_code == "amazon_in",
                    )
                ).scalar_one_or_none()
                if existing_pay:
                    existing_pay.report_import_id = imp.id
                    existing_pay.gross_commission = gross_c
                    existing_pay.returns_adjustments = adj_c
                    existing_pay.net_earnings = net_c
                    existing_pay.tds_deducted = tds
                    existing_pay.carried_forward_in = cf_in
                    if paid_amt is not None:
                        existing_pay.actual_payment_amount = paid_amt
                        existing_pay.actual_payment_date = r_date
                    existing_pay.status = p_status
                else:
                    db.add(
                        PaymentRecord(
                            report_import_id=imp.id,
                            marketplace_code="amazon_in",
                            period_year=yr,
                            period_month=mo,
                            gross_commission=gross_c,
                            returns_adjustments=adj_c,
                            net_earnings=net_c,
                            carried_forward_in=cf_in,
                            tds_deducted=tds,
                            estimated_payout_date=_estimate_payout_date(yr, mo),
                            actual_payment_date=r_date if paid_amt is not None else None,
                            actual_payment_amount=paid_amt,
                            status=p_status,
                            reference_note=_get(raw_row, "reason") or None,
                        )
                    )

            # Save provenance record if not already stored
            src_fp = _row_fingerprint(f"src_{final_type}", [fp])
            if not db.execute(
                select(ReportSourceRecord.id).where(ReportSourceRecord.row_fingerprint == src_fp)
            ).scalar_one_or_none():
                db.add(
                    ReportSourceRecord(
                        report_import_id=imp.id,
                        row_index=idx,
                        row_fingerprint=src_fp,
                        record_date=r_date,
                        raw_data={k: str(v)[:300] for k, v in raw_row.items()},
                    )
                )

            imported_count += 1
        except Exception as exc:
            error_details.append({"row": idx, "error": str(exc)[:250]})

    imp.period_start = min_date
    imp.period_end = max_date
    imp.imported_rows = imported_count
    imp.duplicate_rows = duplicate_count
    imp.error_rows = len(error_details)
    imp.error_details = error_details[:100]
    imp.status = "completed" if not error_details else ("partial" if imported_count > 0 else "failed")

    log_audit(
        db,
        category="report_import",
        level="info" if imp.status == "completed" else "warning",
        action="report_imported",
        actor=imported_by,
        entity_type="report_import",
        entity_id=imp.id,
        message=(
            f"Imported '{filename}' ({final_type}): {imported_count} added, "
            f"{duplicate_count} duplicates skipped, {len(error_details)} errors."
        ),
        details={
            "report_type": final_type,
            "imported_rows": imported_count,
            "duplicate_rows": duplicate_count,
            "error_rows": len(error_details),
        },
    )
    if get_setting(db, "notifications_report_imports", True):
        notify(
            db,
            title=f"Report imported: {final_type}",
            message=f"{imported_count} rows imported from {filename} ({duplicate_count} duplicates skipped).",
            severity="success" if imp.status == "completed" else "warning",
        )
    db.commit()
    db.refresh(imp)
    return imp
