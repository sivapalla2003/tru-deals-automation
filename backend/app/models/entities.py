"""Normalized SQLAlchemy ORM models for Tru_deals.

All timestamps are stored internally as UTC.
All monetary values use Numeric(14, 2) -> Decimal (NEVER floating-point).
No fake Amazon customer identity tables exist anywhere in this schema.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


Money = Numeric(14, 2)


# ---------------------------------------------------------------------------
# 1. Admin Users & Sessions
# ---------------------------------------------------------------------------


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Owner")
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    sessions: Mapped[list["AdminSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(512))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["AdminUser"] = relationship(back_populates="sessions")


# ---------------------------------------------------------------------------
# 2. Application Settings (Non-secret config ONLY!)
# ---------------------------------------------------------------------------


class AppSetting(Base):
    __tablename__ = "app_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    updated_by: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# 3. Marketplaces & Affiliate Tracking IDs
# ---------------------------------------------------------------------------


class Marketplace(Base):
    __tablename__ = "marketplaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # amazon_in, flipkart
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(10), nullable=False, default="IN")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    domain: Mapped[str] = mapped_column(String(120), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supports_api: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    compliance_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    tracking_ids: Mapped[list["AffiliateTrackingId"]] = relationship(back_populates="marketplace")


class AffiliateTrackingId(Base):
    __tablename__ = "affiliate_tracking_ids"
    __table_args__ = (
        UniqueConstraint("marketplace_id", "tracking_tag", name="uq_marketplace_tracking_tag"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    marketplace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketplaces.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tracking_tag: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(String(120))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    marketplace: Mapped["Marketplace"] = relationship(back_populates="tracking_ids")


# ---------------------------------------------------------------------------
# 4. Source Channels, Destination Channels & Source Permissions
# ---------------------------------------------------------------------------


class SourceChannel(Base):
    __tablename__ = "source_channels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    handle: Mapped[str | None] = mapped_column(String(120), index=True)
    source_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="telegram_channel"
    )  # telegram_channel, manual, rss, api
    authorization_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="permission_pending", index=True
    )  # permission_pending, authorized, denied, revoked
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    last_successful_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    deals_discovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deals_accepted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deals_rejected: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    permissions: Mapped[list["SourcePermission"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class SourcePermission(Base):
    __tablename__ = "source_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_channels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False)  # permission_pending, authorized, denied, revoked
    granted_by_note: Mapped[str | None] = mapped_column(String(500))
    evidence_reference: Mapped[str | None] = mapped_column(String(500))
    confirmed_by_admin: Mapped[str | None] = mapped_column(String(255))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    source: Mapped["SourceChannel"] = relationship(back_populates="permissions")


class DestinationChannel(Base):
    __tablename__ = "destination_channels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    handle: Mapped[str] = mapped_column(String(120), nullable=False, index=True)  # @tru_deals
    platform: Mapped[str] = mapped_column(String(40), nullable=False, default="telegram")
    amazon_approval_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="pending_confirmation"
    )  # pending_confirmation, approved, rejected
    bot_admin_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bot_can_post_messages: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# 5. Incoming Events, Products, Deals, Affiliate Links, Captions
# ---------------------------------------------------------------------------


class IncomingEvent(Base):
    __tablename__ = "incoming_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_incoming_event_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_channels.id", ondelete="SET NULL"), index=True
    )
    event_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="manual_submission"
    )  # manual_submission, telegram_webhook, telegram_mtproto, api
    external_event_id: Mapped[str | None] = mapped_column(String(120), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text)
    extracted_urls: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    payload_sanitized: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="received", index=True
    )  # received, processed, skipped_unauthorized, skipped_duplicate, failed
    error_reason: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("marketplace_id", "external_id", name="uq_product_marketplace_ext"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    marketplace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketplaces.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # ASIN for Amazon
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), index=True)
    canonical_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(1000))
    image_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    image_source: Mapped[str | None] = mapped_column(String(64))  # creators_api, owner_supplied, none
    verified_price: Mapped[Decimal | None] = mapped_column(Money)
    verified_mrp: Mapped[Decimal | None] = mapped_column(Money)
    verified_discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    price_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    availability: Mapped[str | None] = mapped_column(String(100))
    metadata_source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AffiliateLink(Base):
    __tablename__ = "affiliate_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    marketplace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketplaces.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tracking_id_ref: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("affiliate_tracking_ids.id", ondelete="SET NULL")
    )
    product_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    input_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    resolved_url: Mapped[str | None] = mapped_column(String(2000))
    asin: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    tracking_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    affiliate_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    stripped_params: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    validation_notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Deal(Base):
    __tablename__ = "deals"
    __table_args__ = (
        Index("ix_deals_status_discovered", "status", "discovered_at"),
        Index("ix_deals_asin_discovered", "asin", "discovered_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    marketplace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketplaces.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_channels.id", ondelete="SET NULL"), index=True
    )
    incoming_event_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("incoming_events.id", ondelete="SET NULL")
    )
    affiliate_link_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("affiliate_links.id", ondelete="SET NULL")
    )
    asin: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), index=True)
    affiliate_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(1000))
    image_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_price: Mapped[Decimal | None] = mapped_column(Money)
    verified_mrp: Mapped[Decimal | None] = mapped_column(Money)
    verified_discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    price_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", index=True
    )  # pending, approved, scheduled, publishing, published, rejected, failed, duplicate, archived
    caption_text: Mapped[str | None] = mapped_column(Text)
    caption_language: Mapped[str] = mapped_column(String(20), default="en,te", nullable=False)
    caption_provider: Mapped[str | None] = mapped_column(String(40))  # gemini, template, manual
    telegram_message_id: Mapped[str | None] = mapped_column(String(64), index=True)
    telegram_post_url: Mapped[str | None] = mapped_column(String(500))
    error_reason: Mapped[str | None] = mapped_column(Text)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[str | None] = mapped_column(String(255))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class GeneratedCaption(Base):
    __tablename__ = "generated_captions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(40), nullable=False)  # gemini, template, manual
    model_name: Mapped[str | None] = mapped_column(String(100))
    language: Mapped[str] = mapped_column(String(20), default="en,te", nullable=False)
    caption_text: Mapped[str] = mapped_column(Text, nullable=False)
    disclosure_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    affiliate_url_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    fallback_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 6. Persistent Publishing Queue & Published Messages
# ---------------------------------------------------------------------------


class PublishingJob(Base):
    __tablename__ = "publishing_jobs"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_publishing_job_idempotency"),
        Index("ix_publishing_jobs_status_run_after", "status", "next_retry_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    destination_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("destination_channels.id", ondelete="SET NULL")
    )
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    job_type: Mapped[str] = mapped_column(String(40), nullable=False, default="telegram_publish")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", index=True
    )  # queued, scheduled, running, completed, failed, cancelled, ambiguous
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PublishedMessage(Base):
    __tablename__ = "published_messages"
    __table_args__ = (
        UniqueConstraint("destination_id", "telegram_message_id", name="uq_dest_tg_msg"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    destination_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("destination_channels.id", ondelete="SET NULL")
    )
    job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("publishing_jobs.id", ondelete="SET NULL")
    )
    telegram_chat: Mapped[str] = mapped_column(String(120), nullable=False)
    telegram_message_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    message_url: Mapped[str | None] = mapped_column(String(500))
    caption_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    had_image: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_test_post: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 7. Amazon Reports Import, Provenance, Financial Analytics & Payments
# ---------------------------------------------------------------------------


class ReportImport(Base):
    __tablename__ = "report_imports"
    __table_args__ = (
        UniqueConstraint("file_sha256", name="uq_report_import_sha256"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    marketplace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("marketplaces.id", ondelete="SET NULL")
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # csv, tsv, xlsx
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # earnings, orders, daily_trends, tracking_id, returns, payments
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="completed", index=True
    )  # preview, completed, partial, failed, superseded
    column_mapping: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    error_details: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    imported_by: Mapped[str | None] = mapped_column(String(255))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReportSourceRecord(Base):
    __tablename__ = "report_source_records"
    __table_args__ = (
        UniqueConstraint("row_fingerprint", name="uq_report_row_fingerprint"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_import_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("report_imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    row_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    record_date: Mapped[date | None] = mapped_column(Date, index=True)
    raw_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OrderRecord(Base):
    """Aggregate product/ASIN-level order data from Amazon reports. NO customer PII."""

    __tablename__ = "orders_data"
    __table_args__ = (
        UniqueConstraint("record_fingerprint", name="uq_orders_fingerprint"),
        Index("ix_orders_report_date", "report_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_import_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("report_imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    tracking_tag: Mapped[str | None] = mapped_column(String(100), index=True)
    asin: Mapped[str | None] = mapped_column(String(32), index=True)
    product_title: Mapped[str | None] = mapped_column(String(500))
    category: Mapped[str | None] = mapped_column(String(120), index=True)
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_ordered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    direct_items_ordered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    other_items_ordered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancelled_items: Mapped[int | None] = mapped_column(Integer)  # NULL unless explicitly reported
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EarningsRecord(Base):
    """Authoritative Amazon-reported shipped/dispatched commission data."""

    __tablename__ = "earnings_data"
    __table_args__ = (
        UniqueConstraint("record_fingerprint", name="uq_earnings_fingerprint"),
        Index("ix_earnings_report_date", "report_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_import_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("report_imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    tracking_tag: Mapped[str | None] = mapped_column(String(100), index=True)
    asin: Mapped[str | None] = mapped_column(String(32), index=True)
    product_title: Mapped[str | None] = mapped_column(String(500))
    category: Mapped[str | None] = mapped_column(String(120), index=True)
    seller: Mapped[str | None] = mapped_column(String(160))
    unit_price: Mapped[Decimal | None] = mapped_column(Money)
    commission_rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    items_shipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    revenue: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    gross_commission: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    adjustment_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    net_commission: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    net_includes_adjustments: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReturnAdjustment(Base):
    """Signed return / refund / clawback adjustment records from Amazon reports."""

    __tablename__ = "returns_adjustments"
    __table_args__ = (
        UniqueConstraint("record_fingerprint", name="uq_returns_fingerprint"),
        Index("ix_returns_report_date", "report_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_import_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("report_imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    tracking_tag: Mapped[str | None] = mapped_column(String(100), index=True)
    asin: Mapped[str | None] = mapped_column(String(32), index=True)
    product_title: Mapped[str | None] = mapped_column(String(500))
    items_returned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    adjustment_amount: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )  # Always signed (typically negative for return clawbacks)
    reason: Mapped[str | None] = mapped_column(String(255))
    already_reflected_in_earnings: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DailyMetric(Base):
    """Normalized daily summary metrics from Daily Trends / Tracking ID reports."""

    __tablename__ = "daily_metrics"
    __table_args__ = (
        UniqueConstraint("metric_date", "tracking_tag", "source_type", name="uq_daily_metric_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_import_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("report_imports.id", ondelete="CASCADE"), index=True
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    tracking_tag: Mapped[str] = mapped_column(String(100), nullable=False, default="default")
    source_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="daily_trends"
    )  # daily_trends, tracking_id, computed
    clicks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_ordered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_shipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_returned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    items_cancelled: Mapped[int | None] = mapped_column(Integer)
    revenue: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    gross_commission: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    adjustments: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    net_commission: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PaymentRecord(Base):
    """Monthly commission payout summaries and reconciliation (no bank credentials!)."""

    __tablename__ = "payment_records"
    __table_args__ = (
        UniqueConstraint("period_year", "period_month", "marketplace_code", name="uq_payment_period"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_import_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("report_imports.id", ondelete="SET NULL")
    )
    marketplace_code: Mapped[str] = mapped_column(String(32), nullable=False, default="amazon_in")
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_month: Mapped[int] = mapped_column(Integer, nullable=False)
    gross_commission: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    returns_adjustments: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    net_earnings: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    carried_forward_in: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    tds_deducted: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    carried_forward_out: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    estimated_payout_date: Mapped[date | None] = mapped_column(Date)
    actual_payment_date: Mapped[date | None] = mapped_column(Date)
    actual_payment_amount: Mapped[Decimal | None] = mapped_column(Money)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="estimated", index=True
    )  # estimated, pending, processing, paid, adjusted, unknown
    reference_note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# 8. Integration Status, Audit Logs & Notifications
# ---------------------------------------------------------------------------


class IntegrationStatus(Base):
    __tablename__ = "integration_statuses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="not_configured", index=True
    )  # not_configured, permission_pending, connected, verified, failed, disabled
    summary: Mapped[str | None] = mapped_column(String(500))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    docs_url: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_category_created", "category", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # deal_event, url_extract, asin_validation, duplicate, caption, publish, telegram, report_import, integration, admin, security
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="info")  # info, warning, error
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    actor: Mapped[str] = mapped_column(String(255), nullable=False, default="system")
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_redacted: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class NotificationRecord(Base):
    __tablename__ = "notification_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")  # info, warning, error, success
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
