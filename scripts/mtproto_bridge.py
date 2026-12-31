"""Optional Authorized MTProto Bridge for Tru_deals (Telethon).

PURPOSE:
  Reads NEW messages from an explicitly authorized Telegram source channel
  (where the channel owner granted permission, e.g., @iamprasadtech) and
  forwards ONLY the raw Amazon product URLs + message ID to your own live
  Tru_deals Render webhook (/api/webhooks/telegram).

COMPLIANCE & SAFETY:
  - Refuses to run unless SOURCE_PERMISSION_CONFIRMED=true is explicitly set.
  - Respects Telegram protected content (`message.noforwards`) — skips them.
  - Never copies third-party captions verbatim or downloads unauthorized images.
  - Tru_deals server generates a fresh independent genztrudeals-21 link, writes
    an original English + Telugu caption via Gemini, verifies disclosure, and
    auto-publishes directly to @tru_deals.
  - Respects FloodWaitError rate limits safely.
  - Store TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_WEBHOOK_SECRET ONLY in
    your local gitignored .env file. NEVER commit *.session files!

USAGE:
  1. pip install -r scripts/requirements-mtproto.txt
  2. Set in local .env:
       TELEGRAM_API_ID=...         (from https://my.telegram.org)
       TELEGRAM_API_HASH=...
       TELEGRAM_SOURCE_CHANNEL=@iamprasadtech
       PUBLIC_BASE_URL=https://tru-deals-automation.onrender.com
       TELEGRAM_WEBHOOK_SECRET=... (copy EXACT value from Render Environment)
       SOURCE_PERMISSION_CONFIRMED=true
  3. One-shot test/poll (safe for Task Scheduler):
       python scripts/mtproto_bridge.py --once --limit 5
  4. Real-time listener (runs while PC/host is online):
       python scripts/mtproto_bridge.py --listen
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = REPO_ROOT / "scripts" / ".mtproto_state.json"
URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.IGNORECASE)
AMAZON_HINT_RE = re.compile(r"(amazon\.in|amzn\.to|amzn\.in|a\.co|link\.amazon(?:\.in)?)", re.IGNORECASE)


def load_dotenv_file(env_path: Path) -> None:
    """Minimal zero-dependency .env loader (does not override existing env vars)."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def extract_amazon_urls_only(text: str, extra_urls: list[str] | None = None) -> list[str]:
    """Extract ONLY Amazon India / supported short-link URLs — never copy third-party captions."""
    candidates: list[str] = []
    seen: set[str] = set()
    for raw in (URL_RE.findall(text or "") + (extra_urls or [])):
        cleaned = raw.rstrip(".,;:!?\"')")
        if cleaned and cleaned not in seen and AMAZON_HINT_RE.search(cleaned):
            seen.add(cleaned)
            candidates.append(cleaned)
    return candidates


def build_webhook_payload(
    *,
    chat_id: int,
    chat_username: str,
    message_id: int,
    amazon_urls: list[str],
) -> dict[str, Any]:
    """Build a minimal Telegram Bot API channel_post Update payload with ONLY Amazon URLs."""
    return {
        "update_id": message_id,
        "channel_post": {
            "message_id": message_id,
            "chat": {
                "id": chat_id,
                "username": chat_username.lstrip("@"),
                "type": "channel",
            },
            # Send ONLY the extracted URLs (never copy the source channel's caption text!)
            "text": "\n".join(amazon_urls),
            "entities": [],
        },
    }


def load_last_id(channel_key: str) -> int:
    if not STATE_FILE.is_file():
        return 0
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return int(data.get(channel_key, 0))
    except Exception:
        return 0


def save_last_id(channel_key: str, last_id: int) -> None:
    data: dict[str, int] = {}
    if STATE_FILE.is_file():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    if last_id > int(data.get(channel_key, 0)):
        data[channel_key] = last_id
        STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def forward_to_webhook(
    *,
    webhook_url: str,
    webhook_secret: str,
    payload: dict[str, Any],
    timeout: float = 75.0,
) -> dict[str, Any]:
    """POST minimal update to Tru_deals Render webhook (75s timeout allows free-tier cold start)."""
    resp = httpx.post(
        webhook_url,
        json=payload,
        headers={
            "Content-Type": "application/json",
            "X-Telegram-Bot-Api-Secret-Token": webhook_secret,
        },
        timeout=httpx.Timeout(timeout, connect=15.0),
    )
    resp.raise_for_status()
    return resp.json()


def _extract_entity_urls(message: Any) -> list[str]:
    urls: list[str] = []
    for ent in (getattr(message, "entities", None) or []):
        u = getattr(ent, "url", None)
        if isinstance(u, str) and u.startswith(("http://", "https://")):
            urls.append(u)
    rm = getattr(message, "reply_markup", None)
    if rm and getattr(rm, "rows", None):
        for row in rm.rows:
            for btn in getattr(row, "buttons", None) or []:
                u = getattr(btn, "url", None)
                if isinstance(u, str) and u.startswith(("http://", "https://")):
                    urls.append(u)
    return urls


async def run_bridge(*, once: bool, limit: int, dry_run: bool) -> None:
    load_dotenv_file(REPO_ROOT / ".env")

    if os.environ.get("SOURCE_PERMISSION_CONFIRMED", "").strip().lower() != "true":
        print(
            "REFUSED: Set SOURCE_PERMISSION_CONFIRMED=true in .env ONLY after obtaining "
            "explicit permission from the source channel owner."
        )
        sys.exit(2)

    api_id_raw = os.environ.get("TELEGRAM_API_ID", "").strip()
    api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
    source_channel = os.environ.get("TELEGRAM_SOURCE_CHANNEL", "@iamprasadtech").strip()
    base_url = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    webhook_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()

    if not api_id_raw or not api_hash:
        print("ERROR: TELEGRAM_API_ID and TELEGRAM_API_HASH must be set (get them at https://my.telegram.org).")
        sys.exit(1)
    if not dry_run and (not base_url.startswith("https://") or not webhook_secret):
        print("ERROR: PUBLIC_BASE_URL (https://...) and TELEGRAM_WEBHOOK_SECRET must match your Render service.")
        sys.exit(1)

    webhook_url = f"{base_url}/api/webhooks/telegram"
    session_path = str(REPO_ROOT / "scripts" / "trudeals_mtproto")

    try:
        from telethon import TelegramClient, events
        from telethon.errors import FloodWaitError
    except ImportError:
        print("ERROR: Telethon not installed. Run: pip install -r scripts/requirements-mtproto.txt")
        sys.exit(1)

    client = TelegramClient(session_path, int(api_id_raw), api_hash)
    await client.start()
    print(f"Connected to Telegram MTProto. Authorized source: {source_channel}")
    entity = await client.get_entity(source_channel)
    chat_id = int(getattr(entity, "id", 0))
    chat_username = str(getattr(entity, "username", "") or source_channel.lstrip("@"))
    channel_key = f"@{chat_username.lower()}"

    async def process_msg(msg: Any) -> None:
        if getattr(msg, "noforwards", False):
            print(f"[SKIP] msg {msg.id}: protected content (noforwards=True).")
            return
        text = getattr(msg, "message", "") or getattr(msg, "text", "") or ""
        amazon_urls = extract_amazon_urls_only(text, _extract_entity_urls(msg))
        if not amazon_urls:
            return
        payload = build_webhook_payload(
            chat_id=chat_id,
            chat_username=chat_username,
            message_id=int(msg.id),
            amazon_urls=amazon_urls,
        )
        if dry_run:
            print(f"[DRY RUN] msg {msg.id} -> {len(amazon_urls)} Amazon URL(s): {amazon_urls}")
            return
        try:
            res = forward_to_webhook(
                webhook_url=webhook_url,
                webhook_secret=webhook_secret,
                payload=payload,
            )
            print(f"[OK] msg {msg.id} -> webhook status={res.get('status')} created={res.get('deals_created')} published={res.get('deals_published')}")
            save_last_id(channel_key, int(msg.id))
        except Exception as exc:
            print(f"[ERR] msg {msg.id} failed: {exc}")

    if once:
        last_seen = load_last_id(channel_key)
        print(f"Polling latest {limit} message(s) (last seen ID: {last_seen})...")
        msgs = await client.get_messages(entity, limit=limit)
        # Process oldest -> newest
        for m in reversed(msgs):
            if int(m.id) <= last_seen and not dry_run:
                continue
            try:
                await process_msg(m)
            except FloodWaitError as exc:
                print(f"[RATE LIMIT] FloodWait {exc.seconds}s — exiting cleanly.")
                break
        await client.disconnect()
        return

    print(f"Listening live on {channel_key} -> {webhook_url} (Ctrl+C to stop)")

    @client.on(events.NewMessage(chats=entity))
    async def handler(event: Any) -> None:
        try:
            await process_msg(event.message)
        except FloodWaitError as exc:
            print(f"[RATE LIMIT] Sleeping {exc.seconds}s...")
            await asyncio.sleep(exc.seconds + 1)

    await client.run_until_disconnected()


def main() -> None:
    parser = argparse.ArgumentParser(description="Authorized Tru_deals MTProto Bridge")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Poll recent messages once and exit")
    mode.add_argument("--listen", action="store_true", help="Stay connected and forward new messages live")
    parser.add_argument("--limit", type=int, default=5, help="Max messages to inspect in --once mode")
    parser.add_argument("--dry-run", action="store_true", help="Print extracted Amazon URLs without posting")
    args = parser.parse_args()
    asyncio.run(run_bridge(once=args.once, limit=max(1, min(args.limit, 50)), dry_run=args.dry_run))


if __name__ == "__main__":
    main()
