"""Tests for MarketPackProvider, MozioProvider, and MockProvider compliance."""

from __future__ import annotations

import httpx
import pytest

from backend.markets.loader import MarketRegistry
from backend.providers.market_pack_provider import MarketPackProvider
from backend.providers.mock import MockProvider
from backend.providers.mozio import MozioProvider
from shared.constants import DataSourceType
from shared.models import Coordinates, Route


@pytest.mark.asyncio
async def test_market_pack_provider_warsaw_and_remote_fallback(
    market_registry: MarketRegistry,
) -> None:
    provider = MarketPackProvider(market_registry)
    assert await provider.health_check() is True

    warsaw_route = Route(
        origin="Warszawa Centralna",
        destination="Lotnisko Chopina",
        origin_coords=Coordinates(lat=52.2288, lon=21.0033),
        destination_coords=Coordinates(lat=52.1657, lon=20.9671),
        distance_km=9.5,
        duration_min=19.0,
    )
    offers = await provider.get_offers(warsaw_route)
    assert len(offers) >= 10
    assert any(o.source_type == DataSourceType.regulated_cap for o in offers)

    # Remote coordinates outside any loaded Market Pack -> graceful generic fallback
    remote_route = Route(
        origin="Reykjavik Center",
        destination="Keflavik",
        origin_coords=Coordinates(lat=64.1466, lon=-21.9426),
        destination_coords=Coordinates(lat=63.9850, lon=-22.6056),
        distance_km=48.0,
        duration_min=45.0,
    )
    fallback_offers = await provider.get_offers(remote_route)
    assert len(fallback_offers) == 1
    assert fallback_offers[0].provider_id == "global_fallback"


@pytest.mark.asyncio
async def test_mozio_provider_disabled_and_result_parsing() -> None:
    async with httpx.AsyncClient() as client:
        disabled = MozioProvider(client, api_key=None, offline_mode=False)
        assert await disabled.health_check() is False

        route = Route(
            origin="Warszawa Centralna",
            destination="WAW",
            origin_coords=Coordinates(lat=52.2288, lon=21.0033),
            destination_coords=Coordinates(lat=52.1657, lon=20.9671),
            distance_km=9.5,
            duration_min=18.0,
        )
        assert await disabled.get_offers(route) == []

        active = MozioProvider(client, api_key="sandbox-key", offline_mode=False)
        parsed = active._parse_results(
            [
                {
                    "total_price": {"total_price": {"value": "89.50", "currency": "PLN"}},
                    "steps": [
                        {
                            "details": {
                                "provider_name": "Warsaw Airport Transfer",
                                "vehicle": {"vehicle_type": "Standard Sedan"},
                            }
                        }
                    ],
                },
                {"total_price": {"total_price": {"value": "not-a-number", "currency": "PLN"}}},
            ]
        )
        assert len(parsed) == 1
        assert parsed[0].source_type == DataSourceType.live_quote
        assert "Bookable" not in parsed[0].product_name
        assert parsed[0].currency == "PLN"


@pytest.mark.asyncio
async def test_mock_provider_and_safe_log_truncation() -> None:
    provider = MockProvider()
    route = Route(
        origin="Aleje Jerozolimskie 54, Warszawa",
        destination="ul. Żwirki i Wigury 1, Warszawa",
        origin_coords=Coordinates(lat=52.2288, lon=21.0033),
        destination_coords=Coordinates(lat=52.1657, lon=20.9671),
        distance_km=8.5,
        duration_min=17.0,
    )
    log_str = provider._safe_log_route(route)
    assert "Jerozolimskie" not in log_str
    assert "Wigury" not in log_str
    offers = await provider.get_offers(route)
    assert len(offers) == 1
