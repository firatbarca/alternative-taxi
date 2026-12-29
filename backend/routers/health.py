"""Health and operational readiness endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from backend.dependencies import ContainerDep
from shared.constants import APP_NAME, APP_VERSION

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(container: ContainerDep) -> dict[str, object]:
    rs = container.admin_state.runtime_settings
    return {
        "status": "ok",
        "service": APP_NAME,
        "version": APP_VERSION,
        "mode": container.settings.app_mode.value,
        "offline_mode": rs.offline_mode,
        "markets_loaded": len(container.registry.list_markets()),
        "maintenance_banner": rs.maintenance_banner,
        "default_display_currency": rs.default_display_currency,
    }
