"""Validation and domain-rule tests for Poland pilot and global Market Packs."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from backend.markets.loader import MarketRegistry
from backend.markets.tariff_engine import (
    build_market_context,
    compute_provider_offers,
    compute_regulated_cap,
    enrich_route_with_market,
)
from shared.constants import FairFareStatus
from shared.models import Coordinates, Route


def test_all_market_packs_load_and_validate(market_registry: MarketRegistry) -> None:
    markets = market_registry.list_markets()
    slugs = {m.city_slug for m in markets}
    # Poland Wave 0 pilot
    assert {"warsaw", "krakow", "wroclaw", "gdansk", "poznan"}.issubset(slugs)
    # Wave 1-2 global extensibility packs
    assert {"london", "berlin", "paris", "rome", "new-york", "dubai", "tokyo", "istanbul"}.issubset(
        slugs
    )
    assert len(markets) >= 13


def test_global_airport_flat_rates_and_multi_currency(market_registry: MarketRegistry) -> None:
    paris = market_registry.get_by_slug("paris")
    assert paris is not None
    cdg = market_registry.match_airport(paris, Coordinates(lat=49.0097, lon=2.5479))
    assert cdg is not None and cdg.code == "CDG" and cdg.flat_rate_to_center == Decimal("56.00")

    nyc = market_registry.get_by_slug("new-york")
    assert nyc is not None and nyc.currency == "USD"
    jfk = market_registry.match_airport(nyc, Coordinates(lat=40.6413, lon=-73.7781))
    assert jfk is not None and jfk.code == "JFK" and jfk.flat_rate_to_center == Decimal("70.00")

    tokyo = market_registry.get_by_slug("tokyo")
    assert tokyo is not None and tokyo.currency == "JPY"
    hnd = market_registry.match_airport(tokyo, Coordinates(lat=35.5494, lon=139.7798))
    assert hnd is not None and hnd.code == "HND" and hnd.flat_rate_to_center == Decimal("7800.00")


def test_warsaw_day_vs_night_and_holiday_tariff(market_registry: MarketRegistry) -> None:
    pack = market_registry.get_by_slug("warsaw")
    assert pack is not None

    origin = Coordinates(lat=52.2288, lon=21.0033)  # Warszawa Centralna
    dest = Coordinates(lat=52.1657, lon=20.9671)  # Chopin Airport WAW
    zones = market_registry.resolve_zones(pack, origin, dest)
    assert zones.airport is not None
    assert zones.airport.code == "WAW"

    # Tuesday 12:00 UTC (14:00 Warsaw CEST) — daytime Tariff 1
    day_dt = datetime(2026, 6, 16, 12, 0, tzinfo=UTC)
    day_route = Route(
        origin="Warszawa Centralna",
        destination="Warsaw Chopin Airport",
        origin_coords=origin,
        destination_coords=dest,
        distance_km=10.0,
        duration_min=20.0,
        departure_time=day_dt,
    )
    day_ctx = build_market_context(pack, zones, day_dt)
    assert not day_ctx.is_night_or_weekend
    day_shield, _ = compute_regulated_cap(pack, day_route, day_ctx, zones.airport)
    assert day_shield is not None
    assert day_shield.regulated_max_fare is not None

    # Polish Independence Day (Nov 11) daytime -> holiday Tariff 2!
    holiday_dt = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
    hol_ctx = build_market_context(pack, zones, holiday_dt)
    assert hol_ctx.is_holiday is True
    assert hol_ctx.is_night_or_weekend is True
    hol_shield, _ = compute_regulated_cap(pack, day_route, hol_ctx, zones.airport)
    assert hol_shield is not None
    assert hol_shield.regulated_max_fare is not None
    assert hol_shield.regulated_max_fare > day_shield.regulated_max_fare


def test_krakow_airport_crosses_zone_boundary_to_tariff_3(market_registry: MarketRegistry) -> None:
    origin = Coordinates(lat=50.0619, lon=19.9368)  # Rynek Główny (Zone I)
    dest = Coordinates(lat=50.0777, lon=19.7848)  # Balice Airport KRK (Zone II)
    raw_route = Route(
        origin="Rynek Główny, Kraków",
        destination="Kraków Airport KRK",
        origin_coords=origin,
        destination_coords=dest,
        distance_km=14.0,
        duration_min=24.0,
        departure_time=datetime(2026, 6, 16, 10, 0, tzinfo=UTC),
    )
    enriched, pack, zones = enrich_route_with_market(market_registry, raw_route)
    assert pack is not None and pack.city_slug == "krakow"
    assert zones is not None
    assert enriched.crosses_zone_boundary is True
    assert enriched.is_airport_trip is True
    assert enriched.airport_code == "KRK"

    assert enriched.market is not None
    shield, ref_offer = compute_regulated_cap(pack, enriched, enriched.market, zones.airport)
    assert shield is not None
    assert "Tariff 3" in shield.tariff_label
    assert shield.airport_flat_rate == Decimal("109.00")
    assert ref_offer is not None
    assert ref_offer.fair_fare_status == FairFareStatus.reference_cap


def test_london_global_pack_gbp_and_miles(market_registry: MarketRegistry) -> None:
    pack = market_registry.get_by_slug("london")
    assert pack is not None
    assert pack.currency == "GBP"
    assert pack.distance_unit.value == "mi"

    origin = Coordinates(lat=51.5080, lon=-0.1281)
    dest = Coordinates(lat=51.4700, lon=-0.4543)  # Heathrow LHR
    zones = market_registry.resolve_zones(pack, origin, dest)
    assert zones.airport is not None and zones.airport.code == "LHR"

    ctx = build_market_context(pack, zones, datetime(2026, 6, 16, 11, 0, tzinfo=UTC))
    route = Route(
        origin="Trafalgar Square",
        destination="Heathrow Airport",
        origin_coords=origin,
        destination_coords=dest,
        distance_km=26.0,
        duration_min=45.0,
        market=ctx,
    )
    shield, _ = compute_regulated_cap(pack, route, ctx, zones.airport)
    offers = compute_provider_offers(
        pack, route, ctx, zones.airport, shield.regulated_max_fare if shield else None
    )
    assert len(offers) >= 4
    assert all(o.currency == "GBP" for o in offers)
