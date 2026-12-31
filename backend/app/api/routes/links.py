"""Affiliate Link Generator routes (single, bulk, history, CSV export)."""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import AdminUser, AffiliateLink, Marketplace
from app.security.auth import get_current_admin
from app.services.amazon_links import InvalidAmazonInputError, generate_amazon_in_link
from app.services.audit import get_setting, log_audit

router = APIRouter(prefix="/api/links", tags=["links"])


class SingleLinkBody(BaseModel):
    input: str = Field(min_length=3, max_length=2000)


class BulkLinkBody(BaseModel):
    inputs: list[str] = Field(min_length=1, max_length=100)


def _serialize_link(row: AffiliateLink) -> dict[str, Any]:
    return {
        "id": row.id,
        "input_url": row.input_url,
        "resolved_url": row.resolved_url,
        "asin": row.asin,
        "tracking_tag": row.tracking_tag,
        "affiliate_url": row.affiliate_url,
        "stripped_params": row.stripped_params,
        "is_valid": row.is_valid,
        "validation_notes": row.validation_notes,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/generate")
def generate_single(
    body: SingleLinkBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    tag = str(get_setting(db, "associate_tag", settings.amazon_associate_tag))
    try:
        res = generate_amazon_in_link(body.input, tracking_tag=tag, check_dns=not settings.is_testing)
    except InvalidAmazonInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mp = db.execute(select(Marketplace).where(Marketplace.code == "amazon_in")).scalar_one()
    rec = AffiliateLink(
        marketplace_id=mp.id,
        input_url=res.input_url[:2000],
        resolved_url=res.resolved_url[:2000],
        asin=res.product_id,
        tracking_tag=res.tracking_tag,
        affiliate_url=res.affiliate_url,
        stripped_params=res.stripped_params,
        is_valid=res.is_valid,
        validation_notes=res.validation_notes,
        created_by=user.email,
    )
    db.add(rec)
    log_audit(
        db,
        category="asin_validation",
        action="link_generated",
        actor=user.email,
        entity_type="affiliate_link",
        entity_id=rec.id,
        message=f"Generated affiliate link for ASIN {res.product_id} with tag {tag}.",
    )
    db.commit()
    db.refresh(rec)
    return _serialize_link(rec)


@router.post("/bulk-generate")
def generate_bulk(
    body: BulkLinkBody,
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    tag = str(get_setting(db, "associate_tag", settings.amazon_associate_tag))
    mp = db.execute(select(Marketplace).where(Marketplace.code == "amazon_in")).scalar_one()

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for raw in body.inputs:
        item = raw.strip()
        if not item:
            continue
        try:
            res = generate_amazon_in_link(item, tracking_tag=tag, check_dns=not settings.is_testing)
            rec = AffiliateLink(
                marketplace_id=mp.id,
                input_url=res.input_url[:2000],
                resolved_url=res.resolved_url[:2000],
                asin=res.product_id,
                tracking_tag=res.tracking_tag,
                affiliate_url=res.affiliate_url,
                stripped_params=res.stripped_params,
                is_valid=True,
                validation_notes=res.validation_notes,
                created_by=user.email,
            )
            db.add(rec)
            db.flush()
            results.append(_serialize_link(rec))
        except InvalidAmazonInputError as exc:
            errors.append({"input": item[:200], "error": str(exc)})

    db.commit()
    return {"results": results, "errors": errors, "total_success": len(results), "total_failed": len(errors)}


@router.get("/history")
def link_history(
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(AffiliateLink)
    if search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(AffiliateLink.asin.ilike(like) | AffiliateLink.input_url.ilike(like))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(AffiliateLink.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {
        "items": [_serialize_link(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/export-csv")
def export_links_csv(
    user: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rows = db.execute(
        select(AffiliateLink).order_by(AffiliateLink.created_at.desc()).limit(2000)
    ).scalars().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ASIN", "Tracking Tag", "Affiliate URL", "Input URL", "Stripped Params", "Notes", "Created At"])
    for r in rows:
        writer.writerow([
            r.asin,
            r.tracking_tag,
            r.affiliate_url,
            r.input_url,
            ",".join(r.stripped_params or []),
            r.validation_notes or "",
            r.created_at.isoformat() if r.created_at else "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tru_deals_affiliate_links.csv"},
    )
