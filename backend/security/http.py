"""SSRF-hardened async HTTP client enforcing host allowlists, public-IP checks, and TLS."""

from __future__ import annotations

import ipaddress
import logging
import socket
from typing import Any
from urllib.parse import urlparse

import httpx

from shared.constants import APP_NAME, APP_VERSION

logger = logging.getLogger(__name__)


class SecurityError(Exception):
    """Raised when an outbound request violates SSRF, TLS, or host allowlist policy."""


ALLOWED_HOSTS: dict[str, frozenset[str]] = {
    "photon": frozenset({"photon.komoot.io"}),
    "nominatim": frozenset({"nominatim.openstreetmap.org"}),
    "osrm": frozenset({"router.project-osrm.org"}),
    "frankfurter": frozenset({"api.frankfurter.dev"}),
    "mozio": frozenset({"api.mozio.com", "api-testing.mozio.com"}),
    "talixo": frozenset({"api.talixo.com", "api.staging.talixo.com"}),
}

DEFAULT_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)


def _is_forbidden_ip(ip_str: str) -> bool:
    """Return True if an IP address is private, loopback, link-local, multicast, or reserved."""
    ip_obj = ipaddress.ip_address(ip_str)
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_outbound_url(
    provider_name: str,
    url: str,
    *,
    resolve_dns: bool = True,
) -> str:
    """Validate URL scheme, allowlisted hostname, and resolved IP addresses against SSRF."""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise SecurityError(f"Blocked non-HTTPS request for provider {provider_name}")
    if parsed.username is not None or parsed.password is not None:
        raise SecurityError(f"Blocked URL with embedded credentials for provider {provider_name}")

    host = (parsed.hostname or "").lower()
    allowed = ALLOWED_HOSTS.get(provider_name)
    if not allowed or host not in allowed:
        raise SecurityError(f"Blocked request to unexpected host '{host}' for {provider_name}")

    if resolve_dns:
        try:
            addr_info = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise SecurityError(f"DNS resolution failed for provider {provider_name}") from exc
        for entry in addr_info:
            resolved_ip = str(entry[4][0])
            if _is_forbidden_ip(resolved_ip):
                raise SecurityError(
                    f"Blocked SSRF attempt: {provider_name} resolved to forbidden IP"
                )

    return url


def build_user_agent(contact_email: str) -> str:
    return f"{APP_NAME}/{APP_VERSION} (contact: {contact_email})"


def create_secure_async_client(contact_email: str) -> httpx.AsyncClient:
    """Build an httpx.AsyncClient with strict TLS verification and disabled auto-redirects."""
    return httpx.AsyncClient(
        verify=True,
        follow_redirects=False,
        timeout=DEFAULT_TIMEOUT,
        headers={"User-Agent": build_user_agent(contact_email)},
    )


async def safe_get(
    client: httpx.AsyncClient,
    provider_name: str,
    url: str,
    *,
    offline_mode: bool = False,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    resolve_dns: bool = True,
) -> dict[str, Any] | list[Any] | None:
    """Perform an allowlisted, SSRF-protected HTTPS GET request. Returns None on network errors."""
    if offline_mode:
        logger.info("Skipped outbound GET for %s because OFFLINE_MODE is enabled", provider_name)
        return None

    validated_url = validate_outbound_url(provider_name, url, resolve_dns=resolve_dns)
    try:
        response = await client.get(
            validated_url,
            params=params,
            headers=headers,
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
        data: Any = response.json()
        if isinstance(data, (dict, list)):
            return data
        logger.warning("Provider %s returned unexpected JSON root type", provider_name)
        return None
    except httpx.TimeoutException:
        logger.warning("Provider %s request timed out", provider_name)
        return None
    except httpx.HTTPStatusError as exc:
        logger.warning("Provider %s returned HTTP %s", provider_name, exc.response.status_code)
        return None
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("Provider %s request failed: %s", provider_name, type(exc).__name__)
        return None


async def safe_post(
    client: httpx.AsyncClient,
    provider_name: str,
    url: str,
    *,
    offline_mode: bool = False,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    resolve_dns: bool = True,
) -> dict[str, Any] | None:
    """Perform an allowlisted, SSRF-protected HTTPS POST request. Returns None on network errors."""
    if offline_mode:
        logger.info("Skipped outbound POST for %s because OFFLINE_MODE is enabled", provider_name)
        return None

    validated_url = validate_outbound_url(provider_name, url, resolve_dns=resolve_dns)
    try:
        response = await client.post(
            validated_url,
            json=json_body,
            headers=headers,
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
        data: Any = response.json()
        if isinstance(data, dict):
            return data
        logger.warning("Provider %s returned unexpected JSON payload", provider_name)
        return None
    except httpx.TimeoutException:
        logger.warning("Provider %s POST timed out", provider_name)
        return None
    except httpx.HTTPStatusError as exc:
        logger.warning("Provider %s POST returned HTTP %s", provider_name, exc.response.status_code)
        return None
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("Provider %s POST failed: %s", provider_name, type(exc).__name__)
        return None
