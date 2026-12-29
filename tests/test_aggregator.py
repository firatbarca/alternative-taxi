"""Aggregator tests: concurrency, timeouts, partial results, FX conversion, and filtering."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from backend.db.database import DatabaseManager
from backend.db.models import Base
from backend.markets.loader import MarketRegistry
from backend.providers.base import SupplyProvider
from backend.providers.market_pack_provider import MarketPackProvider
from backend.services.aggregator import OfferAggregator
from backend.services.cache import TTLCacheService
from backend.services.fx import FXService
from shared.constants import OfferFeature, SortBy
from shared.models import Coordinates, Route, TaxiOffer


class _SlowProvider(SupplyProvider):
    provider_id = "slow_partner"
    display_name = "Slow Partner"

    async def get_offers(self, route: Route) -> list[TaxiOffer]:
        await asyncio.sleep(2.0)
        return []

    async def health_check(self) -> bool:
        return True


class _CrashingProvider(SupplyProvider):
    provider_id = "crashing_partner"
    display_name = "Crashing Partner"

    async def get_offers(self, route: Route) -> list[TaxiOffer]:
        raise RuntimeError("Simulated upstream crash")

    async def health_check(self) -> bool:
        return False


@pytest.mark.asyncio
async def test_aggregator_partial_results_fx_and_filters(
    tmp_path: Path,
    market_registry: MarketRegistry,
) -> None:
    db = DatabaseManager(f"sqlite:///{tmp_path / 'agg.db'}")
    Base.metadata.create_all(db.engine)
    cache = TTLCacheService(db)

    async with httpx.AsyncClient() as client:
        fx = FXService(client, cache, offline_mode=True)
        aggregator = OfferAggregator(
            providers=[
                MarketPackProvider(market_registry),
                _SlowProvider(),
                _CrashingProvider(),
            ],
            fx_service=fx,
            per_provider_timeout_sec=0.15,
        )

        route = Route(
            origin="Warszawa Centralna",
            destination="Warsaw Chopin Airport",
            origin_coords=Coordinates(lat=52.2288, lon=21.0033),
            destination_coords=Coordinates(lat=52.1657, lon=20.9671),
            distance_km=9.8,
            duration_min=20.0,
        )

        result = await aggregator.get_offers(
            route,
            sort_by=SortBy.price,
            display_currency="EUR",
        )
        assert len(result.offers) >= 10
        assert result.fair_fare_shield is not None
        assert result.display_currency == "EUR"
        assert result.fx_rate_used is not None
        assert all(
            o.display_currency == "EUR" and o.display_price_min is not None for o in result.offers
        )

        statuses = {s.provider_id: s.status for s in result.provider_statuses}
        assert statuses["market_pack_engine"] == "ok"
        assert statuses["slow_partner"] == "timeout"
        assert statuses["crashing_partner"] == "error"

        # Eco filter only returns eco offers
        eco_res = await aggregator.get_offers(
            route,
            required_features=[OfferFeature.eco],
            sort_by=SortBy.eta,
        )
        assert len(eco_res.offers) >= 2
        assert all(OfferFeature.eco in o.features for o in eco_res.offers)

        # Max price filter respected
        capped = await aggregator.get_offers(route, max_price=Decimal("30.00"))
        assert all(o.price_min <= Decimal("30.00") for o in capped.offers)

    db.dispose()
