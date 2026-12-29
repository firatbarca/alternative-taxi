"""Tier 3 global supply provider powered by declarative Market Packs and Fair-Fare Shield."""

from __future__ import annotations

import logging
from decimal import Decimal

from backend.markets.loader import MarketRegistry
from backend.markets.tariff_engine import (
    build_market_context,
    compute_provider_offers,
    compute_regulated_cap,
    compute_transit_benchmarks,
)
from backend.providers.base import SupplyProvider
from shared.constants import (
    BookingMode,
    DataSourceType,
    FairFareStatus,
    OfferFeature,
    VehicleCategory,
)
from shared.deeplink import build_provider_deep_link
from shared.models import FairFareShield, PriceBreakdown, Route, TaxiOffer, TransitBenchmark

logger = logging.getLogger(__name__)


class MarketPackProvider(SupplyProvider):
    provider_id = "market_pack_engine"
    display_name = "Global Market Pack Tariff Engine"

    def __init__(self, registry: MarketRegistry) -> None:
        self._registry = registry

    async def get_offers(self, route: Route) -> list[TaxiOffer]:
        try:
            offers, _, _ = self.evaluate_market(route)
            return offers
        except Exception as exc:  # noqa: BLE001 — provider contract forbids raising
            logger.error(
                "MarketPackProvider failed for %s: %s",
                self._safe_log_route(route),
                type(exc).__name__,
            )
            return []

    def evaluate_market(
        self, route: Route
    ) -> tuple[list[TaxiOffer], FairFareShield | None, list[TransitBenchmark]]:
        pack = self._registry.resolve_market(route.origin_coords)
        if pack is None:
            return self._generic_global_fallback(route), None, []

        zones = self._registry.resolve_zones(pack, route.origin_coords, route.destination_coords)
        context = route.market or build_market_context(
            pack, zones, departure_time=route.departure_time
        )

        shield, ref_offer = compute_regulated_cap(pack, route, context, zones.airport)
        regulated_cap = shield.regulated_max_fare if shield else None
        provider_offers = compute_provider_offers(
            pack=pack,
            route=route,
            context=context,
            airport=zones.airport,
            regulated_cap=regulated_cap,
        )
        transit = compute_transit_benchmarks(pack, route, zones.airport)

        all_offers: list[TaxiOffer] = []
        if ref_offer is not None:
            all_offers.append(ref_offer)
        all_offers.extend(provider_offers)
        return all_offers, shield, transit

    def _generic_global_fallback(self, route: Route) -> list[TaxiOffer]:
        """Fallback estimate for locations outside currently loaded city Market Packs."""
        dist = Decimal(str(route.distance_km))
        dur = Decimal(str(route.duration_min))
        base = Decimal("4.00") + dist * Decimal("1.60") + dur * Decimal("0.25")
        price_min = max(Decimal("6.00"), (base * Decimal("0.85")).quantize(Decimal("0.01")))
        price_max = max(price_min, (base * Decimal("1.35")).quantize(Decimal("0.01")))
        uber_link = build_provider_deep_link(
            "uber",
            route.origin_coords,
            route.destination_coords,
            route.origin,
            route.destination,
        )
        return [
            TaxiOffer(
                provider_id="global_fallback",
                provider_name="Regional Estimate",
                product_name="Standard Ride Estimate (No Local Market Pack Yet)",
                price_min=price_min,
                price_max=price_max,
                currency="EUR",
                eta_min=None,
                vehicle_category=VehicleCategory.economy,
                features=[OfferFeature.cashless],
                source_type=DataSourceType.algorithmic_estimate,
                confidence_score=0.40,
                booking_mode=BookingMode.deep_link,
                fair_fare_status=FairFareStatus.unknown,
                breakdown=PriceBreakdown(
                    flag_drop=Decimal("4.00"),
                    distance_fee=(dist * Decimal("1.60")).quantize(Decimal("0.01")),
                    time_fee=(dur * Decimal("0.25")).quantize(Decimal("0.01")),
                    tariff_applied="global_generic_fallback",
                    notes=[
                        "No city-specific Market Pack loaded for this region yet; "
                        "generic global rate used."
                    ],
                ),
                deep_link=uber_link,
            )
        ]

    async def health_check(self) -> bool:
        return len(self._registry.list_markets()) > 0
