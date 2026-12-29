"""Tests for Administrator Control Plane authentication, CRUD, blocklists, settings, and audit."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.config import AppMode, Settings
from backend.main import create_app
from tests.conftest import PROJECT_ROOT, TEST_ADMIN_TOKEN, TEST_WATCH_TOKEN

ADMIN_HEADERS = {"X-Admin-Token": TEST_ADMIN_TOKEN}


def test_admin_auth_enforcement_and_fail_closed(client: TestClient, tmp_path: Path) -> None:
    assert client.get("/v1/admin/overview").status_code == 401
    assert client.get("/v1/admin/overview", headers={"X-Admin-Token": "wrong"}).status_code == 401

    ok = client.get("/v1/admin/overview", headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    assert ok.json()["active_markets"] >= 13

    # Fail-closed when ADMIN_API_TOKEN is not configured
    db_url = f"sqlite:///{tmp_path / 'no_admin.db'}"
    cfg = AlembicConfig(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
    no_admin_settings = Settings(
        app_mode=AppMode.local,
        app_host="127.0.0.1",
        watch_pairing_token=SecretStr(TEST_WATCH_TOKEN),
        admin_api_token=None,
        nominatim_contact_email="sec@alternative-taxi.example",
        database_url=db_url,
        encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        offline_mode=True,
        markets_dir=str(PROJECT_ROOT / "markets"),
    )
    with TestClient(create_app(settings_override=no_admin_settings)) as no_admin_client:
        res = no_admin_client.get("/v1/admin/overview", headers=ADMIN_HEADERS)
        assert res.status_code == 503


def test_admin_create_block_edit_and_delete_market(client: TestClient) -> None:
    prague_pack = {
        "schema_version": "1.0",
        "country_code": "CZ",
        "city_slug": "prague",
        "city_name": "Prague",
        "timezone": "Europe/Prague",
        "currency": "CZK",
        "distance_unit": "km",
        "center_lat": 50.0755,
        "center_lon": 14.4378,
        "city_zone_radius_km": 12.0,
        "metro_radius_km": 40.0,
        "regulated_taxi": {
            "authority_name": "Prague City Hall",
            "flag_drop": "60.00",
            "included_distance_km": 0.0,
            "t1_per_km": "36.00",
            "t2_per_km": "36.00",
            "waiting_per_hour": "420.00",
            "source_citation": "Admin test",
            "last_verified": "2026-12-28",
        },
        "providers": [
            {
                "provider_id": "bolt",
                "provider_name": "Bolt",
                "product_name": "Bolt Prague",
                "vehicle_category": "economy",
                "base_fare": "45.00",
                "per_km": "22.00",
                "per_min": "5.00",
                "min_fare": "90.00",
            }
        ],
    }

    created = client.post("/v1/admin/markets", json=prague_pack, headers=ADMIN_HEADERS)
    assert created.status_code == 201
    assert client.get("/v1/markets/prague").status_code == 200

    # Block Prague -> disappears from consumer endpoints immediately
    blocked = client.patch(
        "/v1/admin/markets/prague/block",
        json={"is_blocked": True},
        headers=ADMIN_HEADERS,
    )
    assert blocked.status_code == 200
    assert client.get("/v1/markets/prague").status_code == 404

    # Unblock Prague -> reappears
    unblocked = client.patch(
        "/v1/admin/markets/prague/block",
        json={"is_blocked": False},
        headers=ADMIN_HEADERS,
    )
    assert unblocked.status_code == 200
    assert client.get("/v1/markets/prague").status_code == 200

    # Delete custom city
    deleted = client.delete("/v1/admin/markets/prague", headers=ADMIN_HEADERS)
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"
    assert client.get("/v1/markets/prague").status_code == 404


def test_admin_provider_kill_switch_and_city_provider_crud(client: TestClient) -> None:
    route_payload = {
        "route": {
            "origin": "Warsaw Central",
            "destination": "Warsaw Chopin Airport",
            "origin_coords": {"lat": 52.2288, "lon": 21.0033},
            "destination_coords": {"lat": 52.1657, "lon": 20.9671},
        }
    }

    before = client.post("/v1/offers", json=route_payload).json()["offers"]
    assert any(o["provider_id"] == "bolt" for o in before)

    # Globally block Bolt -> disappears from live consumer offers immediately
    block = client.patch(
        "/v1/admin/providers/bolt/block",
        json={"is_blocked": True, "reason": "Temporary maintenance"},
        headers=ADMIN_HEADERS,
    )
    assert block.status_code == 200
    during = client.post("/v1/offers", json=route_payload).json()["offers"]
    assert all(o["provider_id"] != "bolt" for o in during)

    # Unblock Bolt -> restored
    client.patch(
        "/v1/admin/providers/bolt/block",
        json={"is_blocked": False},
        headers=ADMIN_HEADERS,
    )
    after = client.post("/v1/offers", json=route_payload).json()["offers"]
    assert any(o["provider_id"] == "bolt" for o in after)

    # Add & remove custom provider product in Warsaw
    add_res = client.post(
        "/v1/admin/markets/warsaw/providers",
        json={
            "provider_id": "test_fleet",
            "provider_name": "Test Fleet",
            "product_name": "Test Electric",
            "vehicle_category": "eco_ev",
            "base_fare": "7.00",
            "per_km": "2.50",
            "per_min": "0.30",
            "min_fare": "15.00",
        },
        headers=ADMIN_HEADERS,
    )
    assert add_res.status_code == 201
    rm_res = client.delete(
        "/v1/admin/markets/warsaw/providers/test_fleet",
        headers=ADMIN_HEADERS,
    )
    assert rm_res.status_code == 200


def test_admin_live_settings_calibrations_and_audit_log(client: TestClient) -> None:
    upd = client.put(
        "/v1/admin/settings",
        json={
            "offline_mode": True,
            "default_display_currency": "PLN",
            "rate_limit_per_minute": 180,
            "surge_warning_multiplier": "1.30",
            "maintenance_banner": "Warsaw pilot maintenance window at 03:00 CET",
        },
        headers=ADMIN_HEADERS,
    )
    assert upd.status_code == 200
    health = client.get("/health").json()
    assert health["maintenance_banner"] == "Warsaw pilot maintenance window at 03:00 CET"
    assert health["default_display_currency"] == "PLN"

    # Submit calibration & moderate via admin
    client.post(
        "/v1/calibrations",
        json={
            "city_slug": "warsaw",
            "provider_id": "uber",
            "origin_geohash": "u3qcnh",
            "destination_geohash": "u3qch2",
            "distance_km": 9.8,
            "duration_min": 20.0,
            "paid_amount": "45.00",
            "currency": "PLN",
            "observed_hour_utc": 14,
        },
    )
    cals = client.get("/v1/admin/calibrations", headers=ADMIN_HEADERS).json()
    assert len(cals) == 1
    assert (
        client.delete(f"/v1/admin/calibrations/{cals[0]['id']}", headers=ADMIN_HEADERS).status_code
        == 204
    )

    overview = client.get("/v1/admin/overview", headers=ADMIN_HEADERS).json()
    assert len(overview["recent_audit"]) >= 2


def test_admin_open_data_catalog_regional_and_json_import(client: TestClient) -> None:
    catalog = client.get("/v1/admin/open-data/catalog", headers=ADMIN_HEADERS)
    assert catalog.status_code == 200
    items = catalog.json()
    assert len(items) == 30
    assert any(c["city_slug"] == "amsterdam" for c in items)
    assert any(c["city_slug"] == "singapore" for c in items)

    # Import specific cities
    imp = client.post(
        "/v1/admin/open-data/import",
        json={"city_slugs": ["amsterdam", "singapore"]},
        headers=ADMIN_HEADERS,
    )
    assert imp.status_code == 201
    assert imp.json()["imported_count"] == 2
    assert client.get("/v1/markets/amsterdam").status_code == 200
    assert client.get("/v1/markets/singapore").status_code == 200

    # Verify imported Amsterdam airport trip returns NS Rail transit benchmark
    ams_offers = client.post(
        "/v1/offers",
        json={
            "route": {
                "origin": "Amsterdam Centraal",
                "destination": "Amsterdam Schiphol Airport",
                "origin_coords": {"lat": 52.3791, "lon": 4.9003},
                "destination_coords": {"lat": 52.3105, "lon": 4.7683},
            }
        },
    ).json()
    assert ams_offers["route"]["market"]["city_slug"] == "amsterdam"
    assert len(ams_offers["transit_benchmarks"]) == 1
    assert ams_offers["transit_benchmarks"][0]["airport_code"] == "AMS"

    # Bulk import by region
    reg = client.post(
        "/v1/admin/open-data/import",
        json={"region": "Middle East"},
        headers=ADMIN_HEADERS,
    )
    assert reg.status_code == 201
    assert reg.json()["imported_count"] >= 2

    # Custom CC-BY-4.0 style JSON import
    custom = client.post(
        "/v1/admin/open-data/import-json",
        json={
            "records": [
                {
                    "id": "oslo",
                    "cityName": "Oslo",
                    "countryCode": "NO",
                    "currency": "NOK",
                    "timezone": "Europe/Oslo",
                    "centerLat": 59.9139,
                    "centerLon": 10.7522,
                    "officialTaxi": {"flagDrop": "60.00", "perKm": "18.00"},
                    "rideHailing": ["Uber", "Bolt"],
                    "airports": [
                        {"code": "OSL", "name": "Oslo Gardermoen", "lat": 60.1976, "lon": 11.1004}
                    ],
                    "transit": [
                        {
                            "lineName": "Flytoget / Vy Airport Train",
                            "mode": "rail",
                            "price": "124.00",
                            "durationMin": 22,
                            "airportCode": "OSL",
                        }
                    ],
                }
            ]
        },
        headers=ADMIN_HEADERS,
    )
    assert custom.status_code == 201
    assert client.get("/v1/markets/oslo").status_code == 200

    # Malformed custom record rejected cleanly
    bad = client.post(
        "/v1/admin/open-data/import-json",
        json={"records": [{"id": "BAD SLUG!!!", "cityName": ""}]},
        headers=ADMIN_HEADERS,
    )
    assert bad.status_code == 422
