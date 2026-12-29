"""Shared pytest fixtures with Alembic-migrated isolated SQLite DB and offline test settings."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.config import AppMode, Settings, reset_settings_cache
from backend.main import create_app
from backend.markets.loader import MarketRegistry

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_WATCH_TOKEN = "test-watch-token-0123456789abcdef0123456789"
TEST_ADMIN_TOKEN = "test-admin-token-abcdef0123456789abcdef0123"


@pytest.fixture()
def market_registry() -> MarketRegistry:
    return MarketRegistry.load_from_directory(PROJECT_ROOT / "markets")


@pytest.fixture()
def test_settings(tmp_path: Path) -> Generator[Settings, None, None]:
    reset_settings_cache()
    db_path = tmp_path / "test_alt_taxi.db"
    db_url = f"sqlite:///{db_path}"

    alembic_cfg = AlembicConfig(str(PROJECT_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    fernet_key = Fernet.generate_key().decode("utf-8")
    settings = Settings(
        app_mode=AppMode.local,
        app_host="127.0.0.1",
        app_port=8000,
        cors_origins="http://127.0.0.1,http://localhost",
        watch_pairing_token=SecretStr(TEST_WATCH_TOKEN),
        admin_api_token=SecretStr(TEST_ADMIN_TOKEN),
        nominatim_contact_email="tests@alternative-taxi.example",
        database_url=db_url,
        encryption_key=SecretStr(fernet_key),
        offline_mode=True,
        log_level="WARNING",
        rate_limit_per_minute=200,
        markets_dir=str(PROJECT_ROOT / "markets"),
    )
    yield settings
    reset_settings_cache()


@pytest.fixture()
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    app = create_app(settings_override=test_settings)
    with TestClient(app) as test_client:
        yield test_client
