"""Amazon Creators API provider (OAuth 2.0 — replaces retired PA-API 5.0).

Official endpoints verified for India (www.amazon.in, EU region group):
- Version 3.2 (LwA current): https://api.amazon.co.uk/auth/o2/token
- Version 2.2 (Cognito legacy): https://creatorsapi.auth.eu-south-2.amazoncognito.com/oauth2/token
- Catalog getItems: https://creatorsapi.amazon/catalog/v1/getItems (lowerCamelCase JSON)
"""

from __future__ import annotations

import threading
import time
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from app.core.config import Settings, get_settings
from app.services.marketplace_base import ProductMetadata

TOKEN_ENDPOINTS = {
    "3.2": "https://api.amazon.co.uk/auth/o2/token",
    "2.2": "https://creatorsapi.auth.eu-south-2.amazoncognito.com/oauth2/token",
}
CREATORS_GET_ITEMS_URL = "https://creatorsapi.amazon/catalog/v1/getItems"


class CreatorsAPIError(RuntimeError):
    """Raised when Amazon Creators API requests fail."""


class AmazonCreatorsClient:
    """Thread-safe cached OAuth 2.0 client for Amazon Creators API (India)."""

    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None):
        self.settings = settings or get_settings()
        self._http_client = http_client
        self._lock = threading.Lock()
        self._access_token: str | None = None
        self._expires_at: float = 0.0

    @property
    def is_configured(self) -> bool:
        return self.settings.amazon_creators_configured

    @property
    def token_endpoint(self) -> str:
        ver = (self.settings.amazon_creators_api_version or "3.2").strip()
        return TOKEN_ENDPOINTS.get(ver, TOKEN_ENDPOINTS["3.2"])

    def _get_token(self, client: httpx.Client) -> str:
        with self._lock:
            now = time.monotonic()
            if self._access_token and now < self._expires_at - 60:
                return self._access_token

            payload = {
                "grant_type": "client_credentials",
                "client_id": self.settings.amazon_creators_api_credential_id,
                "client_secret": self.settings.amazon_creators_api_credential_secret,
                "scope": "creatorsapi::default",
            }
            resp = client.post(
                self.token_endpoint,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10.0,
            )
            if resp.status_code != 200:
                raise CreatorsAPIError(
                    f"Creators API OAuth token request failed (HTTP {resp.status_code})."
                )
            data = resp.json()
            token = data.get("access_token")
            expires_in = int(data.get("expires_in", 3600))
            if not token:
                raise CreatorsAPIError("Creators API OAuth response missing access_token.")
            self._access_token = token
            self._expires_at = now + max(expires_in, 60)
            return token

    def get_item_metadata(self, asin: str) -> ProductMetadata | None:
        """Fetch authorized product metadata for an ASIN. Returns None if not configured."""
        if not self.is_configured:
            return None

        owns_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=10.0)
        try:
            token = self._get_token(client)
            body = {
                "itemIds": [asin.upper()],
                "itemIdType": "ASIN",
                "marketplace": self.settings.amazon_marketplace_domain,
                "partnerTag": self.settings.amazon_associate_tag,
                "resources": [
                    "images.primary.large",
                    "itemInfo.title",
                    "offersV2.listings.price",
                ],
            }
            resp = client.post(
                CREATORS_GET_ITEMS_URL,
                json=body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "x-marketplace": self.settings.amazon_marketplace_domain,
                },
            )
            if resp.status_code != 200:
                raise CreatorsAPIError(
                    f"Creators API getItems failed (HTTP {resp.status_code})."
                )
            data = resp.json()
            items = (data.get("itemsResult") or {}).get("items") or []
            if not items:
                return None
            return _parse_creators_item(items[0], asin.upper())
        except httpx.RequestError as exc:
            raise CreatorsAPIError(f"Creators API network error: {exc}") from exc
        finally:
            if owns_client:
                client.close()


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _parse_creators_item(item: dict[str, Any], fallback_asin: str) -> ProductMetadata:
    ext_id = str(item.get("asin") or fallback_asin).upper()
    title = ((item.get("itemInfo") or {}).get("title") or {}).get("displayValue")
    image_url = (((item.get("images") or {}).get("primary") or {}).get("large") or {}).get("url")

    price: Decimal | None = None
    mrp: Decimal | None = None
    discount_pct: Decimal | None = None
    availability: str | None = None

    listings = ((item.get("offersV2") or {}).get("listings") or [])
    if listings:
        listing = listings[0]
        price_obj = listing.get("price") or {}
        money_obj = price_obj.get("money") or price_obj
        price = _to_decimal(money_obj.get("amount"))
        savings_obj = price_obj.get("savings") or {}
        basis_obj = price_obj.get("savingBasis") or {}
        mrp = _to_decimal((basis_obj.get("money") or basis_obj).get("amount"))
        pct = savings_obj.get("percentage")
        if pct is not None:
            discount_pct = _to_decimal(pct)
        avail_obj = listing.get("availability") or {}
        availability = avail_obj.get("message") or avail_obj.get("type")

    return ProductMetadata(
        marketplace_code="amazon_in",
        external_id=ext_id,
        title=title,
        image_url=image_url,
        image_authorized=bool(image_url),
        image_source="creators_api" if image_url else "none",
        verified_price=price,
        verified_mrp=mrp,
        verified_discount_pct=discount_pct,
        price_verified=price is not None,
        availability=availability,
        metadata_source="creators_api",
    )
