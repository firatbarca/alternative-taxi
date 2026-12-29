"""Abstract SupplyProvider interface enforcing fail-safe execution and zero-PII logging."""

from __future__ import annotations

from abc import ABC, abstractmethod

from backend.logging_config import truncate_address_for_log
from shared.models import Route, TaxiOffer


class SupplyProvider(ABC):
    provider_id: str
    display_name: str

    @abstractmethod
    async def get_offers(self, route: Route) -> list[TaxiOffer]:
        """
        Return normalized fare offers for a given route.
        MUST never raise unhandled exceptions — catch internally and return [].
        MUST never log raw addresses or exact coordinates.
        """

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the supply source is enabled and reachable."""

    def _safe_log_route(self, route: Route) -> str:
        origin_safe = truncate_address_for_log(route.origin)
        dest_safe = truncate_address_for_log(route.destination)
        return f"{origin_safe} -> {dest_safe} ({route.distance_km:.1f}km)"
