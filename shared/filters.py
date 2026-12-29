"""Offer filtering and multi-criteria ranking logic shared across backend and clients."""

from __future__ import annotations

from decimal import Decimal

from shared.constants import DataSourceType, OfferFeature, SortBy, VehicleCategory
from shared.models import TaxiOffer


def filter_offers(
    offers: list[TaxiOffer],
    required_features: list[OfferFeature] | None = None,
    vehicle_categories: list[VehicleCategory] | None = None,
    max_price: Decimal | None = None,
    include_unavailable: bool = False,
) -> list[TaxiOffer]:
    """Filter offers by typed feature, vehicle category, price, and availability criteria."""
    req_features = set(required_features or [])
    allowed_vehicles = set(vehicle_categories or [])

    filtered: list[TaxiOffer] = []
    for offer in offers:
        if not include_unavailable and offer.source_type == DataSourceType.unavailable:
            continue
        if req_features and not req_features.issubset(set(offer.features)):
            continue
        if allowed_vehicles and offer.vehicle_category not in allowed_vehicles:
            continue
        if max_price is not None and offer.price_min > max_price:
            continue
        filtered.append(offer)
    return filtered


def _midpoint_price(offer: TaxiOffer) -> Decimal:
    if offer.price_max is None:
        return offer.price_min
    return (offer.price_min + offer.price_max) / Decimal("2")


def rank_offers(
    offers: list[TaxiOffer],
    sort_by: SortBy = SortBy.price,
    preferred_providers: list[str] | None = None,
) -> list[TaxiOffer]:
    """Deterministically rank offers by price, ETA, user preference, or composite value."""
    pref_list = preferred_providers or []
    pref_rank = {pid: idx for idx, pid in enumerate(pref_list)}

    if sort_by == SortBy.price:
        return sorted(
            offers,
            key=lambda o: (
                o.source_type == DataSourceType.unavailable,
                _midpoint_price(o),
                o.eta_min if o.eta_min is not None else 9999,
                o.provider_id,
                o.product_name,
            ),
        )

    if sort_by == SortBy.eta:
        return sorted(
            offers,
            key=lambda o: (
                o.source_type == DataSourceType.unavailable,
                o.eta_min if o.eta_min is not None else 9999,
                _midpoint_price(o),
                o.provider_id,
                o.product_name,
            ),
        )

    if sort_by == SortBy.preference:
        return sorted(
            offers,
            key=lambda o: (
                o.source_type == DataSourceType.unavailable,
                pref_rank.get(o.provider_id, 9999),
                _midpoint_price(o),
                o.eta_min if o.eta_min is not None else 9999,
                o.provider_id,
            ),
        )

    # SortBy.value: balance normalized price, ETA, and data confidence
    if not offers:
        return []
    prices = [
        float(_midpoint_price(o)) for o in offers if o.source_type != DataSourceType.unavailable
    ]
    min_p = min(prices) if prices else 1.0
    max_p = max(prices) if prices else 1.0
    span_p = max(max_p - min_p, 1.0)

    def value_key(o: TaxiOffer) -> tuple[bool, float, str, str]:
        is_unavail = o.source_type == DataSourceType.unavailable
        norm_price = (float(_midpoint_price(o)) - min_p) / span_p
        norm_eta = (o.eta_min if o.eta_min is not None else 15) / 30.0
        confidence_bonus = 0.15 * (1.0 - o.confidence_score)
        pref_bonus = -0.10 if o.provider_id in pref_rank else 0.0
        score = 0.65 * norm_price + 0.25 * norm_eta + confidence_bonus + pref_bonus
        return (is_unavail, score, o.provider_id, o.product_name)

    return sorted(offers, key=value_key)
