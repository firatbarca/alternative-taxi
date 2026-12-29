"""Serves the map PWA (/) and Admin Dashboard (/admin) with per-request CSP nonces."""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["web"])

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
INDEX_TEMPLATE_PATH = FRONTEND_DIR / "index.html"
ADMIN_TEMPLATE_PATH = FRONTEND_DIR / "admin.html"
NONCE_PLACEHOLDER = "{{CSP_NONCE}}"


def build_consumer_csp_header(nonce: str) -> str:
    """Strict nonce-based CSP for the consumer map PWA (permits self-hosted Leaflet + map tiles)."""
    return "; ".join(
        [
            "default-src 'self'",
            f"script-src 'nonce-{nonce}' 'strict-dynamic'",
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: https://tile.openstreetmap.org",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "frame-ancestors 'none'",
            "form-action 'self'",
        ]
    )


def build_admin_csp_header(nonce: str) -> str:
    """Maximum-strictness CSP with Trusted Types enforcement for the Administrator Dashboard."""
    return "; ".join(
        [
            "default-src 'self'",
            f"script-src 'nonce-{nonce}' 'strict-dynamic'",
            "style-src 'self'",
            "img-src 'self' data:",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "frame-ancestors 'none'",
            "form-action 'self'",
            "require-trusted-types-for 'script'",
        ]
    )


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def serve_index() -> HTMLResponse:
    """Render the consumer ride-comparison PWA with a fresh per-request CSP nonce."""
    nonce = secrets.token_urlsafe(16)
    template = INDEX_TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = template.replace(NONCE_PLACEHOLDER, nonce)
    return HTMLResponse(
        content=rendered,
        headers={"Content-Security-Policy": build_consumer_csp_header(nonce)},
    )


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def serve_admin() -> HTMLResponse:
    """Render the Administrator Dashboard with a fresh per-request CSP nonce & Trusted Types."""
    nonce = secrets.token_urlsafe(16)
    template = ADMIN_TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = template.replace(NONCE_PLACEHOLDER, nonce)
    return HTMLResponse(
        content=rendered,
        headers={"Content-Security-Policy": build_admin_csp_header(nonce)},
    )
