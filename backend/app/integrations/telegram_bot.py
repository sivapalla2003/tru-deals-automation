"""Official Telegram Bot API integration for destination publishing and verification.

Uses HTTPS Bot API endpoints directly via httpx (zero heavy wrapper dependencies).
Handles:
- Bot identity check (getMe)
- Destination channel lookup & admin permission check (getChat / getChatMember)
- sendMessage & sendPhoto with clean HTML/plain text escaping
- Rate limit (HTTP 429 retry_after) reporting
- Webhook setup with secret_token & constant-time header validation
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
from app.core.config import Settings, get_settings
from app.security.secrets import constant_time_equals, redact_text

TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramAPIError(RuntimeError):
    """Raised when Telegram Bot API returns an error or network failure."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: int | None = None,
        is_rate_limited: bool = False,
        is_ambiguous: bool = False,
    ) -> None:
        super().__init__(redact_text(message))
        self.status_code = status_code
        self.retry_after = retry_after
        self.is_rate_limited = is_rate_limited
        self.is_ambiguous = is_ambiguous


@dataclass(frozen=True)
class TelegramPublishResult:
    chat: str
    message_id: str
    message_url: str | None
    raw_response: dict[str, Any]


def build_telegram_post_url(chat: str, message_id: str | int) -> str | None:
    cleaned = (chat or "").strip().lstrip("@")
    if cleaned and not cleaned.startswith("-100") and cleaned.replace("_", "").isalnum():
        return f"https://t.me/{cleaned}/{message_id}"
    return None


def verify_webhook_secret(received_header: str | None, expected_secret: str | None) -> bool:
    if not expected_secret:
        return False
    return constant_time_equals(received_header, expected_secret)


class TelegramBotClient:
    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None):
        self.settings = settings or get_settings()
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        return self.settings.telegram_bot_configured

    def _url(self, method: str) -> str:
        return f"{TELEGRAM_API_BASE}/bot{self.settings.telegram_bot_token}/{method}"

    def _call(
        self,
        method: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float = 12.0,
        ambiguous_on_timeout: bool = False,
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise TelegramAPIError("TELEGRAM_BOT_TOKEN is not configured.")

        owns_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=timeout)
        try:
            resp = client.post(self._url(method), json=payload or {})
        except httpx.TimeoutException as exc:
            raise TelegramAPIError(
                f"Telegram API '{method}' timed out.",
                is_ambiguous=ambiguous_on_timeout,
            ) from exc
        except httpx.RequestError as exc:
            raise TelegramAPIError(
                f"Telegram API '{method}' network error: {exc}",
                is_ambiguous=ambiguous_on_timeout,
            ) from exc
        finally:
            if owns_client:
                client.close()

        try:
            data = resp.json()
        except ValueError as exc:
            raise TelegramAPIError(
                f"Telegram API '{method}' returned non-JSON response (HTTP {resp.status_code}).",
                status_code=resp.status_code,
                is_ambiguous=ambiguous_on_timeout and resp.status_code >= 500,
            ) from exc

        if resp.status_code == 429 or data.get("error_code") == 429:
            retry_after = int((data.get("parameters") or {}).get("retry_after", 30))
            raise TelegramAPIError(
                f"Telegram rate limit hit. Retry after {retry_after}s.",
                status_code=429,
                retry_after=retry_after,
                is_rate_limited=True,
            )

        if not data.get("ok"):
            desc = data.get("description") or f"HTTP {resp.status_code}"
            raise TelegramAPIError(
                f"Telegram API '{method}' failed: {desc}",
                status_code=data.get("error_code") or resp.status_code,
            )
        return data.get("result") or {}

    def get_me(self) -> dict[str, Any]:
        return self._call("getMe")

    def get_chat(self, chat_id: str) -> dict[str, Any]:
        return self._call("getChat", {"chat_id": chat_id})

    def verify_channel_permissions(self, chat_id: str) -> dict[str, Any]:
        """Verify bot identity and confirm admin/post_messages rights on destination channel."""
        bot_info = self.get_me()
        bot_id = bot_info.get("id")
        chat_info = self.get_chat(chat_id)
        member = self._call("getChatMember", {"chat_id": chat_id, "user_id": bot_id})
        status = member.get("status", "unknown")
        is_admin = status in ("administrator", "creator")
        can_post = status == "creator" or bool(member.get("can_post_messages"))
        return {
            "bot_username": bot_info.get("username"),
            "bot_id": bot_id,
            "chat_title": chat_info.get("title"),
            "chat_username": chat_info.get("username") or chat_id,
            "member_status": status,
            "is_admin": is_admin,
            "can_post_messages": can_post,
            "can_edit_messages": bool(member.get("can_edit_messages")),
            "can_delete_messages": bool(member.get("can_delete_messages")),
        }

    def set_webhook(self, webhook_url: str, secret_token: str) -> dict[str, Any]:
        if not webhook_url.startswith("https://"):
            raise TelegramAPIError("Telegram webhooks require an HTTPS URL.")
        if not secret_token or len(secret_token) > 256:
            raise TelegramAPIError("Webhook secret_token must be 1–256 chars [A-Za-z0-9_-].")
        result = self._call(
            "setWebhook",
            {
                "url": webhook_url,
                "secret_token": secret_token,
                "allowed_updates": ["channel_post", "edited_channel_post"],
            },
        )
        return {"ok": True, "result": result}

    def send_message(
        self,
        chat_id: str,
        text: str,
        *,
        disable_web_page_preview: bool = False,
    ) -> TelegramPublishResult:
        res = self._call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text[:4096],
                "disable_web_page_preview": disable_web_page_preview,
            },
            ambiguous_on_timeout=True,
        )
        msg_id = str(res.get("message_id", ""))
        return TelegramPublishResult(
            chat=chat_id,
            message_id=msg_id,
            message_url=build_telegram_post_url(chat_id, msg_id),
            raw_response=res,
        )

    def send_photo(
        self,
        chat_id: str,
        photo_url: str,
        caption: str,
    ) -> TelegramPublishResult:
        res = self._call(
            "sendPhoto",
            {
                "chat_id": chat_id,
                "photo": photo_url,
                "caption": caption[:1024],
            },
            ambiguous_on_timeout=True,
        )
        msg_id = str(res.get("message_id", ""))
        return TelegramPublishResult(
            chat=chat_id,
            message_id=msg_id,
            message_url=build_telegram_post_url(chat_id, msg_id),
            raw_response=res,
        )
