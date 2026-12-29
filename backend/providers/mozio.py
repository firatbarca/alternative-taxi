"""Tier 1 B2B ground-transport aggregator adapter for Mozio API v2 (180+ countries)."""

from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from pydantic import ValidationError

from backend.providers.base import SupplyProvider
from backend.security.http import SecurityError, safe_post
from shared.constants import (
    BookingMode,
    DataSourceType,
    FairFareStatus,
    OfferFeature,
    VehicleCategory,
)
from shared.deeplink import validate_deep_link
from shared.models import Route, TaxiOffer

logger = logging.getLogger(__name__)


class MozioProvider(SupplyProvider):
    """Official B2B Mozio v2 adapter; stays cleanly inactive unless MOZIO_API_KEY is configured."""

    provider_id = "mozio"
    display_name = "Mozio Global Transfers"

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        api_key: str | None,
        base_url: str = "https://api-testing.mozio.com",
        offline_mode: bool = False,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._offline_mode = offline_mode

    @property
    def is_enabled(self) -> bool:
        return bool(self._api_key) and not self._offline_mode

    async def get_offers(self, route: Route) -> list[TaxiOffer]:
        if not self.is_enabled or not self._api_key:
            return []

        url = f"{self._base_url}/v2/search/"
        payload: dict[str, Any] = {
            "start_lat": route.origin_coords.lat,
            "start_lng": route.origin_coords.lon,
            "end_lat": route.destination_coords.lat,
            "end_lng": route.destination_coords.lon,
            "mode": "one_way",
            "num_passengers": route.passengers,
            "currency": route.market.currency if route.market else "EUR",
        }
        headers = {"API-KEY": self._api_key}

        try:
            data = await safe_post(
                self._client,
                "mozio",
                url,
                offline_mode=self._offline_mode,
                json_body=payload,
                headers=headers,
            )
        except SecurityError as exc:
            logger.error("Blocked Mozio request due to security policy: %s", exc)
            return []

        if not data or not isinstance(data.get("results"), list):
            return []

        return self._parse_results(data["results"])

    def _parse_results(self, raw_results: list[Any]) -> list[TaxiOffer]:
        offers: list[TaxiOffer] = []
        for item in raw_results[:12]:
            if not isinstance(item, dict):
                continue
            try:
                price_raw = item.get("total_price", {}).get("total_price", {}).get("value")
                currency = str(
                    item.get("total_price", {}).get("total_price", {}).get("currency", "EUR")
                )
                if price_raw is None:
                    continue
                amount = Decimal(str(price_raw)).quantize(Decimal("0.01"))
                steps = item.get("steps", [])
                vehicle_name = "Private Transfer"
                provider_label = "Mozio Partner"
                if isinstance(steps, list) and steps and isinstance(steps[0], dict):
                    details = steps[0].get("details", {})
                    if isinstance(details, dict):
                        vehicle_name = str(
                            details.get("vehicle", {}).get("vehicle_type", vehicle_name)
                        )
                        provider_label = str(details.get("provider_name", provider_label))

                offers.append(
                    TaxiOffer(
                        provider_id="mozio",
                        provider_name=provider_label[:100],
                        product_name=vehicle_name[:80],
                        price_min=amount,
                        price_max=amount,
                        currency=currency.upper()[:3],
                        eta_min=None,
                        vehicle_category=VehicleCategory.comfort,
                        features=[
                            OfferFeature.fixed_price,
                            OfferFeature.advance_booking,
                            OfferFeature.cashless,
                            OfferFeature.flight_tracking,
                        ],
                        source_type=DataSourceType.live_quote,
                        confidence_score=0.98,
                        booking_mode=BookingMode.deep_link,
                        fair_fare_status=FairFareStatus.unknown,
                        deep_link=validate_deep_link("https://www.mozio.com/"),
                    )
                )
            except (ValidationError, InvalidOperation, TypeError, ValueError):
                logger.warning("Discarded malformed Mozio offer payload")
                continue
        return offers

    async def health_check(self) -> bool:
        return self.is_enabled
