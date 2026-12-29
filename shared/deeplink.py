"""Strict allowlist validation and static template builder for provider deep links."""

from __future__ import annotations

import logging
from urllib.parse import quote, urlparse

from shared.constants import MAX_URL_LENGTH
from shared.models import Coordinates

logger = logging.getLogger(__name__)

ALLOWED_SCHEMES: frozenset[str] = frozenset(
    {
        "uber",
        "lyft",
        "bolt",
        "freenow",
        "grab",
        "careem",
        "cabify",
        "https",
    }
)

ALLOWED_HTTPS_HOSTS: frozenset[str] = frozenset(
    {
        # Global / Multi-region
        "m.uber.com",
        "ride.lyft.com",
        "bolt.eu",
        "m.bolt.eu",
        "free-now.com",
        "www.free-now.com",
        "www.mozio.com",
        "mozio.com",
        "talixo.com",
        "www.talixo.com",
        "cabify.com",
        "www.grab.com",
        "app.careem.com",
        "www.didiglobal.com",
        "indrive.com",
        "www.olacabs.com",
        "www.gojek.com",
        "yango.com",
        "yassir.com",
        "go.mo-t.com",
        "www.kakaomobility.com",
        # Poland pilot
        "itaxi.pl",
        "www.itaxi.pl",
        "taxipolska.pl",
        "www.taxipolska.pl",
        "ecocar.pl",
        "www.ecocar.pl",
        "optitaxi.pl",
        "www.optitaxi.pl",
        "mojataxi.pl",
        "cab4you.pl",
        "zamiasttaksometru.pl",
        "vooom.pl",
        # Wave 1-2 Global regional operators
        "www.addisonlee.com",
        "www.g7.fr",
        "www.taxi.eu",
        "www.mytaxi.com",
        "www.taxiberlin.de",
        "www.ittaxi.it",
        "www.gocurb.com",
        "www.bitaksi.com",
    }
)

# Static base web/universal links for providers without public coordinate query schemas
STATIC_PROVIDER_LINKS: dict[str, str] = {
    "bolt": "https://m.bolt.eu/",
    "freenow": "https://www.free-now.com/",
    "itaxi": "https://itaxi.pl/",
    "taxi_polska": "https://taxipolska.pl/",
    "ecocar": "https://ecocar.pl/",
    "optitaxi": "https://optitaxi.pl/",
    "mojataxi": "https://mojataxi.pl/",
    "cab4you": "https://cab4you.pl/",
    "zamiast_taksometru": "https://zamiasttaksometru.pl/",
    "vooom": "https://vooom.pl/",
    "mozio": "https://www.mozio.com/",
    "talixo": "https://talixo.com/",
    "grab": "https://www.grab.com/",
    "careem": "https://app.careem.com/",
    "cabify": "https://cabify.com/",
    "addison_lee": "https://www.addisonlee.com/",
    "taxi_eu": "https://www.taxi.eu/",
    "g7": "https://www.g7.fr/",
    "ittaxi": "https://www.ittaxi.it/",
    "curb": "https://www.gocurb.com/",
    "yango": "https://yango.com/",
    "go_japan": "https://go.mo-t.com/",
    "bitaksi": "https://www.bitaksi.com/",
    "didi": "https://www.didiglobal.com/",
    "indrive": "https://indrive.com/",
    "ola": "https://www.olacabs.com/",
    "gojek": "https://www.gojek.com/",
    "kakao": "https://www.kakaomobility.com/",
    "yassir": "https://yassir.com/",
}


def validate_deep_link(url: str | None) -> str | None:
    """Validate a deep-link URL against scheme, host, length, and safety rules."""
    if not url or len(url) > MAX_URL_LENGTH:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        logger.warning("Rejected deep link containing control characters")
        return None

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        logger.warning("Rejected deep link with disallowed scheme: %s", scheme)
        return None

    # Disallow userinfo (e.g., https://trusted.com@evil.com)
    if parsed.username is not None or parsed.password is not None:
        logger.warning("Rejected deep link containing embedded credentials")
        return None

    if scheme == "https":
        host = (parsed.hostname or "").lower()
        if host not in ALLOWED_HTTPS_HOSTS:
            logger.warning("Rejected deep link to non-allowlisted host: %s", host)
            return None
        if parsed.port is not None and parsed.port != 443:
            logger.warning("Rejected deep link with non-standard HTTPS port")
            return None

    return url


def build_provider_deep_link(
    provider_id: str,
    origin_coords: Coordinates,
    destination_coords: Coordinates,
    origin_label: str = "",
    destination_label: str = "",
) -> str | None:
    """Construct a safe deep link from static templates with URL-encoded route parameters."""
    safe_origin = quote(origin_label[:120], safe="")
    safe_dest = quote(destination_label[:120], safe="")

    if provider_id == "uber":
        url = (
            "https://m.uber.com/looking?"
            f"action=setPickup"
            f"&pickup[latitude]={origin_coords.lat:.6f}"
            f"&pickup[longitude]={origin_coords.lon:.6f}"
            f"&pickup[formatted_address]={safe_origin}"
            f"&dropoff[latitude]={destination_coords.lat:.6f}"
            f"&dropoff[longitude]={destination_coords.lon:.6f}"
            f"&dropoff[formatted_address]={safe_dest}"
        )
        return validate_deep_link(url)

    if provider_id == "lyft":
        url = (
            "https://ride.lyft.com/u?"
            f"pickup[latitude]={origin_coords.lat:.6f}"
            f"&pickup[longitude]={origin_coords.lon:.6f}"
            f"&destination[latitude]={destination_coords.lat:.6f}"
            f"&destination[longitude]={destination_coords.lon:.6f}"
        )
        return validate_deep_link(url)

    static_url = STATIC_PROVIDER_LINKS.get(provider_id)
    if static_url is None:
        return None
    return validate_deep_link(static_url)
