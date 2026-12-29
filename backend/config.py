"""Fail-fast application configuration supporting dual-mode (local & cloud) deployment."""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from platformdirs import user_data_dir
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.constants import APP_NAME

LOCAL_ONLY_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class AppMode(StrEnum):
    local = "local"
    cloud = "cloud"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_mode: AppMode = AppMode.local
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1024, le=65535)
    cors_origins: str = (
        "http://localhost,http://127.0.0.1,http://localhost:3000,http://127.0.0.1:3000"
    )

    # Required secrets & fair-use contact
    watch_pairing_token: SecretStr
    admin_api_token: SecretStr | None = None
    nominatim_contact_email: str

    # Storage & encryption
    database_url: str | None = None
    encryption_key: SecretStr | None = None

    # Optional external B2B partner & routing credentials
    mozio_api_key: SecretStr | None = None
    mozio_base_url: str = "https://api-testing.mozio.com"
    routing_provider: str = "osrm"
    geocoding_provider: str = "photon"
    maps_api_key: SecretStr | None = None

    # Runtime controls
    offline_mode: bool = False
    log_level: str = "INFO"
    rate_limit_per_minute: int = Field(default=60, ge=5, le=10000)
    markets_dir: str = "markets"

    @field_validator("watch_pairing_token")
    @classmethod
    def validate_watch_token(cls, v: SecretStr) -> SecretStr:
        raw = v.get_secret_value().strip()
        if len(raw) < 32 or raw.startswith("REPLACE_ME"):
            raise ValueError(
                "WATCH_PAIRING_TOKEN must be a strong secret of at least 32 characters"
            )
        return v

    @field_validator("admin_api_token")
    @classmethod
    def validate_admin_token(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None:
            return None
        raw = v.get_secret_value().strip()
        if not raw:
            return None
        if len(raw) < 32 or raw.startswith("REPLACE_ME"):
            raise ValueError("ADMIN_API_TOKEN must be a strong secret of at least 32 characters")
        return v

    @field_validator("nominatim_contact_email")
    @classmethod
    def validate_contact_email(cls, v: str) -> str:
        cleaned = v.strip()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("NOMINATIM_CONTACT_EMAIL must be a valid contact email address")
        return cleaned

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        upper = v.strip().upper()
        if upper not in VALID_LOG_LEVELS:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(VALID_LOG_LEVELS)}")
        return upper

    @field_validator("cors_origins")
    @classmethod
    def reject_wildcard_cors(cls, v: str) -> str:
        origins = [item.strip() for item in v.split(",") if item.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS must specify at least one explicit origin")
        for origin in origins:
            if origin == "*" or "*" in origin:
                raise ValueError("Wildcard CORS origins are strictly forbidden")
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"Invalid CORS origin scheme: {origin}")
        return ",".join(origins)

    @model_validator(mode="after")
    def enforce_mode_invariants(self) -> Settings:
        if self.app_mode == AppMode.local and self.app_host not in LOCAL_ONLY_HOSTS:
            raise ValueError(
                f"Binding to {self.app_host} is forbidden in local mode; use 127.0.0.1"
            )
        if self.app_mode == AppMode.cloud:
            if not self.database_url:
                raise ValueError("DATABASE_URL is required in cloud mode")
            if self.encryption_key is None:
                raise ValueError("ENCRYPTION_KEY (KMS/Secret Manager) is required in cloud mode")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        data_dir = Path(user_data_dir(APP_NAME))
        data_dir.mkdir(parents=True, exist_ok=True)
        db_file = data_dir / "alternative_taxi.db"
        return f"sqlite:///{db_file}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache validated settings; raises ValidationError immediately if misconfigured."""
    return Settings()  # type: ignore[call-arg]


def reset_settings_cache() -> None:
    """Clear cached settings (intended for isolated test suites)."""
    get_settings.cache_clear()
