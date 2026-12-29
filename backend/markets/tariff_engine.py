"""Global timezone-, holiday-, zone-, and airport-aware tariff and Fair-Fare Shield engine."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

import holidays

from backend.markets.loader import MarketRegistry, ZoneResolution
from backend.markets.schema import AirportZone, MarketPack, ProviderProductCard, RegulatedTariffRule
from shared.constants import (
    BookingMode,
    DataSourceType,
    FairFareStatus,
    OfferFeature,
    VehicleCategory,
)
from shared.deeplink import build_provider_deep_link
from shared.models import (
    FairFareShield,
    MarketContext,
    PriceBreakdown,
    Route,
    TaxiOffer,
    TransitBenchmark,
)

TWO_PLACES = Decimal("0.01")


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _is_night_hour(hour: int, start_hour: int, end_hour: int) -> bool:
    if start_hour > end_hour:
        return hour >= start_hour or hour < end_hour
    return start_hour <= hour < end_hour


def _is_peak_hour(local_dt: datetime) -> bool:
    weekday = local_dt.weekday()  # 0=Mon, 6=Sun
    hour = local_dt.hour
    if weekday < 5 and (7 <= hour <= 9 or 16 <= hour <= 19):
        return True
    if weekday in (4, 5) and (hour >= 21 or hour <= 2):
        return True
    return False


def _is_public_holiday(country_code: str, local_dt: datetime) -> bool:
    try:
        country_cal = holidays.country_holidays(country_code, years=[local_dt.year])
        return local_dt.date() in country_cal
    except NotImplementedError:
        return False


def build_market_context(
    pack: MarketPack,
    zones: ZoneResolution,
    departure_time: datetime | None = None,
) -> MarketContext:
    """Resolve local timezone, public holiday, night/weekend tariff state, and airport context."""
    tz = ZoneInfo(pack.timezone)
    utc_dt = departure_time.astimezone(UTC) if departure_time else datetime.now(UTC)
    local_dt = utc_dt.astimezone(tz)

    is_holiday = _is_public_holiday(pack.country_code, local_dt)
    reg = pack.regulated_taxi
    night_start = reg.night_start_hour if reg else 22
    night_end = reg.night_end_hour if reg else 6
    is_sunday = local_dt.weekday() == 6
    is_night_or_weekend = (
        _is_night_hour(local_dt.hour, night_start, night_end)
        or (is_sunday and (reg.sunday_uses_night_tariff if reg else True))
        or (is_holiday and (reg.holiday_uses_night_tariff if reg else True))
    )

    zone_label = "zone_2_out_of_city" if zones.crosses_zone_boundary else "zone_1_city"
    return MarketContext(
        country_code=pack.country_code,
        city_slug=pack.city_slug,
        city_name=pack.city_name,
        timezone=pack.timezone,
        currency=pack.currency,
        distance_unit=pack.distance_unit,
        is_holiday=is_holiday,
        is_night_or_weekend=is_night_or_weekend,
        zone_label=zone_label,
        airport_code=zones.airport.code if zones.airport else None,
    )


def compute_regulated_cap(
    pack: MarketPack,
    route: Route,
    context: MarketContext,
    airport: AirportZone | None,
) -> tuple[FairFareShield | None, TaxiOffer | None]:
    """Estimate the regulated municipal maximum fare and Fair-Fare Shield reference offer."""
    rule: RegulatedTariffRule | None = pack.regulated_taxi
    if rule is None:
        return None, None

    billable_km = max(0.0, route.distance_km - rule.included_distance_km)
    is_night = context.is_night_or_weekend
    crosses = route.crosses_zone_boundary and not rule.unified_city_zone

    if crosses and rule.t3_per_km is not None and rule.t4_per_km is not None:
        in_km = (
            route.in_city_distance_km
            if route.in_city_distance_km is not None
            else billable_km * 0.5
        )
        out_km = (
            route.out_of_city_distance_km
            if route.out_of_city_distance_km is not None
            else max(0.0, billable_km - in_km)
        )
        in_rate = rule.t2_per_km if is_night else rule.t1_per_km
        out_rate = rule.t4_per_km if is_night else rule.t3_per_km
        distance_fee = _quantize(Decimal(str(in_km)) * in_rate + Decimal(str(out_km)) * out_rate)
        tariff_label = (
            "Tariff 2 + Tariff 4 (Night/Holiday + Out-of-City)"
            if is_night
            else "Tariff 1 + Tariff 3 (Day + Out-of-City)"
        )
    else:
        rate = rule.t2_per_km if is_night else rule.t1_per_km
        distance_fee = _quantize(Decimal(str(billable_km)) * rate)
        tariff_label = (
            "Tariff 2 (Night / Sunday / Holiday)" if is_night else "Tariff 1 (Daytime City Zone)"
        )

    # Approximate traffic/idle waiting time (~12% of urban trip duration)
    est_wait_hours = Decimal(str(route.duration_min * 0.12 / 60.0))
    time_fee = _quantize(est_wait_hours * rule.waiting_per_hour)
    airport_fee = airport.pickup_surcharge if airport else Decimal("0.00")
    total_cap = _quantize(rule.flag_drop + distance_fee + time_fee + airport_fee)

    airport_flat = airport.flat_rate_to_center if airport else None
    verification = (
        f"checked {rule.last_verified}"
        if rule.last_verified
        else "not independently verified; check the official tariff"
    )
    notes = [
        f"Estimated from the {rule.authority_name} taxi tariff ({verification}).",
        "Distance and waiting time are estimates, so the metered fare may differ.",
    ]
    if airport and airport.notes:
        notes.append(airport.notes)

    advisory = (
        f"Estimated regulated taxi max for this trip is ~{total_cap} {pack.currency} "
        f"({tariff_label}). A much higher quote may mean surge pricing or an overpriced fare."
    )
    if airport_flat is not None:
        advisory += f" Fixed airport-to-center rate available: {airport_flat} {pack.currency}."

    shield = FairFareShield(
        regulated_max_fare=total_cap,
        currency=pack.currency,
        tariff_label=tariff_label,
        airport_flat_rate=airport_flat,
        advisory=advisory,
    )

    short_tariff = " ".join(tariff_label.split(" ")[:2])
    ref_offer = TaxiOffer(
        provider_id=f"municipal_{pack.city_slug}",
        provider_name=f"{pack.city_name} Licensed Taxi",
        product_name=f"Regulated Meter Cap ({short_tariff})",
        price_min=_quantize(total_cap * Decimal("0.88")),
        price_max=total_cap,
        currency=pack.currency,
        eta_min=5,
        vehicle_category=VehicleCategory.metered_taxi,
        features=[OfferFeature.meter_regulated, OfferFeature.cashless],
        source_type=DataSourceType.regulated_cap,
        confidence_score=0.92,
        booking_mode=BookingMode.street_hail,
        fair_fare_status=FairFareStatus.reference_cap,
        breakdown=PriceBreakdown(
            flag_drop=rule.flag_drop,
            distance_fee=distance_fee,
            time_fee=time_fee,
            airport_fee=airport_fee,
            tariff_applied=tariff_label,
            notes=notes,
        ),
        deep_link=None,
    )
    return shield, ref_offer


def classify_fair_fare(
    price_min: Decimal,
    price_max: Decimal | None,
    regulated_cap: Decimal | None,
) -> FairFareStatus:
    """Compare an offer's price range against the local regulated municipal cap."""
    if regulated_cap is None or regulated_cap <= Decimal("0.00"):
        return FairFareStatus.unknown
    high = price_max if price_max is not None else price_min
    if high <= regulated_cap * Decimal("0.92"):
        return FairFareStatus.below_cap
    if price_min > regulated_cap * Decimal("1.25"):
        return FairFareStatus.surge_warning
    if high > regulated_cap * Decimal("1.05"):
        return FairFareStatus.above_cap
    return FairFareStatus.within_cap


def compute_provider_offers(
    pack: MarketPack,
    route: Route,
    context: MarketContext,
    airport: AirportZone | None,
    regulated_cap: Decimal | None,
) -> list[TaxiOffer]:
    """Generate calibrated global Market Pack offers with breakdowns and safe deep links."""
    tz = ZoneInfo(pack.timezone)
    utc_dt = route.departure_time.astimezone(UTC) if route.departure_time else datetime.now(UTC)
    local_dt = utc_dt.astimezone(tz)
    peak = _is_peak_hour(local_dt)

    offers: list[TaxiOffer] = []
    for card in pack.providers:
        offers.append(
            _estimate_single_card(
                card=card,
                pack=pack,
                route=route,
                context=context,
                airport=airport,
                peak=peak,
                regulated_cap=regulated_cap,
            )
        )
    return offers


def _estimate_single_card(
    *,
    card: ProviderProductCard,
    pack: MarketPack,
    route: Route,
    context: MarketContext,
    airport: AirportZone | None,
    peak: bool,
    regulated_cap: Decimal | None,
) -> TaxiOffer:
    dist_dec = Decimal(str(route.distance_km))
    dur_dec = Decimal(str(route.duration_min))

    rate_multiplier = Decimal("1.00")
    if context.is_night_or_weekend:
        rate_multiplier *= card.night_multiplier
    if route.crosses_zone_boundary:
        rate_multiplier *= card.out_of_zone_multiplier

    distance_fee = _quantize(dist_dec * card.per_km * rate_multiplier)
    time_fee = _quantize(dur_dec * card.per_min)
    airport_fee = card.airport_surcharge if airport is not None else Decimal("0.00")
    subtotal = card.base_fare + distance_fee + time_fee + card.booking_fee + airport_fee
    subtotal = max(subtotal, card.min_fare)

    surge_low = card.peak_surge_low if peak else card.offpeak_surge_low
    surge_high = card.peak_surge_high if peak else card.offpeak_surge_high

    price_min = _quantize(max(card.min_fare, subtotal * surge_low))
    price_max = _quantize(max(price_min, subtotal * surge_high))

    notes: list[str] = []
    if peak:
        notes.append("Peak demand window: dynamic surge range widened.")
    if context.is_holiday:
        notes.append("Local public holiday tariff rules applied.")
    if airport is not None:
        notes.append(f"Airport zone detected ({airport.code}).")

    deep_link = build_provider_deep_link(
        provider_id=card.provider_id,
        origin_coords=route.origin_coords,
        destination_coords=route.destination_coords,
        origin_label=route.origin,
        destination_label=route.destination,
    )

    return TaxiOffer(
        provider_id=card.provider_id,
        provider_name=card.provider_name,
        product_name=card.product_name,
        price_min=price_min,
        price_max=price_max,
        currency=pack.currency,
        eta_min=card.typical_eta_min,
        vehicle_category=card.vehicle_category,
        features=list(card.features),
        source_type=card.source_type,
        confidence_score=card.confidence_score,
        booking_mode=card.booking_mode,
        fair_fare_status=classify_fair_fare(price_min, price_max, regulated_cap),
        breakdown=PriceBreakdown(
            flag_drop=card.base_fare,
            distance_fee=distance_fee,
            time_fee=time_fee,
            airport_fee=airport_fee,
            surcharges=card.booking_fee,
            tariff_applied="peak_dynamic" if peak else "standard_dynamic",
            surge_multiplier_low=surge_low,
            surge_multiplier_high=surge_high,
            notes=notes,
        ),
        deep_link=deep_link,
    )


def compute_transit_benchmarks(
    pack: MarketPack,
    route: Route,
    airport: AirportZone | None,
) -> list[TransitBenchmark]:
    """Select relevant airport express or urban public transit benchmarks for the route."""
    if not pack.transit_options:
        return []

    selected: list[TransitBenchmark] = []
    for opt in pack.transit_options:
        if airport is not None:
            # On airport trips, prioritize lines serving this specific airport
            if opt.airport_code == airport.code:
                selected.append(
                    TransitBenchmark(
                        line_name=opt.line_name,
                        mode=opt.mode,
                        price=opt.price,
                        currency=pack.currency,
                        duration_min=opt.typical_duration_min,
                        frequency_min=opt.frequency_min,
                        airport_code=opt.airport_code,
                        notes=opt.notes,
                    )
                )
        elif opt.airport_code is None:
            # Non-airport urban trip: scale duration gently by route distance
            est_dur = max(10, int(round(route.distance_km * 3.1 + 8)))
            selected.append(
                TransitBenchmark(
                    line_name=opt.line_name,
                    mode=opt.mode,
                    price=opt.price,
                    currency=pack.currency,
                    duration_min=min(est_dur, 180),
                    frequency_min=opt.frequency_min,
                    airport_code=None,
                    notes=opt.notes,
                )
            )
    return selected


def enrich_route_with_market(
    registry: MarketRegistry,
    route: Route,
) -> tuple[Route, MarketPack | None, ZoneResolution | None]:
    """Attach resolved MarketPack, zone boundary flags, and airport metadata to a Route."""
    pack = registry.resolve_market(route.origin_coords)
    if pack is None:
        return route, None, None

    zones = registry.resolve_zones(pack, route.origin_coords, route.destination_coords)
    context = build_market_context(pack, zones, departure_time=route.departure_time)
    enriched = route.model_copy(
        update={
            "market": context,
            "crosses_zone_boundary": zones.crosses_zone_boundary,
            "is_airport_trip": zones.airport is not None,
            "airport_code": zones.airport.code if zones.airport else None,
        }
    )
    return enriched, pack, zones
