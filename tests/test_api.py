"""End-to-end FastAPI endpoint tests covering global routing, offers, encryption, and watch auth."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.db.models import FareCalibrationRow, UserPreferenceRow
from tests.conftest import TEST_WATCH_TOKEN


def test_health_and_markets_endpoints(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["markets_loaded"] >= 7
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"

    markets = client.get("/v1/markets")
    assert markets.status_code == 200
    slugs = {m["city_slug"] for m in markets.json()}
    assert {"warsaw", "krakow", "london", "berlin"}.issubset(slugs)

    warsaw = client.get("/v1/markets/warsaw")
    assert warsaw.status_code == 200
    assert warsaw.json()["currency"] == "PLN"

    missing = client.get("/v1/markets/atlantis")
    assert missing.status_code == 404


def test_geocode_route_and_offers_poland_and_london(client: TestClient) -> None:
    geo = client.get("/v1/geocode", params={"q": "Warsaw"})
    assert geo.status_code == 200
    assert len(geo.json()) >= 2

    route_resp = client.post(
        "/v1/route",
        json={
            "origin": "Warsaw Central Station",
            "destination": "Warsaw Chopin Airport",
            "origin_coords": {"lat": 52.2288, "lon": 21.0033},
            "destination_coords": {"lat": 52.1657, "lon": 20.9671},
        },
    )
    assert route_resp.status_code == 200
    route_data = route_resp.json()
    assert route_data["market"]["city_slug"] == "warsaw"
    assert route_data["is_airport_trip"] is True
    assert route_data["airport_code"] == "WAW"

    offers_resp = client.post(
        "/v1/offers",
        json={
            "route": {
                "origin": "Warsaw Central Station",
                "destination": "Warsaw Chopin Airport",
                "origin_coords": {"lat": 52.2288, "lon": 21.0033},
                "destination_coords": {"lat": 52.1657, "lon": 20.9671},
            },
            "sort_by": "price",
            "display_currency": "USD",
        },
    )
    assert offers_resp.status_code == 200
    offers_body = offers_resp.json()
    assert len(offers_body["offers"]) >= 10
    assert offers_body["fair_fare_shield"]["currency"] == "PLN"
    assert offers_body["display_currency"] == "USD"
    assert offers_body["offers"][0]["display_currency"] == "USD"
    assert len(offers_body["transit_benchmarks"]) >= 1
    tb = offers_body["transit_benchmarks"][0]
    assert tb["airport_code"] == "WAW"
    assert tb["display_currency"] == "USD"
    assert float(tb["savings_vs_cheapest_ride"]) > 0

    # London global check
    london_resp = client.post(
        "/v1/offers",
        json={
            "route": {
                "origin": "Trafalgar Square, London",
                "destination": "Heathrow Airport, London",
                "origin_coords": {"lat": 51.5080, "lon": -0.1281},
                "destination_coords": {"lat": 51.4700, "lon": -0.4543},
            },
            "filters": ["wheelchair"],
        },
    )
    assert london_resp.status_code == 200
    london_offers = london_resp.json()["offers"]
    assert len(london_offers) >= 1
    assert all(o["currency"] == "GBP" for o in london_offers)


def test_preferences_encrypted_at_rest_and_gdpr_erasure(client: TestClient) -> None:
    secret_home = "ul. Mokotowska 49, Warszawa"
    secret_work = "Rondo Daszyńskiego 2, Warszawa"

    put_resp = client.put(
        "/v1/preferences",
        json={
            "preferred_providers": ["bolt", "itaxi"],
            "filters": ["eco", "cashless"],
            "sort_by": "preference",
            "display_currency": "EUR",
            "distance_unit": "km",
            "home_address": secret_home,
            "work_address": secret_work,
        },
    )
    assert put_resp.status_code == 200

    # Verify DB stores ciphertext, never plaintext addresses
    container = client.app.state.container
    with container.db.session() as session:
        row = session.execute(select(UserPreferenceRow)).scalar_one()
        assert row.home_address_enc is not None
        assert secret_home not in row.home_address_enc
        assert row.work_address_enc is not None
        assert secret_work not in row.work_address_enc

    get_resp = client.get("/v1/preferences")
    assert get_resp.status_code == 200
    assert get_resp.json()["home_address"] == secret_home
    assert get_resp.json()["work_address"] == secret_work

    # GDPR erasure
    del_resp = client.delete("/v1/preferences")
    assert del_resp.status_code == 204
    after_del = client.get("/v1/preferences")
    assert after_del.json()["home_address"] is None


def test_anonymous_calibration_submission(client: TestClient) -> None:
    resp = client.post(
        "/v1/calibrations",
        json={
            "city_slug": "warsaw",
            "provider_id": "bolt",
            "origin_geohash": "u3qcnh",
            "destination_geohash": "u3qch2",
            "distance_km": 9.4,
            "duration_min": 19.5,
            "paid_amount": "41.50",
            "currency": "PLN",
            "observed_hour_utc": 16,
        },
    )
    assert resp.status_code == 201
    container = client.app.state.container
    with container.db.session() as session:
        rows = session.execute(select(FareCalibrationRow)).scalars().all()
        assert len(rows) == 1
        assert rows[0].provider_id == "bolt"


def test_watch_summary_requires_valid_pairing_token(client: TestClient) -> None:
    params = {
        "origin_lat": 52.2288,
        "origin_lon": 21.0033,
        "dest_lat": 52.1657,
        "dest_lon": 20.9671,
    }
    assert client.get("/v1/watch/summary", params=params).status_code == 401
    assert (
        client.get(
            "/v1/watch/summary", params=params, headers={"X-Watch-Token": "wrong"}
        ).status_code
        == 401
    )

    ok_resp = client.get(
        "/v1/watch/summary",
        params=params,
        headers={"X-Watch-Token": TEST_WATCH_TOKEN},
    )
    assert ok_resp.status_code == 200
    summary = ok_resp.json()
    assert summary["cheapest_provider"] is not None
    assert summary["currency"] == "PLN"


def test_web_ui_serves_per_request_csp_nonce_and_static_assets(client: TestClient) -> None:
    r1 = client.get("/")
    r2 = client.get("/")
    assert r1.status_code == 200
    assert r2.status_code == 200

    csp1 = r1.headers["Content-Security-Policy"]
    csp2 = r2.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp1
    assert "'strict-dynamic'" in csp1
    assert csp1 != csp2  # fresh cryptographic nonce per request
    assert "{{CSP_NONCE}}" not in r1.text
    assert r1.headers["Cross-Origin-Opener-Policy"] == "same-origin-allow-popups"
    assert r1.headers["Cross-Origin-Resource-Policy"] == "same-origin"

    # Admin dashboard enforces Trusted Types + strict style-src
    adm = client.get("/admin")
    assert adm.status_code == 200
    assert "require-trusted-types-for 'script'" in adm.headers["Content-Security-Policy"]
    assert "style-src 'self'" in adm.headers["Content-Security-Policy"]
    assert "{{CSP_NONCE}}" not in adm.text

    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/admin.js").status_code == 200
    assert client.get("/static/admin.css").status_code == 200
    assert client.get("/static/vendor/leaflet/leaflet.js").status_code == 200
    assert client.get("/static/vendor/leaflet/leaflet.css").status_code == 200
    assert client.get("/static/manifest.webmanifest").status_code == 200
    assert client.get("/static/icon.svg").status_code == 200
