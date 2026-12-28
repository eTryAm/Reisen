"""
Ride Dispatch & Execution Engine for Captains and Passengers.

Handles:
- Captain profile enrichment + online readiness gate
- City-level open offer discovery & decline tracking
- Atomic Redis SETNX ride acceptance + hashed 4-digit start OTP
- Ride lifecycle transitions: CAPTAIN_ASSIGNED -> CAPTAIN_ARRIVING ->
  CAPTAIN_ARRIVED -> IN_PROGRESS (OTP verified) -> COMPLETED (fare + commission
  + CashCollection + FinancialLedger) and cancellations
- Real-time WebSocket broadcasts to Passenger and Captains
"""

from datetime import datetime, timedelta, timezone
import math
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.security import generate_ride_otp, hash_otp, verify_otp
from app.models.captain import Captain, CaptainDocument, CaptainStatus, DocumentStatus, Vehicle
from app.models.city import City, ServiceZone
from app.models.fare import FareBreakdown, FareConfiguration
from app.models.financial import (
    CashCollection,
    CommissionConfiguration,
    FinancialLedger,
    LedgerEntityType,
    LedgerTransactionType,
)
from app.models.passenger import Passenger
from app.models.ride import (
    AssignmentResponse,
    CancelledBy,
    LocationUpdate,
    Ride,
    RideAssignment,
    RideOTP,
    RideRequest,
    RideRequestStatus,
    RideStatusHistory,
)
from app.models.user import User, UserProfile
from app.models.vehicle_category import VehicleCategory, resolve_category_slug_from_vehicle_type
from app.schemas.captain import (
    AdminCaptainResponse,
    CaptainActiveRideResponse,
    CaptainDetailResponse,
    CaptainDocumentResponse,
    CaptainOfferResponse,
    VehicleResponse,
)
from app.services.fare_service import (
    SYSTEM_DEFAULT_BASE_FARE_PAISE,
    SYSTEM_DEFAULT_FREE_WAITING_MINUTES,
    SYSTEM_DEFAULT_MINIMUM_FARE_PAISE,
    SYSTEM_DEFAULT_PER_KM_FARE_PAISE,
    SYSTEM_DEFAULT_WAITING_CHARGE_PER_MIN_PAISE,
    calculate_fare,
)
from app.services.ride_query_service import normalize_ride_status, serialize_ride_request
from app.services.vehicle_category_service import (
    check_category_area_availability,
    compute_captain_eligible_category_slugs,
    get_all_vehicle_categories,
)
from app.services.push import (
    cancel_pending_ride_offer_pushes,
    enqueue_customer_ride_status_push,
    notify_push_worker,
)
from app.websockets.manager import ws_manager

PLATFORM_LEDGER_ENTITY_ID = UUID("aa000000-0000-4000-8000-000000000001")
DEFAULT_COMMISSION_RATE_PERCENT = 15.0
MAX_RIDE_OTP_ATTEMPTS = 5


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _mask_passenger_name(full_name: Optional[str]) -> str:
    if not full_name or not full_name.strip():
        return "Reisen Rider"
    parts = full_name.strip().split()
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0].upper()}."


async def resolve_city_commission_config(
    db: AsyncSession, city_id: Optional[UUID], now_utc: Optional[datetime] = None
) -> tuple[float, int]:
    """Return (commission_rate_percent, minimum_commission_paise) for city or default 15%."""
    ref_now = _as_utc(now_utc) or datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(CommissionConfiguration)
            .where(CommissionConfiguration.is_active.is_(True))
            .order_by(CommissionConfiguration.created_at.desc())
        )
    ).scalars().all()

    valid: list[CommissionConfiguration] = []
    for cfg in rows:
        eff_from = _as_utc(cfg.effective_from)
        eff_until = _as_utc(cfg.effective_until)
        if eff_from and eff_from > ref_now:
            continue
        if eff_until and eff_until <= ref_now:
            continue
        valid.append(cfg)

    if city_id is not None:
        for cfg in valid:
            if cfg.city_id == city_id:
                return float(cfg.commission_rate_percent), int(cfg.minimum_commission_paise)

    for cfg in valid:
        if cfg.city_id is None:
            return float(cfg.commission_rate_percent), int(cfg.minimum_commission_paise)

    return DEFAULT_COMMISSION_RATE_PERCENT, 0


def compute_commission_paise(
    fare_paise: int, rate_percent: float, min_commission_paise: int = 0
) -> int:
    if fare_paise <= 0:
        return 0
    raw = round(fare_paise * (rate_percent / 100.0))
    return min(fare_paise, max(min_commission_paise, raw))


async def get_online_captain_user_ids_in_city(
    db: AsyncSession,
    city_id: Optional[UUID],
    exclude_captain_id: Optional[UUID] = None,
    vehicle_category_slug: Optional[str] = None,
) -> list[UUID]:
    if city_id is None:
        return []
    stmt = select(Captain).where(
        Captain.city_id == city_id,
        Captain.status == CaptainStatus.approved,
        Captain.is_online.is_(True),
    )
    if exclude_captain_id is not None:
        stmt = stmt.where(Captain.id != exclude_captain_id)
    captains = list((await db.execute(stmt)).scalars().all())
    if not captains:
        return []
    if not vehicle_category_slug:
        return [c.user_id for c in captains]

    target_slug = resolve_category_slug_from_vehicle_type(vehicle_category_slug)
    cap_ids = [c.id for c in captains]
    v_rows = (
        await db.execute(
            select(Vehicle)
            .where(Vehicle.captain_id.in_(cap_ids))
            .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
        )
    ).scalars().all()
    v_map: dict[UUID, list[Vehicle]] = {cid: [] for cid in cap_ids}
    for v in v_rows:
        v_map.setdefault(v.captain_id, []).append(v)

    all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    cats_by_id = {c.id: c for c in all_cats}
    cats_by_slug = {c.slug.lower(): c for c in all_cats}

    matched_user_ids: list[UUID] = []
    for cap in captains:
        eligible = await compute_captain_eligible_category_slugs(
            db,
            cap,
            vehicles=v_map.get(cap.id, []),
            categories_by_id=cats_by_id,
            categories_by_slug=cats_by_slug,
        )
        if target_slug in eligible:
            matched_user_ids.append(cap.user_id)
    return matched_user_ids


async def build_captain_detail(
    captain: Captain, db: AsyncSession, include_admin_fields: bool = False
) -> CaptainDetailResponse | AdminCaptainResponse:
    user = (await db.execute(select(User).where(User.id == captain.user_id))).scalar_one_or_none()
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == captain.user_id))
    ).scalar_one_or_none()

    city_name = None
    city_row = None
    if captain.city_id:
        city_row = (
            await db.execute(
                select(City).where(City.id == captain.city_id, City.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        city_name = city_row.name if city_row else None

    docs = (
        await db.execute(
            select(CaptainDocument)
            .where(CaptainDocument.captain_id == captain.id)
            .order_by(CaptainDocument.created_at.desc())
        )
    ).scalars().all()
    vehicles = (
        await db.execute(
            select(Vehicle)
            .where(Vehicle.captain_id == captain.id)
            .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
        )
    ).scalars().all()

    cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
    online_block_reason: Optional[str] = None
    if not user or not user.mobile_number:
        online_block_reason = "Add your 10-digit mobile number in your Profile before going online."
    elif cap_status != CaptainStatus.approved.value:
        online_block_reason = f"Account status is '{cap_status}'. Admin approval is required before going online."
    elif captain.city_id is None or city_row is None:
        online_block_reason = "Select an active operating city in your profile before going online."
    elif not (city_row.is_active and city_row.is_operationally_authorized):
        online_block_reason = f"City '{city_row.name}' is currently inactive or unauthorized."

    doc_types_present = {
        (d.document_type.value if hasattr(d.document_type, "value") else str(d.document_type))
        for d in docs
        if (d.status.value if hasattr(d.status, "value") else str(d.status)) != DocumentStatus.rejected.value
    }
    has_aadhaar = "aadhaar_front" in doc_types_present and "aadhaar_back" in doc_types_present
    has_dl = "driving_license_front" in doc_types_present
    has_no_dl_declaration = (
        not captain.has_driving_license
        and bool(captain.no_license_sanction)
        and bool(captain.no_license_statement)
        and bool(captain.kyc_declaration_accepted)
    )
    kyc_complete = bool(
        has_aadhaar and captain.kyc_declaration_accepted and (has_dl or has_no_dl_declaration)
    )

    all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    cats_by_id = {c.id: c for c in all_cats}
    cats_by_slug = {c.slug.lower(): c for c in all_cats}
    serialized_vehicles: list[VehicleResponse] = []
    for v in vehicles:
        cat = cats_by_id.get(v.vehicle_category_id) if v.vehicle_category_id else None
        if cat is None:
            cat = cats_by_slug.get(resolve_category_slug_from_vehicle_type(v.vehicle_type))
        v_resp = VehicleResponse.model_validate(v)
        v_resp.vehicle_category_slug = cat.slug if cat else resolve_category_slug_from_vehicle_type(v.vehicle_type)
        v_resp.vehicle_category_name = cat.display_name if cat else (v_resp.vehicle_category_slug or "Bike").replace("_", "-").title()
        serialized_vehicles.append(v_resp)

    base_kwargs = dict(
        id=captain.id,
        user_id=captain.user_id,
        city_id=captain.city_id,
        city_name=city_name,
        full_name=profile.full_name if profile else None,
        mobile_number=user.mobile_number if user else None,
        email=user.email if user else None,
        status=cap_status,
        is_online=captain.is_online,
        is_available=captain.is_available,
        current_latitude=captain.current_latitude,
        current_longitude=captain.current_longitude,
        total_rides=captain.total_rides,
        total_earnings_paise=captain.total_earnings_paise,
        outstanding_dues_paise=captain.outstanding_dues_paise,
        rating_average=captain.rating_average,
        rating_count=captain.rating_count,
        online_block_reason=online_block_reason,
        has_driving_license=captain.has_driving_license,
        no_license_sanction=captain.no_license_sanction,
        no_license_statement=captain.no_license_statement,
        kyc_declaration_accepted=captain.kyc_declaration_accepted,
        kyc_declaration_text=captain.kyc_declaration_text,
        kyc_declaration_accepted_at=captain.kyc_declaration_accepted_at,
        kyc_declaration_ip=captain.kyc_declaration_ip,
        kyc_complete=kyc_complete,
        documents=[CaptainDocumentResponse.model_validate(d) for d in docs],
        vehicles=serialized_vehicles,
        created_at=captain.created_at,
    )

    if not include_admin_fields:
        return CaptainDetailResponse(**base_kwargs)

    doc_statuses = {
        (d.status.value if hasattr(d.status, "value") else str(d.status)) for d in docs
    }
    if not docs:
        agg_doc_status = DocumentStatus.not_submitted.value
    elif DocumentStatus.rejected.value in doc_statuses:
        agg_doc_status = DocumentStatus.rejected.value
    elif all(s == DocumentStatus.approved.value for s in doc_statuses):
        agg_doc_status = DocumentStatus.approved.value
    elif DocumentStatus.under_review.value in doc_statuses:
        agg_doc_status = DocumentStatus.under_review.value
    else:
        agg_doc_status = DocumentStatus.submitted.value

    return AdminCaptainResponse(**base_kwargs, documents_status=agg_doc_status)


async def _serialize_captain_active_ride(
    db: AsyncSession, req: RideRequest, ride: Ride
) -> CaptainActiveRideResponse:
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

    p_row = (
        await db.execute(
            select(Passenger, UserProfile, User)
            .outerjoin(UserProfile, UserProfile.user_id == Passenger.user_id)
            .outerjoin(User, User.id == Passenger.user_id)
            .where(Passenger.id == req.passenger_id)
        )
    ).first()
    p_rating = p_row[0].rating_average if p_row else 0.0
    p_name = _mask_passenger_name(p_row[1].full_name if p_row and p_row[1] else None)
    p_mobile = p_row[2].mobile_number if p_row and p_row[2] else None

    snap = req.fare_breakdown_snapshot or {}
    fare_for_calc = ride.final_fare_paise if ride.final_fare_paise is not None else (req.estimated_fare_paise or 0)
    rate_pct, min_comm = await resolve_city_commission_config(db, req.city_id)
    comm_paise = compute_commission_paise(fare_for_calc, rate_pct, min_comm)

    cash = (
        await db.execute(select(CashCollection).where(CashCollection.ride_id == ride.id))
    ).scalar_one_or_none()
    if cash:
        comm_paise = cash.commission_paise
        earning_paise = cash.captain_earning_paise
    else:
        earning_paise = max(0, fare_for_calc - comm_paise)

    req_cat_slug = getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike"
    req_cat_name = snap.get("vehicle_category_name") or (
        "E-Rickshaw" if req_cat_slug == "e_rickshaw" else req_cat_slug.replace("_", "-").title()
    )
    if req.vehicle_category_id:
        cat_row = (
            await db.execute(select(VehicleCategory).where(VehicleCategory.id == req.vehicle_category_id))
        ).scalar_one_or_none()
        if cat_row:
            req_cat_slug = cat_row.slug
            req_cat_name = cat_row.display_name

    return CaptainActiveRideResponse(
        ride_id=ride.id,
        request_id=req.id,
        status=normalize_ride_status(req, ride),
        city_name=city_name,
        vehicle_category_id=req.vehicle_category_id,
        vehicle_category_slug=req_cat_slug,
        vehicle_category_name=req_cat_name,
        pickup_zone_name=pz_name,
        destination_zone_name=dz_name,
        passenger_masked_name=p_name,
        passenger_mobile_number=p_mobile,
        passenger_rating=p_rating,
        pickup_address=req.pickup_address,
        pickup_latitude=req.pickup_latitude,
        pickup_longitude=req.pickup_longitude,
        destination_address=req.destination_address,
        destination_latitude=req.destination_latitude,
        destination_longitude=req.destination_longitude,
        estimated_distance_km=req.estimated_distance_km,
        estimated_duration_minutes=req.estimated_duration_minutes,
        estimated_fare_paise=req.estimated_fare_paise,
        final_fare_paise=ride.final_fare_paise,
        commission_paise=comm_paise,
        captain_earning_paise=earning_paise,
        route_coordinates=snap.get("route_coordinates"),
        assigned_at=ride.assigned_at,
        captain_arrived_at=ride.captain_arrived_at,
        ride_started_at=ride.ride_started_at,
        ride_completed_at=ride.ride_completed_at,
    )


async def get_open_offers_for_captain(
    captain: Captain, db: AsyncSession
) -> list[CaptainOfferResponse]:
    cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
    if cap_status != CaptainStatus.approved.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only approved captains can view ride offers",
        )
    if not captain.is_online or captain.city_id is None or not captain.is_available:
        return []

    all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    cats_by_id = {c.id: c for c in all_cats}
    cats_by_slug = {c.slug.lower(): c for c in all_cats}
    eligible_slugs = await compute_captain_eligible_category_slugs(
        db,
        captain,
        categories_by_id=cats_by_id,
        categories_by_slug=cats_by_slug,
    )
    if not eligible_slugs:
        return []

    now_utc = datetime.now(timezone.utc)
    PickupZone = aliased(ServiceZone)
    DestZone = aliased(ServiceZone)

    declined_ids = set(
        (
            await db.execute(
                select(RideAssignment.ride_request_id).where(
                    RideAssignment.captain_id == captain.id,
                    RideAssignment.response == AssignmentResponse.rejected,
                )
            )
        )
        .scalars()
        .all()
    )

    rows = (
        await db.execute(
            select(RideRequest, City.name, PickupZone.name, DestZone.name, UserProfile.full_name)
            .outerjoin(City, City.id == RideRequest.city_id)
            .outerjoin(PickupZone, PickupZone.id == RideRequest.pickup_zone_id)
            .outerjoin(DestZone, DestZone.id == RideRequest.destination_zone_id)
            .join(Passenger, Passenger.id == RideRequest.passenger_id)
            .outerjoin(UserProfile, UserProfile.user_id == Passenger.user_id)
            .where(
                RideRequest.city_id == captain.city_id,
                RideRequest.status == RideRequestStatus.searching,
                func.coalesce(RideRequest.vehicle_category_slug, "bike").in_(eligible_slugs),
            )
            .order_by(RideRequest.created_at.desc())
        )
    ).all()

    rate_pct, min_comm = await resolve_city_commission_config(db, captain.city_id, now_utc=now_utc)
    offers: list[CaptainOfferResponse] = []

    for req, city_name, pz_name, dz_name, p_full_name in rows:
        if req.id in declined_ids:
            continue
        exp = _as_utc(req.expires_at)
        if exp is not None and exp <= now_utc:
            continue
        seconds_remaining = int(max(0, (exp - now_utc).total_seconds())) if exp else 300
        est_fare = req.estimated_fare_paise or 0
        est_comm = compute_commission_paise(est_fare, rate_pct, min_comm)
        est_earning = max(0, est_fare - est_comm)
        snap = req.fare_breakdown_snapshot or {}
        req_slug = (getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike").lower()
        cat_obj = cats_by_id.get(req.vehicle_category_id) if req.vehicle_category_id else cats_by_slug.get(req_slug)

        offers.append(
            CaptainOfferResponse(
                request_id=req.id,
                city_name=city_name,
                vehicle_category_id=req.vehicle_category_id or (cat_obj.id if cat_obj else None),
                vehicle_category_slug=cat_obj.slug if cat_obj else req_slug,
                vehicle_category_name=cat_obj.display_name if cat_obj else (snap.get("vehicle_category_name") or req_slug.replace("_", "-").title()),
                pickup_zone_name=pz_name,
                destination_zone_name=dz_name,
                passenger_masked_name=_mask_passenger_name(p_full_name),
                pickup_address=req.pickup_address,
                pickup_latitude=req.pickup_latitude,
                pickup_longitude=req.pickup_longitude,
                destination_address=req.destination_address,
                destination_latitude=req.destination_latitude,
                destination_longitude=req.destination_longitude,
                estimated_distance_km=req.estimated_distance_km,
                estimated_duration_minutes=req.estimated_duration_minutes,
                estimated_fare_paise=req.estimated_fare_paise,
                estimated_earning_paise=est_earning,
                route_coordinates=snap.get("route_coordinates"),
                created_at=req.created_at,
                expires_at=req.expires_at,
                seconds_remaining=seconds_remaining,
            )
        )
    return offers


async def get_captain_active_ride(
    captain: Captain, db: AsyncSession
) -> Optional[CaptainActiveRideResponse]:
    row = (
        await db.execute(
            select(Ride, RideRequest)
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                Ride.captain_id == captain.id,
                RideRequest.status.in_(
                    [
                        RideRequestStatus.assigned,
                        RideRequestStatus.captain_arrived,
                        RideRequestStatus.in_progress,
                    ]
                ),
            )
            .order_by(Ride.created_at.desc())
            .limit(1)
        )
    ).first()
    if not row:
        return None
    ride, req = row
    return await _serialize_captain_active_ride(db, req, ride)


async def _resolve_captain_ride(
    captain: Captain, ride_or_request_id: UUID, db: AsyncSession
) -> tuple[Ride, RideRequest]:
    ride = (
        await db.execute(
            select(Ride).where(
                Ride.id == ride_or_request_id,
                Ride.captain_id == captain.id,
            )
        )
    ).scalar_one_or_none()
    if ride:
        req = (
            await db.execute(select(RideRequest).where(RideRequest.id == ride.request_id))
        ).scalar_one()
        return ride, req

    req = (
        await db.execute(select(RideRequest).where(RideRequest.id == ride_or_request_id))
    ).scalar_one_or_none()
    if req:
        ride = (
            await db.execute(
                select(Ride).where(Ride.request_id == req.id, Ride.captain_id == captain.id)
            )
        ).scalar_one_or_none()
        if ride:
            return ride, req

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")


async def _emit_ride_status_ws(
    db: AsyncSession,
    req: RideRequest,
    ride: Optional[Ride],
    captain: Captain,
    status_str: str,
    *,
    redis: Any = None,
    captain_ride: Optional[CaptainActiveRideResponse] = None,
) -> None:
    """Broadcast committed ride status update to passenger, captain, and admins."""
    passenger_user_id = (
        await db.execute(select(Passenger.user_id).where(Passenger.id == req.passenger_id))
    ).scalar_one_or_none()

    passenger_payload = {
        "type": "ride_status_update",
        "request_id": str(req.id),
        "ride_id": str(ride.id) if ride else None,
        "status": status_str,
    }
    captain_payload = {
        "type": "ride_status_update",
        "request_id": str(req.id),
        "ride_id": str(ride.id) if ride else None,
        "status": status_str,
    }

    if passenger_user_id:
        passenger_ride = await serialize_ride_request(
            db,
            req,
            ride=ride,
            include_passenger_otp=status_str in ("CAPTAIN_ASSIGNED", "CAPTAIN_ARRIVING", "CAPTAIN_ARRIVED"),
            redis=redis,
        )
        passenger_payload["ride"] = passenger_ride.model_dump(mode="json")
        await ws_manager.send_to_user(passenger_user_id, passenger_payload)

    if ride is not None and status_str in (
        "CAPTAIN_ASSIGNED",
        "CAPTAIN_ARRIVING",
        "CAPTAIN_ARRIVED",
        "IN_PROGRESS",
    ):
        cap_view = captain_ride or await _serialize_captain_active_ride(db, req, ride)
        captain_payload["ride"] = cap_view.model_dump(mode="json")

    await ws_manager.send_to_user(captain.user_id, captain_payload)
    await ws_manager.broadcast_to_admins(
        {
            "type": "admin_ride_update",
            "request_id": str(req.id),
            "ride_id": str(ride.id) if ride else None,
            "status": status_str,
        }
    )
    if ride is not None and status_str in (
        "COMPLETED",
        "CANCELLED_BY_CAPTAIN",
        "CANCELLED_BY_PASSENGER",
        "CANCELLED_BY_ADMIN",
    ):
        ws_manager.clear_ride_subscriptions(str(ride.id))


async def accept_ride_offer(
    captain: Captain,
    request_id: UUID,
    db: AsyncSession,
    redis: Any,
    actor_user_id: UUID,
) -> CaptainActiveRideResponse:
    cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
    if cap_status != CaptainStatus.approved.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Captain account is not approved")
    if not captain.is_online:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Go online before accepting rides")
    if not captain.is_available:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You already have an active ride")

    lock_key = f"ride_accept_lock:{request_id}"
    acquired = await redis.set(lock_key, str(captain.id), nx=True, ex=15)
    if not acquired:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride offer is already being claimed")

    try:
        req = (
            await db.execute(select(RideRequest).where(RideRequest.id == request_id))
        ).scalar_one_or_none()
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride request not found")
        if captain.city_id is None or req.city_id != captain.city_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ride request is in another city")

        req_slug = (getattr(req, "vehicle_category_slug", None) or "bike").lower()
        eligible_slugs = await compute_captain_eligible_category_slugs(db, captain)
        if req_slug not in eligible_slugs:
            cat_label = "E-Rickshaw" if req_slug == "e_rickshaw" else req_slug.replace("_", "-").title()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your approved active vehicle is not eligible for {cat_label} rides.",
            )

        now_utc = datetime.now(timezone.utc)
        exp = _as_utc(req.expires_at)
        if exp is not None and exp <= now_utc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ride offer has expired")

        cur_status = req.status.value if hasattr(req.status, "value") else str(req.status)
        if cur_status != RideRequestStatus.searching.value:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride offer is no longer available")

        existing_ride = (
            await db.execute(select(Ride).where(Ride.request_id == req.id))
        ).scalar_one_or_none()
        if existing_ride is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ride already assigned to another captain")

        pin = generate_ride_otp()
        pin_hash = hash_otp(pin)

        ride = Ride(
            request_id=req.id,
            passenger_id=req.passenger_id,
            captain_id=captain.id,
            assigned_at=now_utc,
            start_otp=pin_hash,
        )
        db.add(ride)
        await db.flush()

        db.add(
            RideOTP(
                ride_id=ride.id,
                otp_hash=pin_hash,
                expires_at=now_utc + timedelta(hours=24),
                is_used=False,
            )
        )

        existing_assign = (
            await db.execute(
                select(RideAssignment).where(
                    RideAssignment.ride_request_id == req.id,
                    RideAssignment.captain_id == captain.id,
                )
            )
        ).scalar_one_or_none()
        if existing_assign:
            existing_assign.response = AssignmentResponse.accepted
            existing_assign.responded_at = now_utc
        else:
            db.add(
                RideAssignment(
                    ride_request_id=req.id,
                    captain_id=captain.id,
                    offered_at=now_utc,
                    responded_at=now_utc,
                    response=AssignmentResponse.accepted,
                    attempt_number=1,
                )
            )

        req.status = RideRequestStatus.assigned
        captain.is_available = False

        db.add(
            RideStatusHistory(
                ride_request_id=req.id,
                previous_status=cur_status,
                new_status=RideRequestStatus.assigned.value,
                changed_by_user_id=actor_user_id,
                metadata_={"captain_id": str(captain.id), "ride_id": str(ride.id)},
            )
        )

        await db.flush()
        await db.refresh(ride)
        await db.refresh(req)

        # Cache plaintext 4-digit PIN in Redis strictly for owning Passenger
        await redis.set(f"ride_otp:{req.id}", pin, ex=86400)
        await redis.delete(f"ride_otp_attempts:{req.id}")

        captain_view = await _serialize_captain_active_ride(db, req, ride)
        other_captains = await get_online_captain_user_ids_in_city(
            db,
            captain.city_id,
            exclude_captain_id=captain.id,
            vehicle_category_slug=req_slug,
        )
        await cancel_pending_ride_offer_pushes(db, request_id=req.id)
        push_enqueued = await enqueue_customer_ride_status_push(
            db,
            request_id=req.id,
            status_str="CAPTAIN_ASSIGNED",
            passenger_id=req.passenger_id,
            ride_id=ride.id,
        )
        await db.commit()
        if push_enqueued > 0:
            notify_push_worker()

        await _emit_ride_status_ws(
            db, req, ride, captain, "CAPTAIN_ASSIGNED", redis=redis, captain_ride=captain_view
        )
        await ws_manager.broadcast_to_users(
            other_captains, {"type": "offer_taken", "request_id": str(req.id)}
        )

        return captain_view
    finally:
        await redis.delete(lock_key)


async def decline_ride_offer(captain: Captain, request_id: UUID, db: AsyncSession) -> dict:
    req = (await db.execute(select(RideRequest).where(RideRequest.id == request_id))).scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride request not found")

    now_utc = datetime.now(timezone.utc)
    existing = (
        await db.execute(
            select(RideAssignment).where(
                RideAssignment.ride_request_id == request_id,
                RideAssignment.captain_id == captain.id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        if existing.response == AssignmentResponse.accepted:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Offer already accepted")
        existing.response = AssignmentResponse.rejected
        existing.responded_at = now_utc
    else:
        db.add(
            RideAssignment(
                ride_request_id=request_id,
                captain_id=captain.id,
                offered_at=now_utc,
                responded_at=now_utc,
                response=AssignmentResponse.rejected,
                attempt_number=1,
            )
        )
    await db.commit()
    return {"message": "Offer declined", "request_id": str(request_id)}


async def mark_captain_arriving(
    captain: Captain, ride_or_request_id: UUID, db: AsyncSession, actor_user_id: UUID, redis: Any = None
) -> CaptainActiveRideResponse:
    ride, req = await _resolve_captain_ride(captain, ride_or_request_id, db)
    cur = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur != RideRequestStatus.assigned.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot mark arriving from status '{normalize_ride_status(req, ride)}'",
        )
    snap = dict(req.fare_breakdown_snapshot or {})
    snap["captain_arriving"] = True
    req.fare_breakdown_snapshot = snap
    db.add(
        RideStatusHistory(
            ride_request_id=req.id,
            previous_status="CAPTAIN_ASSIGNED",
            new_status="CAPTAIN_ARRIVING",
            changed_by_user_id=actor_user_id,
        )
    )
    captain_view = await _serialize_captain_active_ride(db, req, ride)
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="CAPTAIN_ARRIVING",
        passenger_id=req.passenger_id,
        ride_id=ride.id,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()
    await _emit_ride_status_ws(
        db, req, ride, captain, "CAPTAIN_ARRIVING", redis=redis, captain_ride=captain_view
    )
    return captain_view


async def mark_captain_arrived(
    captain: Captain, ride_or_request_id: UUID, db: AsyncSession, actor_user_id: UUID, redis: Any = None
) -> CaptainActiveRideResponse:
    ride, req = await _resolve_captain_ride(captain, ride_or_request_id, db)
    cur = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur != RideRequestStatus.assigned.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot mark arrived from status '{normalize_ride_status(req, ride)}'",
        )
    now_utc = datetime.now(timezone.utc)
    prev_norm = normalize_ride_status(req, ride)
    req.status = RideRequestStatus.captain_arrived
    ride.captain_arrived_at = now_utc
    snap = dict(req.fare_breakdown_snapshot or {})
    snap.pop("captain_arriving", None)
    req.fare_breakdown_snapshot = snap

    db.add(
        RideStatusHistory(
            ride_request_id=req.id,
            previous_status=prev_norm,
            new_status=RideRequestStatus.captain_arrived.value,
            changed_by_user_id=actor_user_id,
        )
    )
    captain_view = await _serialize_captain_active_ride(db, req, ride)
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="CAPTAIN_ARRIVED",
        passenger_id=req.passenger_id,
        ride_id=ride.id,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()
    await _emit_ride_status_ws(
        db, req, ride, captain, "CAPTAIN_ARRIVED", redis=redis, captain_ride=captain_view
    )
    return captain_view


async def verify_and_start_ride(
    captain: Captain,
    ride_or_request_id: UUID,
    otp: str,
    db: AsyncSession,
    redis: Any,
    actor_user_id: UUID,
) -> CaptainActiveRideResponse:
    ride, req = await _resolve_captain_ride(captain, ride_or_request_id, db)
    cur = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur not in (RideRequestStatus.assigned.value, RideRequestStatus.captain_arrived.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot start ride from status '{normalize_ride_status(req, ride)}'",
        )

    attempts_key = f"ride_otp_attempts:{req.id}"
    attempts = int(await redis.get(attempts_key) or 0)
    if attempts >= MAX_RIDE_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum ride PIN verification attempts exceeded",
        )

    ride_otp = (
        await db.execute(select(RideOTP).where(RideOTP.ride_id == ride.id))
    ).scalar_one_or_none()
    otp_hash = ride_otp.otp_hash if ride_otp else ride.start_otp
    if not otp_hash or (ride_otp and ride_otp.is_used):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ride start PIN is unavailable or already used")

    if not verify_otp(otp.strip(), otp_hash):
        await redis.incr(attempts_key)
        await redis.expire(attempts_key, 3600)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid start-ride PIN")

    now_utc = datetime.now(timezone.utc)
    if ride_otp:
        ride_otp.is_used = True
        ride_otp.used_at = now_utc
    ride.otp_verified_at = now_utc
    ride.ride_started_at = now_utc
    req.status = RideRequestStatus.in_progress

    await redis.delete(f"ride_otp:{req.id}", attempts_key)

    db.add(
        RideStatusHistory(
            ride_request_id=req.id,
            previous_status=cur,
            new_status=RideRequestStatus.in_progress.value,
            changed_by_user_id=actor_user_id,
        )
    )
    captain_view = await _serialize_captain_active_ride(db, req, ride)
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="IN_PROGRESS",
        passenger_id=req.passenger_id,
        ride_id=ride.id,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()
    await _emit_ride_status_ws(
        db, req, ride, captain, "IN_PROGRESS", redis=redis, captain_ride=captain_view
    )
    return captain_view


async def _append_ledger_entry(
    db: AsyncSession,
    *,
    entity_type: LedgerEntityType,
    entity_id: UUID,
    transaction_type: LedgerTransactionType,
    ride_id: Optional[UUID],
    amount_paise: int,
    description: str,
) -> FinancialLedger:
    last = (
        await db.execute(
            select(FinancialLedger.balance_after_paise)
            .where(
                FinancialLedger.entity_type == entity_type,
                FinancialLedger.entity_id == entity_id,
            )
            .order_by(FinancialLedger.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    prev_balance = int(last or 0)
    entry = FinancialLedger(
        entity_type=entity_type,
        entity_id=entity_id,
        transaction_type=transaction_type,
        ride_id=ride_id,
        amount_paise=amount_paise,
        balance_after_paise=prev_balance + amount_paise,
        description=description,
    )
    db.add(entry)
    await db.flush()
    return entry


async def complete_ride(
    captain: Captain,
    ride_or_request_id: UUID,
    actual_distance_km: Optional[float],
    db: AsyncSession,
    actor_user_id: UUID,
) -> CaptainActiveRideResponse:
    ride, req = await _resolve_captain_ride(captain, ride_or_request_id, db)
    cur = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur != RideRequestStatus.in_progress.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ride must be IN_PROGRESS before completion (current: {normalize_ride_status(req, ride)})",
        )

    now_utc = datetime.now(timezone.utc)
    distance_km = float(
        actual_distance_km
        if actual_distance_km is not None
        else (req.estimated_distance_km or 1.0)
    )

    waiting_minutes = 0.0
    if ride.captain_arrived_at and ride.ride_started_at:
        arr = _as_utc(ride.captain_arrived_at)
        started = _as_utc(ride.ride_started_at)
        if arr and started and started > arr:
            waiting_minutes = round((started - arr).total_seconds() / 60.0, 2)

    snap = req.fare_breakdown_snapshot or {}
    req_cat_slug = getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike"
    req_cat_name = snap.get("vehicle_category_name") or (
        "E-Rickshaw" if req_cat_slug == "e_rickshaw" else req_cat_slug.replace("_", "-").title()
    )

    base_fare = int(snap.get("base_fare_paise", SYSTEM_DEFAULT_BASE_FARE_PAISE))
    min_fare = int(snap.get("minimum_fare_paise", SYSTEM_DEFAULT_MINIMUM_FARE_PAISE))
    per_min = int(snap.get("per_minute_fare_paise", 0))
    booking_fee = int(snap.get("booking_fee_paise", 0))
    min_dist_km = float(snap.get("min_distance_km", 0.0) or 0.0)
    wait_per_min = int(snap.get("waiting_charge_per_min_paise", SYSTEM_DEFAULT_WAITING_CHARGE_PER_MIN_PAISE))
    free_wait = int(snap.get("free_waiting_minutes", SYSTEM_DEFAULT_FREE_WAITING_MINUTES))
    rounding_unit = int(snap.get("rounding_unit_paise", 1) or 1)
    surge = float(snap.get("surge_multiplier", 1.0) or 1.0)
    promo_discount = int(snap.get("promo_discount_paise", 0))

    if snap.get("per_km_fare_paise") is not None:
        per_km = int(snap["per_km_fare_paise"])
    elif req.fare_configuration_id:
        cfg = (
            await db.execute(
                select(FareConfiguration).where(FareConfiguration.id == req.fare_configuration_id)
            )
        ).scalar_one_or_none()
        per_km = cfg.per_km_fare_paise if cfg else SYSTEM_DEFAULT_PER_KM_FARE_PAISE
    elif req.estimated_distance_km and req.estimated_distance_km > 0 and snap.get("distance_fare_paise") is not None:
        per_km = round(int(snap["distance_fare_paise"]) / float(req.estimated_distance_km))
    else:
        per_km = SYSTEM_DEFAULT_PER_KM_FARE_PAISE

    duration_minutes = req.estimated_duration_minutes or max(1, round(distance_km * 2.5))
    if ride.ride_started_at:
        started_utc = _as_utc(ride.ride_started_at)
        if started_utc and now_utc > started_utc:
            elapsed_min = round((now_utc - started_utc).total_seconds() / 60.0)
            if elapsed_min > 0:
                duration_minutes = elapsed_min

    fare_res = calculate_fare(
        distance_km=distance_km,
        base_fare_paise=base_fare,
        per_km_fare_paise=per_km,
        minimum_fare_paise=min_fare,
        waiting_minutes=waiting_minutes,
        free_waiting_minutes=free_wait,
        waiting_charge_per_min_paise=wait_per_min,
        promo_discount_paise=promo_discount,
        duration_minutes=float(duration_minutes),
        per_minute_fare_paise=per_min,
        booking_fee_paise=booking_fee,
        min_distance_km=min_dist_km,
        rounding_unit_paise=rounding_unit,
        surge_multiplier=surge,
    )

    rate_pct, min_comm = await resolve_city_commission_config(db, req.city_id, now_utc=now_utc)
    commission_paise = compute_commission_paise(fare_res.final_fare_paise, rate_pct, min_comm)
    captain_earning_paise = max(0, fare_res.final_fare_paise - commission_paise)

    ride.actual_distance_km = round(distance_km, 2)
    ride.actual_duration_minutes = int(duration_minutes)
    ride.final_fare_paise = fare_res.final_fare_paise
    ride.ride_completed_at = now_utc
    req.status = RideRequestStatus.completed

    db.add(
        FareBreakdown(
            ride_id=ride.id,
            fare_config_id=req.fare_configuration_id,
            vehicle_category_id=req.vehicle_category_id,
            base_fare_paise=fare_res.base_fare_paise,
            distance_fare_paise=fare_res.distance_fare_paise,
            per_minute_fare_paise=fare_res.time_fare_paise,
            booking_fee_paise=fare_res.booking_fee_paise,
            waiting_fare_paise=fare_res.waiting_fare_paise,
            promo_discount_paise=fare_res.promo_discount_paise,
            final_fare_paise=fare_res.final_fare_paise,
            surge_multiplier=fare_res.surge_multiplier,
            distance_km=round(distance_km, 2),
            waiting_minutes=waiting_minutes,
            calculation_version="v2",
            snapshot_config={
                "name": snap.get("fare_configuration_name", f"Standard {req_cat_name} Fare"),
                "vehicle_category_slug": req_cat_slug,
                "vehicle_category_name": req_cat_name,
                "fare_config_version": int(snap.get("fare_config_version", 1)),
                "base_fare_paise": base_fare,
                "per_km_fare_paise": per_km,
                "per_minute_fare_paise": per_min,
                "booking_fee_paise": booking_fee,
                "minimum_fare_paise": min_fare,
                "min_distance_km": min_dist_km,
                "waiting_charge_per_min_paise": wait_per_min,
                "free_waiting_minutes": free_wait,
                "rounding_unit_paise": rounding_unit,
                "surge_multiplier": surge,
                "commission_rate_percent": rate_pct,
            },
        )
    )

    db.add(
        CashCollection(
            ride_id=ride.id,
            captain_id=captain.id,
            passenger_id=req.passenger_id,
            total_fare_paise=fare_res.final_fare_paise,
            commission_paise=commission_paise,
            captain_earning_paise=captain_earning_paise,
            collected_at=now_utc,
            confirmed_at=now_utc,
        )
    )

    await _append_ledger_entry(
        db,
        entity_type=LedgerEntityType.captain,
        entity_id=captain.id,
        transaction_type=LedgerTransactionType.ride_earning,
        ride_id=ride.id,
        amount_paise=fare_res.final_fare_paise,
        description=f"Ride {ride.id} cash fare earned",
    )
    await _append_ledger_entry(
        db,
        entity_type=LedgerEntityType.captain,
        entity_id=captain.id,
        transaction_type=LedgerTransactionType.commission,
        ride_id=ride.id,
        amount_paise=-commission_paise,
        description=f"Platform commission ({rate_pct:.1f}%) for ride {ride.id}",
    )
    await _append_ledger_entry(
        db,
        entity_type=LedgerEntityType.platform,
        entity_id=PLATFORM_LEDGER_ENTITY_ID,
        transaction_type=LedgerTransactionType.commission,
        ride_id=ride.id,
        amount_paise=commission_paise,
        description=f"Commission earned from ride {ride.id}",
    )

    captain.total_rides += 1
    captain.total_earnings_paise += captain_earning_paise
    captain.outstanding_dues_paise += commission_paise
    captain.is_available = captain.is_online

    passenger = (
        await db.execute(select(Passenger).where(Passenger.id == req.passenger_id))
    ).scalar_one_or_none()
    if passenger:
        passenger.total_rides += 1

    db.add(
        RideStatusHistory(
            ride_request_id=req.id,
            previous_status=cur,
            new_status=RideRequestStatus.completed.value,
            changed_by_user_id=actor_user_id,
            metadata_={
                "final_fare_paise": fare_res.final_fare_paise,
                "commission_paise": commission_paise,
                "captain_earning_paise": captain_earning_paise,
            },
        )
    )
    await db.flush()
    captain_view = await _serialize_captain_active_ride(db, req, ride)
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="COMPLETED",
        passenger_id=req.passenger_id,
        ride_id=ride.id,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()
    await _emit_ride_status_ws(
        db, req, ride, captain, "COMPLETED", captain_ride=captain_view
    )
    return captain_view


async def cancel_ride_by_captain(
    captain: Captain,
    ride_or_request_id: UUID,
    reason: Optional[str],
    db: AsyncSession,
    redis: Any,
    actor_user_id: UUID,
) -> dict:
    ride, req = await _resolve_captain_ride(captain, ride_or_request_id, db)
    cur = req.status.value if hasattr(req.status, "value") else str(req.status)
    if cur not in (RideRequestStatus.assigned.value, RideRequestStatus.captain_arrived.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel ride in status '{normalize_ride_status(req, ride)}'",
        )

    now_utc = datetime.now(timezone.utc)
    ride.cancelled_at = now_utc
    ride.cancel_reason = reason
    ride.cancelled_by = CancelledBy.captain
    req.status = RideRequestStatus.cancelled

    snap = dict(req.fare_breakdown_snapshot or {})
    snap.pop("captain_arriving", None)
    snap["cancelled_by"] = "captain"
    snap["cancel_reason"] = reason
    snap["cancelled_at"] = now_utc.isoformat()
    req.fare_breakdown_snapshot = snap

    captain.is_available = captain.is_online
    await redis.delete(f"ride_otp:{req.id}", f"ride_otp_attempts:{req.id}")

    db.add(
        RideStatusHistory(
            ride_request_id=req.id,
            previous_status=cur,
            new_status=RideRequestStatus.cancelled.value,
            changed_by_user_id=actor_user_id,
            metadata_={"reason": reason, "cancelled_by": "captain"},
        )
    )
    push_enqueued = await enqueue_customer_ride_status_push(
        db,
        request_id=req.id,
        status_str="CANCELLED_BY_CAPTAIN",
        passenger_id=req.passenger_id,
        ride_id=ride.id,
    )
    await db.commit()
    if push_enqueued > 0:
        notify_push_worker()
    await _emit_ride_status_ws(db, req, ride, captain, "CANCELLED_BY_CAPTAIN")
    return {
        "message": "Ride cancelled",
        "request_id": str(req.id),
        "ride_id": str(ride.id),
        "status": "CANCELLED_BY_CAPTAIN",
    }


async def get_captain_rides_paginated(
    captain: Captain, page: int, size: int, db: AsyncSession
) -> dict[str, Any]:
    total = (
        await db.execute(select(func.count(Ride.id)).where(Ride.captain_id == captain.id))
    ).scalar() or 0

    rows = (
        await db.execute(
            select(Ride, RideRequest, CashCollection)
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .outerjoin(CashCollection, CashCollection.ride_id == Ride.id)
            .where(Ride.captain_id == captain.id)
            .order_by(Ride.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
    ).all()

    items = []
    for ride, req, cash in rows:
        snap = req.fare_breakdown_snapshot or {}
        cat_slug = getattr(req, "vehicle_category_slug", None) or snap.get("vehicle_category_slug") or "bike"
        cat_name = snap.get("vehicle_category_name") or (
            "E-Rickshaw" if cat_slug == "e_rickshaw" else cat_slug.replace("_", "-").title()
        )
        items.append(
            {
                "id": str(ride.id),
                "request_id": str(req.id),
                "ride_id": str(ride.id),
                "status": normalize_ride_status(req, ride),
                "vehicle_category_slug": cat_slug,
                "vehicle_category_name": cat_name,
                "pickup_address": req.pickup_address,
                "destination_address": req.destination_address,
                "estimated_distance_km": req.estimated_distance_km,
                "estimated_fare_paise": req.estimated_fare_paise,
                "final_fare_paise": ride.final_fare_paise,
                "captain_earning_paise": cash.captain_earning_paise if cash else None,
                "commission_paise": cash.commission_paise if cash else None,
                "created_at": ride.created_at.isoformat(),
                "ride_completed_at": ride.ride_completed_at.isoformat() if ride.ride_completed_at else None,
            }
        )

    pages = max(1, math.ceil(total / size)) if total > 0 else 1
    return {
        "items": items,
        "total": int(total),
        "page": page,
        "size": size,
        "pages": pages,
    }


async def get_captain_earnings_summary(captain: Captain, db: AsyncSession) -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    today_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)

    rows = (
        await db.execute(
            select(CashCollection, Ride, RideRequest)
            .join(Ride, Ride.id == CashCollection.ride_id)
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(CashCollection.captain_id == captain.id)
            .order_by(CashCollection.collected_at.desc())
        )
    ).all()

    today_earned = 0
    week_earned = 0
    month_earned = 0
    today_rides_count = 0
    recent_collections = []

    for cash, ride, req in rows:
        c_at = _as_utc(cash.collected_at) or now_utc
        if c_at >= month_start:
            month_earned += cash.captain_earning_paise
        if c_at >= week_start:
            week_earned += cash.captain_earning_paise
        if c_at >= today_start:
            today_earned += cash.captain_earning_paise
            today_rides_count += 1

        if len(recent_collections) < 10:
            recent_collections.append(
                {
                    "id": str(cash.id),
                    "ride_id": str(ride.id),
                    "pickup_address": req.pickup_address,
                    "destination_address": req.destination_address,
                    "total_fare_paise": cash.total_fare_paise,
                    "commission_paise": cash.commission_paise,
                    "captain_earning_paise": cash.captain_earning_paise,
                    "collected_at": cash.collected_at.isoformat(),
                }
            )

    # Compute real online hours from today's LocationUpdate span if present
    loc_times = (
        await db.execute(
            select(func.min(LocationUpdate.timestamp), func.max(LocationUpdate.timestamp))
            .where(
                LocationUpdate.captain_id == captain.id,
                LocationUpdate.timestamp >= today_start,
            )
        )
    ).first()
    today_hours_online = 0.0
    if loc_times and loc_times[0] and loc_times[1]:
        t_min = _as_utc(loc_times[0])
        t_max = _as_utc(loc_times[1])
        if t_min and t_max and t_max > t_min:
            today_hours_online = round((t_max - t_min).total_seconds() / 3600.0, 2)

    return {
        "captain_id": str(captain.id),
        "total_earned_paise": captain.total_earnings_paise,
        "month_earned_paise": month_earned,
        "week_earned_paise": week_earned,
        "today_earned_paise": today_earned,
        "outstanding_dues_paise": captain.outstanding_dues_paise,
        "today_rides_count": today_rides_count,
        "total_rides": captain.total_rides,
        "today_hours_online": today_hours_online,
        "currency": "INR",
        "recent_collections": recent_collections,
    }
