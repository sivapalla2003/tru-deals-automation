"""Unit tests for the optional authorized MTProto bridge helper functions (no network/Telethon required)."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_bridge_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "mtproto_bridge.py"
    spec = importlib.util.spec_from_file_location("mtproto_bridge", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_extract_amazon_urls_only_ignores_captions_and_other_domains():
    mod = _load_bridge_module()
    raw = (
        "Third-party caption text should NEVER be forwarded! "
        "Check https://www.amazon.in/dp/B0863TXGM3?tag=other-21 "
        "and https://amzn.to/3ShortLink and https://evil.example.com/spam"
    )
    urls = mod.extract_amazon_urls_only(raw, ["https://www.amazon.in/dp/B09XS7JWHH"])
    assert len(urls) == 3
    assert all("evil.example.com" not in u for u in urls)


def test_build_webhook_payload_omits_source_caption():
    mod = _load_bridge_module()
    payload = mod.build_webhook_payload(
        chat_id=-100123456789,
        chat_username="@iamprasadtech",
        message_id=55,
        amazon_urls=["https://www.amazon.in/dp/B0863TXGM3"],
    )
    post = payload["channel_post"]
    assert post["message_id"] == 55
    assert post["chat"]["username"] == "iamprasadtech"
    assert post["text"] == "https://www.amazon.in/dp/B0863TXGM3"
