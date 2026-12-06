"""Standardized Locations & Routing endpoints backed by OpenStreetMap providers (Geoapify + OpenRouteService)."""

from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
import redis.asyncio as aioredis
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import get_current_user
from app.core.redis import get_redis
from app.models.city import City, ServiceZone, ZoneType
from app.models.user import User
from app.services.geo_service import geometry_to_geojson_and_coords
from app.services.maps_service import GeocodingService, RoutingService

locations_router = APIRouter()
routes_router = APIRouter()


class RoutePoint(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class RouteCalculateRequest(BaseModel):
    pickup: RoutePoint
    destination: RoutePoint


async def _matching_service_zone_predictions(
    db: AsyncSession,
    query: str,
    city_id: Optional[UUID] = None,
) -> list[dict[str, Any]]:
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []
    try:
        stmt = (
            select(ServiceZone, City)
            .join(City, City.id == ServiceZone.city_id)
            .where(
                City.deleted_at.is_(None),
                City.is_active.is_(True),
                City.is_operationally_authorized.is_(True),
                ServiceZone.deleted_at.is_(None),
                ServiceZone.is_active.is_(True),
                ServiceZone.zone_type != ZoneType.restricted,
                or_(
                    ServiceZone.name.ilike(f"%{cleaned}%"),
                    ServiceZone.slug.ilike(f"%{cleaned}%"),
                ),
            )
            .order_by(ServiceZone.name.asc())
            .limit(4)
        )
        if city_id is not None:
            stmt = stmt.where(ServiceZone.city_id == city_id)
        rows = (await db.execute(stmt)).all()
    except Exception:
        return []

    matches: list[dict[str, Any]] = []
    for zone, city in rows:
        _, coords = geometry_to_geojson_and_coords(zone.boundary)
        if not coords:
            continue
        ring = coords[:-1] if len(coords) >= 2 and coords[0] == coords[-1] else coords
        if not ring:
            continue
        cent_lng = round(sum(pt[0] for pt in ring) / len(ring), 6)
        cent_lat = round(sum(pt[1] for pt in ring) / len(ring), 6)
        matches.append(
            {
                "place_id": f"zone-{zone.id}",
                "description": f"{zone.name}, {city.name}, {city.state}",
                "main_text": zone.name,
                "secondary_text": f"Reisen Service Area • {city.name}, {city.state}",
                "latitude": cent_lat,
                "longitude": cent_lng,
                "result_type": "service_zone",
            }
        )
    return matches


@locations_router.get("/search")
async def search_locations(
    q: str = Query(..., min_length=2),
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    city_id: Optional[UUID] = Query(None),
    city_name: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
):
    """Search places and autocomplete address suggestions using configured OSM geocoder + active city zones."""
    lon_val = lon if lon is not None else lng
    actor_key = f"user:{current_user.id}"
    res = await GeocodingService.search_places(
        q, lat=lat, lng=lon_val, redis=redis, actor_key=actor_key
    )
    predictions = list(res.get("predictions") or [])

    # Enrich short queries within the selected operating city if results are sparse
    cleaned = q.strip()
    if (
        len(predictions) < 4
        and city_name
        and city_name.strip()
        and city_name.strip().lower() not in cleaned.lower()
    ):
        try:
            extra_res = await GeocodingService.search_places(
                f"{cleaned} {city_name.strip()}",
                lat=lat,
                lng=lon_val,
                redis=redis,
                actor_key=actor_key,
            )
            seen = {(round(p["latitude"], 3), round(p["longitude"], 3)) for p in predictions if p.get("latitude") is not None and p.get("longitude") is not None}
            for item in extra_res.get("predictions") or []:
                if item.get("latitude") is not None and item.get("longitude") is not None:
                    k = (round(item["latitude"], 3), round(item["longitude"], 3))
                    if k in seen:
                        continue
                    seen.add(k)
                predictions.append(item)
                if len(predictions) >= 12:
                    break
        except Exception:
            pass

    zone_matches = await _matching_service_zone_predictions(db, cleaned, city_id=city_id)
    if zone_matches:
        existing_names = {str(p.get("main_text") or "").strip().lower() for p in predictions}
        merged_zones = [
            zm for zm in zone_matches if zm["main_text"].strip().lower() not in existing_names
        ]
        predictions = [*merged_zones, *predictions][:12]

    return {
        "provider": res["provider"],
        "predictions": predictions,
        "cached": res.get("cached", False),
    }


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
