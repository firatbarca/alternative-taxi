"""Fare comparison and privacy-preserving crowdsourced calibration endpoints."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from backend.db.models import FareCalibrationRow
from backend.dependencies import ContainerDep, enforce_rate_limit
from shared.constants import MAX_PRICE_AMOUNT, OfferFeature, SortBy, VehicleCategory
from shared.models import CalibrationSubmission, OffersResponse, RouteRequest

router = APIRouter(prefix="/v1", tags=["offers"], dependencies=[Depends(enforce_rate_limit)])


class OffersSearchRequest(BaseModel):
    route: RouteRequest
    sort_by: SortBy = SortBy.price
    filters: list[OfferFeature] = Field(default_factory=list, max_length=20)
    vehicle_categories: list[VehicleCategory] = Field(default_factory=list, max_length=15)
    preferred_providers: list[str] = Field(default_factory=list, max_length=30)
    max_price: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=MAX_PRICE_AMOUNT)
    display_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


@router.post("/offers", response_model=OffersResponse)
async def compare_offers(
    payload: OffersSearchRequest,
    container: ContainerDep,
) -> OffersResponse:
    try:
        route = await container.geospatial.calculate_route(payload.route)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    target_currency = payload.display_currency or payload.route.display_currency
    return await container.aggregator.get_offers(
        route,
        sort_by=payload.sort_by,
        required_features=payload.filters,
        vehicle_categories=payload.vehicle_categories,
        preferred_providers=payload.preferred_providers,
        blocked_providers=container.admin_state.blocked_providers,
        max_price=payload.max_price,
        display_currency=target_currency,
    )


@router.post("/calibrations", status_code=status.HTTP_201_CREATED)
async def submit_calibration(
    payload: CalibrationSubmission,
    container: ContainerDep,
) -> dict[str, str]:
    """Store an anonymous, coarsened-geohash fare observation to improve estimate accuracy."""
    with container.db.session() as session:
        session.add(
            FareCalibrationRow(
                city_slug=payload.city_slug,
                provider_id=payload.provider_id,
                origin_geohash=payload.origin_geohash,
                destination_geohash=payload.destination_geohash,
                distance_km=payload.distance_km,
                duration_min=payload.duration_min,
                paid_amount=str(payload.paid_amount),
                currency=payload.currency,
                observed_hour_utc=payload.observed_hour_utc,
            )
        )
        session.commit()
    return {"status": "recorded"}
