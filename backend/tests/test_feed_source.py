"""Tests for authorized RSS/Atom deal-feed discovery adapter."""

from __future__ import annotations

import pytest
from app.integrations.feed_source import parse_feed_xml


def test_parse_rss_feed_extracts_amazon_deals():
    rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Authorized Deals</title>
      <item>
        <title>Sony Headphones Deal</title>
        <link>https://www.amazon.in/dp/B0863TXGM3</link>
        <description>Check latest price</description>
        <guid>deal-1</guid>
      </item>
    </channel></rss>"""
    items = parse_feed_xml(rss)
    assert len(items) == 1
    assert items[0].external_id == "deal-1"
    assert items[0].title == "Sony Headphones Deal"
    assert "B0863TXGM3" in items[0].link


def test_parse_atom_feed():
    atom = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>entry-1</id>
        <title>USB Hub Offer</title>
        <link href="https://www.amazon.in/dp/B0B3N8W2V5"/>
        <summary>Available now</summary>
      </entry>
    </feed>"""
    items = parse_feed_xml(atom)
    assert len(items) == 1
    assert items[0].external_id == "entry-1"
    assert "B0B3N8W2V5" in items[0].link


def test_blocks_xml_entity_expansion():
    evil = '<!DOCTYPE foo [<!ENTITY xxe "boom">]><rss><channel><item><title>&xxe;</title></item></channel></rss>'
    with pytest.raises(ValueError, match="entities"):
        parse_feed_xml(evil)
