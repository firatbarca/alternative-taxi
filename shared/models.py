"""Global Pydantic v2 data models with strict boundary and Unicode-safe validation."""

from __future__ import annotations

import math
import unicodedata
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from shared.constants import (
    MAX_ADDRESS_LENGTH,
    MAX_DISTANCE_KM,
    MAX_DURATION_MIN,
    MAX_PRICE_AMOUNT,
    MAX_URL_LENGTH,
    MIN_ADDRESS_LENGTH,
    BookingMode,
    DataSourceType,
    DistanceUnit,
    FairFareStatus,
    OfferFeature,
    SortBy,
    VehicleCategory,
)

FORBIDDEN_ADDRESS_CHARS = frozenset({"<", ">", "{", "}", "`", "$", ";", "\\"})
ISO_CURRENCY_RE = r"^[A-Z]{3}$"
ISO_COUNTRY_RE = r"^[A-Z]{2}$"
GEOHASH_RE = r"^[0-9b-hjkmnp-z]{4,7}$"


def sanitize_global_address(value: str) -> str:
    """Normalize and validate an international address without rejecting non-Latin scripts."""
    normalized = unicodedata.normalize("NFKC", value).strip()
    if len(normalized) < MIN_ADDRESS_LENGTH:
        raise ValueError("Address is too short")
    if len(normalized) > MAX_ADDRESS_LENGTH:
        raise ValueError(f"Address exceeds maximum length of {MAX_ADDRESS_LENGTH} characters")

    cleaned_chars: list[str] = []
    for ch in normalized:
        category = unicodedata.category(ch)
        if category.startswith("C"):
            raise ValueError("Address contains forbidden control characters")
        if ch in FORBIDDEN_ADDRESS_CHARS:
            raise ValueError("Address contains disallowed punctuation characters")
        cleaned_chars.append(ch)

    result = " ".join("".join(cleaned_chars).split())
    if len(result) < MIN_ADDRESS_LENGTH:
        raise ValueError("Address is empty after normalization")
    return result


class Coordinates(BaseModel):
    model_config = ConfigDict(frozen=True)

    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)

    @field_validator("lat", "lon")
    @classmethod
    def reject_non_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("Coordinate must be a finite number")
        return v


class RouteRequest(BaseModel):
    origin: str = Field(..., min_length=MIN_ADDRESS_LENGTH, max_length=MAX_ADDRESS_LENGTH)
    destination: str = Field(..., min_length=MIN_ADDRESS_LENGTH, max_length=MAX_ADDRESS_LENGTH)
    origin_coords: Coordinates | None = None
    destination_coords: Coordinates | None = None
    departure_time: datetime | None = None
    display_currency: str | None = Field(default=None, pattern=ISO_CURRENCY_RE)
    passengers: int = Field(default=1, ge=1, le=16)

    @field_validator("origin", "destination")
    @classmethod
    def validate_address(cls, v: str) -> str:
        return sanitize_global_address(v)


class MarketContext(BaseModel):
    country_code: str = Field(..., pattern=ISO_COUNTRY_RE)
    city_slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")
    city_name: str = Field(..., min_length=1, max_length=120)
    timezone: str = Field(..., min_length=2, max_length=64)
    currency: str = Field(..., pattern=ISO_CURRENCY_RE)
    distance_unit: DistanceUnit = DistanceUnit.km
    is_holiday: bool = False
    is_night_or_weekend: bool = False
    zone_label: str = Field(default="zone_1", max_length=64)
    airport_code: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class Route(BaseModel):
    origin: str = Field(..., min_length=MIN_ADDRESS_LENGTH, max_length=MAX_ADDRESS_LENGTH)
    destination: str = Field(..., min_length=MIN_ADDRESS_LENGTH, max_length=MAX_ADDRESS_LENGTH)
    origin_coords: Coordinates
    destination_coords: Coordinates
    distance_km: float = Field(..., ge=0.0, le=MAX_DISTANCE_KM)
    duration_min: float = Field(..., ge=0.0, le=MAX_DURATION_MIN)
    polyline: str | None = Field(default=None, max_length=50000)
    market: MarketContext | None = None
    crosses_zone_boundary: bool = False
    in_city_distance_km: float | None = Field(default=None, ge=0.0, le=MAX_DISTANCE_KM)
    out_of_city_distance_km: float | None = Field(default=None, ge=0.0, le=MAX_DISTANCE_KM)
    is_airport_trip: bool = False
    airport_code: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    departure_time: datetime | None = None
    passengers: int = Field(default=1, ge=1, le=16)

    @field_validator("origin", "destination")
    @classmethod
    def validate_route_addresses(cls, v: str) -> str:
        return sanitize_global_address(v)


class PriceBreakdown(BaseModel):
    flag_drop: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    distance_fee: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    time_fee: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    airport_fee: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    surcharges: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    tariff_applied: str = Field(default="standard", max_length=80)
    surge_multiplier_low: Decimal = Field(
        default=Decimal("1.00"), ge=Decimal("0.50"), le=Decimal("10.0")
    )
    surge_multiplier_high: Decimal = Field(
        default=Decimal("1.00"), ge=Decimal("0.50"), le=Decimal("10.0")
    )
    notes: list[str] = Field(default_factory=list, max_length=10)


class TaxiOffer(BaseModel):
    provider_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-z0-9_\-]+$")
    provider_name: str = Field(..., min_length=1, max_length=100)
    product_name: str = Field(..., min_length=1, max_length=100)
    price_min: Decimal = Field(..., ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    price_max: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    currency: str = Field(..., pattern=ISO_CURRENCY_RE)
    display_price_min: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    display_price_max: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    display_currency: str | None = Field(default=None, pattern=ISO_CURRENCY_RE)
    eta_min: int | None = Field(default=None, ge=0, le=240)
    vehicle_category: VehicleCategory = VehicleCategory.economy
    features: list[OfferFeature] = Field(default_factory=list, max_length=20)
    source_type: DataSourceType = DataSourceType.algorithmic_estimate
    confidence_score: float = Field(default=0.7, ge=0.0, le=1.0)
    booking_mode: BookingMode = BookingMode.deep_link
    fair_fare_status: FairFareStatus = FairFareStatus.unknown
    breakdown: PriceBreakdown | None = None
    deep_link: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    logo_url: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_price_range(self) -> TaxiOffer:
        if self.price_max is not None and self.price_max < self.price_min:
            raise ValueError("price_max must be greater than or equal to price_min")
        if (
            self.display_price_min is not None
            and self.display_price_max is not None
            and self.display_price_max < self.display_price_min
        ):
            raise ValueError("display_price_max must be greater than or equal to display_price_min")
        return self


class FairFareShield(BaseModel):
    regulated_max_fare: Decimal | None = Field(
        default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT
    )
    currency: str = Field(..., pattern=ISO_CURRENCY_RE)
    tariff_label: str = Field(..., max_length=120)
    airport_flat_rate: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    advisory: str = Field(..., max_length=400)


class TransitBenchmark(BaseModel):
    """Public transit / airport express benchmark shown alongside ride-hailing quotes."""

    line_name: str = Field(..., min_length=2, max_length=120)
    mode: str = Field(..., pattern=r"^(rail|metro|bus|tram|ferry)$")
    price: Decimal = Field(..., ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    currency: str = Field(..., pattern=ISO_CURRENCY_RE)
    display_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    display_currency: str | None = Field(default=None, pattern=ISO_CURRENCY_RE)
    duration_min: int = Field(..., ge=1, le=360)
    frequency_min: int | None = Field(default=None, ge=1, le=180)
    airport_code: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    savings_vs_cheapest_ride: Decimal | None = None
    notes: str = Field(default="", max_length=280)


class ProviderHealthStatus(BaseModel):
    provider_id: str = Field(..., min_length=1, max_length=64)
    status: str = Field(..., pattern=r"^(ok|timeout|error|disabled|offline)$")
    offer_count: int = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)


class OffersResponse(BaseModel):
    route: Route
    offers: list[TaxiOffer]
    transit_benchmarks: list[TransitBenchmark] = Field(default_factory=list)
    fair_fare_shield: FairFareShield | None = None
    fx_rate_used: Decimal | None = None
    display_currency: str | None = Field(default=None, pattern=ISO_CURRENCY_RE)
    provider_statuses: list[ProviderHealthStatus] = Field(default_factory=list)
    generated_at: datetime


class UserPreferences(BaseModel):
    preferred_providers: list[str] = Field(default_factory=list, max_length=30)
    filters: list[OfferFeature] = Field(default_factory=list, max_length=20)
    sort_by: SortBy = SortBy.price
    display_currency: str = Field(default="EUR", pattern=ISO_CURRENCY_RE)
    distance_unit: DistanceUnit = DistanceUnit.km
    home_address: str | None = Field(default=None, max_length=MAX_ADDRESS_LENGTH)
    work_address: str | None = Field(default=None, max_length=MAX_ADDRESS_LENGTH)

    @field_validator("home_address", "work_address")
    @classmethod
    def validate_saved_address(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        return sanitize_global_address(v)


class GeocodeSuggestion(BaseModel):
    label: str = Field(..., min_length=1, max_length=MAX_ADDRESS_LENGTH)
    coords: Coordinates
    country_code: str | None = Field(default=None, pattern=ISO_COUNTRY_RE)
    city: str | None = Field(default=None, max_length=120)


class CalibrationSubmission(BaseModel):
    """Privacy-preserving anonymous fare observation (no user ID or exact address)."""

    city_slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")
    provider_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-z0-9_\-]+$")
    origin_geohash: str = Field(..., pattern=GEOHASH_RE)
    destination_geohash: str = Field(..., pattern=GEOHASH_RE)
    distance_km: float = Field(..., gt=0.0, le=500.0)
    duration_min: float = Field(..., gt=0.0, le=600.0)
    paid_amount: Decimal = Field(..., gt=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    currency: str = Field(..., pattern=ISO_CURRENCY_RE)
    observed_hour_utc: int = Field(..., ge=0, le=23)


class WatchSummaryResponse(BaseModel):
    cheapest_provider: str | None = None
    product_name: str | None = None
    price_min: Decimal | None = None
    price_max: Decimal | None = None
    currency: str = Field(default="PLN", pattern=ISO_CURRENCY_RE)
    eta_min: int | None = None
    source_type: DataSourceType = DataSourceType.unavailable
    fair_fare_advisory: str | None = None
    deep_link: str | None = None
