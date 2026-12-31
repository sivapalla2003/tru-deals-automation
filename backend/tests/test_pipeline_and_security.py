"""Tests for automation safety gates, Telegram mocks, Gemini fallback, auth, CSRF & webhook security."""

from __future__ import annotations

from decimal import Decimal

import httpx
from app.automation.pipeline import (
    enqueue_publish_job,
    execute_publish_job,
    process_deal_event,
)
from app.core.config import Settings
from app.integrations.gemini_captions import generate_caption
from app.integrations.telegram_bot import TelegramBotClient
from app.models.entities import DestinationChannel, SourceChannel
from app.security.secrets import redact_mapping, redact_text
from app.services.audit import set_setting
from fastapi.testclient import TestClient
from sqlalchemy import select


def test_unauthorized_dashboard_access_blocked(client: TestClient):
    assert client.get("/api/dashboard/overview").status_code == 401
    assert client.get("/api/deals").status_code == 401
    assert client.get("/api/settings").status_code == 401


def test_csrf_protection_enforced(authed_client: TestClient):
    old_csrf = authed_client.headers.pop("X-CSRF-Token", None)
    resp = authed_client.post("/api/links/generate", json={"input": "B09XS7JWHH"})
    assert resp.status_code == 403
    if old_csrf:
        authed_client.headers["X-CSRF-Token"] = old_csrf


def test_public_registration_disabled_after_setup(authed_client: TestClient):
    resp = authed_client.post(
        "/api/auth/setup",
        json={"email": "hacker@example.org", "full_name": "X", "password": "StrongPassword123"},
    )
    assert resp.status_code == 403


def test_proposed_source_channel_blocked_until_authorized(db_session):
    proposed = db_session.execute(
        select(SourceChannel).where(SourceChannel.handle == "@iamprasadtech")
    ).scalar_one()
    assert proposed.authorization_status == "permission_pending"
    assert proposed.is_enabled is False

    outcome = process_deal_event(
        db_session,
        raw_text="https://www.amazon.in/dp/B09XS7JWHH",
        source=proposed,
        event_type="telegram_webhook",
        external_event_id="evt-1",
    )
    assert outcome.status == "skipped_unauthorized"
    assert outcome.deals_created == []


def test_multiple_products_and_duplicate_detection(db_session):
    manual = db_session.execute(
        select(SourceChannel).where(SourceChannel.source_type == "manual")
    ).scalar_one()

    msg = "Check https://www.amazon.in/dp/B0863TXGM3 and https://www.amazon.in/dp/B09XS7JWHH"
    out1 = process_deal_event(db_session, raw_text=msg, source=manual, event_type="manual_submission")
    assert len(out1.deals_created) == 2

    # Same ASIN within cooldown window is flagged duplicate
    out2 = process_deal_event(
        db_session,
        raw_text="https://www.amazon.in/dp/B0863TXGM3",
        source=manual,
        event_type="manual_submission",
    )
    assert out2.deals_created == []
    assert out2.status == "duplicate"


def test_missing_price_omitted_and_disclosure_present():
    res = generate_caption(
        title="Sample Headphones",
        affiliate_url="https://www.amazon.in/dp/B0863TXGM3?tag=genztrudeals-21",
        verified_price=None,
        price_verified=False,
        settings=Settings(app_env="testing", gemini_api_key=""),
    )
    assert res.provider == "template"
    assert "₹" not in res.caption_text
    assert "As an Amazon Associate I earn from qualifying purchases." in res.caption_text
    assert "https://www.amazon.in/dp/B0863TXGM3?tag=genztrudeals-21" in res.caption_text
    assert "English:" not in res.caption_text
    assert "Telugu:" not in res.caption_text


def test_gemini_quota_exhaustion_falls_back_to_template():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

    mock_http = httpx.Client(transport=httpx.MockTransport(handler))
    res = generate_caption(
        title="Test Mouse",
        affiliate_url="https://www.amazon.in/dp/B09XS7JWHH?tag=genztrudeals-21",
        verified_price=Decimal("1299.00"),
        price_verified=True,
        settings=Settings(app_env="testing", gemini_api_key="fake-key"),
        http_client=mock_http,
    )
    assert res.provider == "template"
    assert "429" in (res.fallback_reason or "")
    assert "₹1,299" in res.caption_text
    assert res.disclosure_verified is True


def test_destination_approval_and_emergency_stop_enforce_gates(db_session):
    manual = db_session.execute(select(SourceChannel).where(SourceChannel.source_type == "manual")).scalar_one()
    out = process_deal_event(db_session, raw_text="B0863TXGM3", source=manual)
    deal = out.deals_created[0]
    job = enqueue_publish_job(db_session, deal)

    # Blocked while destination approval is unconfirmed
    ok, reason = execute_publish_job(db_session, job, is_manual_publish=True)
    assert ok is False
    assert "approval" in reason.lower()

    # Confirm approval & verify mocked Telegram publish succeeds
    set_setting(db_session, "destination_approval_confirmed", True)
    dest = db_session.execute(select(DestinationChannel)).scalar_one()
    dest.amazon_approval_status = "approved"
    db_session.commit()

    def tg_ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 42}})

    tg_client = TelegramBotClient(
        settings=Settings(app_env="testing", telegram_bot_token="123456:TESTTOKEN_ABC"),
        http_client=httpx.Client(transport=httpx.MockTransport(tg_ok_handler)),
    )
    # Emergency stop blocks even manual publish
    set_setting(db_session, "emergency_stop", True)
    db_session.commit()
    ok_stop, reason_stop = execute_publish_job(db_session, job, is_manual_publish=True, tg_client=tg_client)
    assert ok_stop is False
    assert "emergency stop" in reason_stop.lower()

    # Clear stop and publish via mock
    set_setting(db_session, "emergency_stop", False)
    db_session.commit()
    # Patch global token check for this call via env var
    import os
    os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TESTTOKEN_ABC"
    from app.core.config import get_settings
    get_settings.cache_clear()
    try:
        ok_pub, _msg = execute_publish_job(db_session, job, is_manual_publish=True, tg_client=tg_client)
        assert ok_pub is True
        db_session.refresh(deal)
        assert deal.status == "published"
        assert deal.telegram_message_id == "42"
    finally:
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        get_settings.cache_clear()


def test_telegram_rate_limit_and_ambiguous_timeout(db_session):
    import os

    from app.core.config import get_settings

    manual = db_session.execute(select(SourceChannel).where(SourceChannel.source_type == "manual")).scalar_one()
    deal = process_deal_event(db_session, raw_text="B0B3N8W2V5", source=manual).deals_created[0]
    job = enqueue_publish_job(db_session, deal)

    set_setting(db_session, "destination_approval_confirmed", True)
    dest = db_session.execute(select(DestinationChannel)).scalar_one()
    dest.amazon_approval_status = "approved"
    db_session.commit()

    os.environ["TELEGRAM_BOT_TOKEN"] = "123456:TESTTOKEN_ABC"
    get_settings.cache_clear()
    try:
        def rl_handler(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(429, json={"ok": False, "error_code": 429, "parameters": {"retry_after": 15}})

        tg_rl = TelegramBotClient(
            settings=Settings(app_env="testing", telegram_bot_token="123456:TESTTOKEN_ABC"),
            http_client=httpx.Client(transport=httpx.MockTransport(rl_handler)),
        )
        ok, msg = execute_publish_job(db_session, job, is_manual_publish=True, tg_client=tg_rl)
        assert ok is False
        assert "rate limit" in msg.lower()
        assert job.status == "queued"
        assert job.next_retry_at is not None

        def timeout_handler(_req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("Timed out waiting for Telegram")

        tg_to = TelegramBotClient(
            settings=Settings(app_env="testing", telegram_bot_token="123456:TESTTOKEN_ABC"),
            http_client=httpx.Client(transport=httpx.MockTransport(timeout_handler)),
        )
        ok2, _msg2 = execute_publish_job(db_session, job, is_manual_publish=True, tg_client=tg_to)
        assert ok2 is False
        assert job.status == "ambiguous"
    finally:
        os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        get_settings.cache_clear()


def test_webhook_secret_token_enforced(client: TestClient):
    bad = client.post(
        "/api/webhooks/telegram",
        json={"channel_post": {"chat": {"username": "iamprasadtech", "id": -1001}, "message_id": 1, "text": "hi"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
    )
    assert bad.status_code == 403

    good = client.post(
        "/api/webhooks/telegram",
        json={"channel_post": {"chat": {"username": "iamprasadtech", "id": -1001}, "message_id": 1, "text": "https://www.amazon.in/dp/B09XS7JWHH"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "test-webhook-secret-123"},
    )
    assert good.status_code == 200
    assert good.json()["status"] == "skipped_unauthorized"


def test_secret_redaction():
    raw = "token=123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789 key=AIzaSyA12345678901234567890123456"
    red = redact_text(raw)
    assert "ABCDEFGHIJKLMNOPQRSTUVWXYZ" not in red
    assert "AIzaSyA" not in red
    mapped = redact_mapping({"password": "secret", "safe": "ok", "api_key": "xyz"})
    assert mapped["password"] == "[REDACTED]"
    assert mapped["api_key"] == "[REDACTED]"
    assert mapped["safe"] == "ok"
