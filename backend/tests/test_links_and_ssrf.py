"""Tests for Amazon India affiliate link generation, ASIN validation, and SSRF protection."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlparse

import httpx
import pytest
from app.security.ssrf import UnsafeURLError, is_ip_public, safe_resolve_short_url
from app.services.amazon_links import (
    InvalidAmazonInputError,
    extract_urls_from_text,
    generate_amazon_in_link,
    validate_asin,
)


def _tag_count(url: str) -> list[str]:
    return [v for k, v in parse_qsl(urlparse(url).query) if k == "tag"]


def test_valid_amazon_in_product_url():
    res = generate_amazon_in_link(
        "https://www.amazon.in/Sony-WH-1000XM4-Headphones/dp/B0863TXGM3",
        tracking_tag="genztrudeals-21",
        check_dns=False,
    )
    assert res.product_id == "B0863TXGM3"
    assert res.affiliate_url == "https://www.amazon.in/dp/B0863TXGM3?tag=genztrudeals-21"
    assert _tag_count(res.affiliate_url) == ["genztrudeals-21"]


def test_strips_third_party_tags_and_duplicate_params():
    dirty = (
        "https://www.amazon.in/gp/product/B09XS7JWHH"
        "?tag=otheraff-21&tag=dup-21&utm_source=tg&ref=sr_1_1&linkCode=ll1&fbclid=abc"
    )
    res = generate_amazon_in_link(dirty, tracking_tag="genztrudeals-21", check_dns=False)
    assert res.affiliate_url == "https://www.amazon.in/dp/B09XS7JWHH?tag=genztrudeals-21"
    assert _tag_count(res.affiliate_url) == ["genztrudeals-21"]
    assert "tag" in res.stripped_params
    assert "utm_source" in res.stripped_params


def test_direct_asin_input():
    res = generate_amazon_in_link("b0b3n8w2v5", tracking_tag="genztrudeals-21", check_dns=False)
    assert res.product_id == "B0B3N8W2V5"
    assert res.affiliate_url == "https://www.amazon.in/dp/B0B3N8W2V5?tag=genztrudeals-21"


def test_supported_short_link_safe_resolution_mocked():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "amzn.to":
            return httpx.Response(
                301,
                headers={"Location": "https://www.amazon.in/dp/B09XS7JWHH?tag=someoneelse-21"},
            )
        return httpx.Response(200)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    res = generate_amazon_in_link(
        "https://amzn.to/3MockInd",
        tracking_tag="genztrudeals-21",
        check_dns=False,
        http_client=mock_client,
    )
    assert res.product_id == "B09XS7JWHH"
    assert res.affiliate_url == "https://www.amazon.in/dp/B09XS7JWHH?tag=genztrudeals-21"


def test_link_amazon_short_domain_supported():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "link.amazon":
            return httpx.Response(
                302,
                headers={"Location": "https://www.amazon.in/dp/B0863TXGM3?tag=thirdparty-21"},
            )
        return httpx.Response(200)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    res = generate_amazon_in_link(
        "https://link.amazon/mockdeal",
        tracking_tag="genztrudeals-21",
        check_dns=False,
        http_client=mock_client,
    )
    assert res.product_id == "B0863TXGM3"
    assert res.affiliate_url == "https://www.amazon.in/dp/B0863TXGM3?tag=genztrudeals-21"


def test_unsafe_short_link_redirect_blocked():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(UnsafeURLError):
        safe_resolve_short_url("https://amzn.to/evil", check_dns=False, client=mock_client)


@pytest.mark.parametrize(
    "bad_input",
    [
        "",
        "not-a-url",
        "https://www.amazon.com/dp/B09XS7JWHH",  # wrong marketplace (.com)
        "https://www.flipkart.com/product/p/itm123",  # non-Amazon
        "https://evil-amazon.in.attacker.com/dp/B09XS7JWHH",
        "http://127.0.0.1:8000/admin",
        "http://localhost/secret",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:pass@www.amazon.in/dp/B09XS7JWHH",
        "https://www.amazon.in/no-asin-here/page",
    ],
)
def test_rejects_invalid_wrong_domain_and_ssrf_urls(bad_input: str):
    with pytest.raises(InvalidAmazonInputError):
        generate_amazon_in_link(bad_input, check_dns=False)


def test_validate_asin():
    assert validate_asin("B0863TXGM3") == "B0863TXGM3"
    with pytest.raises(InvalidAmazonInputError):
        validate_asin("TOO_SHORT")
    with pytest.raises(InvalidAmazonInputError):
        validate_asin("B0863TXGM3!")


def test_private_ip_detection():
    assert is_ip_public("127.0.0.1") is False
    assert is_ip_public("10.0.0.1") is False
    assert is_ip_public("192.168.1.5") is False
    assert is_ip_public("169.254.169.254") is False
    assert is_ip_public("::1") is False
    assert is_ip_public("8.8.8.8") is True


def test_extract_multiple_urls_from_text_and_entities():
    text = "Deal 1: https://www.amazon.in/dp/B0863TXGM3, Deal 2: https://www.amazon.in/dp/B09XS7JWHH."
    entities = [{"url": "https://www.amazon.in/dp/B0B3N8W2V5"}]
    urls = extract_urls_from_text(text, entities)
    assert len(urls) == 3
