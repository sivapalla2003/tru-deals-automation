"""Amazon Report Import Center & CSV export routes."""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.timezone import resolve_date_range
from app.models.entities import AdminUser, IntegrationStatus, ReportImport
from app.security.auth import get_current_admin
from app.services.analytics import compute_detailed_analytics
from app.services.report_importer import MAX_REPORT_SIZE_BYTES, import_report, preview_report

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _serialize_import(r: ReportImport) -> dict[str, Any]:
    return {
        "id": r.id,
        "filename": r.filename,
        "file_format": r.file_format,
        "file_sha256": r.file_sha256[:16] + "...",
        "report_type": r.report_type,
        "period_start": r.period_start.isoformat() if r.period_start else None,
        "period_end": r.period_end.isoformat() if r.period_end else None,
        "total_rows": r.total_rows,
        "imported_rows": r.imported_rows,
        "duplicate_rows": r.duplicate_rows,
        "error_rows": r.error_rows,
        "status": r.status,
        "column_mapping": r.column_mapping,
        "error_details": r.error_details,
        "imported_by": r.imported_by,
        "imported_at": r.imported_at.isoformat() if r.imported_at else None,
    }


@router.post("/preview")
async def preview_report_upload(
    file: UploadFile = File(...),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw = await file.read(MAX_REPORT_SIZE_BYTES + 1)
    if len(raw) > MAX_REPORT_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB upload limit.")
    try:
        prev = preview_report(db, raw, file.filename or "report.csv")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "filename": prev.filename,
        "file_format": prev.file_format,
        "file_sha256": prev.file_sha256,
        "already_imported": prev.already_imported,
        "detected_report_type": prev.detected_report_type,
        "headers": prev.headers,
        "suggested_mapping": prev.suggested_mapping,
        "total_rows": prev.total_rows,
        "sample_rows": prev.sample_rows,
        "warnings": prev.warnings,
    }


@router.post("/import", status_code=201)
async def execute_report_import(
    file: UploadFile = File(...),
    report_type: str | None = Form(default=None),
    column_mapping_json: str | None = Form(default=None),
    fallback_date: date | None = Form(default=None),
    allow_reprocess: bool = Form(default=False),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw = await file.read(MAX_REPORT_SIZE_BYTES + 1)
    if len(raw) > MAX_REPORT_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB upload limit.")

    col_map: dict[str, str] | None = None
    if column_mapping_json:
        try:
            parsed = json.loads(column_mapping_json)
            if isinstance(parsed, dict):
                col_map = {str(k): str(v) for k, v in parsed.items() if v}
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column mapping JSON: {exc}") from exc

    try:
        imp = import_report(
            db,
            raw_bytes=raw,
            filename=file.filename or "report.csv",
            report_type=report_type or None,
            column_mapping=col_map,
            fallback_date=fallback_date,
            imported_by=user.email,
            allow_reprocess=allow_reprocess,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Update Integration Setup Wizard step 10 status
    step = db.execute(
        select(IntegrationStatus).where(IntegrationStatus.key == "report_import")
    ).scalar_one_or_none()
    if step and imp.imported_rows > 0:
        step.status = "verified"
        step.summary = f"Latest import: {imp.filename} ({imp.imported_rows} rows)."
        db.commit()

    return _serialize_import(imp)


@router.get("/history")
def list_import_history(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(
        select(ReportImport).order_by(ReportImport.imported_at.desc()).limit(100)
    ).scalars().all()
    return {"items": [_serialize_import(r) for r in rows]}


@router.get("/export-analytics-csv")
def export_analytics_csv(
    preset: str = Query(default="last_30_days"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    s_date, e_date = resolve_date_range(preset, start_date, end_date)
    data = compute_detailed_analytics(db, s_date, e_date)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Clicks", "Orders", "Shipped", "Revenue (INR)", "Gross Commission (INR)", "Adjustments (INR)", "Net Commission (INR)"])
    for row in data["daily_trend"]:
        writer.writerow([
            row["date"],
            row["clicks"],
            row["orders"],
            row["shipped"],
            row["revenue"],
            row["gross_commission"],
            row["adjustments"],
            row["net_commission"],
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=tru_deals_earnings_{s_date}_{e_date}.csv"},
    )
