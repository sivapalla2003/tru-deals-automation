"""Authorized RSS / Atom / JSON deal-feed discovery adapter with SSRF protection.

Allows Tru_deals to automatically discover Amazon India deals from explicitly authorized
public deal feeds, owner-managed RSS feeds, or licensed product feeds — without scraping
unauthorized Telegram channels or bypassing access controls.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx
from app.security.ssrf import UnsafeURLError, ensure_host_resolves_public, validate_url_syntax


@dataclass(frozen=True)
class FeedDealEntry:
    external_id: str
    title: str
    link: str
    summary: str


def fetch_authorized_rss_feed(
    feed_url: str,
    *,
    max_items: int = 20,
    timeout_seconds: float = 10.0,
    check_dns: bool = True,
    http_client: httpx.Client | None = None,
) -> list[FeedDealEntry]:
    """Fetch & parse an authorized RSS/Atom feed safely with strict SSRF checks."""
    cleaned_url, host = validate_url_syntax(feed_url)
    if not cleaned_url.lower().startswith("https://"):
        raise UnsafeURLError("Feed URL must use HTTPS.")
    if check_dns:
        ensure_host_resolves_public(host)

    owns_client = http_client is None
    client = http_client or httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(timeout_seconds, connect=6.0),
        headers={"User-Agent": "TruDealsFeedReader/1.0"},
    )
    try:
        resp = client.get(cleaned_url)
        if resp.status_code != 200:
            raise RuntimeError(f"Feed returned HTTP {resp.status_code}.")
        if len(resp.content) > 2 * 1024 * 1024:
            raise RuntimeError("Feed response exceeds 2 MB limit.")
        return parse_feed_xml(resp.text, max_items=max_items)
    finally:
        if owns_client:
            client.close()


def parse_feed_xml(xml_text: str, *, max_items: int = 20) -> list[FeedDealEntry]:
    """Parse RSS 2.0 or Atom XML safely using stdlib ElementTree."""
    # Defend against basic XML entity expansion attacks
    if "<!ENTITY" in xml_text.upper():
        raise ValueError("XML entities are disallowed for security.")

    root = ET.fromstring(xml_text)
    entries: list[FeedDealEntry] = []

    # RSS 2.0 <channel><item>
    for item in root.findall(".//item")[:max_items]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        guid = (item.findtext("guid") or link or title).strip()
        if link or desc:
            entries.append(FeedDealEntry(external_id=guid[:120], title=title[:300], link=link, summary=desc[:2000]))

    if entries:
        return entries

    # Atom <entry>
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in (root.findall("atom:entry", ns) or root.findall("entry"))[:max_items]:
        title = (entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title") or "").strip()
        link_el = entry.find("atom:link", ns)
        if link_el is None:
            link_el = entry.find("link")
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        summary = (
            entry.findtext("atom:summary", default="", namespaces=ns)
            or entry.findtext("atom:content", default="", namespaces=ns)
            or entry.findtext("summary")
            or ""
        ).strip()
        eid = (entry.findtext("atom:id", default="", namespaces=ns) or entry.findtext("id") or link or title).strip()
        if link or summary:
            entries.append(FeedDealEntry(external_id=eid[:120], title=title[:300], link=link, summary=summary[:2000]))

    return entries
