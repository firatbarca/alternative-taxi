"""Regression tests: personal data stays out of cloud mode responses and logs."""

from __future__ import annotations

import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import AppMode, Settings
from backend.logging_config import AccessLogQueryFilter, configure_logging
from backend.main import create_app
from backend.security.http import safe_get


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
def test_preferences_are_blocked_in_cloud_mode(test_settings: Settings, method: str) -> None:
    cloud_settings = test_settings.model_copy(update={"app_mode": AppMode.cloud})
    with TestClient(create_app(settings_override=cloud_settings)) as cloud_client:
        body = {"home_address": "Test Street 1"} if method == "PUT" else None
        resp = cloud_client.request(method, "/v1/preferences", json=body)
    assert resp.status_code == 403
    assert "Test Street" not in resp.text


@pytest.mark.asyncio
@pytest.mark.parametrize("level", ["DEBUG", "INFO"])
async def test_outbound_urls_are_not_logged(level: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    configure_logging(level)
    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={}))
    async with httpx.AsyncClient(transport=transport) as http_client:
        await safe_get(
            http_client,
            "photon",
            "https://photon.komoot.io/api",
            params={"q": "Secretstreet 7"},
            resolve_dns=False,
        )
        await safe_get(
            http_client,
            "osrm",
            "https://router.project-osrm.org/route/v1/driving/21.0033,52.2288;20.9671,52.1657",
            resolve_dns=False,
        )
    assert "Secretstreet" not in caplog.text
    assert "21.0033" not in caplog.text


def test_access_log_drops_query_string() -> None:
    configure_logging("INFO")
    configure_logging("INFO")
    access_logger = logging.getLogger("uvicorn.access")
    filters = [f for f in access_logger.filters if isinstance(f, AccessLogQueryFilter)]
    assert len(filters) == 1
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", "/v1/geocode?q=Secretstreet+7", "1.1", 200),
        None,
    )
    assert filters[0].filter(record)
    assert record.getMessage() == '127.0.0.1:1 - "GET /v1/geocode HTTP/1.1" 200'
