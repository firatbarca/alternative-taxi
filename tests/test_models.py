"""Boundary and internationalization validation tests for shared Pydantic v2 models."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from shared.constants import DataSourceType, VehicleCategory
from shared.models import Coordinates, RouteRequest, TaxiOffer, UserPreferences


@pytest.mark.parametrize(
    "address",
    [
        "ul. Świętokrzyska 14, Łódź, Poland",
        "10 O'Connell Street, Dublin 1",
        "221B Baker St, Apt #4B, London",
        "Place de l'Opéra, Paris",
        "渋谷駅, 東京都渋谷区",
        "شارع الشيخ زايد، دبي",
        "Alexanderplatz 1, 10178 Berlin",
    ],
)
def test_global_unicode_addresses_accepted(address: str) -> None:
    req = RouteRequest(origin=address, destination="Warsaw Chopin Airport (WAW)")
    assert req.origin == address


@pytest.mark.parametrize(
    "bad_address",
    [
        "",
        "a",
        "   ",
        "a" * 501,
        "Warsaw\x00Central",
        "Warsaw\nDrop Table",
        "<script>alert(1)</script>",
        "Warsaw; DROP TABLE users;--",
    ],
)
def test_malicious_and_invalid_addresses_rejected(bad_address: str) -> None:
    with pytest.raises(ValidationError):
        RouteRequest(origin=bad_address, destination="Warsaw Central")


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (-90.1, 0.0),
        (90.1, 0.0),
        (0.0, -180.1),
        (0.0, 180.1),
        (float("nan"), 21.0),
        (52.2, float("inf")),
    ],
)
def test_invalid_coordinates_rejected(lat: float, lon: float) -> None:
    with pytest.raises(ValidationError):
        Coordinates(lat=lat, lon=lon)


def test_taxi_offer_rejects_inverted_price_range() -> None:
    with pytest.raises(ValidationError):
        TaxiOffer(
            provider_id="uber",
            provider_name="Uber",
            product_name="UberX",
            price_min=Decimal("50.00"),
            price_max=Decimal("30.00"),
            currency="PLN",
            vehicle_category=VehicleCategory.economy,
            source_type=DataSourceType.algorithmic_estimate,
        )


def test_user_preferences_validates_currency_and_addresses() -> None:
    prefs = UserPreferences(
        preferred_providers=["bolt", "itaxi"],
        display_currency="USD",
        home_address="ul. Mokotowska 49, Warszawa",
    )
    assert prefs.display_currency == "USD"
    with pytest.raises(ValidationError):
        UserPreferences(display_currency="pln")  # lowercase ISO code invalid
