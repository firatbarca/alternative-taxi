"""Token-authenticated companion endpoints for Wear OS / watchOS."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.dependencies import (
    ContainerDep,
    enforce_rate_limit,
    verify_watch_token,
)
from shared.constants import DataSourceType, SortBy
from shared.models import Coordinates, RouteRequest, WatchSummaryResponse

router = APIRouter(
    prefix="/v1/watch",
    tags=["watch"],
    dependencies=[Depends(enforce_rate_limit), Depends(verify_watch_token)],
)


@router.get("/summary", response_model=WatchSummaryResponse)
async def watch_summary(
    origin_lat: Annotated[float, Query(ge=-90.0, le=90.0)],
    origin_lon: Annotated[float, Query(ge=-180.0, le=180.0)],
    dest_lat: Annotated[float, Query(ge=-90.0, le=90.0)],
    dest_lon: Annotated[float, Query(ge=-180.0, le=180.0)],
    container: ContainerDep,
) -> WatchSummaryResponse:
    """Return cheapest single offer summary for a watch glance without storing history on watch."""
    try:
        route = await container.geospatial.calculate_route(
            RouteRequest(
                origin="Watch Origin",
                destination="Watch Destination",
                origin_coords=Coordinates(lat=origin_lat, lon=origin_lon),
                destination_coords=Coordinates(lat=dest_lat, lon=dest_lon),
            )
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    result = await container.aggregator.get_offers(
        route,
        sort_by=SortBy.price,
        blocked_providers=container.admin_state.blocked_providers,
    )
    if not result.offers:
        return WatchSummaryResponse(
            currency=route.market.currency if route.market else "EUR",
            source_type=DataSourceType.unavailable,
        )

    best = result.offers[0]
    return WatchSummaryResponse(
        cheapest_provider=best.provider_name,
        product_name=best.product_name,
        price_min=best.price_min,
        price_max=best.price_max,
        currency=best.currency,
        eta_min=best.eta_min,
        source_type=best.source_type,
        fair_fare_advisory=result.fair_fare_shield.advisory if result.fair_fare_shield else None,
        deep_link=best.deep_link,
    )
