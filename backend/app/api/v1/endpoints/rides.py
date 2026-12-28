"""Ride estimation, booking, active status, history, receipt, cancellation, and rating endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import get_current_user, require_passenger
from app.core.redis import get_redis
from app.models.captain import Captain
from app.models.city import City, CitySettings, ServiceZone
from app.models.fare import FareBreakdown
from app.models.passenger import Passenger, PassengerRecentSearch
from app.models.rating import RatedEntityType, Rating, Review
from app.models.ride import (
    CancelledBy,
    Ride,
    RideRequest,
    RideRequestStatus,
    RideStatusHistory,
)
from app.models.user import User, UserType
from app.schemas.ride import (
    PaginatedRideHistoryResponse,
    RideCancelRequest,
    RideEstimateRequest,
    RideEstimateResponse,
    RideRatingRequest,
    RideReceiptResponse,
    RideRequestCreate,
    RideRequestResponse,
)
from app.schemas.vehicle_category import MultiCategoryRideEstimatesResponse
from app.services.fare_service import build_multi_category_estimates, build_ride_estimate
from app.services.push import (
    cancel_pending_ride_offer_pushes,
    enqueue_captain_ride_offer_push,
    enqueue_customer_ride_status_push,
    notify_push_worker,
)
from app.services.ride_engine_service import get_online_captain_user_ids_in_city
from app.services.ride_query_service import (
    ACTIVE_REQUEST_STATUSES,
    expire_stale_searching_requests,
    get_passenger_ride_history,
    normalize_ride_status,
    serialize_ride_request,
)
from app.services.site_settings_service import get_effective_site_config
from app.websockets.manager import ws_manager

router = APIRouter()
settings = get_settings()


async def _get_passenger_for_user(user: User, db: AsyncSession) -> Passenger:
    passenger = (
        await db.execute(select(Passenger).where(Passenger.user_id == user.id))
    ).scalar_one_or_none()
    if not passenger:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passenger profile not found")
    return passenger


async def _resolve_request_and_ride(
    ride_or_request_id: UUID, db: AsyncSession
) -> tuple[Optional[RideRequest], Optional[Ride]]:
    ride = (
        await db.execute(select(Ride).where(Ride.id == ride_or_request_id))
    ).scalar_one_or_none()
    if ride:
        req = (
            await db.execute(select(RideRequest).where(RideRequest.id == ride.request_id))
        ).scalar_one_or_none()
        return req, ride

    req = (
        await db.execute(select(RideRequest).where(RideRequest.id == ride_or_request_id))
    ).scalar_one_or_none()
    if req:
        ride = (
            await db.execute(select(Ride).where(Ride.request_id == req.id))
        ).scalar_one_or_none()
        return req, ride
    return None, None


async def _enforce_ride_ownership(
    req: RideRequest, current_user: User, db: AsyncSession
) -> None:
    utype = (
        current_user.user_type.value
        if hasattr(current_user.user_type, "value")
        else str(current_user.user_type)
    )
    if utype == UserType.admin.value:
        return
    passenger = await _get_passenger_for_user(current_user, db)
    if req.passenger_id != passenger.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this ride",
        )


@router.post("/estimate", response_model=RideEstimateResponse)
async def estimate_ride_fare(
    payload: RideEstimateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Validate trip geography and calculate route + itemized fare estimate."""
    passenger_id = None
    utype = (
        current_user.user_type.value
        if hasattr(current_user.user_type, "value")
        else str(current_user.user_type)
    )
    if utype == UserType.passenger.value:
        p = (
            await db.execute(select(Passenger).where(Passenger.user_id == current_user.id))
        ).scalar_one_or_none()
        passenger_id = p.id if p else None

    estimate = await build_ride_estimate(
        db=db,
        pickup_lat=payload.pickup_latitude,
        pickup_lng=payload.pickup_longitude,
        dropoff_lat=payload.destination_latitude,
        dropoff_lng=payload.destination_longitude,
        passenger_id=passenger_id,
        promo_code=payload.promo_code,
        redis=redis,
        actor_key=f"user:{current_user.id}",
        vehicle_category_id=payload.vehicle_category_id,
        vehicle_category=payload.vehicle_category,
    )
    return RideEstimateResponse(**estimate)


@router.post("/estimates", response_model=MultiCategoryRideEstimatesResponse)
async def estimate_all_vehicle_categories(
    payload: RideEstimateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Calculate route once and return fares & availability across all visible vehicle categories."""
    passenger_id: Optional[UUID] = None
    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    if utype == UserType.passenger.value:
        p = (
            await db.execute(select(Passenger).where(Passenger.user_id == current_user.id))
        ).scalar_one_or_none()
        passenger_id = p.id if p else None

    result = await build_multi_category_estimates(
        db=db,
        pickup_lat=payload.pickup_latitude,
        pickup_lng=payload.pickup_longitude,
        dropoff_lat=payload.destination_latitude,
        dropoff_lng=payload.destination_longitude,
        passenger_id=passenger_id,
        promo_code=payload.promo_code,
        redis=redis,
        actor_key=f"user:{current_user.id}",
    )
    return MultiCategoryRideEstimatesResponse(**result)


@router.post("/request", response_model=RideRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_ride_request(
    payload: RideRequestCreate,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """
    Create a category-scoped ride request after server-side category & geographic validation,
    duplicate active-booking check, and immutable server-side fare snapshot calculation.
    Broadcasts `new_ride_offer` via WebSocket strictly to eligible captains in the city.
    """
    passenger = await _get_passenger_for_user(current_user, db)
    if passenger.is_blocked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Passenger account is blocked")
    if not current_user.mobile_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please add your 10-digit mobile number before booking a ride so your Captain can call you at pickup.",
        )

    await expire_stale_searching_requests(db, passenger_id=passenger.id)

    existing_active = (
        await db.execute(
            select(RideRequest).where(
                RideRequest.passenger_id == passenger.id,
                RideRequest.status.in_(ACTIVE_REQUEST_STATUSES),
            )
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active ride request",
        )

    estimate = await build_ride_estimate(
        db=db,
        pickup_lat=payload.pickup_latitude,
        pickup_lng=payload.pickup_longitude,
        dropoff_lat=payload.destination_latitude,
        dropoff_lng=payload.destination_longitude,
        passenger_id=passenger.id,
        promo_code=payload.promo_code,
        redis=redis,
        actor_key=f"user:{current_user.id}",
        vehicle_category_id=payload.vehicle_category_id,
        vehicle_category=payload.vehicle_category,
    )
    if not estimate["is_serviceable"] or not estimate.get("is_bookable", True):
        if estimate.get("reason_code") == "ROUTE_UNAVAILABLE":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=estimate["validation_message"],
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=estimate["validation_message"],
        )
    if payload.promo_code and estimate.get("promo_error"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=estimate["promo_error"],
        )

    expiry_seconds = 300 if settings.is_development else 120
    city_id = estimate.get("city_id")
    if city_id:
        city_settings = (
            await db.execute(select(CitySettings).where(CitySettings.city_id == city_id))
        ).scalar_one_or_none()
        if city_settings:
            min_exp = 300 if settings.is_development else 120
            expiry_seconds = max(city_settings.request_expiry_seconds, min_exp)

    snapshot = {
        "pricing_scope": estimate.get("pricing_scope"),
        "fare_configuration_id": str(estimate["fare_configuration_id"]) if estimate.get("fare_configuration_id") else None,
        "fare_configuration_name": estimate.get("fare_configuration_name"),
        "fare_config_version": int(estimate.get("fare_config_version", 1)),
        "vehicle_category_id": str(estimate["vehicle_category_id"]) if estimate.get("vehicle_category_id") else None,
        "vehicle_category_slug": estimate.get("vehicle_category_slug", "bike"),
        "vehicle_category_name": estimate.get("vehicle_category_name", "Bike"),
        "fare_type": "estimated",
        "base_fare_paise": estimate["base_fare_paise"],
        "distance_fare_paise": estimate["distance_fare_paise"],
        "per_km_fare_paise": estimate.get("per_km_fare_paise"),
        "per_minute_fare_paise": estimate.get("per_minute_fare_paise", 0),
        "time_fare_paise": estimate.get("time_fare_paise", 0),
        "booking_fee_paise": estimate.get("booking_fee_paise", 0),
        "minimum_fare_paise": estimate["minimum_fare_paise"],
        "minimum_fare_adjustment_paise": estimate["minimum_fare_adjustment_paise"],
        "min_distance_km": estimate.get("min_distance_km", 0.0),
        "waiting_charge_per_min_paise": estimate["waiting_charge_per_min_paise"],
        "free_waiting_minutes": estimate["free_waiting_minutes"],
        "cancellation_charge_paise": estimate["cancellation_charge_paise"],
        "rounding_unit_paise": estimate.get("rounding_unit_paise", 1),
        "surge_multiplier": estimate.get("surge_multiplier", 1.0),
        "promo_code": estimate.get("promo_code"),
        "promo_discount_paise": estimate["promo_discount_paise"],
        "estimated_fare_paise": estimate["estimated_fare_paise"],
        "distance_source": estimate["distance_source"],
        "distance_meters": estimate.get("distance_meters"),
        "duration_seconds": estimate.get("duration_seconds"),
        "route_coordinates": estimate.get("route_coordinates"),
    }

    ride_req = RideRequest(
        passenger_id=passenger.id,
        pickup_latitude=payload.pickup_latitude,
        pickup_longitude=payload.pickup_longitude,
        pickup_address=payload.pickup_address,
        destination_latitude=payload.destination_latitude,
        destination_longitude=payload.destination_longitude,
        destination_address=payload.destination_address,
        pickup_zone_id=estimate.get("pickup_zone_id"),
        destination_zone_id=estimate.get("destination_zone_id"),
        estimated_distance_km=estimate["estimated_distance_km"],
        estimated_duration_minutes=estimate["estimated_duration_minutes"],
        estimated_fare_paise=estimate["estimated_fare_paise"],
        fare_configuration_id=estimate.get("fare_configuration_id"),
        vehicle_category_id=estimate.get("vehicle_category_id"),
        vehicle_category_slug=estimate.get("vehicle_category_slug", "bike"),
        promo_code_id=estimate.get("promo_code_id"),
        fare_breakdown_snapshot=snapshot,
        status=RideRequestStatus.searching,
        city_id=city_id,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=expiry_seconds),
    )
    db.add(ride_req)
    await db.flush()

    db.add(
        RideStatusHistory(
            ride_request_id=ride_req.id,
            previous_status=None,
            new_status=RideRequestStatus.searching.value,
            changed_by_user_id=current_user.id,
        )
    )

    dest_addr = (payload.destination_address or "").strip()
    if dest_addr:
        existing_search = (
            await db.execute(
                select(PassengerRecentSearch).where(
                    PassengerRecentSearch.passenger_id == passenger.id,
                    PassengerRecentSearch.formatted_address == dest_addr,
                )
            )
        ).scalar_one_or_none()
        now_utc = datetime.now(timezone.utc)
        if existing_search:
            existing_search.latitude = payload.destination_latitude
            existing_search.longitude = payload.destination_longitude
            existing_search.searched_at = now_utc
        else:
            db.add(
                PassengerRecentSearch(
                    passenger_id=passenger.id,
                    query_text=dest_addr[:255],
                    formatted_address=dest_addr,
                    latitude=payload.destination_latitude,
                    longitude=payload.destination_longitude,
                    searched_at=now_utc,
                )
            )

    await db.flush()
    await db.refresh(ride_req)

    serialized = await serialize_ride_request(
        db,
        ride_req,
        route_coordinates=estimate.get("route_coordinates"),
        include_passenger_otp=True,
        redis=redis,
    )
    captain_user_ids = (
        await get_online_captain_user_ids_in_city(
            db,
            city_id,
            vehicle_category_slug=ride_req.vehicle_category_slug,
        )
        if city_id
        else []
    )
    push_enqueued = 0
    if captain_user_ids:
        push_enqueued = await enqueue_captain_ride_offer_push(
            db,
            request_id=ride_req.id,
            captain_user_ids=captain_user_ids,
            expires_at=ride_req.expires_at,
            vehicle_category_name=serialized.vehicle_category_name,
        )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()

    # Notify category-eligible online approved captains in city via WebSocket AFTER DB commit
    if captain_user_ids:
        await ws_manager.broadcast_to_users(
            captain_user_ids,
            {
                "type": "new_ride_offer",
                "request_id": str(ride_req.id),
                "city_id": str(city_id),
                "vehicle_category_slug": ride_req.vehicle_category_slug,
                "vehicle_category_name": serialized.vehicle_category_name,
                "pickup_address": ride_req.pickup_address,
                "destination_address": ride_req.destination_address,
                "estimated_fare_paise": ride_req.estimated_fare_paise,
                "estimated_distance_km": ride_req.estimated_distance_km,
            },
        )
    await ws_manager.broadcast_to_admins(
        {
            "type": "admin_ride_update",
            "request_id": str(ride_req.id),
            "ride_id": None,
            "status": "SEARCHING_CAPTAIN",
        }
    )

    return serialized


@router.get("/requests/active", response_model=Optional[RideRequestResponse])
async def get_active_ride_request(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Return the passenger's current non-terminal ride request, or null."""
    passenger = await _get_passenger_for_user(current_user, db)
    await expire_stale_searching_requests(db, passenger_id=passenger.id)
    req = (
        await db.execute(
            select(RideRequest)
            .where(
                RideRequest.passenger_id == passenger.id,
                RideRequest.status.in_(ACTIVE_REQUEST_STATUSES),
            )
            .order_by(RideRequest.created_at.desc())
        )
    ).scalar_one_or_none()
    if not req:
        return None
    ride = (
        await db.execute(select(Ride).where(Ride.request_id == req.id))
    ).scalar_one_or_none()
    return await serialize_ride_request(
        db, req, ride=ride, include_passenger_otp=True, redis=redis
    )


@router.get("/history", response_model=PaginatedRideHistoryResponse)
async def get_ride_history(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None),
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Return paginated ride history for the authenticated passenger."""
    passenger = await _get_passenger_for_user(current_user, db)
    return await get_passenger_ride_history(
        db=db,
        passenger_id=passenger.id,
        page=page,
        size=size,
        status_filter=status_filter,
    )


@router.get("/{ride_or_request_id}", response_model=RideRequestResponse)
async def get_ride_or_request(
    ride_or_request_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Get ride or ride request details by either Ride.id or RideRequest.id."""
    req, ride = await _resolve_request_and_ride(ride_or_request_id, db)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    await _enforce_ride_ownership(req, current_user, db)
    utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
    return await serialize_ride_request(
        db,
        req,
        ride=ride,
        include_passenger_otp=(utype == UserType.passenger.value),
        redis=redis,
    )


@router.get("/{ride_or_request_id}/receipt", response_model=RideReceiptResponse)
async def get_ride_receipt(
    ride_or_request_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return itemized fare receipt from FareBreakdown or RideRequest snapshot."""
    req, ride = await _resolve_request_and_ride(ride_or_request_id, db)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    await _enforce_ride_ownership(req, current_user, db)

    city_name = None
    if req.city_id:
        city_name = (
            await db.execute(select(City.name).where(City.id == req.city_id))
        ).scalar_one_or_none()
    pz_name = None
    if req.pickup_zone_id:
        pz_name = (
            await db.execute(select(ServiceZone.name).where(ServiceZone.id == req.pickup_zone_id))
        ).scalar_one_or_none()
    dz_name = None
    if req.destination_zone_id:
        dz_name = (
            await db.execute(select(ServiceZone.name).where(ServiceZone.id == req.destination_zone_id))
        ).scalar_one_or_none()

    breakdown = None
    if ride:
        breakdown = (
            await db.execute(select(FareBreakdown).where(FareBreakdown.ride_id == ride.id))
        ).scalar_one_or_none()

    snap = req.fare_breakdown_snapshot or {}
    req_cat_slug = getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike"
    req_cat_name = snap.get("vehicle_category_name") or (
        "E-Rickshaw" if req_cat_slug == "e_rickshaw" else req_cat_slug.replace("_", "-").title()
    )
    if breakdown:
        base_fare = breakdown.base_fare_paise
        distance_fare = breakdown.distance_fare_paise
        time_fare = getattr(breakdown, "per_minute_fare_paise", 0)
        booking_fee = getattr(breakdown, "booking_fee_paise", 0)
        waiting_fare = breakdown.waiting_fare_paise
        min_adj = 0
        promo_discount = breakdown.promo_discount_paise
        final_fare = breakdown.final_fare_paise
        distance_km = breakdown.distance_km
        duration_minutes = (ride.actual_duration_minutes if ride and ride.actual_duration_minutes else None) or (req.estimated_duration_minutes or 0)
        policy_name = (breakdown.snapshot_config or {}).get("name", f"Standard {req_cat_name} Fare")
    else:
        base_fare = int(snap.get("base_fare_paise", 0))
        distance_fare = int(snap.get("distance_fare_paise", 0))
        time_fare = int(snap.get("time_fare_paise", 0))
        booking_fee = int(snap.get("booking_fee_paise", 0))
        waiting_fare = 0
        min_adj = int(snap.get("minimum_fare_adjustment_paise", 0))
        promo_discount = int(snap.get("promo_discount_paise", 0))
        final_fare = int(
            (ride.final_fare_paise if ride and ride.final_fare_paise is not None else None)
            or req.estimated_fare_paise
            or 0
        )
        distance_km = float(
            (ride.actual_distance_km if ride and ride.actual_distance_km is not None else None)
            or req.estimated_distance_km
            or 0.0
        )
        duration_minutes = int(
            (ride.actual_duration_minutes if ride and ride.actual_duration_minutes else None)
            or req.estimated_duration_minutes
            or 0
        )
        policy_name = snap.get("fare_configuration_name") or f"Standard {req_cat_name} Fare"

    cancelled_at = ride.cancelled_at if ride else None
    if cancelled_at is None and snap.get("cancelled_at"):
        try:
            cancelled_at = datetime.fromisoformat(snap["cancelled_at"])
        except Exception:
            cancelled_at = None

    site_cfg = await get_effective_site_config(db)
    return RideReceiptResponse(
        request_id=req.id,
        ride_id=ride.id if ride else None,
        status=normalize_ride_status(req, ride),
        city_name=city_name,
        vehicle_category_slug=req_cat_slug,
        vehicle_category_name=req_cat_name,
        pickup_address=req.pickup_address,
        destination_address=req.destination_address,
        pickup_zone_name=pz_name,
        destination_zone_name=dz_name,
        distance_km=distance_km,
        duration_minutes=duration_minutes,
        pricing_policy_name=policy_name,
        base_fare_paise=base_fare,
        distance_fare_paise=distance_fare,
        time_fare_paise=time_fare,
        booking_fee_paise=booking_fee,
        waiting_fare_paise=waiting_fare,
        minimum_fare_adjustment_paise=min_adj,
        promo_discount_paise=promo_discount,
        final_fare_paise=final_fare,
        currency="INR",
        payment_method="Cash",
        created_at=req.created_at,
        ride_started_at=ride.ride_started_at if ride else None,
        ride_completed_at=ride.ride_completed_at if ride else None,
        cancelled_at=cancelled_at,
        support_phone=site_cfg.support_phone,
        support_email=site_cfg.support_email,
    )


@router.post("/{ride_or_request_id}/cancel")
async def cancel_ride(
    ride_or_request_id: UUID,
    payload: Optional[RideCancelRequest] = Body(default=None),
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Cancel an active unaccepted RideRequest OR an assigned Ride before completion."""
    passenger = await _get_passenger_for_user(current_user, db)
    req, ride = await _resolve_request_and_ride(ride_or_request_id, db)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if req.passenger_id != passenger.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to cancel this ride",
        )

    cur_status = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur_status == RideRequestStatus.completed.value or (ride and ride.ride_completed_at is not None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Completed ride cannot be cancelled",
        )
    if cur_status in (
        RideRequestStatus.cancelled.value,
        RideRequestStatus.expired.value,
        RideRequestStatus.no_captain_found.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ride is already cancelled or closed",
        )
    if cur_status == RideRequestStatus.in_progress.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot cancel a ride that is already in progress",
        )

    now_utc = datetime.now(timezone.utc)
    reason = payload.reason if payload else None
    captain_user_id: Optional[UUID] = None
    was_searching = cur_status in (
        RideRequestStatus.pending.value,
        RideRequestStatus.searching.value,
    )

    if ride:
        ride.cancelled_at = now_utc
        ride.cancel_reason = reason
        ride.cancelled_by = CancelledBy.passenger
        captain = (
            await db.execute(select(Captain).where(Captain.id == ride.captain_id))
        ).scalar_one_or_none()
        if captain:
            captain.is_available = captain.is_online
            captain_user_id = captain.user_id

    req.status = RideRequestStatus.cancelled
    snap = dict(req.fare_breakdown_snapshot or {})
    snap.pop("captain_arriving", None)
    snap["cancelled_by"] = "passenger"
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
            metadata_={"reason": reason, "cancelled_by": "passenger"},
        )
    )
    searching_captains = (
        await get_online_captain_user_ids_in_city(
            db, req.city_id, vehicle_category_slug=getattr(req, "vehicle_category_slug", None)
        )
        if was_searching and req.city_id
        else []
    )
    if was_searching:
        await cancel_pending_ride_offer_pushes(db, request_id=req.id)
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="CANCELLED_BY_PASSENGER",
        passenger_user_id=current_user.id,
        ride_id=ride.id if ride else None,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()

    ws_targets: list[UUID] = [current_user.id]
    if captain_user_id:
        ws_targets.append(captain_user_id)
    await ws_manager.broadcast_to_users(
        ws_targets,
        {
            "type": "ride_status_update",
            "request_id": str(req.id),
            "ride_id": str(ride.id) if ride else None,
            "status": "CANCELLED_BY_PASSENGER",
        },
    )
    if searching_captains:
        await ws_manager.broadcast_to_users(
            searching_captains,
            {"type": "offer_taken", "request_id": str(req.id), "reason": "cancelled_by_passenger"},
        )
    await ws_manager.broadcast_to_admins(
        {
            "type": "admin_ride_update",
            "request_id": str(req.id),
            "ride_id": str(ride.id) if ride else None,
            "status": "CANCELLED_BY_PASSENGER",
        }
    )
    if ride is not None:
        ws_manager.clear_ride_subscriptions(str(ride.id))

    return {
        "message": "Ride cancelled",
        "request_id": str(req.id),
        "ride_id": str(ride.id) if ride else None,
        "status": "CANCELLED_BY_PASSENGER",
    }


@router.post("/{ride_or_request_id}/rate")
async def rate_completed_ride(
    ride_or_request_id: UUID,
    payload: RideRatingRequest,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Allow passenger to rate the captain (1..5) and optionally add a review after ride completion."""
    passenger = await _get_passenger_for_user(current_user, db)
    req, ride = await _resolve_request_and_ride(ride_or_request_id, db)
    if not req or not ride:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    if req.passenger_id != passenger.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to rate this ride")
    if req.status != RideRequestStatus.completed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only completed rides can be rated")

    existing = (
        await db.execute(
            select(Rating).where(
                Rating.ride_id == ride.id,
                Rating.rater_id == current_user.id,
                Rating.rated_entity_type == RatedEntityType.captain,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already rated this ride")

    rating = Rating(
        ride_id=ride.id,
        rater_id=current_user.id,
        rated_entity_type=RatedEntityType.captain,
        rated_entity_id=ride.captain_id,
        score=payload.score,
    )
    db.add(rating)
    await db.flush()

    if payload.comment and payload.comment.strip():
        db.add(
            Review(
                rating_id=rating.id,
                comment=payload.comment.strip(),
                is_visible=True,
            )
        )

    captain = (
        await db.execute(select(Captain).where(Captain.id == ride.captain_id))
    ).scalar_one_or_none()
    if captain:
        new_count = captain.rating_count + 1
        new_avg = ((captain.rating_average * captain.rating_count) + payload.score) / new_count
        captain.rating_count = new_count
        captain.rating_average = round(new_avg, 2)

    await db.flush()
    return {
        "message": "Rating submitted",
        "ride_id": str(ride.id),
        "score": payload.score,
        "captain_rating_average": captain.rating_average if captain else None,
    }


@router.get("/{ride_or_request_id}/status")
async def get_ride_status(
    ride_or_request_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current normalized ride status by Ride.id or RideRequest.id."""
    req, ride = await _resolve_request_and_ride(ride_or_request_id, db)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")
    await _enforce_ride_ownership(req, current_user, db)
    return {
        "ride_id": str(ride.id) if ride else None,
        "request_id": str(req.id),
        "status": normalize_ride_status(req, ride),
    }
