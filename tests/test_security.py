"""Security regression tests: config, SSRF, PII redaction, file perms, and rate limits."""

from __future__ import annotations

import os
import socket
import stat
from pathlib import Path
from typing import Any

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from backend.config import AppMode, Settings
from backend.db.database import ensure_secure_sqlite_permissions
from backend.logging_config import _scrub_event_dict
from backend.main import create_app
from backend.security.http import SecurityError, validate_outbound_url
from tests.conftest import TEST_WATCH_TOKEN


def test_settings_forbids_zero_bind_in_local_mode() -> None:
    with pytest.raises(ValidationError, match="forbidden in local mode"):
        Settings(
            app_mode=AppMode.local,
            app_host="0.0.0.0",  # noqa: S104 — intentional negative security test
            watch_pairing_token=SecretStr(TEST_WATCH_TOKEN),
            nominatim_contact_email="sec@alternative-taxi.example",
        )


def test_settings_forbids_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings(
            cors_origins="*",
            watch_pairing_token=SecretStr(TEST_WATCH_TOKEN),
            nominatim_contact_email="sec@alternative-taxi.example",
        )


def test_settings_rejects_weak_watch_token() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            watch_pairing_token=SecretStr("short-token"),
            nominatim_contact_email="sec@alternative-taxi.example",
        )


def test_cloud_mode_requires_database_and_kms_key() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL is required"):
        Settings(
            app_mode=AppMode.cloud,
            app_host="127.0.0.1",
            watch_pairing_token=SecretStr(TEST_WATCH_TOKEN),
            nominatim_contact_email="sec@alternative-taxi.example",
            database_url=None,
            encryption_key=None,
        )


@pytest.mark.parametrize(
    ("provider", "url"),
    [
        ("photon", "http://photon.komoot.io/api"),  # non-HTTPS
        ("photon", "https://evil.example.com/api"),  # not allowlisted
        ("unknown_provider", "https://photon.komoot.io/api"),  # unknown provider
        ("mozio", "https://user:pass@api.mozio.com/v2/search/"),  # embedded creds
        ("mozio", "https://169.254.169.254/latest/meta-data/"),  # cloud metadata SSRF
    ],
)
def test_outbound_url_blocks_ssrf_and_non_allowlisted_hosts(provider: str, url: str) -> None:
    with pytest.raises(SecurityError):
        validate_outbound_url(provider, url, resolve_dns=False)


@pytest.mark.parametrize(
    "private_ip",
    ["127.0.0.1", "10.0.0.5", "172.16.0.10", "192.168.1.1", "169.254.169.254", "::1"],
)
def test_dns_rebinding_to_private_ip_blocked(
    monkeypatch: pytest.MonkeyPatch,
    private_ip: str,
) -> None:
    def fake_getaddrinfo(*_args: Any, **_kwargs: Any) -> list[Any]:
        family = socket.AF_INET6 if ":" in private_ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (private_ip, 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(SecurityError, match="SSRF"):
        validate_outbound_url("mozio", "https://api.mozio.com/v2/search/", resolve_dns=True)


def test_log_scrubber_redacts_secrets_coords_and_full_addresses() -> None:
    event = {
        "event": "route_lookup",
        "api_key": "super-secret-value",
        "watch_token": "tok-12345",
        "origin": "Aleje Jerozolimskie 54, Warszawa",
        "lat": 52.2297,
        "lon": 21.0122,
    }
    scrubbed = _scrub_event_dict(None, "info", event)
    assert scrubbed["api_key"] == "[REDACTED]"
    assert scrubbed["watch_token"] == "[REDACTED]"
    assert scrubbed["lat"] == "[REDACTED_COORDS]"
    assert scrubbed["lon"] == "[REDACTED_COORDS]"
    assert scrubbed["origin"] == "Aleje Jero..."


def test_sqlite_database_file_has_0600_permissions(tmp_path: Path) -> None:
    if os.name != "posix":
        pytest.skip("POSIX file permission test")
    db_file = tmp_path / "secure_dir" / "app.db"
    ensure_secure_sqlite_permissions(f"sqlite:///{db_file}")
    mode = stat.S_IMODE(db_file.stat().st_mode)
    assert mode == 0o600


def test_api_rejects_injection_payloads_and_enforces_rate_limit(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'rl.db'}"
    from alembic import command
    from alembic.config import Config as AlembicConfig

    project_root = Path(__file__).resolve().parent.parent
    cfg = AlembicConfig(str(project_root / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    strict_settings = Settings(
        app_mode=AppMode.local,
        app_host="127.0.0.1",
        watch_pairing_token=SecretStr(TEST_WATCH_TOKEN),
        nominatim_contact_email="sec@alternative-taxi.example",
        database_url=db_url,
        encryption_key=SecretStr(Fernet.generate_key().decode("utf-8")),
        offline_mode=True,
        rate_limit_per_minute=5,
        markets_dir=str(project_root / "markets"),
    )
    app = create_app(settings_override=strict_settings)
    with TestClient(app) as limited_client:
        # Injection payload rejected with 422
        bad = limited_client.post(
            "/v1/route",
            json={
                "origin": "Warsaw; DROP TABLE user_preferences;--",
                "destination": "Krakow",
            },
        )
        assert bad.status_code == 422

        # Trigger rate limit (5 requests/minute; 1 already consumed above)
        statuses = [limited_client.get("/v1/markets").status_code for _ in range(6)]
        assert 429 in statuses
