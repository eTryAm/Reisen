"""
Shared ride status normalization and passenger ride history query helpers.
"""

from datetime import datetime, timezone
import math
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.models.captain import Captain, Vehicle
from app.models.city import City, ServiceZone
from app.models.ride import (
    CancelledBy,
    Ride,
    RideRequest,
    RideRequestStatus,
    RideStatusHistory,
)
from app.models.user import User, UserProfile
from app.models.vehicle_category import VehicleCategory, resolve_category_slug_from_vehicle_type
from app.schemas.ride import (
    PaginatedRideHistoryResponse,
    RideCaptainSummary,
    RideHistoryItemResponse,
    RideRequestResponse,
)

ACTIVE_REQUEST_STATUSES = [
    RideRequestStatus.pending,
    RideRequestStatus.searching,
    RideRequestStatus.assigned,
    RideRequestStatus.captain_arrived,
    RideRequestStatus.in_progress,
]

CANCELLED_REQUEST_STATUSES = [
    RideRequestStatus.cancelled,
    RideRequestStatus.expired,
    RideRequestStatus.no_captain_found,
]


def normalize_ride_status(req: RideRequest, ride: Optional[Ride] = None) -> str:
    """Map internal RideRequestStatus + CancelledBy + snapshot flags into canonical uppercase status."""
    raw = req.status.value if hasattr(req.status, "value") else str(req.status)
    snap = req.fare_breakdown_snapshot or {}

    if raw == RideRequestStatus.assigned.value:
        if snap.get("captain_arriving"):
            return "CAPTAIN_ARRIVING"
        return "CAPTAIN_ASSIGNED"

    mapping = {
        RideRequestStatus.pending.value: "REQUESTED",
        RideRequestStatus.searching.value: "SEARCHING_CAPTAIN",
        RideRequestStatus.captain_arrived.value: "CAPTAIN_ARRIVED",
        RideRequestStatus.in_progress.value: "IN_PROGRESS",
        RideRequestStatus.completed.value: "COMPLETED",
        RideRequestStatus.expired.value: "EXPIRED",
        RideRequestStatus.no_captain_found.value: "NO_CAPTAIN_AVAILABLE",
    }
    if raw in mapping:
        return mapping[raw]

    if raw == RideRequestStatus.cancelled.value:
        if ride and ride.cancelled_by:
            cby = (
                ride.cancelled_by.value
                if hasattr(ride.cancelled_by, "value")
                else str(ride.cancelled_by)
            )
            if cby == CancelledBy.captain.value:
                return "CANCELLED_BY_CAPTAIN"
            if cby == CancelledBy.admin.value:
                return "CANCELLED_BY_ADMIN"
        snap_by = snap.get("cancelled_by")
        if snap_by == "captain":
            return "CANCELLED_BY_CAPTAIN"
        if snap_by == "admin":
            return "CANCELLED_BY_ADMIN"
        return "CANCELLED_BY_PASSENGER"

    return raw.upper()


async def _build_ride_captain_summary(
    db: AsyncSession, captain_id: UUID, preferred_category_slug: Optional[str] = None
) -> Optional[RideCaptainSummary]:
    row = (
        await db.execute(
            select(Captain, User, UserProfile)
            .join(User, User.id == Captain.user_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(Captain.id == captain_id)
        )
    ).first()
    if not row:
        return None
    captain, user, profile = row
    vehicles = (
        await db.execute(
            select(Vehicle)
            .where(Vehicle.captain_id == captain.id)
            .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
        )
    ).scalars().all()
    vehicle = next((v for v in vehicles if v.is_active), None) or (vehicles[0] if vehicles else None)
    if preferred_category_slug and vehicles:
        for candidate in vehicles:
            c_slug = resolve_category_slug_from_vehicle_type(candidate.vehicle_type)
            if c_slug == preferred_category_slug and candidate.is_active:
                vehicle = candidate
                break

    cat_slug = resolve_category_slug_from_vehicle_type(vehicle.vehicle_type) if vehicle else (preferred_category_slug or "bike")
    cat_obj = None
    if vehicle and getattr(vehicle, "vehicle_category_id", None):
        cat_obj = (
            await db.execute(select(VehicleCategory).where(VehicleCategory.id == vehicle.vehicle_category_id))
        ).scalar_one_or_none()
    if cat_obj is None:
        cat_obj = (
            await db.execute(select(VehicleCategory).where(VehicleCategory.slug == cat_slug))
        ).scalar_one_or_none()
    cat_name = cat_obj.display_name if cat_obj else (
        "E-Rickshaw" if cat_slug == "e_rickshaw" else cat_slug.replace("_", "-").title()
    )

    settings = get_settings()
    now_utc = datetime.now(timezone.utc)
    loc_updated = captain.location_updated_at
    if loc_updated is not None and loc_updated.tzinfo is None:
        loc_updated = loc_updated.replace(tzinfo=timezone.utc)
    is_stale = bool(
        loc_updated is not None
        and (now_utc - loc_updated).total_seconds() > settings.CAPTAIN_LOCATION_STALE_SECONDS
    )

    return RideCaptainSummary(
        id=captain.id,
        full_name=(profile.full_name if profile and profile.full_name else "Reisen Captain"),
        mobile_number=user.mobile_number,
        rating_average=captain.rating_average,
        total_rides=captain.total_rides,
        current_latitude=captain.current_latitude,
        current_longitude=captain.current_longitude,
        location_updated_at=loc_updated,
        is_location_stale=is_stale,
        vehicle_registration=vehicle.registration_number if vehicle else None,
        vehicle_make=vehicle.make if vehicle else None,
        vehicle_model=vehicle.model if vehicle else None,
        vehicle_color=vehicle.color if vehicle else None,
        vehicle_category_slug=cat_slug,
        vehicle_category_name=cat_name,
    )


async def serialize_ride_request(
    db: AsyncSession,
    req: RideRequest,
    ride: Optional[Ride] = None,
    route_coordinates: Optional[list[list[float]]] = None,
    include_passenger_otp: bool = False,
    redis: Any = None,
) -> RideRequestResponse:
    city_name = None
    if req.city_id:
        city_name = (
            await db.execute(select(City.name).where(City.id == req.city_id))
        ).scalar_one_or_none()

    pickup_zone_name = None
    if req.pickup_zone_id:
        pickup_zone_name = (
            await db.execute(select(ServiceZone.name).where(ServiceZone.id == req.pickup_zone_id))
        ).scalar_one_or_none()

    dest_zone_name = None
    if req.destination_zone_id:
        dest_zone_name = (
            await db.execute(select(ServiceZone.name).where(ServiceZone.id == req.destination_zone_id))
        ).scalar_one_or_none()

    snap = req.fare_breakdown_snapshot or {}
    req_cat_slug = getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike"
    req_cat_name = snap.get("vehicle_category_name") or (
        "E-Rickshaw" if req_cat_slug == "e_rickshaw" else req_cat_slug.replace("_", "-").title()
    )
    if getattr(req, "vehicle_category_id", None) and not snap.get("vehicle_category_name"):
        cat_row = (
            await db.execute(select(VehicleCategory).where(VehicleCategory.id == req.vehicle_category_id))
        ).scalar_one_or_none()
        if cat_row:
            req_cat_slug = cat_row.slug
            req_cat_name = cat_row.display_name

    coords = route_coordinates or snap.get("route_coordinates")
    status_str = normalize_ride_status(req, ride)

    start_otp = None
    if (
        include_passenger_otp
        and redis is not None
        and status_str in ("CAPTAIN_ASSIGNED", "CAPTAIN_ARRIVING", "CAPTAIN_ARRIVED")
    ):
        start_otp = await redis.get(f"ride_otp:{req.id}")

    captain_summary = None
    if ride is not None:
        captain_summary = await _build_ride_captain_summary(db, ride.captain_id, preferred_category_slug=req_cat_slug)

    return RideRequestResponse(
        id=req.id,
        ride_id=ride.id if ride else None,
        passenger_id=req.passenger_id,
        city_id=req.city_id,
        city_name=city_name,
        vehicle_category_id=getattr(req, "vehicle_category_id", None),
        vehicle_category_slug=req_cat_slug,
        vehicle_category_name=req_cat_name,
        pickup_zone_id=req.pickup_zone_id,
        pickup_zone_name=pickup_zone_name,
        destination_zone_id=req.destination_zone_id,
        destination_zone_name=dest_zone_name,
        pickup_latitude=req.pickup_latitude,
        pickup_longitude=req.pickup_longitude,
        pickup_address=req.pickup_address,
        destination_latitude=req.destination_latitude,
        destination_longitude=req.destination_longitude,
        destination_address=req.destination_address,
        estimated_distance_km=req.estimated_distance_km,
        estimated_duration_minutes=req.estimated_duration_minutes,
        estimated_fare_paise=req.estimated_fare_paise,
        final_fare_paise=ride.final_fare_paise if ride else None,
        fare_breakdown_snapshot=req.fare_breakdown_snapshot,
        route_coordinates=coords,
        status=status_str,
        start_otp=start_otp,
        captain=captain_summary,
        assigned_at=ride.assigned_at if ride else None,
        captain_arrived_at=ride.captain_arrived_at if ride else None,
        ride_started_at=ride.ride_started_at if ride else None,
        ride_completed_at=ride.ride_completed_at if ride else None,
        created_at=req.created_at,
        expires_at=req.expires_at,
    )


async def get_passenger_ride_history(
    db: AsyncSession,
    passenger_id: UUID,
    page: int = 1,
    size: int = 20,
    status_filter: Optional[str] = None,
) -> PaginatedRideHistoryResponse:
    """Return paginated RideRequest + Ride history for a passenger."""
    PickupZone = aliased(ServiceZone)
    DestZone = aliased(ServiceZone)

    base_filter = [RideRequest.passenger_id == passenger_id]
    if status_filter and status_filter.lower() != "all":
        sf = status_filter.lower()
        if sf == "active":
            base_filter.append(RideRequest.status.in_(ACTIVE_REQUEST_STATUSES))
        elif sf == "completed":
            base_filter.append(RideRequest.status == RideRequestStatus.completed)
        elif sf == "cancelled":
            base_filter.append(RideRequest.status.in_(CANCELLED_REQUEST_STATUSES))

    total = (
        await db.execute(select(func.count(RideRequest.id)).where(*base_filter))
    ).scalar() or 0

    stmt = (
        select(RideRequest, Ride, City.name, PickupZone.name, DestZone.name)
        .outerjoin(Ride, Ride.request_id == RideRequest.id)
        .outerjoin(City, City.id == RideRequest.city_id)
        .outerjoin(PickupZone, PickupZone.id == RideRequest.pickup_zone_id)
        .outerjoin(DestZone, DestZone.id == RideRequest.destination_zone_id)
        .where(*base_filter)
        .order_by(RideRequest.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    rows = (await db.execute(stmt)).all()

    items: list[RideHistoryItemResponse] = []
    for req, ride, city_name, pz_name, dz_name in rows:
        snap = req.fare_breakdown_snapshot or {}
        req_cat_slug = getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike"
        req_cat_name = snap.get("vehicle_category_name") or (
            "E-Rickshaw" if req_cat_slug == "e_rickshaw" else req_cat_slug.replace("_", "-").title()
        )
        cancel_reason = ride.cancel_reason if ride else snap.get("cancel_reason")
        cancelled_at = ride.cancelled_at if ride else None
        if cancelled_at is None and snap.get("cancelled_at"):
            cancelled_at = snap.get("cancelled_at")

        items.append(
            RideHistoryItemResponse(
                id=req.id,
                ride_id=ride.id if ride else None,
                status=normalize_ride_status(req, ride),
                city_name=city_name,
                vehicle_category_slug=req_cat_slug,
                vehicle_category_name=req_cat_name,
                pickup_zone_name=pz_name,
                destination_zone_name=dz_name,
                pickup_address=req.pickup_address,
                destination_address=req.destination_address,
                pickup_latitude=req.pickup_latitude,
                pickup_longitude=req.pickup_longitude,
                destination_latitude=req.destination_latitude,
                destination_longitude=req.destination_longitude,
                estimated_distance_km=req.estimated_distance_km,
                actual_distance_km=ride.actual_distance_km if ride else None,
                estimated_duration_minutes=req.estimated_duration_minutes,
                actual_duration_minutes=ride.actual_duration_minutes if ride else None,
                estimated_fare_paise=req.estimated_fare_paise,
                final_fare_paise=ride.final_fare_paise if ride else None,
                cancel_reason=cancel_reason,
                created_at=req.created_at,
                ride_completed_at=ride.ride_completed_at if ride else None,
                cancelled_at=cancelled_at,
            )
        )

    pages = max(1, math.ceil(total / size)) if total > 0 else 1
    return PaginatedRideHistoryResponse(
        items=items,
        total=int(total),
        page=page,
        size=size,
        pages=pages,
    )


async def expire_and_collect_stale_requests(
    db: AsyncSession, passenger_id: Optional[UUID] = None
) -> list[dict[str, Any]]:
    """Transition expired pending/searching RideRequests to `expired` and return expired descriptors."""
    now_utc = datetime.now(timezone.utc)
    stmt = select(RideRequest).where(
        RideRequest.status.in_([RideRequestStatus.pending, RideRequestStatus.searching]),
        RideRequest.expires_at.is_not(None),
    )
    if passenger_id is not None:
        stmt = stmt.where(RideRequest.passenger_id == passenger_id)

    rows = (await db.execute(stmt)).scalars().all()
    expired_items: list[dict[str, Any]] = []
    for req in rows:
        exp = req.expires_at
        if exp is None:
            continue
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        else:
            exp = exp.astimezone(timezone.utc)
        if exp <= now_utc:
            prev = req.status.value if hasattr(req.status, "value") else str(req.status)
            req.status = RideRequestStatus.expired
            db.add(
                RideStatusHistory(
                    ride_request_id=req.id,
                    previous_status=prev,
                    new_status=RideRequestStatus.expired.value,
                    changed_by_system=True,
                )
            )
            expired_items.append(
                {
                    "request_id": req.id,
                    "passenger_id": req.passenger_id,
                    "city_id": req.city_id,
                }
            )
    if expired_items:
        await db.flush()
    return expired_items


async def expire_stale_searching_requests(
    db: AsyncSession, passenger_id: Optional[UUID] = None
) -> int:
    """Transition expired pending/searching RideRequests to `expired` so passengers never get stuck."""
    expired = await expire_and_collect_stale_requests(db, passenger_id=passenger_id)
    return len(expired)
