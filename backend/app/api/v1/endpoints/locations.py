"""Standardized Locations & Routing endpoints backed by OpenStreetMap providers (Geoapify + OpenRouteService)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
import redis.asyncio as aioredis

from app.core.rbac import get_current_user
from app.core.redis import get_redis
from app.models.user import User
from app.services.maps_service import GeocodingService, RoutingService

locations_router = APIRouter()
routes_router = APIRouter()


class RoutePoint(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class RouteCalculateRequest(BaseModel):
    pickup: RoutePoint
    destination: RoutePoint


@locations_router.get("/search")
async def search_locations(
    q: str = Query(..., min_length=2),
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Search places and autocomplete address suggestions using configured OSM geocoder."""
    lon_val = lon if lon is not None else lng
    return await GeocodingService.search_places(
        q, lat=lat, lng=lon_val, redis=redis, actor_key=f"user:{current_user.id}"
    )


@locations_router.get("/reverse")
async def reverse_location(
    lat: float = Query(..., ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Reverse geocode coordinates into a structured address."""
    lon_val = lon if lon is not None else lng
    if lon_val is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="lon or lng query parameter is required",
        )
    return await GeocodingService.reverse_geocode(
        lat, lon_val, redis=redis, actor_key=f"user:{current_user.id}"
    )


@routes_router.post("/calculate")
async def calculate_route(
    payload: RouteCalculateRequest,
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Calculate a road route, distanceMeters, durationSeconds, and GeoJSON LineString geometry."""
    return await RoutingService.calculate_route(
        payload.pickup.latitude,
        payload.pickup.longitude,
        payload.destination.latitude,
        payload.destination.longitude,
        redis=redis,
        actor_key=f"user:{current_user.id}",
    )
