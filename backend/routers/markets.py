"""Global Market Pack discovery and offline download endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status

from backend.dependencies import ContainerDep, enforce_rate_limit
from backend.markets.schema import MarketPack

router = APIRouter(
    prefix="/v1/markets",
    tags=["markets"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.get("")
async def list_markets(container: ContainerDep) -> list[dict[str, object]]:
    """List all loaded global cities/markets with currency, airports, and provider counts."""
    return [
        {
            "country_code": pack.country_code,
            "city_slug": pack.city_slug,
            "city_name": pack.city_name,
            "currency": pack.currency,
            "distance_unit": pack.distance_unit.value,
            "timezone": pack.timezone,
            "airports": [a.code for a in pack.airports],
            "provider_count": len(pack.providers),
            "has_regulated_cap": pack.regulated_taxi is not None,
        }
        for pack in container.registry.list_markets()
    ]


@router.get("/{city_slug}", response_model=MarketPack)
async def get_market_pack(
    city_slug: Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")],
    container: ContainerDep,
) -> MarketPack:
    """Download a full validated Market Pack for offline client-side fare calculation."""
    pack = container.registry.get_by_slug(city_slug)
    if pack is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requested market pack was not found.",
        )
    return pack
