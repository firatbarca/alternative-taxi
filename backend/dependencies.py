"""FastAPI application container and security dependencies (auth, rate limiting)."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Annotated

import httpx
from fastapi import Depends, Header, HTTPException, Request, status

from backend.config import AppMode, Settings
from backend.db.database import DatabaseManager
from backend.markets.loader import MarketRegistry
from backend.providers.base import SupplyProvider
from backend.providers.market_pack_provider import MarketPackProvider
from backend.providers.mozio import MozioProvider
from backend.security.encryption import EncryptionService
from backend.security.http import create_secure_async_client
from backend.security.rate_limit import SlidingWindowRateLimiter
from backend.services.admin_state import AdminStateService
from backend.services.aggregator import OfferAggregator
from backend.services.cache import TTLCacheService
from backend.services.fx import FXService
from backend.services.geospatial import GeospatialService


@dataclass
class AppContainer:
    settings: Settings
    db: DatabaseManager
    encryption: EncryptionService
    registry: MarketRegistry
    admin_state: AdminStateService
    http_client: httpx.AsyncClient
    cache: TTLCacheService
    fx: FXService
    geospatial: GeospatialService
    aggregator: OfferAggregator
    rate_limiter: SlidingWindowRateLimiter


def build_container(settings: Settings) -> AppContainer:
    db = DatabaseManager(settings.resolved_database_url)
    enc_key = (
        settings.encryption_key.get_secret_value().encode("utf-8")
        if settings.encryption_key is not None
        else None
    )
    encryption = EncryptionService(key=enc_key)
    registry = MarketRegistry.load_from_directory(settings.markets_dir)
    admin_state = AdminStateService(db, registry, settings)
    admin_state.load_from_db()

    effective_offline = admin_state.runtime_settings.offline_mode
    http_client = create_secure_async_client(settings.nominatim_contact_email)
    cache = TTLCacheService(db)
    fx = FXService(http_client, cache, offline_mode=effective_offline)
    geospatial = GeospatialService(http_client, registry, offline_mode=effective_offline)

    providers: list[SupplyProvider] = [
        MarketPackProvider(registry),
        MozioProvider(
            http_client,
            api_key=settings.mozio_api_key.get_secret_value() if settings.mozio_api_key else None,
            base_url=settings.mozio_base_url,
            offline_mode=effective_offline,
        ),
    ]
    aggregator = OfferAggregator(providers=providers, fx_service=fx)
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=admin_state.runtime_settings.rate_limit_per_minute
    )
    return AppContainer(
        settings=settings,
        db=db,
        encryption=encryption,
        registry=registry,
        admin_state=admin_state,
        http_client=http_client,
        cache=cache,
        fx=fx,
        geospatial=geospatial,
        aggregator=aggregator,
        rate_limiter=rate_limiter,
    )


def get_container(request: Request) -> AppContainer:
    container: AppContainer = request.app.state.container
    return container


ContainerDep = Annotated[AppContainer, Depends(get_container)]


def enforce_rate_limit(request: Request) -> None:
    container = get_container(request)
    client_host = request.client.host if request.client else "unknown"
    if not container.rate_limiter.allow(client_host):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry shortly.",
        )


def require_local_mode(request: Request) -> None:
    """Block single-profile personal data endpoints in cloud mode, which has no user accounts."""
    if get_container(request).settings.app_mode != AppMode.local:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Saved preferences are only available in local mode.",
        )


def verify_watch_token(
    request: Request,
    x_watch_token: str | None = Header(default=None, alias="X-Watch-Token"),
) -> None:
    """Validate paired Wear OS / watchOS companion token in constant time."""
    container = get_container(request)
    expected = container.settings.watch_pairing_token.get_secret_value()
    if not x_watch_token or not hmac.compare_digest(x_watch_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing watch pairing token.",
        )


def verify_admin_token(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> None:
    """Authenticate administrator control-plane requests in constant time; fails closed if unset."""
    container = get_container(request)
    configured = container.settings.admin_api_token
    if configured is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin control plane is disabled (ADMIN_API_TOKEN is not configured).",
        )
    expected = configured.get_secret_value()
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing administrator token.",
        )
