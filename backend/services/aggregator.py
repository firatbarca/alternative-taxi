"""Async multi-provider offer aggregator with per-provider timeouts, FX, and Fair-Fare Shield."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from decimal import Decimal

from backend.markets.tariff_engine import classify_fair_fare
from backend.providers.base import SupplyProvider
from backend.providers.market_pack_provider import MarketPackProvider
from backend.services.fx import FXService
from shared.constants import OfferFeature, SortBy, VehicleCategory
from shared.filters import filter_offers, rank_offers
from shared.models import (
    FairFareShield,
    OffersResponse,
    ProviderHealthStatus,
    Route,
    TaxiOffer,
    TransitBenchmark,
)

logger = logging.getLogger(__name__)


class OfferAggregator:
    """Concurrently queries supply providers with isolated timeouts and partial results."""

    def __init__(
        self,
        providers: list[SupplyProvider],
        fx_service: FXService,
        *,
        per_provider_timeout_sec: float = 6.0,
    ) -> None:
        self._providers = providers
        self._fx = fx_service
        self._timeout = per_provider_timeout_sec

    async def get_offers(
        self,
        route: Route,
        *,
        sort_by: SortBy = SortBy.price,
        required_features: list[OfferFeature] | None = None,
        vehicle_categories: list[VehicleCategory] | None = None,
        preferred_providers: list[str] | None = None,
        blocked_providers: set[str] | None = None,
        max_price: Decimal | None = None,
        display_currency: str | None = None,
    ) -> OffersResponse:
        shield: FairFareShield | None = None
        transit_benchmarks: list[TransitBenchmark] = []
        blocked = blocked_providers or set()
        tasks = [self._run_provider(provider, route) for provider in self._providers]
        results = await asyncio.gather(*tasks)

        combined_offers: list[TaxiOffer] = []
        statuses: list[ProviderHealthStatus] = []
        for offers, status, maybe_shield, maybe_transit in results:
            statuses.append(status)
            combined_offers.extend([o for o in offers if o.provider_id not in blocked])
            if maybe_shield is not None:
                shield = maybe_shield
            if maybe_transit:
                transit_benchmarks.extend(maybe_transit)

        # Re-classify external partner offers (e.g. Mozio) against local regulated cap
        if shield and shield.regulated_max_fare is not None:
            reclassified: list[TaxiOffer] = []
            for offer in combined_offers:
                if offer.fair_fare_status.value == "unknown" and offer.currency == shield.currency:
                    offer = offer.model_copy(
                        update={
                            "fair_fare_status": classify_fair_fare(
                                offer.price_min, offer.price_max, shield.regulated_max_fare
                            )
                        }
                    )
                reclassified.append(offer)
            combined_offers = reclassified

        fx_rate_used: Decimal | None = None
        if display_currency:
            combined_offers, fx_rate_used = await self._apply_display_currency(
                combined_offers, display_currency
            )
            transit_benchmarks = await self._apply_transit_currency(
                transit_benchmarks, display_currency
            )

        filtered = filter_offers(
            combined_offers,
            required_features=required_features,
            vehicle_categories=vehicle_categories,
            max_price=max_price,
        )
        ranked = rank_offers(
            filtered,
            sort_by=sort_by,
            preferred_providers=preferred_providers,
        )

        # Compute savings vs cheapest ride offer in same currency
        cheapest_ride = next(
            (o for o in ranked if o.source_type.value != "regulated_cap"),
            ranked[0] if ranked else None,
        )
        if cheapest_ride is not None and transit_benchmarks:
            cheapest_mid = (
                (cheapest_ride.price_min + cheapest_ride.price_max) / Decimal("2")
                if cheapest_ride.price_max is not None
                else cheapest_ride.price_min
            )
            updated_transit: list[TransitBenchmark] = []
            for tb in transit_benchmarks:
                if tb.currency == cheapest_ride.currency:
                    savings = max(Decimal("0.00"), cheapest_mid - tb.price).quantize(
                        Decimal("0.01")
                    )
                    tb = tb.model_copy(update={"savings_vs_cheapest_ride": savings})
                updated_transit.append(tb)
            transit_benchmarks = updated_transit

        return OffersResponse(
            route=route,
            offers=ranked,
            transit_benchmarks=transit_benchmarks,
            fair_fare_shield=shield,
            fx_rate_used=fx_rate_used,
            display_currency=display_currency.upper() if display_currency else None,
            provider_statuses=statuses,
            generated_at=datetime.now(UTC),
        )

    async def _run_provider(
        self,
        provider: SupplyProvider,
        route: Route,
    ) -> tuple[
        list[TaxiOffer], ProviderHealthStatus, FairFareShield | None, list[TransitBenchmark]
    ]:
        started = time.monotonic()
        try:
            if isinstance(provider, MarketPackProvider):
                offers, shield, transit = await asyncio.wait_for(
                    asyncio.to_thread(provider.evaluate_market, route),
                    timeout=self._timeout,
                )
            else:
                offers = await asyncio.wait_for(provider.get_offers(route), timeout=self._timeout)
                shield = None
                transit = []
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return (
                offers,
                ProviderHealthStatus(
                    provider_id=provider.provider_id,
                    status="ok",
                    offer_count=len(offers),
                    latency_ms=elapsed_ms,
                ),
                shield,
                transit,
            )
        except TimeoutError:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            logger.warning("Provider %s timed out after %dms", provider.provider_id, elapsed_ms)
            return (
                [],
                ProviderHealthStatus(
                    provider_id=provider.provider_id,
                    status="timeout",
                    offer_count=0,
                    latency_ms=elapsed_ms,
                ),
                None,
                [],
            )
        except Exception as exc:  # noqa: BLE001 — isolate failing provider from partial results
            elapsed_ms = int((time.monotonic() - started) * 1000)
            logger.error("Provider %s failed: %s", provider.provider_id, type(exc).__name__)
            return (
                [],
                ProviderHealthStatus(
                    provider_id=provider.provider_id,
                    status="error",
                    offer_count=0,
                    latency_ms=elapsed_ms,
                ),
                None,
                [],
            )

    async def _apply_transit_currency(
        self,
        benchmarks: list[TransitBenchmark],
        target_currency: str,
    ) -> list[TransitBenchmark]:
        target = target_currency.upper()
        enriched: list[TransitBenchmark] = []
        for tb in benchmarks:
            rate = await self._fx.get_rate(tb.currency, target)
            if rate is None:
                enriched.append(tb)
                continue
            enriched.append(
                tb.model_copy(
                    update={
                        "display_price": self._fx.convert(tb.price, rate),
                        "display_currency": target,
                    }
                )
            )
        return enriched

    async def _apply_display_currency(
        self,
        offers: list[TaxiOffer],
        target_currency: str,
    ) -> tuple[list[TaxiOffer], Decimal | None]:
        target = target_currency.upper()
        primary_rate: Decimal | None = None
        enriched: list[TaxiOffer] = []
        rate_memo: dict[str, Decimal | None] = {}

        for offer in offers:
            if offer.currency not in rate_memo:
                rate_memo[offer.currency] = await self._fx.get_rate(offer.currency, target)
            rate = rate_memo[offer.currency]
            if rate is None:
                enriched.append(offer)
                continue
            if primary_rate is None:
                primary_rate = rate
            enriched.append(
                offer.model_copy(
                    update={
                        "display_price_min": self._fx.convert(offer.price_min, rate),
                        "display_price_max": (
                            self._fx.convert(offer.price_max, rate)
                            if offer.price_max is not None
                            else None
                        ),
                        "display_currency": target,
                    }
                )
            )
        return enriched, primary_rate
