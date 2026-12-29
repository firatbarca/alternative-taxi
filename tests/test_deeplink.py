"""Allowlist and anti-open-redirect tests for provider deep-link generation and validation."""

from __future__ import annotations

import pytest

from shared.deeplink import build_provider_deep_link, validate_deep_link
from shared.models import Coordinates


def test_valid_uber_and_lyft_prefill_links() -> None:
    origin = Coordinates(lat=52.2297, lon=21.0122)
    dest = Coordinates(lat=52.1657, lon=20.9671)

    uber_url = build_provider_deep_link("uber", origin, dest, "Warszawa Centralna", "WAW Airport")
    assert uber_url is not None
    assert uber_url.startswith("https://m.uber.com/looking?")
    assert "pickup[latitude]=52.229700" in uber_url
    assert "dropoff[latitude]=52.165700" in uber_url

    lyft_url = build_provider_deep_link("lyft", origin, dest)
    assert lyft_url is not None
    assert lyft_url.startswith("https://ride.lyft.com/u?")


def test_static_provider_links_validated() -> None:
    coords = Coordinates(lat=52.2297, lon=21.0122)
    for pid in ("bolt", "freenow", "itaxi", "ecocar", "taxi_polska", "mozio", "addison_lee"):
        link = build_provider_deep_link(pid, coords, coords)
        assert link is not None
        assert link.startswith("https://")


@pytest.mark.parametrize(
    "malicious_url",
    [
        "",
        None,
        "javascript:alert(1)",
        "file:///etc/passwd",
        "http://m.uber.com/looking",
        "https://evil.example.com/phish",
        "https://m.uber.com@evil.example.com/phish",
        "https://m.uber.com:8443/looking",
        "https://m.uber.com/looking\r\nX-Injected: true",
        "https://m.uber.com/" + "a" * 2048,
    ],
)
def test_malicious_deep_links_rejected(malicious_url: str | None) -> None:
    assert validate_deep_link(malicious_url) is None
