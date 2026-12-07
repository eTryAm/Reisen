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
from app.services.city_catalog import KNOWN_INDIAN_CITY_CENTERS
from app.services.geo_service import geometry_to_geojson_and_coords
from app.services.maps_service import GeocodingService, RoutingService, rank_and_filter_predictions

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


async def _resolve_area_anchor(
    db: AsyncSession,
    *,
    city_id: Optional[UUID],
    zone_id: Optional[UUID],
    city_name: Optional[str],
) -> tuple[Optional[float], Optional[float], Optional[str]]:
    """Resolve representative (lat, lng) + city label from zone boundary, city zones, or catalog."""
    resolved_city_name = city_name.strip() if city_name and city_name.strip() else None
    try:
        if zone_id is not None:
            row = (
                await db.execute(
                    select(ServiceZone, City)
                    .join(City, City.id == ServiceZone.city_id)
                    .where(
                        ServiceZone.id == zone_id,
                        ServiceZone.deleted_at.is_(None),
                        City.deleted_at.is_(None),
                    )
                )
            ).first()
            if row:
                zone, city = row
                resolved_city_name = resolved_city_name or city.name
                _, coords = geometry_to_geojson_and_coords(zone.boundary)
                ring = coords[:-1] if len(coords) >= 2 and coords[0] == coords[-1] else coords
                if ring:
                    return (
                        round(sum(pt[1] for pt in ring) / len(ring), 6),
                        round(sum(pt[0] for pt in ring) / len(ring), 6),
                        resolved_city_name,
                    )

        if city_id is not None:
            city_obj = (
                await db.execute(
                    select(City).where(City.id == city_id, City.deleted_at.is_(None))
                )
            ).scalar_one_or_none()
            if city_obj:
                resolved_city_name = resolved_city_name or city_obj.name
                zones = (
                    await db.execute(
                        select(ServiceZone)
                        .where(
                            ServiceZone.city_id == city_id,
                            ServiceZone.deleted_at.is_(None),
                            ServiceZone.is_active.is_(True),
                            ServiceZone.zone_type != ZoneType.restricted,
                        )
                        .limit(5)
                    )
                ).scalars().all()
                lat_pts: list[float] = []
                lng_pts: list[float] = []
                for z in zones:
                    _, coords = geometry_to_geojson_and_coords(z.boundary)
                    ring = coords[:-1] if len(coords) >= 2 and coords[0] == coords[-1] else coords
                    if ring:
                        lat_pts.append(sum(pt[1] for pt in ring) / len(ring))
                        lng_pts.append(sum(pt[0] for pt in ring) / len(ring))
                if lat_pts:
                    return (
                        round(sum(lat_pts) / len(lat_pts), 6),
                        round(sum(lng_pts) / len(lng_pts), 6),
                        resolved_city_name,
                    )
                slug_key = city_obj.slug.lower().replace("_", "-")
                if slug_key in KNOWN_INDIAN_CITY_CENTERS:
                    clat, clng = KNOWN_INDIAN_CITY_CENTERS[slug_key]
                    return clat, clng, resolved_city_name
    except Exception:
        pass
    return None, None, resolved_city_name


@locations_router.get("/search")
async def search_locations(
    q: str = Query(..., min_length=2),
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    city_id: Optional[UUID] = Query(None),
    city_name: Optional[str] = Query(None),
    zone_id: Optional[UUID] = Query(None),
    radius_km: float = Query(50.0, gt=1.0, le=150.0),
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
):
    """Search places and autocomplete address suggestions scoped to the selected area & nearby hubs."""
    lon_val = lon if lon is not None else lng
    anchor_lat = lat
    anchor_lng = lon_val
    resolved_city_name = city_name.strip() if city_name and city_name.strip() else None

    if anchor_lat is None or anchor_lng is None or zone_id is not None or (city_id is not None and not resolved_city_name):
        zone_lat, zone_lng, db_city_name = await _resolve_area_anchor(
            db, city_id=city_id, zone_id=zone_id, city_name=resolved_city_name
        )
        if db_city_name and not resolved_city_name:
            resolved_city_name = db_city_name
        if zone_lat is not None and zone_lng is not None and (zone_id is not None or anchor_lat is None or anchor_lng is None):
            anchor_lat = zone_lat
            anchor_lng = zone_lng

    actor_key = f"user:{current_user.id}"
    res = await GeocodingService.search_places(
        q, lat=anchor_lat, lng=anchor_lng, redis=redis, actor_key=actor_key
    )
    predictions = list(res.get("predictions") or [])

    # Always enrich with city-scoped query if local matches within radius_km are sparse
    cleaned = q.strip()
    local_count = (
        sum(
            1
            for p in predictions
            if p.get("distance_km") is None or float(p["distance_km"]) <= radius_km
        )
        if anchor_lat is not None and anchor_lng is not None
        else len(predictions)
    )
    if (
        local_count < 5
        and resolved_city_name
        and resolved_city_name.lower() not in cleaned.lower()
    ):
        try:
            extra_res = await GeocodingService.search_places(
                f"{cleaned} {resolved_city_name}",
                lat=anchor_lat,
                lng=anchor_lng,
                redis=redis,
                actor_key=actor_key,
            )
            seen = {
                (round(p["latitude"], 3), round(p["longitude"], 3))
                for p in predictions
                if p.get("latitude") is not None and p.get("longitude") is not None
            }
            for item in extra_res.get("predictions") or []:
                if item.get("latitude") is not None and item.get("longitude") is not None:
                    k = (round(item["latitude"], 3), round(item["longitude"], 3))
                    if k in seen:
                        continue
                    seen.add(k)
                predictions.append(item)
                if len(predictions) >= 16:
                    break
        except Exception:
            pass

    zone_matches = await _matching_service_zone_predictions(db, cleaned, city_id=city_id)
    if zone_matches:
        existing_names = {str(p.get("main_text") or "").strip().lower() for p in predictions}
        merged_zones = [
            zm for zm in zone_matches if zm["main_text"].strip().lower() not in existing_names
        ]
        predictions = [*merged_zones, *predictions]

    predictions = rank_and_filter_predictions(
        predictions,
        cleaned,
        lat=anchor_lat,
        lng=anchor_lng,
        radius_km=radius_km,
        limit=12,
    )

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
