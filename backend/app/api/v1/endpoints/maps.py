"""Maps, geocoding, directions, and safe client configuration endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.rbac import get_current_user
from app.core.redis import get_redis
from app.models.user import User
from app.services.maps_service import (
    GeocodingService,
    RoutingService,
    get_maps_health_summary,
    is_tile_url_configured,
)

router = APIRouter()
settings = get_settings()


@router.get("/status")
async def maps_status(redis: aioredis.Redis = Depends(get_redis)):
    """Return active OpenStreetMap/Geoapify/OpenRouteService provider status without leaking API keys."""
    return await get_maps_health_summary(redis)


@router.get("/config")
async def maps_client_config():
    """
    Public non-secret client mapping configuration (tile URL, attribution, tracking cadence).
    Never exposes private Geoapify or OpenRouteService API keys.
    """
    tile_url = (settings.MAP_TILE_URL or "").strip()
    if not tile_url and not settings.is_production:
        tile_url = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"

    return {
        "tile_url": tile_url or None,
        "tile_attribution": settings.MAP_TILE_ATTRIBUTION,
        "tile_configured": is_tile_url_configured(),
        "captain_location_interval_seconds": settings.CAPTAIN_LOCATION_INTERVAL_SECONDS,
        "captain_min_move_meters": settings.CAPTAIN_LOCATION_MIN_MOVE_METERS,
        "captain_stale_seconds": settings.CAPTAIN_LOCATION_STALE_SECONDS,
        "routing_profile": settings.OPENROUTESERVICE_PROFILE,
        "environment": settings.ENVIRONMENT,
    }


@router.get("/autocomplete")
async def autocomplete_places(
    query: str = Query(..., min_length=2),
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Autocomplete address predictions (cached & rate-limited)."""
    res = await GeocodingService.search_places(
        query, lat=lat, lng=lng, redis=redis, actor_key=f"user:{current_user.id}"
    )
    return {"provider": res["provider"], "predictions": res["predictions"]}


@router.get("/geocode")
async def geocode_address(
    address: str = Query(..., min_length=2),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Convert an address string into coordinates."""
    return await GeocodingService.geocode(
        address, redis=redis, actor_key=f"user:{current_user.id}"
    )


@router.get("/reverse-geocode")
async def reverse_geocode_coords(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Convert coordinates into a human-readable address."""
    return await GeocodingService.reverse_geocode(
        lat, lng, redis=redis, actor_key=f"user:{current_user.id}"
    )


@router.get("/directions")
async def get_directions(
    origin_lat: float = Query(..., ge=-90, le=90),
    origin_lng: float = Query(..., ge=-180, le=180),
    dest_lat: float = Query(..., ge=-90, le=90),
    dest_lng: float = Query(..., ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Get two-wheeler route distance, duration, and road geometry between two points."""
    return await RoutingService.calculate_route(
        origin_lat,
        origin_lng,
        dest_lat,
        dest_lng,
        redis=redis,
        actor_key=f"user:{current_user.id}",
    )
