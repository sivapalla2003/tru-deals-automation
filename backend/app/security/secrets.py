"""Secret redaction and constant-time comparison helpers."""

from __future__ import annotations

import hmac
import re
from typing import Any

SENSITIVE_KEY_PATTERNS = (
    "token",
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "session",
    "credential",
    "private_key",
    "database_url",
)

# Patterns matching Telegram bot tokens, Bearer tokens, AWS/Gemini style keys in text
_REDACT_VALUE_REGEXES = [
    re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b"),  # Telegram Bot Token
    re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
    re.compile(r"\bAIza[0-9A-Za-z_-]{25,}\b"),  # Google/Gemini API key
    re.compile(r"\bAQ\.[0-9A-Za-z_-]{20,}\b"),  # Google AQ-prefixed API key
    re.compile(r"(postgres(?:ql)?(?:\+\w+)?://[^:\s]+:)[^@\s]+(@)", re.IGNORECASE),
]


def constant_time_equals(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def redact_text(value: str) -> str:
    result = value
    result = _REDACT_VALUE_REGEXES[0].sub("[REDACTED_TG_TOKEN]", result)
    result = _REDACT_VALUE_REGEXES[1].sub(r"\1[REDACTED_TOKEN]", result)
    result = _REDACT_VALUE_REGEXES[2].sub("[REDACTED_GEMINI_KEY]", result)
    result = _REDACT_VALUE_REGEXES[3].sub("[REDACTED_GEMINI_KEY]", result)
    result = _REDACT_VALUE_REGEXES[4].sub(r"\1[REDACTED_DB_PASS]\2", result)
    return result


def redact_mapping(data: Any) -> Any:
    """Recursively mask any sensitive dictionary keys or secret-like string values."""
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(pat in key_lower for pat in SENSITIVE_KEY_PATTERNS):
                cleaned[str(k)] = "[REDACTED]"
            else:
                cleaned[str(k)] = redact_mapping(v)
        return cleaned
    if isinstance(data, list):
        return [redact_mapping(item) for item in data]
    if isinstance(data, str):
        return redact_text(data)
    return data
