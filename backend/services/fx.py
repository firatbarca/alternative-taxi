"""Dual-currency FX conversion service backed by Frankfurter (ECB) + offline reference rates."""

from __future__ import annotations

import logging
from decimal import ROUND_HALF_UP, Decimal

import httpx

from backend.security.http import SecurityError, safe_get
from backend.services.cache import TTLCacheService

logger = logging.getLogger(__name__)

# Baseline EUR-quoted fallback rates for offline airport landings and network outages
OFFLINE_EUR_RATES: dict[str, Decimal] = {
    "EUR": Decimal("1.00"),
    "PLN": Decimal("4.28"),
    "USD": Decimal("1.08"),
    "GBP": Decimal("0.84"),
    "CHF": Decimal("0.94"),
    "CZK": Decimal("25.10"),
    "SEK": Decimal("11.35"),
    "NOK": Decimal("11.65"),
    "DKK": Decimal("7.46"),
    "HUF": Decimal("405.00"),
    "RON": Decimal("4.97"),
    "TRY": Decimal("38.00"),
    "AED": Decimal("3.97"),
    "CAD": Decimal("1.50"),
    "AUD": Decimal("1.65"),
    "JPY": Decimal("165.00"),
    "SGD": Decimal("1.45"),
    "BRL": Decimal("6.20"),
    "INR": Decimal("91.00"),
}

FX_CACHE_TTL_SECONDS = 6 * 3600


class FXService:
    """Converts local offer prices into a traveler's home currency with zero-PII caching."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        cache: TTLCacheService,
        *,
        offline_mode: bool = False,
    ) -> None:
        self._client = client
        self._cache = cache
        self._offline_mode = offline_mode

    async def get_rate(self, base_currency: str, target_currency: str) -> Decimal | None:
        base = base_currency.upper()
        target = target_currency.upper()
        if base == target:
            return Decimal("1.0000")

        cache_key = f"fx:{base}:{target}"
        cached = self._cache.get(cache_key)
        if cached and "rate" in cached:
            return Decimal(str(cached["rate"]))

        if not self._offline_mode:
            live_rate = await self._fetch_frankfurter_rate(base, target)
            if live_rate is not None:
                self._cache.set(cache_key, "fx", {"rate": str(live_rate)}, FX_CACHE_TTL_SECONDS)
                return live_rate

        return self._offline_cross_rate(base, target)

    async def _fetch_frankfurter_rate(self, base: str, target: str) -> Decimal | None:
        try:
            payload = await safe_get(
                self._client,
                "frankfurter",
                "https://api.frankfurter.dev/v1/latest",
                offline_mode=self._offline_mode,
                params={"base": base, "symbols": target},
            )
        except SecurityError as exc:
            logger.error("Blocked FX request: %s", exc)
            return None

        if isinstance(payload, dict):
            rates = payload.get("rates")
            if isinstance(rates, dict) and target in rates:
                return Decimal(str(rates[target])).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )
        return None

    def _offline_cross_rate(self, base: str, target: str) -> Decimal | None:
        base_per_eur = OFFLINE_EUR_RATES.get(base)
        target_per_eur = OFFLINE_EUR_RATES.get(target)
        if base_per_eur is None or target_per_eur is None:
            return None
        return (target_per_eur / base_per_eur).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    @staticmethod
    def convert(amount: Decimal, rate: Decimal) -> Decimal:
        return (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
