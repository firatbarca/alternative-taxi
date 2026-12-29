"""Deterministic mock supply provider for local development and automated testing."""

from __future__ import annotations

from decimal import Decimal

from backend.providers.base import SupplyProvider
from shared.constants import (
    BookingMode,
    DataSourceType,
    FairFareStatus,
    OfferFeature,
    VehicleCategory,
)
from shared.deeplink import build_provider_deep_link
from shared.models import Route, TaxiOffer


class MockProvider(SupplyProvider):
    provider_id = "mock"
    display_name = "Mock Provider"

    async def get_offers(self, route: Route) -> list[TaxiOffer]:
        currency = route.market.currency if route.market else "PLN"
        base = Decimal(str(max(12.0, route.distance_km * 3.1 + 6.0))).quantize(Decimal("0.01"))
        return [
            TaxiOffer(
                provider_id="uber",
                provider_name="Uber (Mock)",
                product_name="UberX Mock",
                price_min=base,
                price_max=(base * Decimal("1.15")).quantize(Decimal("0.01")),
                currency=currency,
                eta_min=4,
                vehicle_category=VehicleCategory.economy,
                features=[OfferFeature.cashless, OfferFeature.fixed_price],
                source_type=DataSourceType.algorithmic_estimate,
                confidence_score=0.80,
                booking_mode=BookingMode.deep_link,
                fair_fare_status=FairFareStatus.within_cap,
                deep_link=build_provider_deep_link(
                    "uber",
                    route.origin_coords,
                    route.destination_coords,
                    route.origin,
                    route.destination,
                ),
            )
        ]

    async def health_check(self) -> bool:
        return True
