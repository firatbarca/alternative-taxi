"""Global address autocomplete and route calculation endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.dependencies import ContainerDep, enforce_rate_limit
from shared.models import GeocodeSuggestion, Route, RouteRequest, sanitize_global_address

router = APIRouter(prefix="/v1", tags=["routing"], dependencies=[Depends(enforce_rate_limit)])


@router.get("/geocode", response_model=list[GeocodeSuggestion])
async def geocode_autocomplete(
    q: Annotated[str, Query(min_length=2, max_length=200)],
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
) -> list[GeocodeSuggestion]:
    try:
        sanitized = sanitize_global_address(q)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return await container.geospatial.autocomplete(sanitized, limit=limit)


@router.post("/route", response_model=Route)
async def calculate_route(
    payload: RouteRequest,
    container: ContainerDep,
) -> Route:
    try:
        return await container.geospatial.calculate_route(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
