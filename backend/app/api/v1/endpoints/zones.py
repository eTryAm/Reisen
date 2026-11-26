"""ServiceZone management, PostGIS coverage check, trip validation, and captain availability endpoints."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import (
    get_accessible_city_ids,
    get_current_user,
    require_admin,
    verify_city_access,
    verify_city_read_access,
)
from app.models.audit import AdminActionType
from app.models.city import City, ServiceZone, ZoneType
from app.models.fare import FareConfiguration
from app.models.user import User
from app.schemas.city import (
    CityFarePolicyUpdate,
    TripGeographyValidationRequest,
    TripGeographyValidationResponse,
    ZoneCaptainAvailabilityResponse,
    ZoneCreate,
    ZoneResponse,
    ZoneUpdate,
)
from app.schemas.fare import FareConfigResponse
from app.services.audit_service import record_admin_action
from app.services.geo_service import (
    check_point_coverage,
    geometry_to_geojson_and_coords,
    get_zone_captain_availability,
    validate_and_build_polygon_ewkt,
    validate_trip_geography,
)

router = APIRouter()


def serialize_zone(zone: ServiceZone) -> ZoneResponse:
    geojson, coords = geometry_to_geojson_and_coords(zone.boundary)
    return ZoneResponse(
        id=zone.id,
        city_id=zone.city_id,
        name=zone.name,
        slug=zone.slug,
        description=zone.description,
        is_active=zone.is_active,
        allows_pickup=zone.allows_pickup,
        allows_dropoff=zone.allows_dropoff,
        zone_type=zone.zone_type.value if hasattr(zone.zone_type, "value") else str(zone.zone_type),
        operating_hours_start=zone.operating_hours_start,
        operating_hours_end=zone.operating_hours_end,
        coordinates=coords,
        geojson=geojson,
        created_at=zone.created_at,
    )


@router.get("/check-coverage")
async def check_coverage(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    mode: Optional[str] = Query(None, pattern="^(pickup|dropoff)$"),
    db: AsyncSession = Depends(get_db),
):
    """Check if a latitude/longitude point falls inside any active service zone."""
    return await check_point_coverage(lat=lat, lng=lng, db=db, mode=mode)


@router.post("/validate-trip", response_model=TripGeographyValidationResponse)
async def validate_trip(
    payload: TripGeographyValidationRequest,
    db: AsyncSession = Depends(get_db),
):
    """Validate pickup & dropoff coordinates against PostGIS zones, city rules, and distance limits."""
    return await validate_trip_geography(
        pickup_lat=payload.pickup_latitude,
        pickup_lng=payload.pickup_longitude,
        dropoff_lat=payload.dropoff_latitude,
        dropoff_lng=payload.dropoff_longitude,
        db=db,
    )


@router.get("/captain-availability", response_model=List[ZoneCaptainAvailabilityResponse])
async def zone_captain_availability(
    city_id: UUID = Query(...),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get live online & available approved captain counts per ServiceZone in `city_id`."""
    await verify_city_read_access(current_user.id, city_id, db)
    return await get_zone_captain_availability(city_id=city_id, db=db)


@router.get("", response_model=List[ZoneResponse])
async def list_zones(
    city_id: Optional[UUID] = Query(None),
    zone_type: Optional[ZoneType] = Query(None),
    is_active: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List non-deleted service zones with optional filters."""
    stmt = select(ServiceZone).where(ServiceZone.deleted_at.is_(None)).order_by(ServiceZone.name.asc())
    if city_id:
        stmt = stmt.where(ServiceZone.city_id == city_id)
    if zone_type:
        stmt = stmt.where(ServiceZone.zone_type == zone_type)
    if is_active is not None:
        stmt = stmt.where(ServiceZone.is_active.is_(is_active))
    zones = (await db.execute(stmt)).scalars().all()
    return [serialize_zone(z) for z in zones]


@router.post("", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
async def create_zone(
    payload: ZoneCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a service zone with Shapely-validated polygon geometry (requires zone.manage + city access)."""
    await verify_city_access(current_user.id, payload.city_id, "zone.manage", db)

    city = (
        await db.execute(select(City).where(City.id == payload.city_id, City.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found")

    dup = (
        await db.execute(
            select(ServiceZone).where(
                ServiceZone.city_id == payload.city_id,
                ServiceZone.slug == payload.slug,
                ServiceZone.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Zone slug already exists in this city")

    boundary = None
    if payload.coordinates is not None:
        try:
            boundary = validate_and_build_polygon_ewkt(payload.coordinates)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    try:
        z_type = ZoneType(payload.zone_type)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid zone_type: {payload.zone_type}")

    zone = ServiceZone(
        city_id=payload.city_id,
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        boundary=boundary,
        is_active=payload.is_active,
        allows_pickup=payload.allows_pickup,
        allows_dropoff=payload.allows_dropoff,
        zone_type=z_type,
        operating_hours_start=payload.operating_hours_start,
        operating_hours_end=payload.operating_hours_end,
    )
    db.add(zone)
    await db.flush()

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.zone_manage,
        description=f"Created service zone '{zone.name}' in '{city.name}'",
        affected_entity_type="service_zone",
        affected_entity_id=zone.id,
        city_id=city.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(zone)
    return serialize_zone(zone)


@router.get("/{zone_id}", response_model=ZoneResponse)
async def get_zone(zone_id: UUID, db: AsyncSession = Depends(get_db)):
    """Get service zone details."""
    zone = (
        await db.execute(
            select(ServiceZone).where(ServiceZone.id == zone_id, ServiceZone.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not zone:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    return serialize_zone(zone)


@router.put("/{zone_id}", response_model=ZoneResponse)
async def update_zone(
    zone_id: UUID,
    payload: ZoneUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a service zone's metadata and/or polygon boundary."""
    zone = (
        await db.execute(
            select(ServiceZone).where(ServiceZone.id == zone_id, ServiceZone.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not zone:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")

    await verify_city_access(current_user.id, zone.city_id, "zone.manage", db)

    updates = payload.model_dump(exclude_unset=True)
    if "slug" in updates and updates["slug"] is not None:
        updates["slug"] = updates["slug"].strip().lower()
        dup = (
            await db.execute(
                select(ServiceZone).where(
                    ServiceZone.city_id == zone.city_id,
                    ServiceZone.slug == updates["slug"],
                    ServiceZone.id != zone.id,
                    ServiceZone.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Zone slug already exists in this city",
            )

    if "coordinates" in updates:
        coords = updates.pop("coordinates")
        if coords is None:
            zone.boundary = None
        else:
            try:
                zone.boundary = validate_and_build_polygon_ewkt(coords)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if "zone_type" in updates and updates["zone_type"] is not None:
        try:
            updates["zone_type"] = ZoneType(updates["zone_type"])
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid zone_type: {updates['zone_type']}")

    for field, val in updates.items():
        setattr(zone, field, val)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.zone_manage,
        description=f"Updated service zone '{zone.name}'",
        affected_entity_type="service_zone",
        affected_entity_id=zone.id,
        city_id=zone.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(zone)
    return serialize_zone(zone)


@router.delete("/{zone_id}")
async def delete_zone(
    zone_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete a service zone (requires zone.manage + city access)."""
    zone = (
        await db.execute(
            select(ServiceZone).where(ServiceZone.id == zone_id, ServiceZone.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not zone:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")

    await verify_city_access(current_user.id, zone.city_id, "zone.manage", db)

    zone.deleted_at = datetime.now(timezone.utc)
    zone.is_active = False

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.zone_manage,
        description=f"Soft-deleted service zone '{zone.name}'",
        affected_entity_type="service_zone",
        affected_entity_id=zone.id,
        city_id=zone.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return {"message": "Zone deleted", "zone_id": str(zone.id)}


@router.put("/{zone_id}/fare-policy", response_model=FareConfigResponse)
async def update_zone_fare_policy(
    zone_id: UUID,
    payload: CityFarePolicyUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a versioned zone-level FareConfiguration override."""
    zone = (
        await db.execute(
            select(ServiceZone).where(ServiceZone.id == zone_id, ServiceZone.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not zone:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")

    await verify_city_access(current_user.id, zone.city_id, "fare.update", db)

    now_utc = datetime.now(timezone.utc)
    prev_configs = (
        await db.execute(
            select(FareConfiguration).where(
                FareConfiguration.zone_id == zone_id,
                FareConfiguration.is_active.is_(True),
            )
        )
    ).scalars().all()
    for prev in prev_configs:
        prev.is_active = False
        prev.effective_until = now_utc

    new_cfg = FareConfiguration(
        city_id=zone.city_id,
        zone_id=zone_id,
        name=payload.name,
        base_fare_paise=payload.base_fare_paise,
        per_km_fare_paise=payload.per_km_fare_paise,
        minimum_fare_paise=payload.minimum_fare_paise,
        waiting_charge_per_min_paise=payload.waiting_charge_per_min_paise,
        cancellation_charge_paise=payload.cancellation_charge_paise,
        free_waiting_minutes=payload.free_waiting_minutes,
        is_active=True,
        effective_from=now_utc,
        created_by=current_user.id,
    )
    db.add(new_cfg)
    await db.flush()

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.fare_update,
        description=f"Updated zone fare override for '{zone.name}'",
        affected_entity_type="fare_configuration",
        affected_entity_id=new_cfg.id,
        city_id=zone.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(new_cfg)
    return new_cfg
