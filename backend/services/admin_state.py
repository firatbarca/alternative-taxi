"""Live Admin Control Plane state manager syncing DB overrides into runtime services."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.config import Settings
from backend.db.database import DatabaseManager
from backend.db.models import (
    AdminAuditLogRow,
    AdminMarketOverrideRow,
    AdminProviderRuleRow,
    AdminRuntimeSettingRow,
)
from backend.markets.loader import MarketRegistry
from backend.markets.schema import MarketPack

logger = logging.getLogger(__name__)


class RuntimePlatformSettings(BaseModel):
    offline_mode: bool = False
    default_display_currency: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")
    rate_limit_per_minute: int = Field(default=60, ge=5, le=10000)
    surge_warning_multiplier: Decimal = Field(
        default=Decimal("1.25"), ge=Decimal("1.05"), le=Decimal("3.00")
    )
    maintenance_banner: str = Field(default="", max_length=300)


class AdminStateService:
    """Loads and persists admin overrides (blocked markets, blocked providers, live settings)."""

    def __init__(
        self,
        db: DatabaseManager,
        registry: MarketRegistry,
        base_settings: Settings,
    ) -> None:
        self._db = db
        self._registry = registry
        self._base_settings = base_settings
        self.blocked_providers: set[str] = set()
        self.provider_block_reasons: dict[str, str] = {}
        self.runtime_settings = RuntimePlatformSettings(
            offline_mode=base_settings.offline_mode,
            rate_limit_per_minute=base_settings.rate_limit_per_minute,
        )

    def load_from_db(self) -> None:
        """Apply persisted DB overrides onto the live registry and runtime settings."""
        try:
            with self._db.session() as session:
                market_rows = session.execute(select(AdminMarketOverrideRow)).scalars().all()
                for row in market_rows:
                    if row.pack_json:
                        pack = MarketPack.model_validate(json.loads(row.pack_json))
                        self._registry.upsert_market(pack, is_custom=row.is_custom)
                    self._registry.set_blocked(row.city_slug, row.is_blocked)

                provider_rows = session.execute(select(AdminProviderRuleRow)).scalars().all()
                self.blocked_providers.clear()
                self.provider_block_reasons.clear()
                for prow in provider_rows:
                    if prow.is_blocked:
                        self.blocked_providers.add(prow.provider_id)
                        if prow.reason:
                            self.provider_block_reasons[prow.provider_id] = prow.reason

                setting_rows = session.execute(select(AdminRuntimeSettingRow)).scalars().all()
                raw_settings = {s.setting_key: s.setting_value for s in setting_rows}
                if raw_settings:
                    self.runtime_settings = RuntimePlatformSettings(
                        offline_mode=(
                            raw_settings.get(
                                "offline_mode", str(self._base_settings.offline_mode)
                            ).lower()
                            == "true"
                        ),
                        default_display_currency=raw_settings.get(
                            "default_display_currency", "EUR"
                        ),
                        rate_limit_per_minute=int(
                            raw_settings.get(
                                "rate_limit_per_minute",
                                str(self._base_settings.rate_limit_per_minute),
                            )
                        ),
                        surge_warning_multiplier=Decimal(
                            raw_settings.get("surge_warning_multiplier", "1.25")
                        ),
                        maintenance_banner=raw_settings.get("maintenance_banner", ""),
                    )
        except (SQLAlchemyError, ValueError) as exc:
            logger.warning("Admin overrides not loaded (DB may need migration): %s", exc)

    def record_audit(self, action: str, target: str, details: str = "") -> None:
        with self._db.session() as session:
            session.add(
                AdminAuditLogRow(
                    action=action[:64],
                    target=target[:120],
                    details=details[:500],
                    created_at=datetime.now(UTC),
                )
            )
            session.commit()

    def save_market(self, pack: MarketPack, *, is_custom: bool = False) -> None:
        pack_json = pack.model_dump_json()
        with self._db.session() as session:
            row = session.get(AdminMarketOverrideRow, pack.city_slug)
            if row is None:
                row = AdminMarketOverrideRow(
                    city_slug=pack.city_slug,
                    is_blocked=False,
                    is_custom=is_custom or not self._registry.has_base_pack(pack.city_slug),
                    pack_json=pack_json,
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.pack_json = pack_json
                row.updated_at = datetime.now(UTC)
            session.commit()
        self._registry.upsert_market(pack, is_custom=is_custom)
        self.record_audit("upsert_market", pack.city_slug, f"{pack.city_name} ({pack.currency})")

    def set_market_blocked(self, city_slug: str, blocked: bool) -> None:
        with self._db.session() as session:
            row = session.get(AdminMarketOverrideRow, city_slug)
            if row is None:
                row = AdminMarketOverrideRow(
                    city_slug=city_slug,
                    is_blocked=blocked,
                    is_custom=self._registry.is_custom(city_slug),
                    pack_json=None,
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.is_blocked = blocked
                row.updated_at = datetime.now(UTC)
            session.commit()
        self._registry.set_blocked(city_slug, blocked)
        self.record_audit("block_market" if blocked else "unblock_market", city_slug, "")

    def delete_or_reset_market(self, city_slug: str) -> str:
        with self._db.session() as session:
            row = session.get(AdminMarketOverrideRow, city_slug)
            if row is not None:
                session.delete(row)
                session.commit()
        outcome = self._registry.remove_or_reset_market(city_slug)
        self.record_audit(f"{outcome}_market", city_slug, "")
        return outcome

    def set_provider_blocked(self, provider_id: str, blocked: bool, reason: str = "") -> None:
        with self._db.session() as session:
            row = session.get(AdminProviderRuleRow, provider_id)
            if row is None:
                row = AdminProviderRuleRow(
                    provider_id=provider_id,
                    is_blocked=blocked,
                    reason=reason[:240] or None,
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.is_blocked = blocked
                row.reason = reason[:240] or None
                row.updated_at = datetime.now(UTC)
            session.commit()
        if blocked:
            self.blocked_providers.add(provider_id)
            if reason:
                self.provider_block_reasons[provider_id] = reason
        else:
            self.blocked_providers.discard(provider_id)
            self.provider_block_reasons.pop(provider_id, None)
        self.record_audit("block_provider" if blocked else "unblock_provider", provider_id, reason)

    def update_runtime_settings(self, updated: RuntimePlatformSettings) -> RuntimePlatformSettings:
        pairs = {
            "offline_mode": "true" if updated.offline_mode else "false",
            "default_display_currency": updated.default_display_currency,
            "rate_limit_per_minute": str(updated.rate_limit_per_minute),
            "surge_warning_multiplier": str(updated.surge_warning_multiplier),
            "maintenance_banner": updated.maintenance_banner,
        }
        with self._db.session() as session:
            for key, val in pairs.items():
                row = session.get(AdminRuntimeSettingRow, key)
                if row is None:
                    session.add(
                        AdminRuntimeSettingRow(
                            setting_key=key,
                            setting_value=val,
                            updated_at=datetime.now(UTC),
                        )
                    )
                else:
                    row.setting_value = val
                    row.updated_at = datetime.now(UTC)
            session.commit()
        self.runtime_settings = updated
        self.record_audit("update_settings", "platform", json.dumps(pairs))
        return updated
