"""
OpenStreetMap-based modular mapping infrastructure (Geoapify + OpenRouteService).

Design:
- Zero Google Maps dependencies.
- Abstract provider interfaces (`GeocodingProvider`, `RoutingProvider`, `MappingProvider`)
  so Geoapify and OpenRouteService can be swapped independently.
- Commercial production compliance: requires configured `GEOAPIFY_API_KEY`,
  `OPENROUTESERVICE_API_KEY`, and commercial `MAP_TILE_URL` rather than unrestricted
  public Nominatim/OSM servers.
- Routing profile note: OpenRouteService v2 standard API provides `driving-car`,
  `driving-hgv`, `cycling-regular`, and `foot-walking` (no native `motorcycle` profile),
  so `OPENROUTESERVICE_PROFILE` defaults to `driving-car` for motorized urban bike roads.
- Explicit failure semantics: routing errors raise HTTP 422/429/502/503 and NEVER
  silently fall back to straight-line distance for fare estimation.
"""

from abc import ABC, abstractmethod
import asyncio
import hashlib
import json
import math
from typing import Any, Optional

from fastapi import HTTPException, status
import httpx
import structlog

from app.core.config import get_settings
from app.services.geo_service import haversine_km

logger = structlog.get_logger()

MIN_TRIP_SEPARATION_KM = 0.05


def decode_polyline(encoded: str) -> list[list[float]]:
    """Decode a precision-5 Encoded Polyline string into [[lat, lng], ...] pairs."""
    coords: list[list[float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded)

    while index < length:
        for is_lng in (False, True):
            shift = 0
            result = 0
            while True:
                if index >= length:
                    return coords
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        coords.append([round(lat / 1e5, 6), round(lng / 1e5, 6)])
    return coords


def _is_unset_key(val: str) -> bool:
    low = (val or "").strip().lower()
    return (
        not low
        or "your-" in low
        or "placeholder" in low
        or "replace_with" in low
        or "changeme" in low
    )


def _validate_coord(lat: float, lng: float, label: str = "coordinate") -> None:
    if not (math.isfinite(lat) and math.isfinite(lng)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid {label}")
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{label.capitalize()} out of valid latitude/longitude bounds",
        )


def is_geoapify_configured() -> bool:
    return not _is_unset_key(get_settings().GEOAPIFY_API_KEY)


def is_openrouteservice_configured() -> bool:
    return not _is_unset_key(get_settings().OPENROUTESERVICE_API_KEY)


def is_tile_url_configured() -> bool:
    settings = get_settings()
    tile_url = (settings.MAP_TILE_URL or "").strip()
    if _is_unset_key(tile_url):
        return False
    if settings.is_production and "tile.openstreetmap.org" in tile_url.lower():
        return False
    return True


def is_osm_providers_configured() -> bool:
    return is_geoapify_configured() and is_openrouteservice_configured()


# ─── Provider Interfaces ───────────────────────────────────────────────────────


class GeocodingProvider(ABC):
    provider_name: str

    @abstractmethod
    async def search_places(
        self, query: str, lat: Optional[float] = None, lng: Optional[float] = None
    ) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def geocode(self, address: str) -> dict[str, Any]:
        ...

    @abstractmethod
    async def reverse_geocode(self, lat: float, lng: float) -> dict[str, Any]:
        ...


class RoutingProvider(ABC):
    provider_name: str

    @abstractmethod
    async def calculate_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> dict[str, Any]:
        ...


class MappingProvider(GeocodingProvider, RoutingProvider, ABC):
    """Unified provider facade keeping backward-compatible + standardized method names."""

    async def searchPlaces(
        self, query: str, lat: Optional[float] = None, lng: Optional[float] = None
    ) -> list[dict[str, Any]]:
        return await self.search_places(query, lat=lat, lng=lng)

    async def autocomplete(
        self, query: str, lat: Optional[float] = None, lng: Optional[float] = None
    ) -> list[dict[str, Any]]:
        return await self.search_places(query, lat=lat, lng=lng)

    async def reverseGeocode(self, lat: float, lng: float) -> dict[str, Any]:
        return await self.reverse_geocode(lat, lng)

    async def calculateRoute(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> dict[str, Any]:
        return await self.calculate_route(origin_lat, origin_lng, dest_lat, dest_lng)

    async def directions(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> dict[str, Any]:
        return await self.calculate_route(origin_lat, origin_lng, dest_lat, dest_lng)


# ─── Resilient HTTP Helper ─────────────────────────────────────────────────────


async def _http_request_json(
    method: str,
    url: str,
    *,
    provider_name: str,
    params: Optional[dict[str, Any]] = None,
    json_body: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    retries: int = 2,
) -> dict[str, Any]:
    timeout = httpx.Timeout(8.0, connect=4.0)
    last_exc: Optional[Exception] = None

    for attempt in range(retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=headers,
                )
            if resp.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                logger.warning("Mapping provider rate limit hit", provider=provider_name)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"{provider_name} rate limit reached. Please retry in a moment.",
                )
            if resp.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
                logger.error("Mapping provider authentication failed", provider=provider_name, status=resp.status_code)
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"{provider_name} credentials rejected",
                )
            if resp.status_code >= 500:
                if attempt < retries:
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"{provider_name} upstream error ({resp.status_code})",
                )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"{provider_name} could not process request ({resp.status_code})",
                )
            return resp.json()
        except HTTPException:
            raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.25 * (attempt + 1))
                continue

    logger.warning(
        "Mapping provider request failed after retries",
        provider=provider_name,
        error=type(last_exc).__name__ if last_exc else "UnknownError",
    )
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"{provider_name} temporarily unavailable",
    )


# ─── Geoapify Geocoding Adapter ────────────────────────────────────────────────


class GeoapifyGeocodingProvider(GeocodingProvider):
    """Geoapify Places Autocomplete, Forward Search, and Reverse Geocoding adapter."""

    provider_name = "geoapify"
    _BASE_URL = "https://api.geoapify.com/v1/geocode"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def _normalize_result(self, item: dict[str, Any]) -> Optional[dict[str, Any]]:
        lat = item.get("lat")
        lon = item.get("lon")
        if lat is None or lon is None:
            return None
        try:
            lat_f = round(float(lat), 6)
            lng_f = round(float(lon), 6)
        except (TypeError, ValueError):
            return None

        main_text = (
            item.get("address_line1")
            or item.get("name")
            or item.get("suburb")
            or item.get("city")
            or item.get("formatted")
            or f"{lat_f:.5f}, {lng_f:.5f}"
        )
        secondary_text = item.get("address_line2") or ", ".join(
            part
            for part in [item.get("suburb"), item.get("city"), item.get("state")]
            if part and part != main_text
        )
        description = item.get("formatted") or (
            f"{main_text}, {secondary_text}" if secondary_text else main_text
        )
        place_id = str(item.get("place_id") or f"geoapify-{lat_f}-{lng_f}")
        rank = item.get("rank") if isinstance(item.get("rank"), dict) else {}

        return {
            "place_id": place_id,
            "description": description,
            "main_text": main_text,
            "secondary_text": secondary_text,
            "latitude": lat_f,
            "longitude": lng_f,
            "result_type": item.get("result_type"),
            "confidence": rank.get("confidence"),
        }

    async def search_places(
        self, query: str, lat: Optional[float] = None, lng: Optional[float] = None
    ) -> list[dict[str, Any]]:
        cleaned = query.strip()
        if len(cleaned) < 2:
            return []

        params: dict[str, Any] = {
            "text": cleaned,
            "filter": "countrycode:in",
            "format": "json",
            "limit": 6,
            "apiKey": self.api_key,
        }
        if lat is not None and lng is not None:
            _validate_coord(lat, lng, "bias coordinate")
            params["bias"] = f"proximity:{lng},{lat}"

        data = await _http_request_json(
            "GET",
            f"{self._BASE_URL}/autocomplete",
            provider_name=self.provider_name,
            params=params,
        )
        results: list[dict[str, Any]] = []
        seen_coords: set[tuple[float, float]] = set()
        for raw in data.get("results", []):
            norm = self._normalize_result(raw)
            if norm is None:
                continue
            coord_key = (round(norm["latitude"], 4), round(norm["longitude"], 4))
            if coord_key in seen_coords:
                continue
            seen_coords.add(coord_key)
            results.append(norm)
        return results

    async def geocode(self, address: str) -> dict[str, Any]:
        cleaned = address.strip()
        if len(cleaned) < 2:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Address query too short")

        data = await _http_request_json(
            "GET",
            f"{self._BASE_URL}/search",
            provider_name=self.provider_name,
            params={
                "text": cleaned,
                "filter": "countrycode:in",
                "format": "json",
                "limit": 3,
                "apiKey": self.api_key,
            },
        )
        for raw in data.get("results", []):
            norm = self._normalize_result(raw)
            if norm is not None:
                return {
                    "formatted_address": norm["description"],
                    "latitude": norm["latitude"],
                    "longitude": norm["longitude"],
                    "place_id": norm["place_id"],
                }
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")

    async def reverse_geocode(self, lat: float, lng: float) -> dict[str, Any]:
        _validate_coord(lat, lng)
        data = await _http_request_json(
            "GET",
            f"{self._BASE_URL}/reverse",
            provider_name=self.provider_name,
            params={"lat": lat, "lon": lng, "format": "json", "apiKey": self.api_key},
        )
        results = data.get("results", [])
        if results:
            norm = self._normalize_result(results[0])
            if norm is not None:
                return {
                    "formatted_address": norm["description"],
                    "latitude": round(lat, 6),
                    "longitude": round(lng, 6),
                    "place_id": norm["place_id"],
                }
        return {
            "formatted_address": f"Pinned location ({lat:.5f}, {lng:.5f})",
            "latitude": round(lat, 6),
            "longitude": round(lng, 6),
            "place_id": f"pin-{lat:.5f}-{lng:.5f}",
        }


# ─── OpenRouteService Routing Adapter ──────────────────────────────────────────


class OpenRouteServiceRoutingProvider(RoutingProvider):
    """
    OpenRouteService v2 Directions adapter.

    Profile note: OpenRouteService exposes `driving-car`, `driving-hgv`, `cycling-regular`,
    and `foot-walking`. Because no dedicated motorcycle profile exists in standard ORS,
    `driving-car` is used by default for road legality and distance calculation, while remaining
    configurable via `OPENROUTESERVICE_PROFILE`.
    """

    provider_name = "openrouteservice"
    _DEFAULT_BASE_URL = "https://api.heigit.org/openrouteservice/v2"

    def __init__(
        self,
        api_key: str,
        profile: str = "driving-car",
        base_url: str = "https://api.heigit.org/openrouteservice/v2",
    ) -> None:
        self.api_key = api_key
        self.profile = (profile or "driving-car").strip()
        clean_base = (base_url or self._DEFAULT_BASE_URL).strip().rstrip("/")
        self.base_url = clean_base or self._DEFAULT_BASE_URL

    async def calculate_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> dict[str, Any]:
        _validate_coord(origin_lat, origin_lng, "pickup coordinate")
        _validate_coord(dest_lat, dest_lng, "destination coordinate")

        if haversine_km(origin_lat, origin_lng, dest_lat, dest_lng) < MIN_TRIP_SEPARATION_KM:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Pickup and destination must be at least 50 meters apart",
            )

        url = f"{self.base_url}/directions/{self.profile}/geojson"
        data = await _http_request_json(
            "POST",
            url,
            provider_name=self.provider_name,
            headers={
                "Authorization": self.api_key,
                "Content-Type": "application/json",
            },
            json_body={
                "coordinates": [[origin_lng, origin_lat], [dest_lng, dest_lat]],
            },
        )

        features = data.get("features") or []
        if not features:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No drivable road route found between pickup and destination",
            )

        feature = features[0]
        props = feature.get("properties") or {}
        summary = props.get("summary") or {}
        geometry = feature.get("geometry") or {}
        raw_coords = geometry.get("coordinates") or []

        if geometry.get("type") != "LineString" or len(raw_coords) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Routing provider returned incomplete route geometry",
            )

        distance_m = round(float(summary.get("distance") or 0))
        duration_s = round(float(summary.get("duration") or 0))
        if distance_m <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Routing provider returned zero road distance",
            )

        route_coords = [[round(float(pt[1]), 6), round(float(pt[0]), 6)] for pt in raw_coords]
        return {
            "distanceMeters": distance_m,
            "durationSeconds": duration_s,
            "distance_km": round(distance_m / 1000.0, 2),
            "duration_minutes": max(1, round(duration_s / 60.0)),
            "geometry": {
                "type": "LineString",
                "coordinates": [[round(float(pt[0]), 6), round(float(pt[1]), 6)] for pt in raw_coords],
            },
            "polyline": None,
            "route_coordinates": route_coords,
            "provider": self.provider_name,
            "profile": self.profile,
        }


# ─── Composite & Development Fallback Providers ─────────────────────────────────


class CompositeOSMProvider(MappingProvider):
    """Combines separate GeocodingProvider and RoutingProvider adapters cleanly."""

    def __init__(self, geocoding: GeocodingProvider, routing: RoutingProvider) -> None:
        self._geocoding = geocoding
        self._routing = routing
        self.provider_name = f"{geocoding.provider_name}+{routing.provider_name}"

    async def search_places(
        self, query: str, lat: Optional[float] = None, lng: Optional[float] = None
    ) -> list[dict[str, Any]]:
        return await self._geocoding.search_places(query, lat=lat, lng=lng)

    async def geocode(self, address: str) -> dict[str, Any]:
        return await self._geocoding.geocode(address)

    async def reverse_geocode(self, lat: float, lng: float) -> dict[str, Any]:
        return await self._geocoding.reverse_geocode(lat, lng)

    async def calculate_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> dict[str, Any]:
        return await self._routing.calculate_route(origin_lat, origin_lng, dest_lat, dest_lng)


class DevFallbackMapsProvider(MappingProvider):
    """Deterministic fallback provider strictly for local development & automated tests."""

    provider_name = "dev_fallback"

    _PLACES = [
        {"place_id": "dev-blr-indiranagar", "description": "Indiranagar 100 Ft Road, Bengaluru, Karnataka", "lat": 12.9784, "lng": 77.6408},
        {"place_id": "dev-blr-koramangala", "description": "Koramangala 4th Block, Bengaluru, Karnataka", "lat": 12.9352, "lng": 77.6245},
        {"place_id": "dev-blr-mgroad", "description": "MG Road Metro, Bengaluru, Karnataka", "lat": 12.9756, "lng": 77.6066},
        {"place_id": "dev-blr-kia", "description": "Kempegowda Airport, Bengaluru, Karnataka", "lat": 13.1986, "lng": 77.7066},
        {"place_id": "dev-blr-hsr", "description": "HSR Layout Sector 2, Bengaluru, Karnataka", "lat": 12.9121, "lng": 77.6446},
        {"place_id": "dev-blr-etv", "description": "Embassy TechVillage, Bengaluru, Karnataka", "lat": 12.9317, "lng": 77.6914},
        {"place_id": "dev-blr-majestic", "description": "Majestic Bus Stand, Bengaluru, Karnataka", "lat": 12.9779, "lng": 77.5724},
        {"place_id": "dev-hyd-hitec", "description": "HITEC City Cyber Towers, Hyderabad, Telangana", "lat": 17.4483, "lng": 78.3812},
        {"place_id": "dev-hyd-banjara", "description": "Banjara Hills, Hyderabad, Telangana", "lat": 17.4156, "lng": 78.4347},
        {"place_id": "dev-jpr-miroad", "description": "MI Road, Jaipur, Rajasthan", "lat": 26.9157, "lng": 75.8055},
    ]

    async def search_places(
        self, query: str, lat: Optional[float] = None, lng: Optional[float] = None
    ) -> list[dict[str, Any]]:
        q = query.strip().lower()
        matches = [p for p in self._PLACES if q in p["description"].lower()]
        if not matches:
            matches = [
                {
                    "place_id": f"dev-query-{q[:12]}",
                    "description": f"{query.strip()}, Bengaluru, India",
                    "lat": lat or 12.9716,
                    "lng": lng or 77.5946,
                }
            ]
        return [
            {
                "place_id": p["place_id"],
                "description": p["description"],
                "main_text": p["description"].split(",")[0],
                "secondary_text": ", ".join(p["description"].split(",")[1:]).strip(),
                "latitude": p["lat"],
                "longitude": p["lng"],
            }
            for p in matches
        ]

    async def geocode(self, address: str) -> dict[str, Any]:
        addr_l = address.lower()
        for p in self._PLACES:
            first_part = p["description"].split(",")[0].lower()
            if first_part in addr_l or any(tok in addr_l for tok in first_part.split() if len(tok) > 3):
                return {
                    "formatted_address": p["description"],
                    "latitude": p["lat"],
                    "longitude": p["lng"],
                    "place_id": p["place_id"],
                }
        return {
            "formatted_address": address,
            "latitude": 12.9784,
            "longitude": 77.6408,
            "place_id": "dev-default-blr",
        }

    async def reverse_geocode(self, lat: float, lng: float) -> dict[str, Any]:
        _validate_coord(lat, lng)
        closest = min(
            self._PLACES,
            key=lambda p: haversine_km(lat, lng, p["lat"], p["lng"]),
        )
        dist = haversine_km(lat, lng, closest["lat"], closest["lng"])
        if dist < 0.35:
            label = closest["description"]
        elif dist < 10:
            landmark = closest["description"].split(",")[0]
            label = f"Near {landmark} ({lat:.4f}, {lng:.4f})"
        else:
            label = f"Pinned location ({lat:.4f}, {lng:.4f})"
        return {
            "formatted_address": label,
            "latitude": round(lat, 6),
            "longitude": round(lng, 6),
            "place_id": closest["place_id"] if dist < 0.35 else "dev-pin",
        }

    async def calculate_route(
        self, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
    ) -> dict[str, Any]:
        _validate_coord(origin_lat, origin_lng, "pickup coordinate")
        _validate_coord(dest_lat, dest_lng, "destination coordinate")

        straight_km = haversine_km(origin_lat, origin_lng, dest_lat, dest_lng)
        if straight_km < MIN_TRIP_SEPARATION_KM:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Pickup and destination must be at least 50 meters apart",
            )

        road_km = round(straight_km * 1.25, 2)
        distance_m = max(50, round(road_km * 1000))
        duration_min = max(2, round(road_km * 2.5))
        duration_s = duration_min * 60

        d_lat = dest_lat - origin_lat
        d_lng = dest_lng - origin_lng
        offset = 0.0008 if (abs(d_lat) + abs(d_lng)) > 0.005 else 0.0
        route_coords = [
            [round(origin_lat, 6), round(origin_lng, 6)],
            [round(origin_lat + 0.25 * d_lat + offset * 0.5, 6), round(origin_lng + 0.25 * d_lng - offset * 0.5, 6)],
            [round(origin_lat + 0.50 * d_lat + offset, 6), round(origin_lng + 0.50 * d_lng - offset * 0.6, 6)],
            [round(origin_lat + 0.75 * d_lat + offset * 0.4, 6), round(origin_lng + 0.75 * d_lng - offset * 0.3, 6)],
            [round(dest_lat, 6), round(dest_lng, 6)],
        ]
        return {
            "distanceMeters": distance_m,
            "durationSeconds": duration_s,
            "distance_km": road_km,
            "duration_minutes": duration_min,
            "geometry": {
                "type": "LineString",
                "coordinates": [[lng, lat] for lat, lng in route_coords],
            },
            "polyline": None,
            "route_coordinates": route_coords,
            "provider": self.provider_name,
            "profile": "dev_simulated",
        }


# ─── Provider Resolution ───────────────────────────────────────────────────────


def get_geocoding_provider() -> GeocodingProvider:
    settings = get_settings()
    mode = settings.MAPS_PROVIDER
    geoapify_key = (settings.GEOAPIFY_API_KEY or "").strip() if is_geoapify_configured() else None

    if mode == "dev":
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="MAPS_PROVIDER=dev cannot be used in production",
            )
        return DevFallbackMapsProvider()

    if mode in ("geoapify_ors", "osm"):
        if not geoapify_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GEOAPIFY_API_KEY is not configured",
            )
        return GeoapifyGeocodingProvider(geoapify_key)

    # Auto mode
    if geoapify_key:
        return GeoapifyGeocodingProvider(geoapify_key)
    if settings.is_development or settings.ENVIRONMENT == "testing":
        return DevFallbackMapsProvider()

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="GEOAPIFY_API_KEY is not configured for production geocoding",
    )


def get_routing_provider() -> RoutingProvider:
    settings = get_settings()
    mode = settings.MAPS_PROVIDER
    ors_key = (settings.OPENROUTESERVICE_API_KEY or "").strip() if is_openrouteservice_configured() else None

    if mode == "dev":
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="MAPS_PROVIDER=dev cannot be used in production",
            )
        return DevFallbackMapsProvider()

    if mode in ("geoapify_ors", "osm"):
        if not ors_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENROUTESERVICE_API_KEY is not configured",
            )
        return OpenRouteServiceRoutingProvider(
            ors_key,
            profile=settings.OPENROUTESERVICE_PROFILE,
            base_url=settings.OPENROUTESERVICE_BASE_URL,
        )

    # Auto mode
    if ors_key:
        return OpenRouteServiceRoutingProvider(
            ors_key,
            profile=settings.OPENROUTESERVICE_PROFILE,
            base_url=settings.OPENROUTESERVICE_BASE_URL,
        )
    if settings.is_development or settings.ENVIRONMENT == "testing":
        return DevFallbackMapsProvider()

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="OPENROUTESERVICE_API_KEY is not configured for production routing",
    )


def get_maps_provider() -> MappingProvider:
    geo = get_geocoding_provider()
    route = get_routing_provider()
    if isinstance(geo, DevFallbackMapsProvider) and isinstance(route, DevFallbackMapsProvider):
        return geo
    return CompositeOSMProvider(geo, route)


# ─── Cached & Rate-Limited Domain Services (Section 7 & 11) ──────────────────


class _RedisOps:
    @staticmethod
    async def check_rate_limit(
        redis: Any, scope: str, actor_key: str, max_requests: int, window_seconds: int = 60
    ) -> None:
        if redis is None:
            return
        rl_key = f"maps:rl:{scope}:{actor_key}"
        try:
            count = await redis.incr(rl_key)
            if count == 1:
                await redis.expire(rl_key, window_seconds)
            if count > max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many location requests. Please slow down.",
                )
        except HTTPException:
            raise
        except Exception:
            pass

    @staticmethod
    async def record_metric(redis: Any, provider: str, outcome: str) -> None:
        if redis is None:
            return
        try:
            await redis.hincrby(f"maps:metrics:{provider}", outcome, 1)
        except Exception:
            pass

    @staticmethod
    async def get_cached_json(redis: Any, key: str) -> Optional[Any]:
        if redis is None:
            return None
        try:
            raw = await redis.get(key)
            if raw:
                return json.loads(raw)
        except Exception:
            pass
        return None

    @staticmethod
    async def set_cached_json(redis: Any, key: str, value: Any, ttl_seconds: int) -> None:
        if redis is None or ttl_seconds <= 0:
            return
        try:
            await redis.set(key, json.dumps(value), ex=ttl_seconds)
        except Exception:
            pass


class GeocodingService:
    """Caching, rate-limited, monitored geocoding service."""

    @staticmethod
    async def search_places(
        query: str,
        *,
        lat: Optional[float] = None,
        lng: Optional[float] = None,
        redis: Any = None,
        actor_key: str = "anon",
    ) -> dict[str, Any]:
        settings = get_settings()
        await _RedisOps.check_rate_limit(
            redis, "search", actor_key, settings.MAPS_RATE_LIMIT_PER_MINUTE
        )
        provider = get_geocoding_provider()
        bias_part = (
            f"{round(lat, 2)}:{round(lng, 2)}"
            if lat is not None and lng is not None
            else "none"
        )
        digest = hashlib.sha256(f"{provider.provider_name}|{query.strip().lower()}|{bias_part}".encode()).hexdigest()[:24]
        cache_key = f"maps:cache:search:{digest}"

        cached = await _RedisOps.get_cached_json(redis, cache_key)
        if isinstance(cached, list):
            await _RedisOps.record_metric(redis, provider.provider_name, "cache_hits")
            return {"provider": provider.provider_name, "predictions": cached, "cached": True}

        await _RedisOps.record_metric(redis, provider.provider_name, "requests")
        try:
            predictions = await provider.search_places(query, lat=lat, lng=lng)
        except Exception:
            await _RedisOps.record_metric(redis, provider.provider_name, "failures")
            raise
        await _RedisOps.set_cached_json(redis, cache_key, predictions, settings.MAPS_CACHE_TTL_SEARCH_SECONDS)
        return {"provider": provider.provider_name, "predictions": predictions, "cached": False}

    @staticmethod
    async def geocode(
        address: str, *, redis: Any = None, actor_key: str = "anon"
    ) -> dict[str, Any]:
        settings = get_settings()
        await _RedisOps.check_rate_limit(
            redis, "search", actor_key, settings.MAPS_RATE_LIMIT_PER_MINUTE
        )
        provider = get_geocoding_provider()
        digest = hashlib.sha256(f"{provider.provider_name}|{address.strip().lower()}".encode()).hexdigest()[:24]
        cache_key = f"maps:cache:geocode:{digest}"
        cached = await _RedisOps.get_cached_json(redis, cache_key)
        if isinstance(cached, dict):
            await _RedisOps.record_metric(redis, provider.provider_name, "cache_hits")
            return cached

        await _RedisOps.record_metric(redis, provider.provider_name, "requests")
        try:
            result = await provider.geocode(address)
        except Exception:
            await _RedisOps.record_metric(redis, provider.provider_name, "failures")
            raise
        await _RedisOps.set_cached_json(redis, cache_key, result, settings.MAPS_CACHE_TTL_SEARCH_SECONDS)
        return result

    @staticmethod
    async def reverse_geocode(
        lat: float, lng: float, *, redis: Any = None, actor_key: str = "anon"
    ) -> dict[str, Any]:
        _validate_coord(lat, lng)
        settings = get_settings()
        await _RedisOps.check_rate_limit(
            redis, "reverse", actor_key, settings.MAPS_RATE_LIMIT_PER_MINUTE
        )
        provider = get_geocoding_provider()
        cache_key = f"maps:cache:reverse:{provider.provider_name}:{round(lat, 5)}:{round(lng, 5)}"
        cached = await _RedisOps.get_cached_json(redis, cache_key)
        if isinstance(cached, dict):
            await _RedisOps.record_metric(redis, provider.provider_name, "cache_hits")
            return cached

        await _RedisOps.record_metric(redis, provider.provider_name, "requests")
        try:
            result = await provider.reverse_geocode(lat, lng)
        except Exception:
            await _RedisOps.record_metric(redis, provider.provider_name, "failures")
            raise
        await _RedisOps.set_cached_json(redis, cache_key, result, settings.MAPS_CACHE_TTL_REVERSE_SECONDS)
        return result


class RoutingService:
    """Caching, rate-limited, monitored road-routing service (no silent straight-line fallback)."""

    @staticmethod
    async def calculate_route(
        origin_lat: float,
        origin_lng: float,
        dest_lat: float,
        dest_lng: float,
        *,
        redis: Any = None,
        actor_key: str = "anon",
        enforce_rate_limit: bool = True,
    ) -> dict[str, Any]:
        _validate_coord(origin_lat, origin_lng, "pickup coordinate")
        _validate_coord(dest_lat, dest_lng, "destination coordinate")

        if haversine_km(origin_lat, origin_lng, dest_lat, dest_lng) < MIN_TRIP_SEPARATION_KM:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Pickup and destination must be at least 50 meters apart",
            )

        settings = get_settings()
        if enforce_rate_limit:
            await _RedisOps.check_rate_limit(
                redis, "route", actor_key, settings.ROUTES_RATE_LIMIT_PER_MINUTE
            )

        provider = get_routing_provider()
        profile = getattr(provider, "profile", "default")
        cache_key = (
            f"maps:cache:route:{provider.provider_name}:{profile}:"
            f"{round(origin_lat, 4)},{round(origin_lng, 4)}:{round(dest_lat, 4)},{round(dest_lng, 4)}"
        )
        cached = await _RedisOps.get_cached_json(redis, cache_key)
        if isinstance(cached, dict) and cached.get("distance_km"):
            await _RedisOps.record_metric(redis, provider.provider_name, "cache_hits")
            return cached

        await _RedisOps.record_metric(redis, provider.provider_name, "requests")
        try:
            route = await provider.calculate_route(origin_lat, origin_lng, dest_lat, dest_lng)
        except Exception:
            await _RedisOps.record_metric(redis, provider.provider_name, "failures")
            raise

        await _RedisOps.set_cached_json(redis, cache_key, route, settings.MAPS_CACHE_TTL_ROUTE_SECONDS)
        return route


class LocationService:
    """Unified facade combining GeocodingService and RoutingService."""

    search_places = staticmethod(GeocodingService.search_places)
    geocode = staticmethod(GeocodingService.geocode)
    reverse_geocode = staticmethod(GeocodingService.reverse_geocode)
    calculate_route = staticmethod(RoutingService.calculate_route)


async def get_maps_health_summary(redis: Any = None) -> dict[str, Any]:
    settings = get_settings()
    try:
        geo_name = get_geocoding_provider().provider_name
        geo_ready = True
    except HTTPException:
        geo_name = "unconfigured"
        geo_ready = False

    try:
        route_name = get_routing_provider().provider_name
        route_ready = True
    except HTTPException:
        route_name = "unconfigured"
        route_ready = False

    combined = geo_name if geo_name == route_name else f"{geo_name}+{route_name}"
    metrics: dict[str, dict[str, int]] = {}
    if redis is not None:
        for p in ("geoapify", "openrouteservice", "dev_fallback"):
            try:
                raw = await redis.hgetall(f"maps:metrics:{p}")
                if raw:
                    metrics[p] = {str(k): int(v) for k, v in raw.items()}
            except Exception:
                pass

    return {
        "provider": combined,
        "geocoding_provider": geo_name,
        "routing_provider": route_name,
        "routing_profile": settings.OPENROUTESERVICE_PROFILE,
        "geoapify_configured": is_geoapify_configured(),
        "openrouteservice_configured": is_openrouteservice_configured(),
        "tile_configured": is_tile_url_configured(),
        "ready": geo_ready and route_ready,
        "environment": settings.ENVIRONMENT,
        "metrics": metrics,
    }
