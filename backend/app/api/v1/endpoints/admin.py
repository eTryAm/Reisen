"""Admin operations, City Admin listings, Roles, Users, and Audit Log endpoints."""

import csv
from datetime import datetime, timezone
import io
import math
from pathlib import Path
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import redis.asyncio as aioredis
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import get_accessible_city_ids, require_admin, require_permission, verify_city_access, verify_city_read_access
from app.core.redis import get_redis
from app.core.security import hash_password
from app.models.audit import AdminActionType, AdminActivityLog
from app.models.captain import Captain, CaptainDocument, CaptainStatus, DocumentStatus, Vehicle
from app.models.city import City, ServiceZone
from app.models.financial import CashCollection
from app.models.passenger import Passenger
from app.models.promotion import DiscountType, Promotion
from app.models.ride import CancelledBy, Ride, RideRequest, RideRequestStatus, RideStatusHistory
from app.models.user import Role, User, UserProfile, UserType
from app.models.vehicle_category import VehicleCategory, resolve_category_slug_from_vehicle_type
from app.schemas.captain import (
    AdminCaptainResponse,
    CaptainDocumentResponse,
    CaptainRejectRequest,
    CaptainResponse,
    DocumentReviewRequest,
    VehicleReviewRequest,
)
from app.schemas.city import CityCreate, CityDetailResponse
from app.schemas.passenger import PassengerResponse
from app.schemas.site_settings import AdminSiteSettingsResponse, AdminSiteSettingsUpdate
from app.services.audit_service import record_admin_action, record_audit_log
from app.services.push import (
    cancel_pending_ride_offer_pushes,
    deactivate_user_subscriptions,
    enqueue_customer_ride_status_push,
    notify_push_worker,
)
from app.services.city_service import (
    build_city_detail,
    create_city_with_defaults,
    list_admin_cities_for_user,
)
from app.services.notification_service import create_and_push_notification
from app.services.ride_engine_service import build_captain_detail, get_online_captain_user_ids_in_city
from app.services.ride_query_service import expire_stale_searching_requests
from app.services.site_settings_service import (
    build_admin_site_settings,
    get_or_create_platform_settings,
)
from app.websockets.manager import ws_manager

router = APIRouter()
settings = get_settings()


async def _compute_dashboard_stats(
    current_user: User,
    db: AsyncSession,
    city_id: Optional[UUID] = None,
) -> dict:
    """Compute real database metrics for AdminDashboardStats, respecting city scope."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)
        scoped_cities: Optional[set[UUID]] = {city_id}
    else:
        scoped_cities = accessible

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    total_passengers = (await db.execute(select(func.count(Passenger.id)))).scalar() or 0

    cap_filter = []
    if scoped_cities is not None:
        cap_filter.append(Captain.city_id.in_(scoped_cities) if scoped_cities else Captain.id.is_(None))

    total_captains = (
        await db.execute(select(func.count(Captain.id)).where(*cap_filter))
    ).scalar() or 0
    approved_captains = (
        await db.execute(
            select(func.count(Captain.id)).where(*cap_filter, Captain.status == CaptainStatus.approved)
        )
    ).scalar() or 0
    pending_approvals = (
        await db.execute(
            select(func.count(Captain.id)).where(
                *cap_filter, Captain.status == CaptainStatus.pending_verification
            )
        )
    ).scalar() or 0
    online_captains = (
        await db.execute(select(func.count(Captain.id)).where(*cap_filter, Captain.is_online.is_(True)))
    ).scalar() or 0
    available_captains_count = (
        await db.execute(
            select(func.count(Captain.id)).where(
                *cap_filter, Captain.is_online.is_(True), Captain.is_available.is_(True)
            )
        )
    ).scalar() or 0
    outstanding_settlements_paise = (
        await db.execute(
            select(func.coalesce(func.sum(Captain.outstanding_dues_paise), 0)).where(*cap_filter)
        )
    ).scalar() or 0

    ride_city_filter = []
    if scoped_cities is not None:
        ride_city_filter.append(
            RideRequest.city_id.in_(scoped_cities) if scoped_cities else RideRequest.id.is_(None)
        )

    total_rides = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(*ride_city_filter)
        )
    ).scalar() or 0
    active_rides = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                *ride_city_filter,
                RideRequest.status.in_(
                    [
                        RideRequestStatus.assigned,
                        RideRequestStatus.captain_arrived,
                        RideRequestStatus.in_progress,
                    ]
                ),
            )
        )
    ).scalar() or 0
    pending_requests_count = (
        await db.execute(
            select(func.count(RideRequest.id)).where(
                *ride_city_filter,
                RideRequest.status.in_([RideRequestStatus.pending, RideRequestStatus.searching]),
            )
        )
    ).scalar() or 0
    completed_today = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                *ride_city_filter,
                RideRequest.status == RideRequestStatus.completed,
                Ride.ride_completed_at >= today_start,
            )
        )
    ).scalar() or 0
    cancelled_today = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                *ride_city_filter,
                RideRequest.status == RideRequestStatus.cancelled,
                Ride.cancelled_at >= today_start,
            )
        )
    ).scalar() or 0

    total_fare_today_paise = (
        await db.execute(
            select(func.coalesce(func.sum(Ride.final_fare_paise), 0))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                *ride_city_filter,
                RideRequest.status == RideRequestStatus.completed,
                Ride.ride_completed_at >= today_start,
            )
        )
    ).scalar() or 0

    platform_commission_today_paise = (
        await db.execute(
            select(func.coalesce(func.sum(CashCollection.commission_paise), 0))
            .join(Ride, Ride.id == CashCollection.ride_id)
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(*ride_city_filter, CashCollection.collected_at >= today_start)
        )
    ).scalar() or 0

    city_filter = [
        City.is_active.is_(True),
        City.is_operationally_authorized.is_(True),
        City.deleted_at.is_(None),
    ]
    if scoped_cities is not None:
        city_filter.append(City.id.in_(scoped_cities) if scoped_cities else City.id.is_(None))
    active_cities = (await db.execute(select(func.count(City.id)).where(*city_filter))).scalar() or 0

    return {
        "total_passengers": int(total_passengers),
        "total_captains": int(total_captains),
        "approved_captains": int(approved_captains),
        "pending_approvals": int(pending_approvals),
        "online_captains": int(online_captains),
        "available_captains_count": int(available_captains_count),
        "total_rides": int(total_rides),
        "active_rides": int(active_rides),
        "pending_requests_count": int(pending_requests_count),
        "completed_today": int(completed_today),
        "cancelled_today": int(cancelled_today),
        "platform_commission_today_paise": int(platform_commission_today_paise),
        "total_fare_today_paise": int(total_fare_today_paise),
        "outstanding_settlements_paise": int(outstanding_settlements_paise),
        "active_cities": int(active_cities),
    }


@router.get("/dashboard")
async def admin_dashboard(
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Platform statistics overview for admins."""
    return await _compute_dashboard_stats(current_user, db, city_id=city_id)


@router.get("/dashboard/stats")
async def admin_dashboard_stats(
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Detailed platform statistics endpoint consumed by the Admin dashboard UI."""
    return await _compute_dashboard_stats(current_user, db, city_id=city_id)


@router.get("/rides/live")
async def admin_live_rides(
    city_id: Optional[UUID] = Query(None),
    vehicle_category_slug: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List live / active ride requests and rides, scoped to accessible cities & optional vehicle category."""
    await expire_stale_searching_requests(db)
    accessible = await get_accessible_city_ids(current_user.id, db)
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)
        scoped_cities: Optional[set[UUID]] = {city_id}
    else:
        scoped_cities = accessible

    live_statuses = [
        RideRequestStatus.pending,
        RideRequestStatus.searching,
        RideRequestStatus.assigned,
        RideRequestStatus.captain_arrived,
        RideRequestStatus.in_progress,
    ]
    filters = [RideRequest.status.in_(live_statuses)]
    if vehicle_category_slug and vehicle_category_slug.strip().lower() != "all":
        norm_cat = resolve_category_slug_from_vehicle_type(vehicle_category_slug)
        filters.append(func.coalesce(RideRequest.vehicle_category_slug, "bike") == norm_cat)
    if scoped_cities is not None:
        if not scoped_cities:
            return {"items": [], "total": 0, "page": page, "size": size, "pages": 0}
        filters.append(RideRequest.city_id.in_(scoped_cities))

    total = (await db.execute(select(func.count(RideRequest.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * size
    rows = (
        await db.execute(
            select(RideRequest, Ride, City, VehicleCategory)
            .outerjoin(Ride, Ride.request_id == RideRequest.id)
            .outerjoin(City, City.id == RideRequest.city_id)
            .outerjoin(VehicleCategory, VehicleCategory.id == RideRequest.vehicle_category_id)
            .where(*filters)
            .order_by(RideRequest.created_at.desc())
            .offset(offset)
            .limit(size)
        )
    ).all()

    status_map = {
        RideRequestStatus.pending.value: "REQUESTED",
        RideRequestStatus.searching.value: "SEARCHING_CAPTAIN",
        RideRequestStatus.assigned.value: "CAPTAIN_ASSIGNED",
        RideRequestStatus.captain_arrived.value: "CAPTAIN_ARRIVED",
        RideRequestStatus.in_progress.value: "IN_PROGRESS",
        RideRequestStatus.completed.value: "COMPLETED",
        RideRequestStatus.cancelled.value: "CANCELLED_BY_ADMIN",
        RideRequestStatus.expired.value: "EXPIRED",
        RideRequestStatus.no_captain_found.value: "NO_CAPTAIN_AVAILABLE",
    }

    items = []
    passenger_ids = {req.passenger_id for req, _, _, _ in rows}
    captain_ids = {ride.captain_id for _, ride, _, _ in rows if ride and ride.captain_id}

    passenger_names: dict[UUID, str] = {}
    if passenger_ids:
        p_rows = (
            await db.execute(
                select(Passenger.id, UserProfile.full_name, User.mobile_number)
                .join(User, User.id == Passenger.user_id)
                .outerjoin(UserProfile, UserProfile.user_id == User.id)
                .where(Passenger.id.in_(passenger_ids))
            )
        ).all()
        for pid, fname, mobile in p_rows:
            passenger_names[pid] = fname or mobile or "Passenger"

    captain_names: dict[UUID, str] = {}
    if captain_ids:
        c_rows = (
            await db.execute(
                select(Captain.id, UserProfile.full_name, User.mobile_number)
                .join(User, User.id == Captain.user_id)
                .outerjoin(UserProfile, UserProfile.user_id == User.id)
                .where(Captain.id.in_(captain_ids))
            )
        ).all()
        for cid, fname, mobile in c_rows:
            captain_names[cid] = fname or mobile or "Captain"

    for req, ride, city, cat in rows:
        raw_status = req.status.value if hasattr(req.status, "value") else str(req.status)
        snap = req.fare_breakdown_snapshot or {}
        cat_slug = getattr(req, "vehicle_category_slug", None) or (cat.slug if cat else None) or "bike"
        cat_name = (
            cat.display_name
            if cat
            else snap.get("vehicle_category_name")
            or ("E-Rickshaw" if cat_slug == "e_rickshaw" else cat_slug.replace("_", "-").title())
        )
        items.append(
            {
                "id": str(ride.id if ride else req.id),
                "request_id": str(req.id),
                "passenger_id": str(req.passenger_id),
                "passenger_name": passenger_names.get(req.passenger_id),
                "captain_id": str(ride.captain_id) if ride else None,
                "captain_name": captain_names.get(ride.captain_id) if ride and ride.captain_id else None,
                "city_name": city.name if city else None,
                "vehicle_category_slug": cat_slug,
                "vehicle_category_name": cat_name,
                "pickup_address": req.pickup_address or f"{req.pickup_latitude:.4f}, {req.pickup_longitude:.4f}",
                "destination_address": req.destination_address
                or f"{req.destination_latitude:.4f}, {req.destination_longitude:.4f}",
                "pickup_latitude": req.pickup_latitude,
                "pickup_longitude": req.pickup_longitude,
                "destination_latitude": req.destination_latitude,
                "destination_longitude": req.destination_longitude,
                "status": status_map.get(raw_status, raw_status.upper()),
                "distance_km": req.estimated_distance_km,
                "duration_minutes": req.estimated_duration_minutes,
                "assigned_at": ride.assigned_at.isoformat() if ride and ride.assigned_at else None,
                "ride_started_at": ride.ride_started_at.isoformat() if ride and ride.ride_started_at else None,
                "final_fare_paise": (ride.final_fare_paise if ride and ride.final_fare_paise is not None else req.estimated_fare_paise) or 0,
                "created_at": req.created_at.isoformat(),
            }
        )

    return {
        "items": items,
        "total": int(total),
        "page": page,
        "size": size,
        "pages": math.ceil(total / size) if total > 0 else 0,
    }


@router.get("/rides")
async def admin_list_all_rides(
    city_id: Optional[UUID] = Query(None),
    vehicle_category_slug: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all rides (live + completed + cancelled) filtered by city, status, and vehicle category."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)
        scoped_cities: Optional[set[UUID]] = {city_id}
    else:
        scoped_cities = accessible

    filters = []
    if vehicle_category_slug and vehicle_category_slug.strip().lower() != "all":
        norm_cat = resolve_category_slug_from_vehicle_type(vehicle_category_slug)
        filters.append(func.coalesce(RideRequest.vehicle_category_slug, "bike") == norm_cat)
    if status_filter and status_filter.strip().lower() != "all":
        sf = status_filter.strip().lower()
        if sf == "active":
            filters.append(
                RideRequest.status.in_(
                    [
                        RideRequestStatus.pending,
                        RideRequestStatus.searching,
                        RideRequestStatus.assigned,
                        RideRequestStatus.captain_arrived,
                        RideRequestStatus.in_progress,
                    ]
                )
            )
        elif sf == "completed":
            filters.append(RideRequest.status == RideRequestStatus.completed)
        elif sf == "cancelled":
            filters.append(
                RideRequest.status.in_(
                    [RideRequestStatus.cancelled, RideRequestStatus.expired, RideRequestStatus.no_captain_found]
                )
            )

    if scoped_cities is not None:
        if not scoped_cities:
            return {"items": [], "total": 0, "page": page, "size": size, "pages": 0}
        filters.append(RideRequest.city_id.in_(scoped_cities))

    total = (await db.execute(select(func.count(RideRequest.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * size
    rows = (
        await db.execute(
            select(RideRequest, Ride, City, VehicleCategory)
            .outerjoin(Ride, Ride.request_id == RideRequest.id)
            .outerjoin(City, City.id == RideRequest.city_id)
            .outerjoin(VehicleCategory, VehicleCategory.id == RideRequest.vehicle_category_id)
            .where(*filters)
            .order_by(RideRequest.created_at.desc())
            .offset(offset)
            .limit(size)
        )
    ).all()

    passenger_ids = {req.passenger_id for req, _, _, _ in rows}
    captain_ids = {ride.captain_id for _, ride, _, _ in rows if ride and ride.captain_id}

    passenger_names: dict[UUID, str] = {}
    if passenger_ids:
        p_rows = (
            await db.execute(
                select(Passenger.id, UserProfile.full_name, User.mobile_number)
                .join(User, User.id == Passenger.user_id)
                .outerjoin(UserProfile, UserProfile.user_id == User.id)
                .where(Passenger.id.in_(passenger_ids))
            )
        ).all()
        for pid, fname, mobile in p_rows:
            passenger_names[pid] = fname or mobile or "Passenger"

    captain_names: dict[UUID, str] = {}
    if captain_ids:
        c_rows = (
            await db.execute(
                select(Captain.id, UserProfile.full_name, User.mobile_number)
                .join(User, User.id == Captain.user_id)
                .outerjoin(UserProfile, UserProfile.user_id == User.id)
                .where(Captain.id.in_(captain_ids))
            )
        ).all()
        for cid, fname, mobile in c_rows:
            captain_names[cid] = fname or mobile or "Captain"

    status_map = {
        RideRequestStatus.pending.value: "REQUESTED",
        RideRequestStatus.searching.value: "SEARCHING_CAPTAIN",
        RideRequestStatus.assigned.value: "CAPTAIN_ASSIGNED",
        RideRequestStatus.captain_arrived.value: "CAPTAIN_ARRIVED",
        RideRequestStatus.in_progress.value: "IN_PROGRESS",
        RideRequestStatus.completed.value: "COMPLETED",
        RideRequestStatus.cancelled.value: "CANCELLED_BY_ADMIN",
        RideRequestStatus.expired.value: "EXPIRED",
        RideRequestStatus.no_captain_found.value: "NO_CAPTAIN_AVAILABLE",
    }

    items = []
    for req, ride, city, cat in rows:
        raw_status = req.status.value if hasattr(req.status, "value") else str(req.status)
        snap = req.fare_breakdown_snapshot or {}
        cat_slug = getattr(req, "vehicle_category_slug", None) or (cat.slug if cat else None) or "bike"
        cat_name = (
            cat.display_name
            if cat
            else snap.get("vehicle_category_name")
            or ("E-Rickshaw" if cat_slug == "e_rickshaw" else cat_slug.replace("_", "-").title())
        )
        items.append(
            {
                "id": str(ride.id if ride else req.id),
                "request_id": str(req.id),
                "passenger_id": str(req.passenger_id),
                "passenger_name": passenger_names.get(req.passenger_id),
                "captain_id": str(ride.captain_id) if ride else None,
                "captain_name": captain_names.get(ride.captain_id) if ride and ride.captain_id else None,
                "city_name": city.name if city else None,
                "vehicle_category_slug": cat_slug,
                "vehicle_category_name": cat_name,
                "pickup_address": req.pickup_address or f"{req.pickup_latitude:.4f}, {req.pickup_longitude:.4f}",
                "destination_address": req.destination_address
                or f"{req.destination_latitude:.4f}, {req.destination_longitude:.4f}",
                "pickup_latitude": req.pickup_latitude,
                "pickup_longitude": req.pickup_longitude,
                "destination_latitude": req.destination_latitude,
                "destination_longitude": req.destination_longitude,
                "status": status_map.get(raw_status, raw_status.upper()),
                "distance_km": (ride.actual_distance_km if ride and ride.actual_distance_km is not None else req.estimated_distance_km),
                "duration_minutes": (ride.actual_duration_minutes if ride and ride.actual_duration_minutes is not None else req.estimated_duration_minutes),
                "assigned_at": ride.assigned_at.isoformat() if ride and ride.assigned_at else None,
                "ride_started_at": ride.ride_started_at.isoformat() if ride and ride.ride_started_at else None,
                "final_fare_paise": (ride.final_fare_paise if ride and ride.final_fare_paise is not None else req.estimated_fare_paise) or 0,
                "created_at": req.created_at.isoformat(),
            }
        )

    return {
        "items": items,
        "total": int(total),
        "page": page,
        "size": size,
        "pages": math.ceil(total / size) if total > 0 else 0,
    }


@router.get("/cities", response_model=List[CityDetailResponse])
async def admin_list_cities(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all non-deleted cities accessible to the current admin."""
    return await list_admin_cities_for_user(current_user, db)


@router.post("/cities", response_model=CityDetailResponse, status_code=status.HTTP_201_CREATED)
async def admin_create_city(
    payload: CityCreate,
    request: Request,
    current_user: User = Depends(require_permission("city.create", global_only=True)),
    db: AsyncSession = Depends(get_db),
):
    """Create a new city (global city.create permission). Starts inactive & unauthorized."""
    ip = request.client.host if request.client else None
    city = await create_city_with_defaults(payload, current_user, db, ip_address=ip)
    return await build_city_detail(city, db)


@router.get("/roles")
async def list_roles(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all RBAC roles."""
    roles = (await db.execute(select(Role).order_by(Role.name.asc()))).scalars().all()
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "description": r.description,
            "is_system_role": r.is_system_role,
        }
        for r in roles
    ]


@router.get("/users")
async def list_admin_users(
    email: Optional[str] = Query(None),
    user_type: Optional[UserType] = Query(UserType.admin),
    current_user: User = Depends(require_permission("admin.manage")),
    db: AsyncSession = Depends(get_db),
):
    """List users (defaults to admin accounts) for role assignment UI."""
    stmt = (
        select(User, UserProfile)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(User.deleted_at.is_(None))
    )
    if user_type is not None:
        stmt = stmt.where(User.user_type == user_type)
    if email:
        stmt = stmt.where(User.email.ilike(f"%{email}%"))
    rows = (await db.execute(stmt.order_by(User.created_at.desc()).limit(100))).all()
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "mobile_number": u.mobile_number,
            "full_name": prof.full_name if prof else None,
            "user_type": u.user_type.value if hasattr(u.user_type, "value") else str(u.user_type),
            "is_active": u.is_active,
        }
        for u, prof in rows
    ]


@router.get("/activity-logs")
async def list_activity_logs(
    city_id: Optional[UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List admin activity audit trail scoped to accessible cities."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    stmt = (
        select(AdminActivityLog, User.email, UserProfile.full_name)
        .outerjoin(User, User.id == AdminActivityLog.admin_user_id)
        .outerjoin(UserProfile, UserProfile.user_id == AdminActivityLog.admin_user_id)
        .order_by(AdminActivityLog.created_at.desc())
    )
    if city_id:
        await verify_city_read_access(current_user.id, city_id, db)
        stmt = stmt.where(AdminActivityLog.city_id == city_id)
    elif accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(AdminActivityLog.city_id.in_(accessible))
    rows = (await db.execute(stmt.offset(skip).limit(limit))).all()
    return [
        {
            "id": str(log.id),
            "admin_user_id": str(log.admin_user_id),
            "admin_name": full_name or email,
            "action_type": log.action_type.value if hasattr(log.action_type, "value") else str(log.action_type),
            "description": log.description,
            "affected_entity_type": log.affected_entity_type,
            "affected_entity_id": str(log.affected_entity_id) if log.affected_entity_id else None,
            "city_id": str(log.city_id) if log.city_id else None,
            "metadata": log.metadata_,
            "ip_address": log.ip_address,
            "created_at": log.created_at.isoformat(),
        }
        for log, email, full_name in rows
    ]


@router.get("/captains", response_model=List[AdminCaptainResponse])
async def list_captains(
    status_filter: Optional[CaptainStatus] = Query(None, alias="status"),
    city_id: Optional[UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List enriched captain profiles with documents, vehicles, and city info."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    stmt = select(Captain).order_by(Captain.created_at.desc())
    if status_filter:
        stmt = stmt.where(Captain.status == status_filter)
    if city_id:
        await verify_city_read_access(current_user.id, city_id, db)
        stmt = stmt.where(Captain.city_id == city_id)
    elif accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(Captain.city_id.in_(accessible))

    captains = (await db.execute(stmt.offset(skip).limit(limit))).scalars().all()
    return [await build_captain_detail(c, db, include_admin_fields=True) for c in captains]


@router.get("/captains/{captain_id}/documents/{doc_id}/file")
async def download_captain_document_file(
    captain_id: UUID,
    doc_id: UUID,
    current_user: User = Depends(require_permission("captain.approve")),
    db: AsyncSession = Depends(get_db),
):
    """Stream an uploaded captain KYC/vehicle file securely to an authorized admin (DB-backed + disk fallback)."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(current_user.id, captain.city_id, "captain.approve", db)

    doc = (
        await db.execute(
            select(CaptainDocument).where(
                CaptainDocument.id == doc_id,
                CaptainDocument.captain_id == captain_id,
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document record not found")

    raw_disp_name = Path(doc.file_name or "document").name.replace('"', "").replace("\n", "")
    safe_disp_name = raw_disp_name.encode("ascii", "ignore").decode("ascii").strip() or "document"
    media_type = doc.mime_type or "application/octet-stream"

    if doc.file_data is not None:
        return Response(
            content=bytes(doc.file_data),
            media_type=media_type,
            headers={
                "Content-Disposition": f'inline; filename="{safe_disp_name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, max-age=300",
            },
        )

    if doc.file_url:
        upload_root = Path(settings.UPLOAD_DIR).resolve()
        target_path = Path(doc.file_url).resolve()
        if target_path.is_relative_to(upload_root) and target_path.is_file():
            return FileResponse(
                path=target_path,
                media_type=media_type,
                filename=safe_disp_name,
            )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Document file is unavailable (legacy upload before persistent DB storage — ask Captain to re-upload).",
    )


@router.post("/captains/{captain_id}/documents/{doc_id}/review", response_model=CaptainDocumentResponse)
async def review_captain_document(
    captain_id: UUID,
    doc_id: UUID,
    payload: DocumentReviewRequest,
    request: Request,
    current_user: User = Depends(require_permission("captain.approve")),
    db: AsyncSession = Depends(get_db),
):
    """Approve or reject a specific captain KYC/vehicle document."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(current_user.id, captain.city_id, "captain.approve", db)

    doc = (
        await db.execute(
            select(CaptainDocument).where(
                CaptainDocument.id == doc_id,
                CaptainDocument.captain_id == captain_id,
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    if payload.status not in (DocumentStatus.approved.value, DocumentStatus.rejected.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document review status must be 'approved' or 'rejected'",
        )

    doc.status = DocumentStatus(payload.status)
    doc.rejection_reason = payload.rejection_reason if payload.status == DocumentStatus.rejected.value else None
    doc.reviewed_by = current_user.id
    doc.reviewed_at = datetime.now(timezone.utc)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.other,
        description=f"Reviewed captain document {doc.document_type} -> {payload.status}",
        affected_entity_type="captain_document",
        affected_entity_id=doc.id,
        city_id=captain.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(doc)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    return doc


async def _finalize_captain_status_change(
    db: AsyncSession,
    *,
    captain: Captain,
    admin_user_id: UUID,
    status_str: str,
    action_type: AdminActionType,
    description: str,
    notif_subject: str,
    notif_body: str,
    metadata: Optional[dict] = None,
    ip_address: Optional[str] = None,
) -> AdminCaptainResponse:
    """Persist audit log + notification, commit, then emit live WebSocket updates."""
    await record_admin_action(
        db=db,
        admin_user_id=admin_user_id,
        action_type=action_type,
        description=description,
        affected_entity_type="captain",
        affected_entity_id=captain.id,
        city_id=captain.city_id,
        metadata=metadata,
        ip_address=ip_address,
    )
    notif = await create_and_push_notification(
        db,
        user_id=captain.user_id,
        subject=notif_subject,
        body=notif_body,
        metadata={"captain_id": str(captain.id), "status": status_str},
        commit=False,
        push_ws=False,
    )
    # Build detail BEFORE commit/push; commit ensures subsequent WS-triggered GETs see committed state
    detail = await build_captain_detail(captain, db, include_admin_fields=True)
    await db.commit()

    await ws_manager.send_to_user(
        captain.user_id,
        {"type": "captain_status_updated", "captain_id": str(captain.id), "status": status_str},
    )
    await ws_manager.send_to_user(
        captain.user_id,
        {
            "type": "notification",
            "id": str(notif.id),
            "subject": notif_subject,
            "body": notif_body,
            "channel": notif.channel.value,
            "created_at": notif.created_at.isoformat(),
        },
    )
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id), "status": status_str}
    )
    return detail


@router.post("/captains/{captain_id}/approve", response_model=AdminCaptainResponse)
async def approve_captain(
    captain_id: UUID,
    request: Request,
    current_user: User = Depends(require_permission("captain.approve")),
    db: AsyncSession = Depends(get_db),
):
    """Approve a pending captain (auto-approving submitted minimal KYC docs) and notify via WebSocket."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(current_user.id, captain.city_id, "captain.approve", db)

    cap_user = (
        await db.execute(select(User).where(User.id == captain.user_id, User.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if not cap_user or not cap_user.mobile_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Captain must add a 10-digit mobile number before approval so riders and captains can call at pickup.",
        )

    now_utc = datetime.now(timezone.utc)
    captain.status = CaptainStatus.approved

    # Auto-approve any submitted/under_review KYC docs so 1-click minimal verification works smoothly
    pending_docs = (
        await db.execute(
            select(CaptainDocument).where(
                CaptainDocument.captain_id == captain.id,
                CaptainDocument.status.in_([DocumentStatus.submitted, DocumentStatus.under_review]),
            )
        )
    ).scalars().all()
    for doc in pending_docs:
        doc.status = DocumentStatus.approved
        doc.rejection_reason = None
        doc.reviewed_by = current_user.id
        doc.reviewed_at = now_utc

    # Auto-approve any pending vehicles on initial/repeat captain approval
    cap_vehicles = (
        await db.execute(
            select(Vehicle)
            .where(Vehicle.captain_id == captain.id)
            .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
        )
    ).scalars().all()
    for v in cap_vehicles:
        if getattr(v, "approval_status", "pending_verification") == "pending_verification":
            v.approval_status = "approved"
            v.rejection_reason = None
            v.approved_by = current_user.id
            v.approved_at = now_utc
    if cap_vehicles and not any(v.is_active and v.approval_status == "approved" for v in cap_vehicles):
        first_approved = next((v for v in cap_vehicles if v.approval_status == "approved"), None)
        if first_approved:
            first_approved.is_active = True

    return await _finalize_captain_status_change(
        db,
        captain=captain,
        admin_user_id=current_user.id,
        status_str="approved",
        action_type=AdminActionType.captain_approve,
        description=f"Approved captain {captain.id}",
        notif_subject="Captain Account Approved",
        notif_body="Congratulations! Your Reisen Captain account has been approved. You can now go online and accept rides.",
        ip_address=request.client.host if request.client else None,
    )


@router.post("/captains/{captain_id}/vehicles/{vehicle_id}/review", response_model=AdminCaptainResponse)
async def review_captain_vehicle(
    captain_id: UUID,
    vehicle_id: UUID,
    payload: VehicleReviewRequest,
    request: Request,
    current_user: User = Depends(require_permission("captain.approve")),
    db: AsyncSession = Depends(get_db),
):
    """Approve or reject a specific captain vehicle / category addition."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(current_user.id, captain.city_id, "captain.approve", db)

    if payload.status not in ("approved", "rejected"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Status must be approved or rejected")
    if payload.status == "rejected" and not (payload.rejection_reason or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rejection reason is required")

    vehicles = (
        await db.execute(select(Vehicle).where(Vehicle.captain_id == captain.id))
    ).scalars().all()
    vehicle = next((v for v in vehicles if v.id == vehicle_id), None)
    if not vehicle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")

    now_utc = datetime.now(timezone.utc)
    old_status = getattr(vehicle, "approval_status", "pending_verification")
    vehicle.approval_status = payload.status
    if payload.status == "approved":
        vehicle.rejection_reason = None
        vehicle.approved_by = current_user.id
        vehicle.approved_at = now_utc
        if not any(v.is_active for v in vehicles):
            vehicle.is_active = True
    else:
        vehicle.rejection_reason = payload.rejection_reason.strip() if payload.rejection_reason else None
        vehicle.is_active = False

    await record_audit_log(
        db,
        user_id=current_user.id,
        action=f"captain_vehicle_{payload.status}",
        resource_type="vehicle",
        resource_id=str(vehicle.id),
        old_value={"approval_status": old_status},
        new_value={"approval_status": vehicle.approval_status, "rejection_reason": vehicle.rejection_reason},
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.captain_approve if payload.status == "approved" else AdminActionType.captain_reject,
        description=f"{payload.status.title()} vehicle {vehicle.registration_number} for captain {captain.id}",
        affected_entity_type="vehicle",
        affected_entity_id=vehicle.id,
        city_id=captain.city_id,
        ip_address=request.client.host if request.client else None,
    )

    cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
    notif = await create_and_push_notification(
        db,
        user_id=captain.user_id,
        subject=f"Vehicle {vehicle.registration_number} {payload.status.title()}",
        body=(
            f"Your vehicle {vehicle.registration_number} has been approved and can now be activated on your profile."
            if payload.status == "approved"
            else f"Your vehicle {vehicle.registration_number} was rejected: {vehicle.rejection_reason}"
        ),
        metadata={"captain_id": str(captain.id), "vehicle_id": str(vehicle.id), "status": payload.status},
        commit=False,
        push_ws=False,
    )
    detail = await build_captain_detail(captain, db, include_admin_fields=True)
    await db.commit()

    await ws_manager.send_to_user(
        captain.user_id,
        {"type": "captain_status_updated", "captain_id": str(captain.id), "status": cap_status},
    )
    await ws_manager.send_to_user(
        captain.user_id,
        {
            "type": "notification",
            "id": str(notif.id),
            "subject": notif.subject,
            "body": notif.body,
            "channel": notif.channel.value,
            "created_at": notif.created_at.isoformat(),
        },
    )
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id), "status": cap_status}
    )
    return detail


@router.post("/captains/{captain_id}/reject", response_model=AdminCaptainResponse)
async def reject_captain(
    captain_id: UUID,
    payload: CaptainRejectRequest,
    request: Request,
    current_user: User = Depends(require_permission("captain.approve")),
    db: AsyncSession = Depends(get_db),
):
    """Reject a captain application and notify via WebSocket."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(current_user.id, captain.city_id, "captain.approve", db)

    captain.status = CaptainStatus.rejected
    captain.is_online = False
    captain.is_available = False
    await deactivate_user_subscriptions(
        db,
        user_id=captain.user_id,
        reason="captain_rejected",
    )
    return await _finalize_captain_status_change(
        db,
        captain=captain,
        admin_user_id=current_user.id,
        status_str="rejected",
        action_type=AdminActionType.captain_reject,
        description=f"Rejected captain {captain.id}: {payload.reason}",
        notif_subject="Captain Verification Update",
        notif_body=f"Your captain verification was rejected: {payload.reason}",
        metadata={"reason": payload.reason},
        ip_address=request.client.host if request.client else None,
    )


@router.post("/captains/{captain_id}/suspend", response_model=AdminCaptainResponse)
async def suspend_captain(
    captain_id: UUID,
    request: Request,
    current_user: User = Depends(require_permission("captain.suspend")),
    db: AsyncSession = Depends(get_db),
):
    """Suspend a captain and notify via WebSocket."""
    captain = (await db.execute(select(Captain).where(Captain.id == captain_id))).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(current_user.id, captain.city_id, "captain.suspend", db)

    captain.status = CaptainStatus.suspended
    captain.is_online = False
    captain.is_available = False
    await deactivate_user_subscriptions(
        db,
        user_id=captain.user_id,
        reason="captain_suspended",
    )
    return await _finalize_captain_status_change(
        db,
        captain=captain,
        admin_user_id=current_user.id,
        status_str="suspended",
        action_type=AdminActionType.captain_suspend,
        description=f"Suspended captain {captain.id}",
        notif_subject="Captain Account Suspended",
        notif_body="Your Reisen Captain account has been suspended by administration. Please contact support.",
        ip_address=request.client.host if request.client else None,
    )


# ─── Admin Live Ride Emergency Cancel ─────────────────────────────────────────

class AdminRideCancelRequest(BaseModel):
    reason: Optional[str] = None


@router.post("/rides/{ride_or_request_id}/cancel")
async def admin_cancel_ride(
    ride_or_request_id: UUID,
    request: Request,
    payload: Optional[AdminRideCancelRequest] = Body(default=None),
    current_user: User = Depends(require_permission("ride.cancel")),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Emergency cancel a ride or ride request as Admin, freeing captain and broadcasting WS."""
    ride = (await db.execute(select(Ride).where(Ride.id == ride_or_request_id))).scalar_one_or_none()
    if ride:
        req = (await db.execute(select(RideRequest).where(RideRequest.id == ride.request_id))).scalar_one_or_none()
    else:
        req = (await db.execute(select(RideRequest).where(RideRequest.id == ride_or_request_id))).scalar_one_or_none()
        if req:
            ride = (await db.execute(select(Ride).where(Ride.request_id == req.id))).scalar_one_or_none()

    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if req.city_id is not None:
        await verify_city_access(current_user.id, req.city_id, "ride.cancel", db)

    cur_status = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur_status in (
        RideRequestStatus.completed.value,
        RideRequestStatus.cancelled.value,
        RideRequestStatus.expired.value,
        RideRequestStatus.no_captain_found.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel ride in status '{cur_status}'",
        )

    now_utc = datetime.now(timezone.utc)
    reason = (payload.reason if payload and payload.reason else None) or "Cancelled by admin"
    captain_user_id: Optional[UUID] = None
    was_searching = cur_status in (
        RideRequestStatus.pending.value,
        RideRequestStatus.searching.value,
    )

    if ride:
        ride.cancelled_at = now_utc
        ride.cancel_reason = reason
        ride.cancelled_by = CancelledBy.admin
        captain = (await db.execute(select(Captain).where(Captain.id == ride.captain_id))).scalar_one_or_none()
        if captain:
            captain.is_available = captain.is_online
            captain_user_id = captain.user_id

    req.status = RideRequestStatus.cancelled
    snap = dict(req.fare_breakdown_snapshot or {})
    snap.pop("captain_arriving", None)
    snap["cancelled_by"] = "admin"
    snap["cancel_reason"] = reason
    snap["cancelled_at"] = now_utc.isoformat()
    req.fare_breakdown_snapshot = snap

    await redis.delete(f"ride_otp:{req.id}", f"ride_otp_attempts:{req.id}")

    db.add(
        RideStatusHistory(
            ride_request_id=req.id,
            previous_status=cur_status,
            new_status=RideRequestStatus.cancelled.value,
            changed_by_user_id=current_user.id,
            metadata_={"reason": reason, "cancelled_by": "admin"},
        )
    )
    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.other,
        description=f"Admin emergency cancelled ride request {req.id}: {reason}",
        affected_entity_type="ride_request",
        affected_entity_id=req.id,
        city_id=req.city_id,
        ip_address=request.client.host if request.client else None,
    )

    passenger_user_id = (
        await db.execute(select(Passenger.user_id).where(Passenger.id == req.passenger_id))
    ).scalar_one_or_none()
    searching_captains = (
        await get_online_captain_user_ids_in_city(db, req.city_id)
        if was_searching and req.city_id
        else []
    )
    if was_searching:
        await cancel_pending_ride_offer_pushes(db, request_id=req.id)
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="CANCELLED_BY_ADMIN",
        passenger_user_id=passenger_user_id,
        ride_id=ride.id if ride else None,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()

    ws_targets = [uid for uid in (passenger_user_id, captain_user_id) if uid is not None]
    await ws_manager.broadcast_to_users(
        ws_targets,
        {
            "type": "ride_status_update",
            "request_id": str(req.id),
            "ride_id": str(ride.id) if ride else None,
            "status": "CANCELLED_BY_ADMIN",
        },
    )
    if searching_captains:
        await ws_manager.broadcast_to_users(
            searching_captains,
            {"type": "offer_taken", "request_id": str(req.id), "reason": "cancelled_by_admin"},
        )
    await ws_manager.broadcast_to_admins(
        {
            "type": "admin_ride_update",
            "request_id": str(req.id),
            "ride_id": str(ride.id) if ride else None,
            "status": "CANCELLED_BY_ADMIN",
        }
    )

    return {
        "message": "Ride cancelled by admin",
        "request_id": str(req.id),
        "ride_id": str(ride.id) if ride else None,
        "status": "CANCELLED_BY_ADMIN",
    }


# ─── Admin Passenger Management ───────────────────────────────────────────────

class PassengerBlockRequest(BaseModel):
    reason: str = Field(..., min_length=1)


@router.get("/passengers")
async def list_passengers(
    search: Optional[str] = Query(None),
    blocked: Optional[bool] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List passengers enriched with User and UserProfile details."""
    stmt = (
        select(Passenger, User, UserProfile)
        .join(User, User.id == Passenger.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .where(User.deleted_at.is_(None))
    )
    if blocked is not None:
        stmt = stmt.where(Passenger.is_blocked.is_(blocked))
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                UserProfile.full_name.ilike(q),
                User.mobile_number.ilike(q),
                User.email.ilike(q),
            )
        )
    rows = (await db.execute(stmt.order_by(Passenger.created_at.desc()).offset(skip).limit(limit))).all()
    return [
        {
            "id": str(p.id),
            "user_id": str(p.user_id),
            "full_name": prof.full_name if prof else None,
            "mobile_number": u.mobile_number,
            "email": u.email,
            "total_rides": p.total_rides,
            "rating_average": p.rating_average,
            "rating_count": p.rating_count,
            "is_blocked": p.is_blocked,
            "block_reason": p.block_reason,
            "created_at": p.created_at.isoformat(),
        }
        for p, u, prof in rows
    ]


@router.post("/passengers/{passenger_id}/block")
async def block_passenger(
    passenger_id: UUID,
    payload: PassengerBlockRequest,
    request: Request,
    current_user: User = Depends(require_permission("passenger.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Block a passenger account with reason."""
    passenger = (await db.execute(select(Passenger).where(Passenger.id == passenger_id))).scalar_one_or_none()
    if not passenger:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passenger not found")

    passenger.is_blocked = True
    passenger.block_reason = payload.reason
    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.user_block,
        description=f"Blocked passenger {passenger.id}: {payload.reason}",
        affected_entity_type="passenger",
        affected_entity_id=passenger.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return {"id": str(passenger.id), "is_blocked": True, "block_reason": passenger.block_reason}


@router.post("/passengers/{passenger_id}/unblock")
async def unblock_passenger(
    passenger_id: UUID,
    request: Request,
    current_user: User = Depends(require_permission("passenger.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Unblock a passenger account."""
    passenger = (await db.execute(select(Passenger).where(Passenger.id == passenger_id))).scalar_one_or_none()
    if not passenger:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passenger not found")

    passenger.is_blocked = False
    passenger.block_reason = None
    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.user_block,
        description=f"Unblocked passenger {passenger.id}",
        affected_entity_type="passenger",
        affected_entity_id=passenger.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return {"id": str(passenger.id), "is_blocked": False, "block_reason": None}


# ─── Admin Promotions ─────────────────────────────────────────────────────────

class PromotionCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=50)
    description: Optional[str] = None
    discount_type: DiscountType
    discount_value_paise: Optional[int] = Field(None, ge=0)
    discount_percent: Optional[float] = Field(None, ge=0, le=100)
    minimum_fare_paise: int = Field(0, ge=0)
    maximum_discount_paise: Optional[int] = Field(None, ge=0)
    start_at: datetime
    end_at: datetime
    usage_limit: Optional[int] = Field(None, ge=1)
    city_id: Optional[UUID] = None
    is_active: bool = True


class PromotionUpdateRequest(BaseModel):
    description: Optional[str] = None
    discount_value_paise: Optional[int] = Field(None, ge=0)
    discount_percent: Optional[float] = Field(None, ge=0, le=100)
    minimum_fare_paise: Optional[int] = Field(None, ge=0)
    maximum_discount_paise: Optional[int] = Field(None, ge=0)
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None
    usage_limit: Optional[int] = Field(None, ge=1)
    city_id: Optional[UUID] = None
    is_active: Optional[bool] = None


def _serialize_promotion(p: Promotion, city_name: Optional[str]) -> dict:
    return {
        "id": str(p.id),
        "code": p.code,
        "description": p.description,
        "discount_type": p.discount_type.value if hasattr(p.discount_type, "value") else str(p.discount_type),
        "discount_value_paise": p.discount_value_paise,
        "discount_percent": p.discount_percent,
        "minimum_fare_paise": p.minimum_fare_paise,
        "maximum_discount_paise": p.maximum_discount_paise,
        "start_at": p.start_at.isoformat(),
        "end_at": p.end_at.isoformat(),
        "usage_limit": p.usage_limit,
        "usage_count": p.usage_count,
        "city_id": str(p.city_id) if p.city_id else None,
        "city_name": city_name,
        "is_active": p.is_active,
        "created_at": p.created_at.isoformat(),
    }


@router.get("/promotions")
async def list_promotions(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all promotion codes."""
    rows = (
        await db.execute(
            select(Promotion, City.name)
            .outerjoin(City, City.id == Promotion.city_id)
            .order_by(Promotion.created_at.desc())
        )
    ).all()
    return [_serialize_promotion(p, city_name) for p, city_name in rows]


@router.post("/promotions", status_code=status.HTTP_201_CREATED)
async def create_promotion(
    payload: PromotionCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Create a promotion code (unique uppercase code)."""
    code_upper = payload.code.strip().upper()
    existing = (
        await db.execute(select(Promotion).where(func.upper(Promotion.code) == code_upper))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Promo code '{code_upper}' already exists")

    if payload.city_id is not None:
        await verify_city_access(current_user.id, payload.city_id, "fare.update", db)

    promo = Promotion(
        code=code_upper,
        description=payload.description,
        discount_type=payload.discount_type,
        discount_value_paise=payload.discount_value_paise,
        discount_percent=payload.discount_percent,
        minimum_fare_paise=payload.minimum_fare_paise,
        maximum_discount_paise=payload.maximum_discount_paise,
        start_at=payload.start_at,
        end_at=payload.end_at,
        usage_limit=payload.usage_limit,
        city_id=payload.city_id,
        is_active=payload.is_active,
    )
    db.add(promo)
    await db.flush()
    await db.refresh(promo)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.fare_update,
        description=f"Created promo code '{code_upper}'",
        affected_entity_type="promotion",
        affected_entity_id=promo.id,
        city_id=payload.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()

    city_name = None
    if promo.city_id:
        city_name = (await db.execute(select(City.name).where(City.id == promo.city_id))).scalar_one_or_none()
    return _serialize_promotion(promo, city_name)


@router.put("/promotions/{promo_id}")
async def update_promotion(
    promo_id: UUID,
    payload: PromotionUpdateRequest,
    request: Request,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Update a promotion code."""
    promo = (await db.execute(select(Promotion).where(Promotion.id == promo_id))).scalar_one_or_none()
    if not promo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Promotion not found")
    if promo.city_id is not None:
        await verify_city_access(current_user.id, promo.city_id, "fare.update", db)

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(promo, k, v)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.fare_update,
        description=f"Updated promo code '{promo.code}'",
        affected_entity_type="promotion",
        affected_entity_id=promo.id,
        city_id=promo.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(promo)

    city_name = None
    if promo.city_id:
        city_name = (await db.execute(select(City.name).where(City.id == promo.city_id))).scalar_one_or_none()
    return _serialize_promotion(promo, city_name)


# ─── Admin Operational Reports & CSV Export ───────────────────────────────────

async def _build_reports_overview(
    current_user: User, db: AsyncSession, city_id: Optional[UUID]
) -> dict:
    accessible = await get_accessible_city_ids(current_user.id, db)
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)
        scoped_cities: Optional[set[UUID]] = {city_id}
    else:
        scoped_cities = accessible

    city_stmt = select(City).where(City.deleted_at.is_(None)).order_by(City.name.asc())
    if scoped_cities is not None:
        if not scoped_cities:
            return {
                "total_rides": 0,
                "completed_rides": 0,
                "cancelled_rides": 0,
                "gross_fare_paise": 0,
                "total_commission_paise": 0,
                "cities": [],
            }
        city_stmt = city_stmt.where(City.id.in_(scoped_cities))

    cities = (await db.execute(city_stmt)).scalars().all()

    total_rides = 0
    completed_rides = 0
    cancelled_rides = 0
    gross_fare_total = 0
    commission_total = 0
    city_rows = []

    for c in cities:
        rides_count = (
            await db.execute(
                select(func.count(RideRequest.id)).where(RideRequest.city_id == c.id)
            )
        ).scalar() or 0
        comp_count = (
            await db.execute(
                select(func.count(RideRequest.id)).where(
                    RideRequest.city_id == c.id,
                    RideRequest.status == RideRequestStatus.completed,
                )
            )
        ).scalar() or 0
        canc_count = (
            await db.execute(
                select(func.count(RideRequest.id)).where(
                    RideRequest.city_id == c.id,
                    RideRequest.status == RideRequestStatus.cancelled,
                )
            )
        ).scalar() or 0
        fin = (
            await db.execute(
                select(
                    func.coalesce(func.sum(CashCollection.total_fare_paise), 0),
                    func.coalesce(func.sum(CashCollection.commission_paise), 0),
                )
                .join(Ride, Ride.id == CashCollection.ride_id)
                .join(RideRequest, RideRequest.id == Ride.request_id)
                .where(RideRequest.city_id == c.id)
            )
        ).one()
        cap_count = (
            await db.execute(select(func.count(Captain.id)).where(Captain.city_id == c.id))
        ).scalar() or 0
        zone_count = (
            await db.execute(
                select(func.count(ServiceZone.id)).where(
                    ServiceZone.city_id == c.id,
                    ServiceZone.deleted_at.is_(None),
                    ServiceZone.is_active.is_(True),
                )
            )
        ).scalar() or 0

        c_gross = int(fin[0])
        c_comm = int(fin[1])

        total_rides += int(rides_count)
        completed_rides += int(comp_count)
        cancelled_rides += int(canc_count)
        gross_fare_total += c_gross
        commission_total += c_comm

        city_rows.append(
            {
                "city_id": str(c.id),
                "city_name": c.name,
                "rides_count": int(rides_count),
                "completed_count": int(comp_count),
                "gross_fare_paise": c_gross,
                "commission_paise": c_comm,
                "captains_count": int(cap_count),
                "active_zones_count": int(zone_count),
            }
        )

    return {
        "total_rides": total_rides,
        "completed_rides": completed_rides,
        "cancelled_rides": cancelled_rides,
        "gross_fare_paise": gross_fare_total,
        "total_commission_paise": commission_total,
        "cities": city_rows,
    }


@router.get("/reports/overview")
async def get_reports_overview(
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Operational and financial reporting overview across cities."""
    return await _build_reports_overview(current_user, db, city_id)


@router.get("/reports/export.csv")
async def export_reports_csv(
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_permission("reports.export")),
    db: AsyncSession = Depends(get_db),
):
    """Export per-city operational & financial metrics as CSV attachment."""
    overview = await _build_reports_overview(current_user, db, city_id)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "city_id",
            "city_name",
            "rides_count",
            "completed_count",
            "gross_fare_paise",
            "commission_paise",
            "captains_count",
            "active_zones_count",
        ]
    )
    for row in overview["cities"]:
        writer.writerow(
            [
                row["city_id"],
                row["city_name"],
                row["rides_count"],
                row["completed_count"],
                row["gross_fare_paise"],
                row["commission_paise"],
                row["captains_count"],
                row["active_zones_count"],
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=reisen_city_report.csv"},
    )


# ─── Platform Site Settings, Dynamic Contact & Analytics Configuration ─────────

_SITE_TEXT_FIELDS = (
    "brand_name",
    "company_name",
    "support_phone",
    "support_email",
    "hero_badge_text",
    "hero_title",
    "hero_subtitle",
    "footer_tagline",
    "footer_note",
)


@router.get("/site-settings", response_model=AdminSiteSettingsResponse)
async def get_admin_site_settings(
    _current_user: User = Depends(require_permission("admin.manage", global_only=True)),
    db: AsyncSession = Depends(get_db),
):
    """Fetch editable site branding, support contacts, copy, and GoatCounter config (token masked)."""
    row = await get_or_create_platform_settings(db)
    return build_admin_site_settings(row)


@router.put("/site-settings", response_model=AdminSiteSettingsResponse)
async def update_admin_site_settings(
    body: AdminSiteSettingsUpdate,
    request: Request,
    current_user: User = Depends(require_permission("admin.manage", global_only=True)),
    db: AsyncSession = Depends(get_db),
):
    """Update dynamic branding, contact details, landing copy, or GoatCounter analytics config."""
    row = await get_or_create_platform_settings(db)
    provided = body.model_fields_set

    for field_name in _SITE_TEXT_FIELDS:
        if field_name in provided:
            val = getattr(body, field_name)
            if val is not None:
                cleaned = val.strip()
                if not cleaned:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"{field_name} cannot be blank",
                    )
                setattr(row, field_name, cleaned)

    if "whatsapp_support_url" in provided:
        row.whatsapp_support_url = body.whatsapp_support_url

    if "analytics_enabled" in provided and body.analytics_enabled is not None:
        row.analytics_enabled = body.analytics_enabled

    if "goatcounter_site_code" in provided:
        row.goatcounter_site_code = body.goatcounter_site_code

    if body.clear_goatcounter_api_token:
        row.goatcounter_api_token = None
    elif "goatcounter_api_token" in provided and body.goatcounter_api_token is not None:
        tok = body.goatcounter_api_token.strip()
        if tok:
            row.goatcounter_api_token = tok

    if "analytics_password" in provided and body.analytics_password is not None:
        pw = body.analytics_password.strip()
        if pw:
            if len(pw) < 6:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Analytics password must be at least 6 characters",
                )
            row.analytics_password_hash = hash_password(pw)

    row.updated_by = current_user.id

    audit_fields = sorted(
        k
        for k in provided
        if k not in ("goatcounter_api_token", "analytics_password")
    )
    if body.goatcounter_api_token:
        audit_fields.append("goatcounter_api_token_rotated")
    if body.analytics_password:
        audit_fields.append("analytics_password_rotated")

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.other,
        description="Updated platform site branding, contact details, or analytics settings",
        affected_entity_type="platform_settings",
        affected_entity_id=row.id,
        metadata={"updated_fields": audit_fields},
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(row)
    return build_admin_site_settings(row)
