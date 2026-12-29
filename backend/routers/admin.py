"""Authenticated Administrator Control Plane API (/v1/admin/*)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import desc, func, select

from backend.db.models import AdminAuditLogRow, FareCalibrationRow
from backend.dependencies import ContainerDep, enforce_rate_limit, verify_admin_token
from backend.markets.open_data_catalog import (
    CATALOG_BY_SLUG,
    OPEN_DATA_CATALOG,
    parse_external_open_data_record,
    seed_to_market_pack,
)
from backend.markets.schema import MarketPack, ProviderProductCard
from backend.services.admin_state import RuntimePlatformSettings

router = APIRouter(
    prefix="/v1/admin",
    tags=["admin"],
    dependencies=[Depends(enforce_rate_limit), Depends(verify_admin_token)],
)


class BlockToggleRequest(BaseModel):
    is_blocked: bool
    reason: str = Field(default="", max_length=240)


@router.get("/overview")
async def admin_overview(container: ContainerDep) -> dict[str, object]:
    all_markets = container.registry.list_markets(include_blocked=True)
    active_markets = container.registry.list_markets(include_blocked=False)
    blocked_markets = len(all_markets) - len(active_markets)

    provider_ids: set[str] = set()
    for pack in all_markets:
        for card in pack.providers:
            provider_ids.add(card.provider_id)

    with container.db.session() as session:
        cal_count = int(session.execute(select(func.count(FareCalibrationRow.id))).scalar() or 0)
        audit_rows = (
            session.execute(select(AdminAuditLogRow).order_by(desc(AdminAuditLogRow.id)).limit(15))
            .scalars()
            .all()
        )

    return {
        "total_markets": len(all_markets),
        "active_markets": len(active_markets),
        "blocked_markets": blocked_markets,
        "total_providers": len(provider_ids),
        "blocked_providers": len(container.admin_state.blocked_providers),
        "calibrations_count": cal_count,
        "runtime_settings": container.admin_state.runtime_settings.model_dump(mode="json"),
        "recent_audit": [
            {
                "id": row.id,
                "action": row.action,
                "target": row.target,
                "details": row.details,
                "created_at": row.created_at.isoformat(),
            }
            for row in audit_rows
        ],
    }


@router.get("/markets")
async def admin_list_markets(container: ContainerDep) -> list[dict[str, object]]:
    """Return every city market (active + blocked + custom) with full pack metadata."""
    result: list[dict[str, object]] = []
    for pack in container.registry.list_markets(include_blocked=True):
        result.append(
            {
                "city_slug": pack.city_slug,
                "city_name": pack.city_name,
                "country_code": pack.country_code,
                "currency": pack.currency,
                "timezone": pack.timezone,
                "is_blocked": container.registry.is_blocked(pack.city_slug),
                "is_custom": container.registry.is_custom(pack.city_slug),
                "has_base_pack": container.registry.has_base_pack(pack.city_slug),
                "provider_count": len(pack.providers),
                "airport_codes": [a.code for a in pack.airports],
                "pack": pack.model_dump(mode="json"),
            }
        )
    return result


@router.post("/markets", status_code=status.HTTP_201_CREATED)
async def admin_create_market(
    payload: MarketPack,
    container: ContainerDep,
) -> dict[str, object]:
    """Create a brand-new global city Market Pack live without restarting."""
    if container.registry.get_by_slug(payload.city_slug, include_blocked=True) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Market '{payload.city_slug}' already exists. Use PUT to edit it.",
        )
    container.admin_state.save_market(payload, is_custom=True)
    return {"status": "created", "city_slug": payload.city_slug}


@router.put("/markets/{city_slug}")
async def admin_update_market(
    city_slug: Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")],
    payload: MarketPack,
    container: ContainerDep,
) -> dict[str, object]:
    """Edit tariffs, airports, providers, or metadata for an existing city Market Pack."""
    if payload.city_slug != city_slug:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Path city_slug must match payload.city_slug.",
        )
    container.admin_state.save_market(payload, is_custom=container.registry.is_custom(city_slug))
    return {"status": "updated", "city_slug": city_slug}


@router.patch("/markets/{city_slug}/block")
async def admin_block_market(
    city_slug: Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")],
    payload: BlockToggleRequest,
    container: ContainerDep,
) -> dict[str, object]:
    """Block or unblock a city market immediately in the live consumer app."""
    if container.registry.get_by_slug(city_slug, include_blocked=True) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Market not found.")
    container.admin_state.set_market_blocked(city_slug, payload.is_blocked)
    return {"city_slug": city_slug, "is_blocked": payload.is_blocked}


@router.delete("/markets/{city_slug}")
async def admin_delete_or_reset_market(
    city_slug: Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")],
    container: ContainerDep,
) -> dict[str, str]:
    """Delete a custom city or reset a YAML-backed city back to its baseline pack."""
    if container.registry.get_by_slug(city_slug, include_blocked=True) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Market not found.")
    outcome = container.admin_state.delete_or_reset_market(city_slug)
    return {"status": outcome, "city_slug": city_slug}


@router.get("/providers")
async def admin_list_providers(container: ContainerDep) -> list[dict[str, object]]:
    """List every provider across all cities with global block status and coverage."""
    coverage: dict[str, dict[str, object]] = {}
    for pack in container.registry.list_markets(include_blocked=True):
        for card in pack.providers:
            entry = coverage.setdefault(
                card.provider_id,
                {
                    "provider_id": card.provider_id,
                    "provider_name": card.provider_name,
                    "cities": [],
                    "product_count": 0,
                    "is_blocked": card.provider_id in container.admin_state.blocked_providers,
                    "block_reason": container.admin_state.provider_block_reasons.get(
                        card.provider_id, ""
                    ),
                },
            )
            cities_list = entry["cities"]
            if isinstance(cities_list, list) and pack.city_slug not in cities_list:
                cities_list.append(pack.city_slug)
            count = entry["product_count"]
            if isinstance(count, int):
                entry["product_count"] = count + 1
    return sorted(coverage.values(), key=lambda x: str(x["provider_id"]))


@router.patch("/providers/{provider_id}/block")
async def admin_block_provider(
    provider_id: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-z0-9_\-]+$")],
    payload: BlockToggleRequest,
    container: ContainerDep,
) -> dict[str, object]:
    """Globally block or unblock a provider across all cities."""
    container.admin_state.set_provider_blocked(
        provider_id, payload.is_blocked, reason=payload.reason
    )
    return {
        "provider_id": provider_id,
        "is_blocked": payload.is_blocked,
        "reason": payload.reason,
    }


@router.post("/markets/{city_slug}/providers", status_code=status.HTTP_201_CREATED)
async def admin_add_city_provider(
    city_slug: Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")],
    card: ProviderProductCard,
    container: ContainerDep,
) -> dict[str, object]:
    """Add a new provider product card into a specific city Market Pack."""
    pack = container.registry.get_by_slug(city_slug, include_blocked=True)
    if pack is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Market not found.")
    updated = pack.model_copy(update={"providers": [*pack.providers, card]})
    container.admin_state.save_market(updated, is_custom=container.registry.is_custom(city_slug))
    return {"status": "added", "city_slug": city_slug, "product_name": card.product_name}


@router.delete("/markets/{city_slug}/providers/{provider_id}")
async def admin_remove_city_provider(
    city_slug: Annotated[str, Path(min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")],
    provider_id: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-z0-9_\-]+$")],
    container: ContainerDep,
) -> dict[str, object]:
    """Remove all product cards belonging to provider_id from a city (min 1 provider must stay)."""
    pack = container.registry.get_by_slug(city_slug, include_blocked=True)
    if pack is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Market not found.")
    remaining = [p for p in pack.providers if p.provider_id != provider_id]
    if len(remaining) == len(pack.providers):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found in city."
        )
    if not remaining:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A city must retain at least one provider. Block the city instead.",
        )
    updated = pack.model_copy(update={"providers": remaining})
    container.admin_state.save_market(updated, is_custom=container.registry.is_custom(city_slug))
    return {"status": "removed", "city_slug": city_slug, "provider_id": provider_id}


@router.get("/settings", response_model=RuntimePlatformSettings)
async def admin_get_settings(container: ContainerDep) -> RuntimePlatformSettings:
    return container.admin_state.runtime_settings


@router.put("/settings", response_model=RuntimePlatformSettings)
async def admin_update_settings(
    payload: RuntimePlatformSettings,
    container: ContainerDep,
) -> RuntimePlatformSettings:
    saved = container.admin_state.update_runtime_settings(payload)
    # Apply live to active services immediately
    container.geospatial._offline_mode = saved.offline_mode
    container.fx._offline_mode = saved.offline_mode
    container.rate_limiter.set_limit(saved.rate_limit_per_minute)
    return saved


@router.get("/calibrations")
async def admin_list_calibrations(container: ContainerDep) -> list[dict[str, object]]:
    with container.db.session() as session:
        rows = (
            session.execute(
                select(FareCalibrationRow).order_by(desc(FareCalibrationRow.id)).limit(100)
            )
            .scalars()
            .all()
        )
    return [
        {
            "id": r.id,
            "city_slug": r.city_slug,
            "provider_id": r.provider_id,
            "origin_geohash": r.origin_geohash,
            "destination_geohash": r.destination_geohash,
            "distance_km": r.distance_km,
            "duration_min": r.duration_min,
            "paid_amount": r.paid_amount,
            "currency": r.currency,
            "observed_hour_utc": r.observed_hour_utc,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.delete("/calibrations/{cal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_calibration(cal_id: int, container: ContainerDep) -> None:
    with container.db.session() as session:
        row = session.get(FareCalibrationRow, cal_id)
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Calibration not found."
            )
        session.delete(row)
        session.commit()
    container.admin_state.record_audit("delete_calibration", str(cal_id), "")


class CatalogImportRequest(BaseModel):
    city_slugs: list[str] = Field(default_factory=list, max_length=50)
    region: str | None = Field(default=None, max_length=40)


class JsonImportRequest(BaseModel):
    records: list[dict[str, Any]] = Field(..., min_length=1, max_length=50)


@router.get("/open-data/catalog")
async def admin_open_data_catalog(container: ContainerDep) -> list[dict[str, object]]:
    """Browse the 30-city Global Open-Data Catalog ready for 1-click import."""
    return [
        {
            "region": seed.region,
            "country_code": seed.country_code,
            "city_slug": seed.city_slug,
            "city_name": seed.city_name,
            "currency": seed.currency,
            "airport_code": seed.airport_code,
            "airport_flat_rate": seed.airport_flat_rate,
            "transit_line": seed.transit_line,
            "transit_price": seed.transit_price,
            "providers": [p[1] for p in seed.ride_apps],
            "installed": (
                container.registry.get_by_slug(seed.city_slug, include_blocked=True) is not None
            ),
        }
        for seed in OPEN_DATA_CATALOG
    ]


@router.post("/open-data/import", status_code=status.HTTP_201_CREATED)
async def admin_import_from_catalog(
    payload: CatalogImportRequest,
    container: ContainerDep,
) -> dict[str, object]:
    """Bulk-import cities from the Global Open-Data Catalog by slug list or region."""
    selected = []
    if payload.region:
        selected = [s for s in OPEN_DATA_CATALOG if s.region.lower() == payload.region.lower()]
    elif payload.city_slugs:
        for slug in payload.city_slugs:
            seed = CATALOG_BY_SLUG.get(slug.lower())
            if seed is not None:
                selected.append(seed)

    if not selected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No matching catalog cities specified.",
        )

    imported: list[str] = []
    for seed in selected:
        pack = seed_to_market_pack(seed)
        container.admin_state.save_market(pack, is_custom=True)
        imported.append(pack.city_slug)

    return {"imported_count": len(imported), "imported_slugs": imported}


@router.post("/open-data/import-json", status_code=status.HTTP_201_CREATED)
async def admin_import_custom_json(
    payload: JsonImportRequest,
    container: ContainerDep,
) -> dict[str, object]:
    """Validate and import pasted/uploaded open-data JSON records (zero outbound fetch/SSRF)."""
    imported: list[str] = []
    errors: list[str] = []
    for idx, rec in enumerate(payload.records):
        try:
            pack = parse_external_open_data_record(rec)
            container.admin_state.save_market(pack, is_custom=True)
            imported.append(pack.city_slug)
        except (ValidationError, ValueError, TypeError) as exc:
            errors.append(f"Record #{idx + 1}: {exc}")

    if not imported and errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(errors[:3]),
        )
    return {"imported_count": len(imported), "imported_slugs": imported, "errors": errors}
