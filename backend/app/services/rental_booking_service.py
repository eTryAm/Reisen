"""
Rent a Car Booking Engine, Concurrency Protection, Lifecycle State Machine,
Payment Records, and Dispute Workflow Service.
"""

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID
import uuid

from fastapi import HTTPException, status
import redis.asyncio as aioredis
from sqlalchemy import and_, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.city import City
from app.models.notification import NotificationChannel
from app.models.rental import (
    CONFIRMED_RESERVATION_STATUSES,
    ModerationStatus,
    ProviderAccountStatus,
    RentalAvailabilityBlock,
    RentalBooking,
    RentalBookingStatus,
    RentalBookingStatusHistory,
    RentalDispute,
    RentalDisputeStatus,
    RentalPaymentRecord,
    RentalPaymentStatus,
    RentalProvider,
    RentalVehicle,
    RentalVehiclePricing,
    RentalVehicleStatus,
)
from app.models.user import User, UserProfile
from app.schemas.rental import (
    RentalBookingCreateRequest,
    RentalBookingPaymentUpdateRequest,
    RentalDisputeCreateRequest,
)
from app.services.email_service import send_email_notification
from app.services.notification_service import create_and_push_notification
from app.services.rental_pricing_service import calculate_rental_quote
from app.services.rental_settings_service import ensure_rental_marketplace_settings

# Allowed state machine transitions enforced server-side
RENTAL_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    RentalBookingStatus.booking_requested.value: {
        RentalBookingStatus.pending_provider_confirmation.value,
        RentalBookingStatus.confirmed.value,
        RentalBookingStatus.rejected.value,
        RentalBookingStatus.cancelled.value,
    },
    RentalBookingStatus.pending_provider_confirmation.value: {
        RentalBookingStatus.confirmed.value,
        RentalBookingStatus.rejected.value,
        RentalBookingStatus.cancelled.value,
    },
    RentalBookingStatus.confirmed.value: {
        RentalBookingStatus.payment_pending.value,
        RentalBookingStatus.payment_confirmed.value,
        RentalBookingStatus.ready_for_pickup.value,
        RentalBookingStatus.rental_active.value,
        RentalBookingStatus.cancellation_requested.value,
        RentalBookingStatus.cancelled.value,
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.payment_pending.value: {
        RentalBookingStatus.payment_confirmed.value,
        RentalBookingStatus.ready_for_pickup.value,
        RentalBookingStatus.cancellation_requested.value,
        RentalBookingStatus.cancelled.value,
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.payment_confirmed.value: {
        RentalBookingStatus.ready_for_pickup.value,
        RentalBookingStatus.rental_active.value,
        RentalBookingStatus.cancellation_requested.value,
        RentalBookingStatus.cancelled.value,
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.ready_for_pickup.value: {
        RentalBookingStatus.rental_active.value,
        RentalBookingStatus.cancellation_requested.value,
        RentalBookingStatus.cancelled.value,
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.rental_active.value: {
        RentalBookingStatus.completed.value,
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.cancellation_requested.value: {
        RentalBookingStatus.cancelled.value,
        RentalBookingStatus.confirmed.value,
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.disputed.value: {
        RentalBookingStatus.completed.value,
        RentalBookingStatus.cancelled.value,
    },
    RentalBookingStatus.completed.value: {
        RentalBookingStatus.disputed.value,
    },
    RentalBookingStatus.cancelled.value: set(),
    RentalBookingStatus.rejected.value: set(),
}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def _acquire_vehicle_lock(
    redis: Optional[aioredis.Redis],
    key: str,
    ttl_seconds: int = 12,
) -> Optional[str]:
    if redis is None:
        return None
    token = uuid.uuid4().hex
    try:
        acquired = await redis.set(key, token, nx=True, ex=ttl_seconds)
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This vehicle booking slot is currently being updated. Please retry in a moment.",
            )
        return token
    except HTTPException:
        raise
    except Exception:
        return None


async def _release_vehicle_lock(
    redis: Optional[aioredis.Redis],
    key: str,
    token: Optional[str],
) -> None:
    if redis is None or not token:
        return
    try:
        current = await redis.get(key)
        if current == token or (isinstance(current, bytes) and current.decode() == token):
            await redis.delete(key)
    except Exception:
        pass


async def _lock_vehicle_row(db: AsyncSession, vehicle_id: UUID) -> RentalVehicle:
    """Lock the RentalVehicle row on PostgreSQL (`FOR UPDATE`) to serialize concurrent confirmations."""
    try:
        vehicle = (
            await db.execute(
                select(RentalVehicle).where(RentalVehicle.id == vehicle_id).with_for_update()
            )
        ).scalar_one_or_none()
    except OperationalError:
        # SQLite fallback in unit/integration tests
        vehicle = (
            await db.execute(select(RentalVehicle).where(RentalVehicle.id == vehicle_id))
        ).scalar_one_or_none()
    if vehicle is None or vehicle.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return vehicle


async def assert_no_overlap(
    db: AsyncSession,
    *,
    vehicle_id: UUID,
    start_at: datetime,
    end_at: datetime,
    exclude_booking_id: Optional[UUID] = None,
) -> None:
    start_utc = _ensure_utc(start_at)
    end_utc = _ensure_utc(end_at)
    booking_stmt = select(RentalBooking.booking_code).where(
        RentalBooking.vehicle_id == vehicle_id,
        RentalBooking.status.in_(CONFIRMED_RESERVATION_STATUSES),
        RentalBooking.start_at < end_utc,
        RentalBooking.end_at > start_utc,
    )
    if exclude_booking_id is not None:
        booking_stmt = booking_stmt.where(RentalBooking.id != exclude_booking_id)

    conflict_code = (await db.execute(booking_stmt.limit(1))).scalar_one_or_none()
    if conflict_code is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vehicle is already booked for overlapping dates.",
        )

    block = (
        await db.execute(
            select(RentalAvailabilityBlock.id).where(
                RentalAvailabilityBlock.vehicle_id == vehicle_id,
                RentalAvailabilityBlock.start_at < end_utc,
                RentalAvailabilityBlock.end_at > start_utc,
            ).limit(1)
        )
    ).scalar_one_or_none()
    if block is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Selected dates are blocked or under maintenance.",
        )


def serialize_booking(
    booking: RentalBooking,
    *,
    provider: Optional[RentalProvider],
    vehicle: Optional[RentalVehicle],
    city_name: Optional[str],
    status_history: Optional[list[RentalBookingStatusHistory]] = None,
    payment_records: Optional[list[RentalPaymentRecord]] = None,
    include_customer_contact: bool = True,
) -> dict[str, Any]:
    snap = booking.pricing_snapshot or {}
    v_snap = snap.get("vehicle_snapshot") or {}
    p_snap = snap.get("provider_snapshot") or {}

    return {
        "id": booking.id,
        "booking_code": booking.booking_code,
        "customer_user_id": booking.customer_user_id,
        "provider_id": booking.provider_id,
        "vehicle_id": booking.vehicle_id,
        "city_id": booking.city_id,
        "city_name": city_name,
        "start_at": booking.start_at,
        "end_at": booking.end_at,
        "rental_mode": booking.rental_mode,
        "with_driver": booking.with_driver,
        "pricing_unit_applied": booking.pricing_unit_applied,
        "pickup_type": booking.pickup_type,
        "pickup_address": booking.pickup_address,
        "dropoff_address": booking.dropoff_address,
        "customer_name": booking.customer_name,
        "customer_phone": booking.customer_phone if include_customer_contact else None,
        "customer_email": booking.customer_email if include_customer_contact else None,
        "special_requests": booking.special_requests,
        "status": booking.status,
        "payment_method": booking.payment_method,
        "payment_status": booking.payment_status,
        "base_rental_paise": booking.base_rental_paise,
        "weekend_peak_adjustment_paise": booking.weekend_peak_adjustment_paise,
        "driver_charge_paise": booking.driver_charge_paise,
        "extra_charges_paise": booking.extra_charges_paise,
        "tax_paise": booking.tax_paise,
        "platform_fee_paise": booking.platform_fee_paise,
        "discount_paise": booking.discount_paise,
        "security_deposit_paise": booking.security_deposit_paise,
        "total_rental_paise": booking.total_rental_paise,
        "total_payable_paise": booking.total_payable_paise,
        "platform_commission_paise": booking.platform_commission_paise,
        "provider_net_paise": booking.provider_net_paise,
        "pricing_snapshot": snap,
        "policy_snapshot": booking.policy_snapshot,
        "rejection_reason": booking.rejection_reason,
        "cancellation_reason": booking.cancellation_reason,
        "cancelled_by": booking.cancelled_by,
        "cancelled_at": booking.cancelled_at,
        "confirmed_at": booking.confirmed_at,
        "pickup_at": booking.pickup_at,
        "completed_at": booking.completed_at,
        "provider_driver_disabled_conflict": booking.provider_driver_disabled_conflict,
        "provider_summary": (
            {
                "id": str(provider.id),
                "business_name": provider.business_name,
                "contact_phone": provider.contact_phone,
                "contact_email": provider.contact_email,
                "business_address": provider.business_address,
                "is_verified": provider.is_verified,
            }
            if provider
            else p_snap
        ),
        "vehicle_summary": (
            {
                "id": str(vehicle.id),
                "title": vehicle.title,
                "manufacturer": vehicle.manufacturer,
                "model": vehicle.model,
                "vehicle_category": vehicle.vehicle_category,
                "transmission": vehicle.transmission,
                "fuel_type": vehicle.fuel_type,
                "seating_capacity": vehicle.seating_capacity,
                "registration_masked": vehicle.registration_masked,
                "pickup_location_address": vehicle.pickup_location_address,
            }
            if vehicle
            else v_snap
        ),
        "status_history": [
            {
                "id": h.id,
                "previous_status": h.previous_status,
                "new_status": h.new_status,
                "actor_role": h.actor_role,
                "reason": h.reason,
                "created_at": h.created_at,
            }
            for h in (status_history or [])
        ],
        "payment_records": [
            {
                "id": pr.id,
                "booking_id": pr.booking_id,
                "record_type": pr.record_type,
                "payment_method": pr.payment_method,
                "amount_paise": pr.amount_paise,
                "status": pr.status,
                "external_reference": pr.external_reference,
                "verified_at": pr.verified_at,
                "notes": pr.notes,
                "created_at": pr.created_at,
            }
            for pr in (payment_records or [])
        ],
        "created_at": booking.created_at,
        "updated_at": booking.updated_at,
    }


async def hydrate_bookings(
    db: AsyncSession,
    bookings: list[RentalBooking],
) -> list[dict[str, Any]]:
    if not bookings:
        return []
    p_ids = list({b.provider_id for b in bookings})
    v_ids = list({b.vehicle_id for b in bookings})
    c_ids = list({b.city_id for b in bookings})
    b_ids = [b.id for b in bookings]

    providers = {
        p.id: p
        for p in (await db.execute(select(RentalProvider).where(RentalProvider.id.in_(p_ids)))).scalars().all()
    }
    vehicles = {
        v.id: v
        for v in (await db.execute(select(RentalVehicle).where(RentalVehicle.id.in_(v_ids)))).scalars().all()
    }
    cities = {
        cid: cname
        for cid, cname in (await db.execute(select(City.id, City.name).where(City.id.in_(c_ids)))).all()
    }
    hist_rows = (
        await db.execute(
            select(RentalBookingStatusHistory)
            .where(RentalBookingStatusHistory.booking_id.in_(b_ids))
            .order_by(RentalBookingStatusHistory.created_at.asc())
        )
    ).scalars().all()
    hist_map: dict[UUID, list[RentalBookingStatusHistory]] = {}
    for h in hist_rows:
        hist_map.setdefault(h.booking_id, []).append(h)

    pay_rows = (
        await db.execute(
            select(RentalPaymentRecord)
            .where(RentalPaymentRecord.booking_id.in_(b_ids))
            .order_by(RentalPaymentRecord.created_at.asc())
        )
    ).scalars().all()
    pay_map: dict[UUID, list[RentalPaymentRecord]] = {}
    for pr in pay_rows:
        pay_map.setdefault(pr.booking_id, []).append(pr)

    out: list[dict[str, Any]] = []
    for b in bookings:
        # Attach loaded child lists directly for uniform serialization without lazy loads
        item = serialize_booking(
            b,
            provider=providers.get(b.provider_id),
            vehicle=vehicles.get(b.vehicle_id),
            city_name=cities.get(b.city_id),
        )
        item["status_history"] = [
            {
                "id": h.id,
                "previous_status": h.previous_status,
                "new_status": h.new_status,
                "actor_role": h.actor_role,
                "reason": h.reason,
                "created_at": h.created_at,
            }
            for h in hist_map.get(b.id, [])
        ]
        item["payment_records"] = [
            {
                "id": pr.id,
                "booking_id": pr.booking_id,
                "record_type": pr.record_type,
                "payment_method": pr.payment_method,
                "amount_paise": pr.amount_paise,
                "status": pr.status,
                "external_reference": pr.external_reference,
                "verified_at": pr.verified_at,
                "notes": pr.notes,
                "created_at": pr.created_at,
            }
            for pr in pay_map.get(b.id, [])
        ]
        out.append(item)
    return out


async def create_rental_booking(
    db: AsyncSession,
    *,
    customer_user: User,
    payload: RentalBookingCreateRequest,
    redis: Optional[aioredis.Redis] = None,
) -> RentalBooking:
    # 1. Idempotency check
    if payload.idempotency_key:
        existing = (
            await db.execute(
                select(RentalBooking).where(
                    RentalBooking.customer_user_id == customer_user.id,
                    RentalBooking.idempotency_key == payload.idempotency_key.strip(),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    mkt = await ensure_rental_marketplace_settings(db)
    if not mkt.is_marketplace_enabled:
        raise HTTPException(status_code=503, detail="Rent a Car marketplace is currently paused by administration.")

    lock_key = f"rental:vehicle_lock:{payload.vehicle_id}"
    lock_token = await _acquire_vehicle_lock(redis, lock_key, ttl_seconds=12)
    try:
        vehicle = await _lock_vehicle_row(db, payload.vehicle_id)
        if vehicle.status != RentalVehicleStatus.published.value:
            raise HTTPException(status_code=400, detail="Vehicle listing is not published")
        if vehicle.moderation_status != ModerationStatus.approved.value:
            raise HTTPException(status_code=400, detail="Vehicle listing is awaiting moderation")
        if not vehicle.is_available_toggle:
            raise HTTPException(status_code=409, detail="Vehicle is currently marked unavailable by provider")

        provider = (
            await db.execute(
                select(RentalProvider).where(
                    RentalProvider.id == vehicle.provider_id,
                    RentalProvider.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if provider is None or provider.status != ProviderAccountStatus.approved.value:
            raise HTTPException(status_code=400, detail="Provider is currently unavailable")

        pricing = (
            await db.execute(
                select(RentalVehiclePricing).where(RentalVehiclePricing.vehicle_id == vehicle.id)
            )
        ).scalar_one_or_none()
        if pricing is None:
            raise HTTPException(status_code=400, detail="Vehicle pricing configuration missing")

        await assert_no_overlap(
            db,
            vehicle_id=vehicle.id,
            start_at=payload.start_at,
            end_at=payload.end_at,
        )

        quote = calculate_rental_quote(
            vehicle=vehicle,
            pricing=pricing,
            provider=provider,
            mkt_settings=mkt,
            start_at=payload.start_at,
            end_at=payload.end_at,
            with_driver=payload.with_driver,
        )

        profile = (
            await db.execute(select(UserProfile).where(UserProfile.user_id == customer_user.id))
        ).scalar_one_or_none()
        cust_name = (payload.customer_name or (profile.full_name if profile else None) or "Reisen Customer").strip()
        cust_phone = (payload.customer_phone or customer_user.mobile_number or "").strip()
        if not cust_phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Customer mobile number is required to submit a car rental request.",
            )
        cust_email = (payload.customer_email or customer_user.email or None)

        booking = RentalBooking(
            booking_code=f"RNC-{uuid.uuid4().hex[:8].upper()}",
            idempotency_key=payload.idempotency_key.strip() if payload.idempotency_key else None,
            customer_user_id=customer_user.id,
            provider_id=provider.id,
            vehicle_id=vehicle.id,
            city_id=vehicle.city_id,
            start_at=quote["start_at"],
            end_at=quote["end_at"],
            rental_mode=quote["rental_mode"],
            with_driver=quote["with_driver"],
            pricing_unit_applied=quote["pricing_unit_applied"],
            pickup_type=payload.pickup_type,
            pickup_address=payload.pickup_address.strip() if payload.pickup_address else vehicle.pickup_location_address,
            dropoff_address=payload.dropoff_address.strip() if payload.dropoff_address else vehicle.pickup_location_address,
            customer_name=cust_name,
            customer_phone=cust_phone,
            customer_email=cust_email,
            special_requests=payload.special_requests.strip() if payload.special_requests else None,
            status=RentalBookingStatus.booking_requested.value,
            payment_method=payload.payment_method,
            payment_status=RentalPaymentStatus.pending.value,
            base_rental_paise=quote["base_rental_paise"],
            weekend_peak_adjustment_paise=quote["weekend_peak_adjustment_paise"],
            driver_charge_paise=quote["driver_charge_paise"],
            extra_charges_paise=quote["extra_charges_paise"],
            tax_paise=quote["tax_paise"],
            platform_fee_paise=quote["platform_fee_paise"],
            discount_paise=quote["discount_paise"],
            security_deposit_paise=quote["security_deposit_paise"],
            total_rental_paise=quote["total_rental_paise"],
            total_payable_paise=quote["total_payable_paise"],
            platform_commission_paise=quote["platform_commission_paise"],
            provider_net_paise=quote["provider_net_paise"],
            pricing_snapshot=quote["pricing_snapshot"],
            policy_snapshot={
                "cancellation_policy": vehicle.cancellation_policy or provider.cancellation_policy or mkt.default_cancellation_policy,
                "pickup_drop_instructions": vehicle.pickup_drop_instructions or provider.pickup_drop_policy,
                "rental_terms": vehicle.rental_terms,
                "driver_terms": vehicle.driver_terms if quote["with_driver"] else None,
            },
        )
        db.add(booking)
        await db.flush()

        db.add(
            RentalBookingStatusHistory(
                booking_id=booking.id,
                previous_status=None,
                new_status=RentalBookingStatus.booking_requested.value,
                changed_by_user_id=customer_user.id,
                actor_role="customer",
                reason="Booking request submitted by customer",
            )
        )

        # Create explicit separated pending payment tracking records (rental vs refundable deposit)
        pay_method_rec = "provider_direct_upi" if payload.payment_method == "provider_direct_upi" else "cash"
        db.add(
            RentalPaymentRecord(
                booking_id=booking.id,
                provider_id=provider.id,
                record_type="rental_charge",
                payment_method=pay_method_rec,
                amount_paise=booking.total_rental_paise,
                status="pending",
                notes="Agreed car rental total",
            )
        )
        if booking.security_deposit_paise > 0:
            db.add(
                RentalPaymentRecord(
                    booking_id=booking.id,
                    provider_id=provider.id,
                    record_type="security_deposit",
                    payment_method=pay_method_rec,
                    amount_paise=booking.security_deposit_paise,
                    status="pending",
                    notes="Refundable security deposit due at pickup",
                )
            )

        await create_and_push_notification(
            db,
            user_id=provider.user_id,
            subject=f"New Car Rental Request: {booking.booking_code}",
            body=f"{cust_name} requested {vehicle.title} ({quote['rental_mode'].replace('_', ' ')}).",
            channel=NotificationChannel.in_app,
            metadata={"booking_id": str(booking.id), "booking_code": booking.booking_code},
            commit=False,
        )
        await create_and_push_notification(
            db,
            user_id=customer_user.id,
            subject=f"Rental Request Submitted: {booking.booking_code}",
            body=f"Your booking request for {vehicle.title} has been sent to {provider.business_name}.",
            channel=NotificationChannel.in_app,
            metadata={"booking_id": str(booking.id), "booking_code": booking.booking_code},
            commit=False,
        )
        await db.flush()
    finally:
        await _release_vehicle_lock(redis, lock_key, lock_token)

    await send_email_notification(
        provider.contact_email,
        f"New Reisen Rental Request {booking.booking_code}",
        f"Hello {provider.owner_name},\n\nYou received a rental request ({booking.booking_code}) for {vehicle.title}.\nSign in to your Partner Portal to confirm or review.\n",
    )
    return booking


async def transition_rental_booking(
    db: AsyncSession,
    *,
    booking: RentalBooking,
    target_status: str,
    actor_user: User,
    actor_role: str,
    reason: Optional[str] = None,
    redis: Optional[aioredis.Redis] = None,
) -> RentalBooking:
    current = booking.status
    allowed = RENTAL_ALLOWED_TRANSITIONS.get(current, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid rental booking transition from '{current}' to '{target_status}'.",
        )

    now_utc = datetime.now(timezone.utc)
    if target_status in (
        RentalBookingStatus.rejected.value,
        RentalBookingStatus.cancelled.value,
    ) and actor_role in ("provider", "admin") and not (reason and reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a reason for rejecting or cancelling this booking.",
        )

    lock_key = f"rental:confirm_lock:{booking.vehicle_id}"
    lock_token = (
        await _acquire_vehicle_lock(redis, lock_key, ttl_seconds=12)
        if target_status == RentalBookingStatus.confirmed.value
        else None
    )
    try:
        if target_status == RentalBookingStatus.confirmed.value:
            vehicle = await _lock_vehicle_row(db, booking.vehicle_id)
            if vehicle.status != RentalVehicleStatus.published.value or not vehicle.is_available_toggle:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Vehicle must be published and available to confirm bookings.",
                )
            await assert_no_overlap(
                db,
                vehicle_id=booking.vehicle_id,
                start_at=booking.start_at,
                end_at=booking.end_at,
                exclude_booking_id=booking.id,
            )
            booking.confirmed_at = now_utc

        elif target_status == RentalBookingStatus.rejected.value:
            booking.rejection_reason = (reason or "Rejected by provider").strip()
        elif target_status == RentalBookingStatus.cancelled.value:
            booking.cancellation_reason = (reason or f"Cancelled by {actor_role}").strip()
            booking.cancelled_by = actor_role
            booking.cancelled_at = now_utc
        elif target_status == RentalBookingStatus.payment_confirmed.value:
            booking.payment_status = RentalPaymentStatus.paid.value
        elif target_status == RentalBookingStatus.rental_active.value:
            booking.pickup_at = now_utc
        elif target_status == RentalBookingStatus.completed.value:
            booking.completed_at = now_utc

        booking.status = target_status
        db.add(
            RentalBookingStatusHistory(
                booking_id=booking.id,
                previous_status=current,
                new_status=target_status,
                changed_by_user_id=actor_user.id,
                actor_role=actor_role,
                reason=reason.strip() if reason else None,
            )
        )

        provider = (
            await db.execute(select(RentalProvider).where(RentalProvider.id == booking.provider_id))
        ).scalar_one_or_none()
        notify_uid = provider.user_id if actor_role == "customer" and provider else booking.customer_user_id
        await create_and_push_notification(
            db,
            user_id=notify_uid,
            subject=f"Booking {booking.booking_code}: {target_status.replace('_', ' ').title()}",
            body=reason.strip() if reason else f"Booking status updated to {target_status.replace('_', ' ')}.",
            channel=NotificationChannel.in_app,
            metadata={"booking_id": str(booking.id), "status": target_status},
            commit=False,
        )
        await db.flush()
    finally:
        await _release_vehicle_lock(redis, lock_key, lock_token)

    return booking


async def record_booking_payment(
    db: AsyncSession,
    *,
    booking: RentalBooking,
    payload: RentalBookingPaymentUpdateRequest,
    actor_user: User,
) -> RentalPaymentRecord:
    now_utc = datetime.now(timezone.utc)
    rec = RentalPaymentRecord(
        booking_id=booking.id,
        provider_id=booking.provider_id,
        record_type=payload.record_type,
        payment_method=payload.payment_method,
        amount_paise=payload.amount_paise,
        status=payload.status,
        external_reference=payload.external_reference.strip() if payload.external_reference else None,
        verified_by_user_id=actor_user.id if payload.status in ("verified_paid", "refunded") else None,
        verified_at=now_utc if payload.status in ("verified_paid", "refunded") else None,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(rec)

    if payload.record_type == "rental_charge" and payload.status == "verified_paid":
        booking.payment_status = RentalPaymentStatus.paid.value
    elif payload.record_type in ("rental_refund", "deposit_refund") and payload.status == "refunded":
        if payload.record_type == "rental_refund":
            booking.payment_status = RentalPaymentStatus.refunded.value

    await db.flush()
    return rec


async def create_rental_dispute(
    db: AsyncSession,
    *,
    booking: RentalBooking,
    actor_user: User,
    actor_role: str,
    payload: RentalDisputeCreateRequest,
) -> RentalDispute:
    dispute = RentalDispute(
        dispute_code=f"DSP-{uuid.uuid4().hex[:8].upper()}",
        booking_id=booking.id,
        provider_id=booking.provider_id,
        raised_by_user_id=actor_user.id,
        raised_by_role=actor_role,
        category=payload.category,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        status=RentalDisputeStatus.open.value,
    )
    db.add(dispute)
    await db.flush()
    return dispute
