"""Global geocoding and routing service (OSM Photon + OSRM default, offline-capable fallback)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.markets.loader import MarketRegistry, haversine_km
from backend.markets.tariff_engine import enrich_route_with_market
from backend.security.http import SecurityError, safe_get
from shared.models import Coordinates, GeocodeSuggestion, Route, RouteRequest

logger = logging.getLogger(__name__)

# Offline landmark directory covering Poland pilot & Wave 1 hubs for instant zero-network testing
OFFLINE_LANDMARKS: list[GeocodeSuggestion] = [
    GeocodeSuggestion(
        label="Warsaw Central Station (Warszawa Centralna), Poland",
        coords=Coordinates(lat=52.2288, lon=21.0033),
        country_code="PL",
        city="Warsaw",
    ),
    GeocodeSuggestion(
        label="Warsaw Chopin Airport (WAW), Żwirki i Wigury 1, Warsaw",
        coords=Coordinates(lat=52.1657, lon=20.9671),
        country_code="PL",
        city="Warsaw",
    ),
    GeocodeSuggestion(
        label="Warsaw Modlin Airport (WMI), Nowy Dwór Mazowiecki",
        coords=Coordinates(lat=52.4511, lon=20.6518),
        country_code="PL",
        city="Warsaw",
    ),
    GeocodeSuggestion(
        label="Kraków Main Square (Rynek Główny), Kraków, Poland",
        coords=Coordinates(lat=50.0619, lon=19.9368),
        country_code="PL",
        city="Kraków",
    ),
    GeocodeSuggestion(
        label="Kraków Airport (KRK), Balice, Poland",
        coords=Coordinates(lat=50.0777, lon=19.7848),
        country_code="PL",
        city="Kraków",
    ),
    GeocodeSuggestion(
        label="Wrocław Market Square (Rynek), Wrocław, Poland",
        coords=Coordinates(lat=51.1097, lon=17.0319),
        country_code="PL",
        city="Wrocław",
    ),
    GeocodeSuggestion(
        label="Gdańsk Main Town (Długi Targ), Gdańsk, Poland",
        coords=Coordinates(lat=54.3485, lon=18.6532),
        country_code="PL",
        city="Gdańsk",
    ),
    GeocodeSuggestion(
        label="Poznań Główny, Poznań, Poland",
        coords=Coordinates(lat=52.4021, lon=16.9120),
        country_code="PL",
        city="Poznań",
    ),
    GeocodeSuggestion(
        label="London Heathrow Airport (LHR), London, UK",
        coords=Coordinates(lat=51.4700, lon=-0.4543),
        country_code="GB",
        city="London",
    ),
    GeocodeSuggestion(
        label="Trafalgar Square, London, UK",
        coords=Coordinates(lat=51.5080, lon=-0.1281),
        country_code="GB",
        city="London",
    ),
    GeocodeSuggestion(
        label="Berlin Brandenburg Airport (BER), Berlin, Germany",
        coords=Coordinates(lat=52.3667, lon=13.5033),
        country_code="DE",
        city="Berlin",
    ),
    GeocodeSuggestion(
        label="Alexanderplatz, Berlin, Germany",
        coords=Coordinates(lat=52.5219, lon=13.4132),
        country_code="DE",
        city="Berlin",
    ),
    GeocodeSuggestion(
        label="Paris Charles de Gaulle Airport (CDG), France",
        coords=Coordinates(lat=49.0097, lon=2.5479),
        country_code="FR",
        city="Paris",
    ),
    GeocodeSuggestion(
        label="Eiffel Tower / Champ de Mars, Paris, France",
        coords=Coordinates(lat=48.8584, lon=2.2945),
        country_code="FR",
        city="Paris",
    ),
    GeocodeSuggestion(
        label="Rome Fiumicino Airport (FCO), Italy",
        coords=Coordinates(lat=41.8003, lon=12.2389),
        country_code="IT",
        city="Rome",
    ),
    GeocodeSuggestion(
        label="Roma Termini Station, Rome, Italy",
        coords=Coordinates(lat=41.9009, lon=12.5020),
        country_code="IT",
        city="Rome",
    ),
    GeocodeSuggestion(
        label="JFK International Airport, New York, USA",
        coords=Coordinates(lat=40.6413, lon=-73.7781),
        country_code="US",
        city="New York City",
    ),
    GeocodeSuggestion(
        label="Times Square, Manhattan, New York, USA",
        coords=Coordinates(lat=40.7580, lon=-73.9855),
        country_code="US",
        city="New York City",
    ),
    GeocodeSuggestion(
        label="Dubai International Airport (DXB), UAE",
        coords=Coordinates(lat=25.2532, lon=55.3657),
        country_code="AE",
        city="Dubai",
    ),
    GeocodeSuggestion(
        label="Burj Khalifa / Downtown Dubai, UAE",
        coords=Coordinates(lat=25.1972, lon=55.2744),
        country_code="AE",
        city="Dubai",
    ),
    GeocodeSuggestion(
        label="Tokyo Haneda Airport (HND), Japan",
        coords=Coordinates(lat=35.5494, lon=139.7798),
        country_code="JP",
        city="Tokyo",
    ),
    GeocodeSuggestion(
        label="Shibuya Crossing (渋谷駅), Tokyo, Japan",
        coords=Coordinates(lat=35.6595, lon=139.7004),
        country_code="JP",
        city="Tokyo",
    ),
    GeocodeSuggestion(
        label="Istanbul Airport (IST), Turkey",
        coords=Coordinates(lat=41.2753, lon=28.7519),
        country_code="TR",
        city="Istanbul",
    ),
    GeocodeSuggestion(
        label="Sultanahmet Square, Istanbul, Turkey",
        coords=Coordinates(lat=41.0054, lon=28.9768),
        country_code="TR",
        city="Istanbul",
    ),
]


class GeospatialService:
    """Resolves global addresses and routes with clean offline & Market Pack enrichment."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        registry: MarketRegistry,
        *,
        offline_mode: bool = False,
    ) -> None:
        self._client = client
        self._registry = registry
        self._offline_mode = offline_mode

    async def autocomplete(self, query: str, limit: int = 5) -> list[GeocodeSuggestion]:
        cleaned = query.strip()
        if len(cleaned) < 2:
            return []

        if not self._offline_mode:
            live = await self._query_photon(cleaned, limit=limit)
            if live:
                return live

        lower = cleaned.lower()
        return [item for item in OFFLINE_LANDMARKS if lower in item.label.lower()][:limit]

    async def _query_photon(self, query: str, limit: int) -> list[GeocodeSuggestion]:
        try:
            data = await safe_get(
                self._client,
                "photon",
                "https://photon.komoot.io/api",
                offline_mode=self._offline_mode,
                params={"q": query, "limit": limit},
            )
        except SecurityError as exc:
            logger.error("Blocked geocoding request: %s", exc)
            return []

        if not isinstance(data, dict) or not isinstance(data.get("features"), list):
            return []

        suggestions: list[GeocodeSuggestion] = []
        for feat in data["features"][:limit]:
            if not isinstance(feat, dict):
                continue
            geom = feat.get("geometry", {})
            props = feat.get("properties", {})
            coords_raw = geom.get("coordinates") if isinstance(geom, dict) else None
            if not isinstance(coords_raw, list) or len(coords_raw) < 2:
                continue
            parts = [
                str(props[k])
                for k in ("name", "street", "city", "country")
                if isinstance(props, dict) and props.get(k)
            ]
            label = ", ".join(parts) or query
            country_code_raw = props.get("countrycode") if isinstance(props, dict) else None
            country_code = (
                str(country_code_raw).upper()
                if isinstance(country_code_raw, str) and len(country_code_raw) == 2
                else None
            )
            suggestions.append(
                GeocodeSuggestion(
                    label=label[:500],
                    coords=Coordinates(lat=float(coords_raw[1]), lon=float(coords_raw[0])),
                    country_code=country_code,
                    city=str(props.get("city"))[:120]
                    if isinstance(props, dict) and props.get("city")
                    else None,
                )
            )
        return suggestions

    async def calculate_route(self, req: RouteRequest) -> Route:
        origin_coords = req.origin_coords or await self._resolve_single_coords(req.origin)
        dest_coords = req.destination_coords or await self._resolve_single_coords(req.destination)
        if origin_coords is None or dest_coords is None:
            raise ValueError(
                "Unable to geocode origin or destination; provide explicit coordinates"
            )

        distance_km, duration_min, polyline = await self._compute_road_metrics(
            origin_coords, dest_coords
        )
        base_route = Route(
            origin=req.origin,
            destination=req.destination,
            origin_coords=origin_coords,
            destination_coords=dest_coords,
            distance_km=round(distance_km, 2),
            duration_min=round(duration_min, 1),
            polyline=polyline,
            departure_time=req.departure_time,
            passengers=req.passengers,
        )
        enriched, _, _ = enrich_route_with_market(self._registry, base_route)
        return enriched

    async def _resolve_single_coords(self, address: str) -> Coordinates | None:
        matches = await self.autocomplete(address, limit=1)
        if matches:
            return matches[0].coords
        return None

    async def _compute_road_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
    ) -> tuple[float, float, str | None]:
        if not self._offline_mode:
            osrm_result = await self._query_osrm(origin, destination)
            if osrm_result is not None:
                return osrm_result

        # Offline / fallback estimate: 1.32x urban detour factor, ~30 km/h average speed
        straight_km = haversine_km(origin, destination)
        road_km = max(0.5, straight_km * 1.32)
        duration_min = max(3.0, (road_km / 30.0) * 60.0)
        return road_km, duration_min, None

    async def _query_osrm(
        self,
        origin: Coordinates,
        destination: Coordinates,
    ) -> tuple[float, float, str | None] | None:
        url = (
            "https://router.project-osrm.org/route/v1/driving/"
            f"{origin.lon:.6f},{origin.lat:.6f};{destination.lon:.6f},{destination.lat:.6f}"
        )
        try:
            payload: Any = await safe_get(
                self._client,
                "osrm",
                url,
                offline_mode=self._offline_mode,
                params={"overview": "simplified"},
            )
        except SecurityError as exc:
            logger.error("Blocked OSRM request: %s", exc)
            return None

        if not isinstance(payload, dict) or not isinstance(payload.get("routes"), list):
            return None
        if not payload["routes"]:
            return None
        best = payload["routes"][0]
        if not isinstance(best, dict):
            return None
        distance_m = float(best.get("distance", 0.0))
        duration_s = float(best.get("duration", 0.0))
        geometry = best.get("geometry")
        polyline = str(geometry) if isinstance(geometry, str) else None
        return distance_m / 1000.0, duration_s / 60.0, polyline
