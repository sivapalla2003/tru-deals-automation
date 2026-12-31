"""Tests for Amazon Associates report importing (CSV/TSV/XLSX), deduplication, returns & payment reconciliation."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
from app.services.analytics import compute_financial_summary, reconcile_monthly_payments
from app.services.report_importer import import_report, parse_inr_decimal, preview_report


def test_inr_decimal_parsing():
    assert parse_inr_decimal("₹1,234.50") == Decimal("1234.50")
    assert parse_inr_decimal("Rs. 500") == Decimal("500.00")
    assert parse_inr_decimal("-₹120.25") == Decimal("-120.25")
    assert parse_inr_decimal("(45.60)") == Decimal("-45.60")
    assert parse_inr_decimal("N/A") is None


def test_csv_earnings_orders_returns_and_no_double_subtraction(db_session):
    earnings_csv = (
        "Date,ASIN,Item Name,Category,Tracking ID,Items Dispatched,Revenue,Commission Income\n"
        "2026-01-10,B0863TXGM3,Sony Headphones,Electronics,genztrudeals-21,2,\"₹40,000.00\",\"₹1,600.00\"\n"
        "2026-01-15,B09XS7JWHH,Wireless Mouse,Computers,genztrudeals-21,1,\"₹1,500.00\",\"₹100.00\"\n"
    ).encode("utf-8")

    prev = preview_report(db_session, earnings_csv, "jan_earnings.csv")
    assert prev.detected_report_type == "earnings"
    assert prev.total_rows == 2

    imp = import_report(db_session, raw_bytes=earnings_csv, filename="jan_earnings.csv")
    assert imp.imported_rows == 2
    assert imp.duplicate_rows == 0

    # Duplicate exact file blocked
    with pytest.raises(ValueError, match="Duplicate report"):
        import_report(db_session, raw_bytes=earnings_csv, filename="jan_earnings.csv")

    # Overlapping period file: 1 overlapping row skipped, 1 new row imported!
    overlap_csv = (
        "Date,ASIN,Item Name,Category,Tracking ID,Items Dispatched,Revenue,Commission Income\n"
        "2026-01-15,B09XS7JWHH,Wireless Mouse,Computers,genztrudeals-21,1,\"₹1,500.00\",\"₹100.00\"\n"
        "2026-01-20,B0B3N8W2V5,USB Hub,Computers,genztrudeals-21,1,\"₹1,000.00\",\"₹50.00\"\n"
    ).encode("utf-8")
    imp_ov = import_report(db_session, raw_bytes=overlap_csv, filename="jan_overlap.csv")
    assert imp_ov.imported_rows == 1
    assert imp_ov.duplicate_rows == 1

    # Orders CSV (clicks & ordered items)
    orders_csv = (
        "Date,ASIN,Item Name,Tracking ID,Direct Link Clicks,Total Items Ordered\n"
        "2026-01-10,B0863TXGM3,Sony Headphones,genztrudeals-21,100,4\n"
    ).encode("utf-8")
    import_report(db_session, raw_bytes=orders_csv, filename="jan_orders.csv", report_type="orders")

    # Standalone return adjustment CSV
    returns_csv = (
        "Date,ASIN,Items Returned,Return Adjustment,Reason\n"
        "2026-01-25,B09XS7JWHH,1,-100.00,Customer return\n"
    ).encode("utf-8")
    import_report(db_session, raw_bytes=returns_csv, filename="jan_returns.csv", report_type="returns")

    summary = compute_financial_summary(db_session, date(2026, 1, 1), date(2026, 1, 31))
    assert summary["gross_commission"] == "1750.00"
    assert summary["return_adjustments"] == "-100.00"
    assert summary["net_commission"] == "1650.00"
    assert summary["clicks"] == 100
    assert summary["items_ordered"] == 4
    assert summary["conversion_rate"] == "4.00"
    assert summary["earnings_per_click"] == "16.50"
    assert summary["cancelled_orders"] is None  # not explicitly reported

    # Payment reconciliation (~60 days after Jan 31 -> April 1, 2026)
    payments = reconcile_monthly_payments(db_session)
    assert len(payments) == 1
    assert payments[0].net_earnings == Decimal("1650.00")
    assert payments[0].status == "pending"  # >= ₹1,000 threshold
    assert payments[0].estimated_payout_date == date(2026, 4, 1)


def test_xlsx_report_import(db_session):
    df = pd.DataFrame([
        {
            "Date": "2026-02-05",
            "ASIN": "B0863TXGM3",
            "Item Name": "XLSX Test Item",
            "Tracking ID": "genztrudeals-21",
            "Items Dispatched": 1,
            "Revenue": "2000.00",
            "Commission Income": "120.00",
        }
    ])
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    imp = import_report(db_session, raw_bytes=buf.getvalue(), filename="feb_earnings.xlsx")
    assert imp.file_format == "xlsx"
    assert imp.imported_rows == 1


def test_zero_clicks_no_division_by_zero(db_session):
    summary = compute_financial_summary(db_session, date(2026, 1, 1), date(2026, 1, 31))
    assert summary["conversion_rate"] is None
    assert summary["earnings_per_click"] is None
