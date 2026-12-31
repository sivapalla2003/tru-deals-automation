"""Amazon India ASIN validation, URL extraction, and canonical affiliate link generation.

Enforces:
- Allowed marketplace domains only (amazon.in, www.amazon.in, m.amazon.in, smile.amazon.in)
- Safe resolution of permitted short links (amzn.to, amzn.in, a.co, link.amazon.in) with SSRF protection
- Strict 10-character alphanumeric ASIN validation (B0... or ISBN-10 style)
- Stripping third-party affiliate tags & tracking parameters
- Inserting configured tracking ID (genztrudeals-21) EXACTLY ONCE
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse

import httpx
from app.security.ssrf import (
    UnsafeURLError,
    is_allowed_amazon_host,
    is_allowed_short_host,
    safe_resolve_short_url,
    validate_url_syntax,
)
from app.services.marketplace_base import GeneratedLinkResult, MarketplaceProvider

# Standard Amazon ASIN: 10 uppercase alphanumeric chars (modern products start with B0, books ISBN-10)
ASIN_EXACT_RE = re.compile(r"^[A-Z0-9]{10}$")

# Extract ASIN from common Amazon URL paths
ASIN_PATH_PATTERNS = [
    re.compile(r"/(?:dp|product|d|exec/obidos/ASIN|o/ASIN)/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"/gp/(?:product|aw/d|offer-listing)/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
    re.compile(r"/[^/]+/dp/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE),
]

# Query params considered safe to preserve (optional product/offer context) — we intentionally
# keep generated links clean and canonical: https://www.amazon.in/dp/ASIN?tag=genztrudeals-21
URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.IGNORECASE)

# Tracking / third-party params always stripped
TRACKING_PARAM_PREFIXES = ("utm_", "pf_rd_", "pd_rd_", "qid", "sr", "ref", "ascsubtag")
TRACKING_PARAM_NAMES = frozenset({
    "tag",
    "linkcode",
    "linkid",
    "creative",
    "creativeasin",
    "camp",
    "psc",
    "th",
    "smid",
    "aref",
    "sp_csd",
    "dib",
    "dib_tag",
    "keywords",
    "__mk_en_in",
    "crid",
    "sprefix",
    "fbclid",
    "gclid",
})


class InvalidAmazonInputError(ValueError):
    """Raised when an input is not a valid Amazon India product URL or ASIN."""


def validate_asin(asin: str) -> str:
    candidate = (asin or "").strip().upper()
    if not ASIN_EXACT_RE.match(candidate):
        raise InvalidAmazonInputError(
            f"Invalid ASIN '{asin}'. ASIN must be exactly 10 alphanumeric characters."
        )
    # Reject obvious non-ASIN words that are pure letters and lowercase in URLs unless clearly valid
    # (Accept standard B0* and numeric/mixed ISBN-10 style)
    return candidate


def extract_asin_from_url(url: str) -> str | None:
    parsed = urlparse(url)
    path = parsed.path or ""
    for pattern in ASIN_PATH_PATTERNS:
        match = pattern.search(path)
        if match:
            return match.group(1).upper()

    # Check query param fallback (e.g., ?asin=B0... or ?ASIN=B0...)
    for key, val in parse_qsl(parsed.query, keep_blank_values=False):
        if key.lower() == "asin" and ASIN_EXACT_RE.match(val.strip().upper()):
            return val.strip().upper()
    return None


def extract_title_hint_from_url(url: str) -> str | None:
    """Extract a clean human-readable product title hint from an Amazon URL slug (no scraping)."""
    parsed = urlparse(url or "")
    match = re.search(r"^/([^/]+)/dp/[A-Z0-9]{10}", parsed.path or "", re.IGNORECASE)
    if not match:
        return None
    slug = match.group(1).strip()
    if slug.lower() in ("gp", "product", "exec", "dp"):
        return None
    title = re.sub(r"[-_]+", " ", slug).strip()
    return title[:180] if len(title) >= 4 else None


def extract_urls_from_text(text: str, entities: list[dict] | None = None) -> list[str]:
    """Extract unique HTTP(S) URLs from message text and optional Telegram entities."""
    urls: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        cleaned = raw.rstrip(".,;:!?\"')")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)

    if text:
        for match in URL_IN_TEXT_RE.findall(text):
            _add(match)

    if entities:
        for ent in entities:
            ent_url = ent.get("url")
            if isinstance(ent_url, str) and ent_url.startswith(("http://", "https://")):
                _add(ent_url)

    return urls


def generate_amazon_in_link(
    raw_input: str,
    tracking_tag: str = "genztrudeals-21",
    *,
    resolve_short_links: bool = True,
    check_dns: bool = True,
    http_client: httpx.Client | None = None,
) -> GeneratedLinkResult:
    """Validate an Amazon India URL, short link, or ASIN and emit canonical affiliate link."""
    if not raw_input or not raw_input.strip():
        raise InvalidAmazonInputError("Please provide an Amazon India product URL, short link, or ASIN.")

    tag = (tracking_tag or "").strip()
    if not tag or not re.match(r"^[A-Za-z0-9._-]{3,64}$", tag):
        raise InvalidAmazonInputError(f"Invalid Amazon Associate tracking tag: '{tracking_tag}'.")

    cleaned = raw_input.strip()
    stripped_params: list[str] = []
    resolved_url = cleaned
    validation_notes: list[str] = []

    # Case 1: Direct ASIN input
    if "://" not in cleaned and "/" not in cleaned and "." not in cleaned:
        asin = validate_asin(cleaned)
        resolved_url = f"https://www.amazon.in/dp/{asin}"
        validation_notes.append("Direct ASIN validated.")
    else:
        # Case 2: URL input (normalize missing scheme only for known amazon/shortener hosts)
        candidate_url = cleaned
        if not candidate_url.lower().startswith(("http://", "https://")):
            if any(
                candidate_url.lower().startswith(prefix)
                for prefix in ("amazon.in/", "www.amazon.in/", "m.amazon.in/", "amzn.to/", "amzn.in/", "a.co/")
            ):
                candidate_url = "https://" + candidate_url
            else:
                raise InvalidAmazonInputError(
                    "Invalid URL format. Provide a full https://www.amazon.in/... URL, supported short link, or 10-character ASIN."
                )

        try:
            validated_url, host = validate_url_syntax(candidate_url)
        except UnsafeURLError as exc:
            raise InvalidAmazonInputError(str(exc)) from exc

        if is_allowed_short_host(host):
            if not resolve_short_links:
                raise InvalidAmazonInputError(
                    f"Short link domain '{host}' requires safe redirect resolution."
                )
            try:
                resolved_url = safe_resolve_short_url(
                    validated_url, check_dns=check_dns, client=http_client
                )
            except UnsafeURLError as exc:
                raise InvalidAmazonInputError(str(exc)) from exc
            validation_notes.append(f"Safely resolved short link from {host}.")
        elif is_allowed_amazon_host(host):
            resolved_url = validated_url
        else:
            raise InvalidAmazonInputError(
                f"Unsupported marketplace domain '{host}'. Only Amazon India (amazon.in) and supported short links are allowed."
            )

        # Inspect query parameters and record stripped tracking params
        parsed_resolved = urlparse(resolved_url)
        existing_params = parse_qsl(parsed_resolved.query, keep_blank_values=True)
        for k, _ in existing_params:
            kl = k.lower()
            if kl in TRACKING_PARAM_NAMES or any(kl.startswith(p) for p in TRACKING_PARAM_PREFIXES):
                if k not in stripped_params:
                    stripped_params.append(k)
            elif k not in stripped_params:
                stripped_params.append(k)

        if "tag" in [p.lower() for p in stripped_params]:
            validation_notes.append("Removed existing tracking tag and replaced with configured tag.")

        extracted = extract_asin_from_url(resolved_url)
        if not extracted:
            raise InvalidAmazonInputError(
                "Could not extract a valid 10-character ASIN from the Amazon India URL."
            )
        asin = validate_asin(extracted)

    # Canonical clean URL with tracking ID appearing EXACTLY ONCE
    canonical_query = urlencode({"tag": tag})
    affiliate_url = f"https://www.amazon.in/dp/{asin}?{canonical_query}"

    # Defensive double-check: tag appears exactly once and host is www.amazon.in
    parsed_final = urlparse(affiliate_url)
    final_tags = [v for k, v in parse_qsl(parsed_final.query) if k == "tag"]
    if parsed_final.netloc != "www.amazon.in" or final_tags != [tag]:
        raise InvalidAmazonInputError("Generated affiliate URL failed integrity self-check.")

    return GeneratedLinkResult(
        marketplace_code="amazon_in",
        product_id=asin,
        input_url=cleaned,
        resolved_url=resolved_url,
        affiliate_url=affiliate_url,
        tracking_tag=tag,
        stripped_params=stripped_params,
        is_valid=True,
        validation_notes=" ".join(validation_notes) if validation_notes else "Valid Amazon India link generated.",
    )


class AmazonIndiaProvider(MarketplaceProvider):
    code = "amazon_in"
    name = "Amazon India"
    domain = "www.amazon.in"
    currency = "INR"

    def supports_input(self, raw_input: str) -> bool:
        val = (raw_input or "").strip()
        if not val:
            return False
        if ASIN_EXACT_RE.match(val.upper()):
            return True
        lower = val.lower()
        return any(
            dom in lower
            for dom in ("amazon.in", "amzn.to", "amzn.in", "a.co", "link.amazon", "link.amazon.in")
        )

    def generate_affiliate_link(self, raw_input: str, tracking_tag: str) -> GeneratedLinkResult:
        return generate_amazon_in_link(raw_input, tracking_tag)

    def required_disclosure(self) -> str:
        return "As an Amazon Associate I earn from qualifying purchases."
