"""SQLAlchemy 2.0 ORM models with zero raw SQL and encrypted sensitive fields."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class UserPreferenceRow(Base):
    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_key: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, default="default"
    )
    preferred_providers_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    filters_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    sort_by: Mapped[str] = mapped_column(String(32), nullable=False, default="price")
    display_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    distance_unit: Mapped[str] = mapped_column(String(4), nullable=False, default="km")
    home_address_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_address_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class TTLCacheRow(Base):
    """Stores strictly non-PII cached payloads (FX rates, coarsened geohash route summaries)."""

    __tablename__ = "ttl_cache"

    cache_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    namespace: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class FareCalibrationRow(Base):
    """Privacy-preserving anonymous fare observation for calibrating non-API provider estimates."""

    __tablename__ = "fare_calibrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    city_slug: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    origin_geohash: Mapped[str] = mapped_column(String(12), nullable=False)
    destination_geohash: Mapped[str] = mapped_column(String(12), nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    paid_amount: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    observed_hour_utc: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class AdminMarketOverrideRow(Base):
    """Persists admin-created cities, live tariff edits, and blocked-city flags."""

    __tablename__ = "admin_market_overrides"

    city_slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_custom: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pack_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class AdminProviderRuleRow(Base):
    """Global provider kill-switch / blocklist persisted across restarts."""

    __tablename__ = "admin_provider_rules"

    provider_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class AdminRuntimeSettingRow(Base):
    """Key-value store for live platform settings editable from the Admin Dashboard."""

    __tablename__ = "admin_runtime_settings"

    setting_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    setting_value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class AdminAuditLogRow(Base):
    """Immutable audit log recording every administrative mutation."""

    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target: Mapped[str] = mapped_column(String(120), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
