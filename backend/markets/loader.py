"""Market Pack loader and spatial geofencing resolver (zero-code global city onboarding)."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path

import yaml
from shapely.geometry import Point, Polygon

from backend.markets.schema import AirportZone, MarketPack
from shared.models import Coordinates

logger = logging.getLogger(__name__)


def haversine_km(a: Coordinates, b: Coordinates) -> float:
    """Great-circle distance in kilometers between two WGS84 coordinates."""
    earth_radius_km = 6371.0088
    lat1 = math.radians(a.lat)
    lat2 = math.radians(b.lat)
    dlat = lat2 - lat1
    dlon = math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2.0) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2.0) ** 2
    return 2.0 * earth_radius_km * math.asin(min(1.0, math.sqrt(h)))


@dataclass(frozen=True)
class ZoneResolution:
    origin_in_city_zone: bool
    destination_in_city_zone: bool
    crosses_zone_boundary: bool
    airport: AirportZone | None


class MarketRegistry:
    """In-memory registry of validated declarative Market Packs with live admin override support."""

    def __init__(self, packs: list[MarketPack]) -> None:
        self._base_packs: dict[str, MarketPack] = {pack.city_slug: pack for pack in packs}
        self._by_slug: dict[str, MarketPack] = dict(self._base_packs)
        self._blocked_slugs: set[str] = set()
        self._custom_slugs: set[str] = set()
        self._polygons: dict[str, Polygon] = {}
        self._rebuild_polygons()

    def _rebuild_polygons(self) -> None:
        self._polygons.clear()
        for pack in self._by_slug.values():
            if pack.zone_polygon and len(pack.zone_polygon) >= 3:
                self._polygons[pack.city_slug] = Polygon(pack.zone_polygon)

    def upsert_market(self, pack: MarketPack, *, is_custom: bool = False) -> None:
        self._by_slug[pack.city_slug] = pack
        if is_custom or pack.city_slug not in self._base_packs:
            self._custom_slugs.add(pack.city_slug)
        self._rebuild_polygons()

    def set_blocked(self, city_slug: str, blocked: bool) -> None:
        if blocked:
            self._blocked_slugs.add(city_slug)
        else:
            self._blocked_slugs.discard(city_slug)

    def is_blocked(self, city_slug: str) -> bool:
        return city_slug in self._blocked_slugs

    def is_custom(self, city_slug: str) -> bool:
        return city_slug in self._custom_slugs

    def has_base_pack(self, city_slug: str) -> bool:
        return city_slug in self._base_packs

    def remove_or_reset_market(self, city_slug: str) -> str:
        """Delete custom city or restore YAML-backed city to its baseline pack."""
        self._blocked_slugs.discard(city_slug)
        if city_slug in self._base_packs:
            self._by_slug[city_slug] = self._base_packs[city_slug]
            self._custom_slugs.discard(city_slug)
            self._rebuild_polygons()
            return "reset"
        self._by_slug.pop(city_slug, None)
        self._custom_slugs.discard(city_slug)
        self._rebuild_polygons()
        return "deleted"

    @classmethod
    def load_from_directory(cls, markets_dir: str | Path) -> MarketRegistry:
        root = Path(markets_dir)
        packs: list[MarketPack] = []
        if not root.exists():
            logger.warning("Markets directory does not exist: %s", root)
            return cls(packs)

        for yaml_path in sorted(root.rglob("*.yaml")):
            raw_text = yaml_path.read_text(encoding="utf-8")
            parsed = yaml.safe_load(raw_text)
            pack = MarketPack.model_validate(parsed)
            packs.append(pack)

        logger.info("Loaded %d validated global Market Packs", len(packs))
        return cls(packs)

    def list_markets(self, *, include_blocked: bool = False) -> list[MarketPack]:
        items = [
            m
            for m in self._by_slug.values()
            if include_blocked or m.city_slug not in self._blocked_slugs
        ]
        return sorted(items, key=lambda m: (m.country_code, m.city_slug))

    def get_by_slug(self, city_slug: str, *, include_blocked: bool = False) -> MarketPack | None:
        if not include_blocked and city_slug in self._blocked_slugs:
            return None
        return self._by_slug.get(city_slug)

    def resolve_market(self, coords: Coordinates) -> MarketPack | None:
        """Return the closest active MarketPack covering coords within its metro radius."""
        best_pack: MarketPack | None = None
        best_dist = float("inf")
        for pack in self._by_slug.values():
            if pack.city_slug in self._blocked_slugs:
                continue
            center = Coordinates(lat=pack.center_lat, lon=pack.center_lon)
            dist = haversine_km(coords, center)
            if dist <= pack.metro_radius_km and dist < best_dist:
                best_dist = dist
                best_pack = pack
        return best_pack

    def is_in_city_zone(self, pack: MarketPack, coords: Coordinates) -> bool:
        polygon = self._polygons.get(pack.city_slug)
        if polygon is not None:
            return bool(polygon.contains(Point(coords.lon, coords.lat)))
        center = Coordinates(lat=pack.center_lat, lon=pack.center_lon)
        return haversine_km(coords, center) <= pack.city_zone_radius_km

    def match_airport(self, pack: MarketPack, coords: Coordinates) -> AirportZone | None:
        for airport in pack.airports:
            airport_center = Coordinates(lat=airport.center_lat, lon=airport.center_lon)
            if haversine_km(coords, airport_center) <= airport.radius_km:
                return airport
        return None

    def resolve_zones(
        self,
        pack: MarketPack,
        origin_coords: Coordinates,
        destination_coords: Coordinates,
    ) -> ZoneResolution:
        origin_in = self.is_in_city_zone(pack, origin_coords)
        dest_in = self.is_in_city_zone(pack, destination_coords)
        crosses = (not pack.regulated_taxi.unified_city_zone if pack.regulated_taxi else True) and (
            origin_in != dest_in or (not origin_in and not dest_in)
        )
        airport = self.match_airport(pack, origin_coords) or self.match_airport(
            pack, destination_coords
        )
        return ZoneResolution(
            origin_in_city_zone=origin_in,
            destination_in_city_zone=dest_in,
            crosses_zone_boundary=crosses,
            airport=airport,
        )
