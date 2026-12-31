"""SSRF protection, private IP blocking, and safe URL/redirect validation."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

ALLOWED_AMAZON_DOMAINS = frozenset({
    "amazon.in",
    "www.amazon.in",
    "m.amazon.in",
    "smile.amazon.in",
})

ALLOWED_SHORT_DOMAINS = frozenset({
    "amzn.to",
    "amzn.in",
    "a.co",
    "link.amazon",
    "link.amazon.in",
    "amzlinks.in",
})

ALL_ALLOWED_REDIRECT_DOMAINS = ALLOWED_AMAZON_DOMAINS | ALLOWED_SHORT_DOMAINS


class UnsafeURLError(ValueError):
    """Raised when a URL fails validation or SSRF safety checks."""


def is_ip_public(ip_str: str) -> bool:
    """Return True only if IP is globally routable (not private/loopback/link-local/reserved)."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_url_syntax(raw_url: str) -> tuple[str, str]:
    """Validate URL scheme (http/https only) and hostname; reject embedded credentials."""
    if not raw_url or not isinstance(raw_url, str):
        raise UnsafeURLError("URL must be a non-empty string.")
    cleaned = raw_url.strip()
    if len(cleaned) > 2048:
        raise UnsafeURLError("URL exceeds maximum allowed length (2048 chars).")
    if any(ch in cleaned for ch in ("\r", "\n", "\t", "\x00")):
        raise UnsafeURLError("URL contains disallowed control characters.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise UnsafeURLError(f"Unsupported URL scheme: '{parsed.scheme}'. Only https/http allowed.")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are not permitted.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeURLError("URL is missing a valid hostname.")
    if host in ("localhost", "metadata.google.internal", "metadata") or host.endswith(".local"):
        raise UnsafeURLError("Local or internal hostnames are blocked.")
    # Reject raw IP literals immediately (Amazon & allowed shorteners always use DNS names)
    try:
        ipaddress.ip_address(host)
        raise UnsafeURLError("Direct IP address URLs are blocked for security.")
    except ValueError:
        pass

    return cleaned, host


def ensure_host_resolves_public(host: str) -> None:
    """Resolve hostname via DNS and confirm every returned IP is globally routable."""
    try:
        addr_info = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"Could not resolve hostname '{host}': {exc}") from exc
    if not addr_info:
        raise UnsafeURLError(f"Hostname '{host}' resolved to no addresses.")
    for entry in addr_info:
        ip_str = entry[4][0]
        if not is_ip_public(ip_str):
            raise UnsafeURLError(f"Hostname '{host}' resolved to non-public IP address (blocked).")


def is_allowed_amazon_host(host: str) -> bool:
    h = host.lower().rstrip(".")
    return h in ALLOWED_AMAZON_DOMAINS


def is_allowed_short_host(host: str) -> bool:
    h = host.lower().rstrip(".")
    return h in ALLOWED_SHORT_DOMAINS


def safe_resolve_short_url(
    url: str,
    *,
    max_hops: int = 5,
    timeout_seconds: float = 6.0,
    check_dns: bool = True,
    client: httpx.Client | None = None,
) -> str:
    """Safely follow redirects ONLY across allowlisted Amazon/shortener domains.

    Prevents SSRF, open redirects to arbitrary hosts, infinite loops, and private IP access.
    """
    current_url, host = validate_url_syntax(url)
    if host not in ALL_ALLOWED_REDIRECT_DOMAINS:
        raise UnsafeURLError(f"Domain '{host}' is not an allowed Amazon India or short-link domain.")

    owns_client = client is None
    http_client = client or httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(timeout_seconds),
        headers={"User-Agent": "TruDealsLinkValidator/1.0"},
    )
    try:
        for _ in range(max_hops + 1):
            current_url, current_host = validate_url_syntax(current_url)
            if current_host not in ALL_ALLOWED_REDIRECT_DOMAINS:
                raise UnsafeURLError(
                    f"Redirect target domain '{current_host}' is not permitted."
                )
            if is_allowed_amazon_host(current_host):
                return current_url

            if check_dns:
                ensure_host_resolves_public(current_host)

            # Use HEAD first; fall back to GET if shortener rejects HEAD (403/404/405)
            response = http_client.head(current_url)
            if response.status_code in (403, 404, 405):
                response = http_client.get(current_url)

            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    raise UnsafeURLError("Short link returned a redirect without a Location header.")
                next_url = urljoin(current_url, location)
                _, next_host = validate_url_syntax(next_url)
                if next_host not in ALL_ALLOWED_REDIRECT_DOMAINS:
                    raise UnsafeURLError(
                        f"Short link redirected to unsupported/unsafe domain '{next_host}'."
                    )
                current_url = next_url
                continue

            # No further redirect; check if current host became amazon.in
            if is_allowed_amazon_host(current_host):
                return current_url
            raise UnsafeURLError(
                f"Short link did not resolve to an Amazon India URL (HTTP {response.status_code})."
            )
        raise UnsafeURLError(f"Short link exceeded maximum redirect hops ({max_hops}).")
    except httpx.RequestError as exc:
        raise UnsafeURLError(f"Failed to resolve short link safely: {exc}") from exc
    finally:
        if owns_client:
            http_client.close()
