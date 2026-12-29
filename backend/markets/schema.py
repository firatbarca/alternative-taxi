"""Strict Pydantic v2 schemas for declarative YAML/JSON global Market Packs."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field

from shared.constants import (
    BookingMode,
    DataSourceType,
    DistanceUnit,
    OfferFeature,
    VehicleCategory,
)


class AirportZone(BaseModel):
    code: str = Field(..., pattern=r"^[A-Z]{3}$")
    name: str = Field(..., min_length=2, max_length=120)
    center_lat: float = Field(..., ge=-90.0, le=90.0)
    center_lon: float = Field(..., ge=-180.0, le=180.0)
    radius_km: float = Field(default=3.0, gt=0.1, le=20.0)
    pickup_surcharge: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    flat_rate_to_center: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    notes: str = Field(default="", max_length=300)


class TransitOptionRule(BaseModel):
    line_name: str = Field(..., min_length=2, max_length=120)
    mode: str = Field(default="rail", pattern=r"^(rail|metro|bus|tram|ferry)$")
    price: Decimal = Field(..., ge=Decimal("0.00"))
    typical_duration_min: int = Field(..., ge=1, le=360)
    frequency_min: int | None = Field(default=None, ge=1, le=180)
    airport_code: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    notes: str = Field(default="", max_length=280)


class RegulatedTariffRule(BaseModel):
    authority_name: str = Field(..., min_length=2, max_length=120)
    flag_drop: Decimal = Field(..., ge=Decimal("0.00"))
    included_distance_km: float = Field(default=0.0, ge=0.0, le=5.0)
    t1_per_km: Decimal = Field(..., gt=Decimal("0.00"))
    t2_per_km: Decimal = Field(..., gt=Decimal("0.00"))
    t3_per_km: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    t4_per_km: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    waiting_per_hour: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    night_start_hour: int = Field(default=22, ge=0, le=23)
    night_end_hour: int = Field(default=6, ge=0, le=23)
    sunday_uses_night_tariff: bool = True
    holiday_uses_night_tariff: bool = True
    unified_city_zone: bool = False
    source_citation: str = Field(..., min_length=3, max_length=240)
    # Set only when a person checked the figures against the cited source on that date.
    last_verified: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class ProviderProductCard(BaseModel):
    provider_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-z0-9_\-]+$")
    provider_name: str = Field(..., min_length=1, max_length=100)
    product_name: str = Field(..., min_length=1, max_length=100)
    vehicle_category: VehicleCategory = VehicleCategory.economy
    base_fare: Decimal = Field(..., ge=Decimal("0.00"))
    per_km: Decimal = Field(..., ge=Decimal("0.00"))
    per_min: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    min_fare: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    booking_fee: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    airport_surcharge: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    night_multiplier: Decimal = Field(
        default=Decimal("1.00"), ge=Decimal("1.00"), le=Decimal("3.00")
    )
    out_of_zone_multiplier: Decimal = Field(
        default=Decimal("1.00"), ge=Decimal("1.00"), le=Decimal("3.00")
    )
    peak_surge_low: Decimal = Field(default=Decimal("1.05"), ge=Decimal("0.80"), le=Decimal("5.00"))
    peak_surge_high: Decimal = Field(
        default=Decimal("1.55"), ge=Decimal("1.00"), le=Decimal("6.00")
    )
    offpeak_surge_low: Decimal = Field(
        default=Decimal("0.95"), ge=Decimal("0.70"), le=Decimal("2.00")
    )
    offpeak_surge_high: Decimal = Field(
        default=Decimal("1.15"), ge=Decimal("0.80"), le=Decimal("3.00")
    )
    typical_eta_min: int | None = Field(default=None, ge=1, le=90)
    features: list[OfferFeature] = Field(default_factory=list)
    booking_mode: BookingMode = BookingMode.deep_link
    source_type: DataSourceType = DataSourceType.algorithmic_estimate
    confidence_score: float = Field(default=0.72, ge=0.1, le=1.0)


class MarketPack(BaseModel):
    schema_version: str = Field(default="1.0", pattern=r"^\d+\.\d+$")
    country_code: str = Field(..., pattern=r"^[A-Z]{2}$")
    city_slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")
    city_name: str = Field(..., min_length=1, max_length=120)
    timezone: str = Field(..., min_length=2, max_length=64)
    currency: str = Field(..., pattern=r"^[A-Z]{3}$")
    distance_unit: DistanceUnit = DistanceUnit.km
    center_lat: float = Field(..., ge=-90.0, le=90.0)
    center_lon: float = Field(..., ge=-180.0, le=180.0)
    city_zone_radius_km: float = Field(default=12.0, gt=1.0, le=100.0)
    metro_radius_km: float = Field(default=45.0, gt=2.0, le=200.0)
    zone_polygon: list[tuple[float, float]] | None = None  # list of (lon, lat) vertices
    airports: list[AirportZone] = Field(default_factory=list)
    transit_options: list[TransitOptionRule] = Field(default_factory=list)
    regulated_taxi: RegulatedTariffRule | None = None
    providers: list[ProviderProductCard] = Field(default_factory=list, min_length=1)
    traveler_tips: list[str] = Field(default_factory=list, max_length=10)
