"""Extensible marketplace-provider abstraction.

Amazon India is implemented first. Flipkart and additional affiliate networks
can plug into this interface independently with separate credentials, URL rules,
affiliate link generation, and compliance requirements.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class GeneratedLinkResult:
    marketplace_code: str
    product_id: str  # ASIN for Amazon
    input_url: str
    resolved_url: str
    affiliate_url: str
    tracking_tag: str
    stripped_params: list[str]
    is_valid: bool
    validation_notes: str


@dataclass(frozen=True)
class ProductMetadata:
    marketplace_code: str
    external_id: str
    title: str | None = None
    category: str | None = None
    image_url: str | None = None
    image_authorized: bool = False
    image_source: str = "none"
    verified_price: Decimal | None = None
    verified_mrp: Decimal | None = None
    verified_discount_pct: Decimal | None = None
    price_verified: bool = False
    availability: str | None = None
    metadata_source: str = "manual"


class MarketplaceProvider(ABC):
    code: str
    name: str
    domain: str
    currency: str

    @abstractmethod
    def supports_input(self, raw_input: str) -> bool:
        """Return True if raw URL or product identifier belongs to this marketplace."""

    @abstractmethod
    def generate_affiliate_link(self, raw_input: str, tracking_tag: str) -> GeneratedLinkResult:
        """Validate input, strip third-party tracking params, and build clean affiliate link."""

    @abstractmethod
    def required_disclosure(self) -> str:
        """Return mandatory affiliate disclosure text for this marketplace."""


class FlipkartPlaceholderProvider(MarketplaceProvider):
    """Future Flipkart Affiliate provider placeholder (strictly disabled)."""

    code = "flipkart"
    name = "Flipkart Affiliate"
    domain = "www.flipkart.com"
    currency = "INR"

    def supports_input(self, raw_input: str) -> bool:
        return "flipkart.com" in (raw_input or "").lower()

    def generate_affiliate_link(self, raw_input: str, tracking_tag: str) -> GeneratedLinkResult:
        raise NotImplementedError(
            "Flipkart Affiliate integration is not yet enabled. "
            "Never apply an Amazon Associate ID to non-Amazon marketplaces."
        )

    def required_disclosure(self) -> str:
        return "This post contains affiliate links. We may earn a commission on qualifying purchases."
