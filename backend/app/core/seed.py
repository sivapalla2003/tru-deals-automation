"""Idempotent initial database seeding for Tru_deals.

Seeds fixed project configuration safely WITHOUT hardcoded admin passwords,
fake earnings, or enabling live automation.
"""

from __future__ import annotations

from app.core.config import get_settings
from app.models.entities import (
    AffiliateTrackingId,
    AppSetting,
    DestinationChannel,
    IntegrationStatus,
    Marketplace,
    SourceChannel,
    SourcePermission,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

DEFAULT_SETTINGS: list[tuple[str, object, str]] = [
    ("app_name", "Tru_deals", "Application display name"),
    ("associate_tag", "genztrudeals-21", "Primary Amazon Associates India tracking tag"),
    ("destination_channel", "@tru_deals", "Default Telegram destination channel"),
    ("post_languages", ["en", "te"], "Languages included in deal captions"),
    ("posting_mode", "manual_approval", "manual_approval or automatic"),
    ("automation_enabled", False, "Global automation ON/OFF switch (OFF by default)"),
    ("emergency_stop", False, "Emergency stop kills all pending/queued publishing immediately"),
    ("source_permission_confirmed", False, "Whether source channel owner permission is confirmed"),
    ("destination_approval_confirmed", False, "Whether Amazon approved @tru_deals as a destination"),
    ("daily_post_limit", 20, "Maximum automated posts per IST calendar day"),
    ("min_post_delay_seconds", 60, "Minimum delay between consecutive Telegram posts"),
    ("quiet_hours_enabled", False, "Pause publishing during quiet hours (IST)"),
    ("quiet_hours_start", "23:00", "Quiet hours start (HH:MM IST)"),
    ("quiet_hours_end", "07:00", "Quiet hours end (HH:MM IST)"),
    ("duplicate_cooldown_hours", 72, "Hours before the same ASIN can be reposted"),
    ("max_publish_retries", 3, "Maximum retry attempts on transient publish failures"),
    ("retry_base_delay_seconds", 30, "Initial exponential backoff delay in seconds"),
    ("category_whitelist", [], "Optional allowed categories (empty = allow all)"),
    ("category_blacklist", [], "Blocked product categories"),
    ("min_verified_price_inr", None, "Optional minimum verified price filter (INR)"),
    ("max_verified_price_inr", None, "Optional maximum verified price filter (INR)"),
    (
        "affiliate_disclosure",
        "As an Amazon Associate I earn from qualifying purchases.",
        "Mandatory Amazon Associates disclosure appended to every post",
    ),
    (
        "caption_template",
        (
            "🔥 Amazon Deal | అమెజాన్ డీల్\n\n"
            "📦 Product: {title}\n"
            "{price_line}"
            "✨ మీకు ఉపయోగపడే ప్రోడక్ట్. కొనుగోలు చేసే ముందు ధర మరియు వివరాలను చెక్ చేయండి.\n\n"
            "🛒 Shop on Amazon:\n{affiliate_url}\n\n"
            "#ad | Affiliate link\n\n"
            "{disclosure}\n\n"
            "Price and availability may change."
        ),
        "Deterministic bilingual fallback caption template",
    ),
    ("currency", "INR", "Display currency"),
    ("timezone", "Asia/Kolkata", "Display timezone"),
    ("notifications_failed_posts", True, "Create in-app alerts on failed posts"),
    ("notifications_report_imports", True, "Create in-app alerts on completed report imports"),
    ("notifications_integration_errors", True, "Create in-app alerts on integration errors"),
]

WIZARD_STEPS: list[tuple[str, str, int, str, str]] = [
    (
        "amazon_tracking_id",
        "Amazon Associates Tracking ID",
        1,
        "Configure your Amazon India tracking ID (genztrudeals-21).",
        "https://affiliate-program.amazon.in",
    ),
    (
        "amazon_destination_approval",
        "Amazon Destination Eligibility",
        2,
        "List https://t.me/tru_deals in Associates Central and confirm approval.",
        "https://affiliate-program.amazon.in/home/account/tag/manage",
    ),
    (
        "telegram_bot_token",
        "Telegram Bot Creation",
        3,
        "Create a bot via @BotFather and set TELEGRAM_BOT_TOKEN in environment variables.",
        "https://core.telegram.org/bots/tutorial",
    ),
    (
        "telegram_destination_perms",
        "Telegram Channel Admin Permissions",
        4,
        "Add your bot as Administrator to @tru_deals with Post Messages permission.",
        "https://core.telegram.org/bots/api#chatadministratorrights",
    ),
    (
        "telegram_connection_test",
        "Telegram Connection Test",
        5,
        "Verify bot identity (getMe) and @tru_deals admin permissions.",
        "https://core.telegram.org/bots/api#getme",
    ),
    (
        "source_channel_setup",
        "Authorized Source Channel Setup",
        6,
        "Confirm permission from source channel owner before enabling @iamprasadtech.",
        "https://core.telegram.org/api/obtaining_api_id",
    ),
    (
        "amazon_creators_api",
        "Amazon Creators API (Optional)",
        7,
        "OAuth 2.0 Credential ID & Secret from Associates Central -> Tools -> Creators API.",
        "https://affiliate-program.amazon.in",
    ),
    (
        "gemini_api",
        "Gemini AI Captions (Optional)",
        8,
        "Optional free-tier Gemini API key from Google AI Studio; template fallback built-in.",
        "https://aistudio.google.com/",
    ),
    (
        "database_connection",
        "Persistent Database Connection",
        9,
        "Connect PostgreSQL (Neon free tier recommended — no 30-day expiration).",
        "https://neon.tech/docs",
    ),
    (
        "report_import",
        "Amazon Report Import",
        10,
        "Download official CSV/TSV/XLSX reports from Associates Central and upload.",
        "https://affiliate-program.amazon.in/home/reports",
    ),
    (
        "test_post",
        "Telegram Test Post",
        11,
        "Preview and optionally send a clearly labeled test post after destination approval.",
        "https://core.telegram.org/bots/api#sendmessage",
    ),
    (
        "live_automation",
        "Live Automation Activation",
        12,
        "Final gate: requires verified destination approval, bot test, and explicit confirmation.",
        "https://affiliate-program.amazon.in/help/operating/agreement",
    ),
]


def seed_initial_data(db: Session) -> None:
    """Insert initial reference records only if absent."""
    settings = get_settings()

    # 1. Marketplaces
    amazon = db.execute(
        select(Marketplace).where(Marketplace.code == "amazon_in")
    ).scalar_one_or_none()
    if not amazon:
        amazon = Marketplace(
            code="amazon_in",
            name="Amazon India",
            country="IN",
            currency="INR",
            domain="www.amazon.in",
            is_enabled=True,
            supports_api=True,
            compliance_notes=(
                "Include 'As an Amazon Associate I earn from qualifying purchases.' "
                "and list destination channels in Associates Central."
            ),
        )
        db.add(amazon)
        db.flush()

    flipkart = db.execute(
        select(Marketplace).where(Marketplace.code == "flipkart")
    ).scalar_one_or_none()
    if not flipkart:
        flipkart = Marketplace(
            code="flipkart",
            name="Flipkart Affiliate (Future)",
            country="IN",
            currency="INR",
            domain="www.flipkart.com",
            is_enabled=False,
            supports_api=False,
            compliance_notes="Placeholder for future expansion. Disabled until credentials & approval exist.",
        )
        db.add(flipkart)
        db.flush()

    # 2. Primary Amazon Tracking ID
    tag_val = settings.amazon_associate_tag or "genztrudeals-21"
    tag = db.execute(
        select(AffiliateTrackingId).where(
            AffiliateTrackingId.marketplace_id == amazon.id,
            AffiliateTrackingId.tracking_tag == tag_val,
        )
    ).scalar_one_or_none()
    if not tag:
        db.add(
            AffiliateTrackingId(
                marketplace_id=amazon.id,
                tracking_tag=tag_val,
                label="Primary Tru_deals India Tag",
                is_primary=True,
                is_active=True,
            )
        )

    # 3. Proposed Source Channel (@iamprasadtech) — STRICTLY permission_pending & disabled!
    proposed_source = db.execute(
        select(SourceChannel).where(SourceChannel.url == "https://t.me/iamprasadtech")
    ).scalar_one_or_none()
    if not proposed_source:
        proposed_source = SourceChannel(
            name="iamprasadtech (Proposed)",
            url="https://t.me/iamprasadtech",
            handle="@iamprasadtech",
            source_type="telegram_channel",
            authorization_status="permission_pending",
            is_enabled=False,
            notes=(
                "Preconfigured proposed source channel. DISABLED until explicit permission "
                "from the channel owner and compliant Telegram access are confirmed."
            ),
        )
        db.add(proposed_source)
        db.flush()
        db.add(
            SourcePermission(
                source_id=proposed_source.id,
                status="permission_pending",
                granted_by_note="Initial seed — awaiting owner authorization confirmation.",
            )
        )

    # Manual Submission Source (always authorized for owner use)
    manual_source = db.execute(
        select(SourceChannel).where(SourceChannel.url == "internal://manual-submission")
    ).scalar_one_or_none()
    if not manual_source:
        manual_source = SourceChannel(
            name="Manual URL Submission",
            url="internal://manual-submission",
            handle="manual",
            source_type="manual",
            authorization_status="authorized",
            is_enabled=True,
            notes="Direct product URL/ASIN submissions entered by the Tru_deals administrator.",
        )
        db.add(manual_source)

    # 4. Destination Channel (@tru_deals)
    dest_url = f"https://t.me/{settings.telegram_destination_channel.lstrip('@')}"
    dest = db.execute(
        select(DestinationChannel).where(DestinationChannel.url == dest_url)
    ).scalar_one_or_none()
    if not dest:
        db.add(
            DestinationChannel(
                name="Tru_deals Official Channel",
                url=dest_url,
                handle=settings.telegram_destination_channel,
                platform="telegram",
                amazon_approval_status=(
                    "approved" if settings.destination_approval_confirmed else "pending_confirmation"
                ),
                bot_admin_verified=False,
                bot_can_post_messages=False,
                is_active=True,
            )
        )

    # 5. App Settings
    for key, val, desc in DEFAULT_SETTINGS:
        existing_setting = db.execute(
            select(AppSetting).where(AppSetting.key == key)
        ).scalar_one_or_none()
        if not existing_setting:
            if key == "associate_tag":
                val = tag_val
            elif key == "destination_channel":
                val = settings.telegram_destination_channel
            elif key == "affiliate_disclosure":
                val = settings.affiliate_disclosure
            db.add(AppSetting(key=key, value=val, description=desc))

    # 6. Integration Statuses (Wizard)
    for key, name, order, summary, docs_url in WIZARD_STEPS:
        existing_int = db.execute(
            select(IntegrationStatus).where(IntegrationStatus.key == key)
        ).scalar_one_or_none()
        if not existing_int:
            initial_status = "not_configured"
            if key == "amazon_tracking_id" and tag_val:
                initial_status = "connected"
            elif key == "source_channel_setup":
                initial_status = "permission_pending"
            elif key == "amazon_destination_approval":
                initial_status = (
                    "verified" if settings.destination_approval_confirmed else "permission_pending"
                )
            elif key == "database_connection":
                initial_status = "connected"
            elif key == "telegram_bot_token" and settings.telegram_bot_configured:
                initial_status = "connected"
            elif key == "amazon_creators_api" and settings.amazon_creators_configured:
                initial_status = "connected"
            elif key == "gemini_api" and settings.gemini_configured:
                initial_status = "connected"
            elif key == "live_automation":
                initial_status = "disabled"

            db.add(
                IntegrationStatus(
                    key=key,
                    display_name=name,
                    step_order=order,
                    status=initial_status,
                    summary=summary,
                    docs_url=docs_url,
                )
            )

    db.commit()
