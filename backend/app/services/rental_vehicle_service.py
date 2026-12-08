"""
Rent a Car Vehicle Management, Gallery Metadata, Independent Pricing, Search Discovery,
Driver-Conflict Guarding, and Availability Calendar Service.
"""

from datetime import datetime, timezone
import math
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.city import City
from app.models.notification import NotificationChannel
from app.models.rental import (
    ACTIVE_BOOKING_STATUSES,
    CONFIRMED_RESERVATION_STATUSES,
    ModerationStatus,
    ProviderAccountStatus,
    RentalAvailabilityBlock,
    RentalBooking,
    RentalBookingStatusHistory,
    RentalMarketplaceSettings,
    RentalProvider,
    RentalProviderServiceCity,
    RentalVehicle,
    RentalVehicleImage,
    RentalVehiclePricing,
    RentalVehicleStatus,
    mask_registration_number,
)
from app.models.user import User
from app.schemas.rental import (
    RentalAvailabilityBlockCreate,
    RentalVehicleCreateRequest,
    RentalVehicleUpdateRequest,
)
from app.services.media_storage_service import delete_object
from app.services.notification_service import create_and_push_notification
from app.services.rental_settings_service import ensure_rental_marketplace_settings


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_vehicle_media_urls(image_id: UUID) -> tuple[str, str]:
    base = f"/api/v1/rentals/media/{image_id}"
    return base, f"{base}?variant=thumb"


def serialize_vehicle_image(img: RentalVehicleImage) -> dict[str, Any]:
    url, thumb_url = build_vehicle_media_urls(img.id)
    return {
        "id": img.id,
        "vehicle_id": img.vehicle_id,
        "image_category": img.image_category,
        "file_name": img.file_name,
        "mime_type": img.mime_type,
        "file_size_bytes": img.file_size_bytes,
        "width": img.width,
        "height": img.height,
        "sort_order": img.sort_order,
        "is_cover": img.is_cover,
        "is_hidden_by_admin": img.is_hidden_by_admin,
        "moderation_note": img.moderation_note,
        "url": url,
        "thumb_url": thumb_url,
        "created_at": img.created_at,
    }


def serialize_vehicle_pricing(pricing: RentalVehiclePricing) -> dict[str, Any]:
    return {
        "id": pricing.id,
        "vehicle_id": pricing.vehicle_id,
        "hourly_rate_paise": pricing.hourly_rate_paise,
        "daily_rate_paise": pricing.daily_rate_paise,
        "weekly_rate_paise": pricing.weekly_rate_paise,
        "weekend_rate_paise": pricing.weekend_rate_paise,
        "weekend_days": pricing.weekend_days if pricing.weekend_days is not None else [5, 6],
        "seasonal_rules": pricing.seasonal_rules or [],
        "peak_date_rules": pricing.peak_date_rules or [],
        "included_km_per_day": pricing.included_km_per_day,
        "included_km_per_hour": pricing.included_km_per_hour,
        "extra_km_charge_paise": pricing.extra_km_charge_paise,
        "security_deposit_paise": pricing.security_deposit_paise,
        "tax_percent": float(pricing.tax_percent or 0.0),
        "extra_charges": pricing.extra_charges or [],
        "pricing_version": pricing.pricing_version,
        "updated_at": pricing.updated_at,
    }


def serialize_rental_vehicle(
    vehicle: RentalVehicle,
    *,
    pricing: Optional[RentalVehiclePricing],
    images: list[RentalVehicleImage],
    provider: Optional[RentalProvider],
    city_name: Optional[str],
    include_private_fields: bool = False,
    is_currently_available: bool = True,
    availability_note: Optional[str] = None,
) -> dict[str, Any]:
    visible_imgs = (
        images if include_private_fields else [im for im in images if not im.is_hidden_by_admin]
    )
    visible_imgs_sorted = sorted(visible_imgs, key=lambda im: (not im.is_cover, im.sort_order, im.created_at))
    serialized_imgs = [serialize_vehicle_image(im) for im in visible_imgs_sorted]
    cover = next((im for im in serialized_imgs if im["is_cover"]), None) or (
        serialized_imgs[0] if serialized_imgs else None
    )

    provider_summary = None
    if provider is not None:
        logo_url = (
            f"/api/v1/rentals/providers/{provider.id}/logo"
            if provider.logo_storage_key
            else None
        )
        provider_summary = {
            "id": provider.id,
            "business_name": provider.business_name,
            "slug": provider.slug,
            "business_type": provider.business_type,
            "primary_city_name": city_name,
            "is_verified": bool(provider.is_verified and provider.status == ProviderAccountStatus.approved.value),
            "operating_hours": provider.operating_hours,
            "pickup_drop_policy": provider.pickup_drop_policy,
            "cancellation_policy": provider.cancellation_policy,
            "logo_url": logo_url,
        }

    return {
        "id": vehicle.id,
        "provider_id": vehicle.provider_id,
        "city_id": vehicle.city_id,
        "city_name": city_name,
        "title": vehicle.title,
        "manufacturer": vehicle.manufacturer,
        "model": vehicle.model,
        "variant": vehicle.variant,
        "model_year": vehicle.model_year,
        "vehicle_category": vehicle.vehicle_category,
        "color": vehicle.color,
        "registration_masked": vehicle.registration_masked,
        "registration_number": vehicle.registration_number if include_private_fields else None,
        "seating_capacity": vehicle.seating_capacity,
        "luggage_capacity": vehicle.luggage_capacity,
        "transmission": vehicle.transmission,
        "fuel_type": vehicle.fuel_type,
        "has_ac": vehicle.has_ac,
        "mileage_info": vehicle.mileage_info,
        "description": vehicle.description,
        "supports_self_drive": vehicle.supports_self_drive,
        "supports_with_driver": vehicle.supports_with_driver,
        "driver_available": vehicle.driver_available,
        "driver_charge_paise": vehicle.driver_charge_paise,
        "driver_charge_type": vehicle.driver_charge_type,
        "driver_availability_hours": vehicle.driver_availability_hours,
        "driver_terms": vehicle.driver_terms,
        "pickup_location_address": vehicle.pickup_location_address,
        "pickup_latitude": vehicle.pickup_latitude,
        "pickup_longitude": vehicle.pickup_longitude,
        "pickup_drop_instructions": vehicle.pickup_drop_instructions,
        "cancellation_policy": vehicle.cancellation_policy,
        "rental_terms": vehicle.rental_terms,
        "status": vehicle.status,
        "moderation_status": vehicle.moderation_status,
        "moderation_note": vehicle.moderation_note if include_private_fields else None,
        "is_available_toggle": vehicle.is_available_toggle,
        "is_currently_available": is_currently_available,
        "availability_note": availability_note,
        "cover_image_url": cover["url"] if cover else None,
        "cover_thumb_url": cover["thumb_url"] if cover else None,
        "images": serialized_imgs,
        "pricing": serialize_vehicle_pricing(pricing) if pricing else None,
        "provider": provider_summary,
        "created_at": vehicle.created_at,
        "updated_at": vehicle.updated_at,
    }


def _validate_vehicle_modes_and_driver(
    *,
    supports_self_drive: bool,
    supports_with_driver: bool,
    driver_available: bool,
) -> tuple[bool, bool, bool]:
    if not supports_self_drive and not (supports_with_driver or driver_available):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vehicle must support Self-Drive, With Driver, or both.",
        )
    if driver_available and not supports_with_driver:
        supports_with_driver = True
    if not supports_with_driver:
        driver_available = False
    return supports_self_drive, supports_with_driver, driver_available


async def check_vehicle_window_availability(
    db: AsyncSession,
    *,
    vehicle: RentalVehicle,
    provider: RentalProvider,
    start_at: datetime,
    end_at: datetime,
    exclude_booking_id: Optional[UUID] = None,
) -> tuple[bool, Optional[str]]:
    start_utc = _ensure_utc(start_at)
    end_utc = _ensure_utc(end_at)
    if end_utc <= start_utc:
        return False, "End time must be after pickup time"
    if provider.status != ProviderAccountStatus.approved.value or provider.deleted_at is not None:
        return False, "Service provider is currently inactive"
    if vehicle.deleted_at is not None or vehicle.status != RentalVehicleStatus.published.value:
        return False, "Vehicle listing is not published"
    if vehicle.moderation_status != ModerationStatus.approved.value:
        return False, "Vehicle listing is pending moderation approval"
    if not vehicle.is_available_toggle:
        return False, "Temporarily marked unavailable by provider"

    booking_stmt = select(RentalBooking.id).where(
        RentalBooking.vehicle_id == vehicle.id,
        RentalBooking.status.in_(CONFIRMED_RESERVATION_STATUSES),
        RentalBooking.start_at < end_utc,
        RentalBooking.end_at > start_utc,
    )
    if exclude_booking_id is not None:
        booking_stmt = booking_stmt.where(RentalBooking.id != exclude_booking_id)
    if (await db.execute(booking_stmt.limit(1))).scalar_one_or_none() is not None:
        return False, "Vehicle is already reserved for the selected dates"

    block_stmt = select(RentalAvailabilityBlock.id).where(
        RentalAvailabilityBlock.vehicle_id == vehicle.id,
        RentalAvailabilityBlock.start_at < end_utc,
        RentalAvailabilityBlock.end_at > start_utc,
    )
    if (await db.execute(block_stmt.limit(1))).scalar_one_or_none() is not None:
        return False, "Dates are blocked or scheduled for maintenance by provider"

    return True, None


async def create_provider_vehicle(
    db: AsyncSession,
    *,
    provider: RentalProvider,
    payload: RentalVehicleCreateRequest,
) -> tuple[RentalVehicle, RentalVehiclePricing]:
    mkt = await ensure_rental_marketplace_settings(db)
    allowed_cats = mkt.allowed_categories or ["hatchback", "sedan", "compact_suv", "suv", "mpv", "luxury", "ev"]
    if payload.vehicle_category not in allowed_cats:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Category '{payload.vehicle_category}' is disabled in marketplace settings.",
        )

    city_id = payload.city_id or provider.primary_city_id
    city = (
        await db.execute(select(City).where(City.id == city_id, City.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if city is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found")

    self_drive, with_driver, drv_avail = _validate_vehicle_modes_and_driver(
        supports_self_drive=payload.supports_self_drive,
        supports_with_driver=payload.supports_with_driver,
        driver_available=payload.driver_available,
    )

    initial_status = (
        RentalVehicleStatus.published.value if payload.publish else RentalVehicleStatus.draft.value
    )
    mod_status = (
        ModerationStatus.pending.value if mkt.require_vehicle_moderation else ModerationStatus.approved.value
    )
    reg_clean = payload.registration_number.strip().upper() if payload.registration_number else None

    vehicle = RentalVehicle(
        provider_id=provider.id,
        city_id=city_id,
        title=payload.title.strip(),
        manufacturer=payload.manufacturer.strip(),
        model=payload.model.strip(),
        variant=payload.variant.strip() if payload.variant else None,
        model_year=payload.model_year,
        vehicle_category=payload.vehicle_category,
        color=payload.color.strip() if payload.color else None,
        registration_number=reg_clean,
        registration_masked=mask_registration_number(reg_clean),
        seating_capacity=payload.seating_capacity,
        luggage_capacity=payload.luggage_capacity.strip() if payload.luggage_capacity else None,
        transmission=payload.transmission,
        fuel_type=payload.fuel_type,
        has_ac=payload.has_ac,
        mileage_info=payload.mileage_info.strip() if payload.mileage_info else None,
        description=payload.description.strip() if payload.description else None,
        supports_self_drive=self_drive,
        supports_with_driver=with_driver,
        driver_available=drv_avail,
        driver_charge_paise=payload.driver_charge_paise if with_driver else 0,
        driver_charge_type=payload.driver_charge_type,
        driver_availability_hours=payload.driver_availability_hours.strip() if payload.driver_availability_hours else None,
        driver_terms=payload.driver_terms.strip() if payload.driver_terms else None,
        pickup_location_address=payload.pickup_location_address.strip(),
        pickup_latitude=payload.pickup_latitude,
        pickup_longitude=payload.pickup_longitude,
        pickup_drop_instructions=payload.pickup_drop_instructions.strip() if payload.pickup_drop_instructions else None,
        cancellation_policy=(
            payload.cancellation_policy.strip()
            if payload.cancellation_policy
            else provider.cancellation_policy or mkt.default_cancellation_policy
        ),
        rental_terms=payload.rental_terms.strip() if payload.rental_terms else None,
        status=initial_status,
        moderation_status=mod_status,
        is_available_toggle=payload.is_available_toggle,
    )
    db.add(vehicle)
    await db.flush()

    p_in = payload.pricing
    pricing = RentalVehiclePricing(
        vehicle_id=vehicle.id,
        provider_id=provider.id,
        hourly_rate_paise=p_in.hourly_rate_paise,
        daily_rate_paise=p_in.daily_rate_paise,
        weekly_rate_paise=p_in.weekly_rate_paise,
        weekend_rate_paise=p_in.weekend_rate_paise,
        weekend_days=p_in.weekend_days,
        seasonal_rules=[r.model_dump() for r in p_in.seasonal_rules],
        peak_date_rules=[r.model_dump() for r in p_in.peak_date_rules],
        included_km_per_day=p_in.included_km_per_day,
        included_km_per_hour=p_in.included_km_per_hour,
        extra_km_charge_paise=p_in.extra_km_charge_paise,
        security_deposit_paise=p_in.security_deposit_paise,
        tax_percent=p_in.tax_percent,
        extra_charges=[e.model_dump() for e in p_in.extra_charges],
        pricing_version=1,
    )
    db.add(pricing)

    # Ensure city is registered under provider service cities
    existing_sc = (
        await db.execute(
            select(RentalProviderServiceCity).where(
                RentalProviderServiceCity.provider_id == provider.id,
                RentalProviderServiceCity.city_id == city_id,
            )
        )
    ).scalar_one_or_none()
    if existing_sc is None:
        db.add(RentalProviderServiceCity(provider_id=provider.id, city_id=city_id, is_active=True))

    await db.flush()
    return vehicle, pricing


async def update_provider_vehicle(
    db: AsyncSession,
    *,
    provider: RentalProvider,
    vehicle: RentalVehicle,
    pricing: RentalVehiclePricing,
    payload: RentalVehicleUpdateRequest,
    actor_user: User,
) -> tuple[RentalVehicle, RentalVehiclePricing, int]:
    if vehicle.provider_id != provider.id or vehicle.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")

    was_driver_enabled = bool(vehicle.driver_available and vehicle.supports_with_driver)

    if payload.city_id is not None:
        city = (
            await db.execute(select(City).where(City.id == payload.city_id, City.deleted_at.is_(None)))
        ).scalar_one_or_none()
        if city is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found")
        vehicle.city_id = payload.city_id

    for field in (
        "title",
        "manufacturer",
        "model",
        "variant",
        "color",
        "luggage_capacity",
        "mileage_info",
        "description",
        "driver_availability_hours",
        "driver_terms",
        "pickup_location_address",
        "pickup_drop_instructions",
        "cancellation_policy",
        "rental_terms",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(vehicle, field, val.strip() or None if field not in ("title", "manufacturer", "model", "pickup_location_address") else val.strip())

    for field in (
        "model_year",
        "vehicle_category",
        "seating_capacity",
        "transmission",
        "fuel_type",
        "has_ac",
        "driver_charge_paise",
        "driver_charge_type",
        "pickup_latitude",
        "pickup_longitude",
        "is_available_toggle",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(vehicle, field, val)

    if payload.registration_number is not None:
        reg_clean = payload.registration_number.strip().upper() or None
        vehicle.registration_number = reg_clean
        vehicle.registration_masked = mask_registration_number(reg_clean)

    next_self = payload.supports_self_drive if payload.supports_self_drive is not None else vehicle.supports_self_drive
    next_with = payload.supports_with_driver if payload.supports_with_driver is not None else vehicle.supports_with_driver
    next_drv = payload.driver_available if payload.driver_available is not None else vehicle.driver_available

    vehicle.supports_self_drive, vehicle.supports_with_driver, vehicle.driver_available = (
        _validate_vehicle_modes_and_driver(
            supports_self_drive=next_self,
            supports_with_driver=next_with,
            driver_available=next_drv,
        )
    )

    if payload.pricing is not None:
        p_in = payload.pricing
        pricing.hourly_rate_paise = p_in.hourly_rate_paise
        pricing.daily_rate_paise = p_in.daily_rate_paise
        pricing.weekly_rate_paise = p_in.weekly_rate_paise
        pricing.weekend_rate_paise = p_in.weekend_rate_paise
        pricing.weekend_days = p_in.weekend_days
        pricing.seasonal_rules = [r.model_dump() for r in p_in.seasonal_rules]
        pricing.peak_date_rules = [r.model_dump() for r in p_in.peak_date_rules]
        pricing.included_km_per_day = p_in.included_km_per_day
        pricing.included_km_per_hour = p_in.included_km_per_hour
        pricing.extra_km_charge_paise = p_in.extra_km_charge_paise
        pricing.security_deposit_paise = p_in.security_deposit_paise
        pricing.tax_percent = p_in.tax_percent
        pricing.extra_charges = [e.model_dump() for e in p_in.extra_charges]
        pricing.pricing_version = int(pricing.pricing_version or 1) + 1

    await db.flush()

    # Handle confirmed booking driver-disable conflict workflow explicitly without mutating snapshots
    now_driver_enabled = bool(vehicle.driver_available and vehicle.supports_with_driver)
    conflict_count = 0
    if was_driver_enabled and not now_driver_enabled:
        now_utc = datetime.now(timezone.utc)
        affected_bookings = (
            await db.execute(
                select(RentalBooking).where(
                    RentalBooking.vehicle_id == vehicle.id,
                    RentalBooking.with_driver.is_(True),
                    RentalBooking.end_at > now_utc,
                    RentalBooking.status.in_(ACTIVE_BOOKING_STATUSES),
                )
            )
        ).scalars().all()
        for b in affected_bookings:
            b.provider_driver_disabled_conflict = True
            conflict_count += 1
            db.add(
                RentalBookingStatusHistory(
                    booking_id=b.id,
                    previous_status=b.status,
                    new_status=b.status,
                    changed_by_user_id=actor_user.id,
                    actor_role="system",
                    reason=(
                        "Provider disabled driver service after booking creation. Original agreed driver "
                        "price remains preserved in snapshot pending customer/provider resolution or cancellation."
                    ),
                )
            )
            await create_and_push_notification(
                db,
                user_id=b.customer_user_id,
                subject=f"Driver Availability Notice for {b.booking_code}",
                body=(
                    f"{provider.business_name} updated driver availability for {vehicle.title}. "
                    "Your agreed pricing remains unchanged; please contact the provider or cancel if needed."
                ),
                channel=NotificationChannel.in_app,
                metadata={"booking_id": str(b.id), "booking_code": b.booking_code},
                commit=False,
            )

    await db.flush()
    return vehicle, pricing, conflict_count


async def create_availability_block(
    db: AsyncSession,
    *,
    provider: RentalProvider,
    vehicle: RentalVehicle,
    payload: RentalAvailabilityBlockCreate,
    actor_user: User,
) -> RentalAvailabilityBlock:
    if vehicle.provider_id != provider.id or vehicle.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    start_utc = _ensure_utc(payload.start_at)
    end_utc = _ensure_utc(payload.end_at)
    if end_utc <= start_utc:
        raise HTTPException(status_code=400, detail="Block end time must be after start time")

    overlap_booking = (
        await db.execute(
            select(RentalBooking.booking_code).where(
                RentalBooking.vehicle_id == vehicle.id,
                RentalBooking.status.in_(CONFIRMED_RESERVATION_STATUSES),
                RentalBooking.start_at < end_utc,
                RentalBooking.end_at > start_utc,
            ).limit(1)
        )
    ).scalar_one_or_none()
    if overlap_booking is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot block dates overlapping confirmed booking {overlap_booking}",
        )

    block = RentalAvailabilityBlock(
        vehicle_id=vehicle.id,
        provider_id=provider.id,
        start_at=start_utc,
        end_at=end_utc,
        block_type=payload.block_type,
        reason=payload.reason.strip() if payload.reason else None,
        created_by=actor_user.id,
    )
    db.add(block)
    await db.flush()
    return block


async def delete_vehicle_or_archive(
    db: AsyncSession,
    *,
    provider: RentalProvider,
    vehicle: RentalVehicle,
) -> str:
    if vehicle.provider_id != provider.id or vehicle.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")

    has_active_bookings = (
        await db.execute(
            select(RentalBooking.id).where(
                RentalBooking.vehicle_id == vehicle.id,
                RentalBooking.status.in_(ACTIVE_BOOKING_STATUSES),
            ).limit(1)
        )
    ).scalar_one_or_none()
    if has_active_bookings is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete or archive a vehicle with active or upcoming bookings. Mark it paused/unavailable instead.",
        )

    has_any_history = (
        await db.execute(
            select(RentalBooking.id).where(RentalBooking.vehicle_id == vehicle.id).limit(1)
        )
    ).scalar_one_or_none()
    if has_any_history is not None:
        vehicle.deleted_at = datetime.now(timezone.utc)
        vehicle.status = RentalVehicleStatus.paused.value
        vehicle.is_available_toggle = False
        await db.flush()
        return "archived"

    imgs = (
        await db.execute(select(RentalVehicleImage).where(RentalVehicleImage.vehicle_id == vehicle.id))
    ).scalars().all()
    for im in imgs:
        await delete_object(im.storage_backend, im.storage_key, "media")
        await delete_object(im.storage_backend, im.thumb_storage_key, "media")
    await db.delete(vehicle)
    await db.flush()
    return "deleted"


async def hydrate_vehicles_list(
    db: AsyncSession,
    vehicles: list[RentalVehicle],
    *,
    include_private_fields: bool = False,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    """Batch-load pricing, images, providers, cities, and availability with zero N+1 queries."""
    if not vehicles:
        return []

    v_ids = [v.id for v in vehicles]
    p_ids = list({v.provider_id for v in vehicles})
    c_ids = list({v.city_id for v in vehicles})

    pricings = (
        await db.execute(select(RentalVehiclePricing).where(RentalVehiclePricing.vehicle_id.in_(v_ids)))
    ).scalars().all()
    pricing_map = {p.vehicle_id: p for p in pricings}

    images = (
        await db.execute(
            select(RentalVehicleImage)
            .where(RentalVehicleImage.vehicle_id.in_(v_ids))
            .order_by(RentalVehicleImage.sort_order.asc())
        )
    ).scalars().all()
    images_map: dict[UUID, list[RentalVehicleImage]] = {}
    for im in images:
        images_map.setdefault(im.vehicle_id, []).append(im)

    providers = (
        await db.execute(select(RentalProvider).where(RentalProvider.id.in_(p_ids)))
    ).scalars().all()
    provider_map = {pr.id: pr for pr in providers}

    cities = (await db.execute(select(City.id, City.name).where(City.id.in_(c_ids)))).all()
    city_map = {cid: cname for cid, cname in cities}

    blocked_booking_vids: set[UUID] = set()
    blocked_manual_vids: set[UUID] = set()
    if start_at is not None and end_at is not None:
        s_utc = _ensure_utc(start_at)
        e_utc = _ensure_utc(end_at)
        blocked_booking_vids = set(
            (
                await db.execute(
                    select(RentalBooking.vehicle_id).where(
                        RentalBooking.vehicle_id.in_(v_ids),
                        RentalBooking.status.in_(CONFIRMED_RESERVATION_STATUSES),
                        RentalBooking.start_at < e_utc,
                        RentalBooking.end_at > s_utc,
                    )
                )
            )
            .scalars()
            .all()
        )
        blocked_manual_vids = set(
            (
                await db.execute(
                    select(RentalAvailabilityBlock.vehicle_id).where(
                        RentalAvailabilityBlock.vehicle_id.in_(v_ids),
                        RentalAvailabilityBlock.start_at < e_utc,
                        RentalAvailabilityBlock.end_at > s_utc,
                    )
                )
            )
            .scalars()
            .all()
        )

    out: list[dict[str, Any]] = []
    for v in vehicles:
        prov = provider_map.get(v.provider_id)
        avail = True
        avail_note: Optional[str] = None
        if not v.is_available_toggle:
            avail = False
            avail_note = "Temporarily unavailable"
        elif v.id in blocked_booking_vids:
            avail = False
            avail_note = "Already booked for selected dates"
        elif v.id in blocked_manual_vids:
            avail = False
            avail_note = "Dates blocked by provider"

        out.append(
            serialize_rental_vehicle(
                v,
                pricing=pricing_map.get(v.id),
                images=images_map.get(v.id, []),
                provider=prov,
                city_name=city_map.get(v.city_id),
                include_private_fields=include_private_fields,
                is_currently_available=avail,
                availability_note=avail_note,
            )
        )
    return out


async def search_public_vehicles(
    db: AsyncSession,
    *,
    city_id: Optional[UUID] = None,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
    category: Optional[str] = None,
    min_budget_paise: Optional[int] = None,
    max_budget_paise: Optional[int] = None,
    min_seats: Optional[int] = None,
    transmission: Optional[str] = None,
    fuel_type: Optional[str] = None,
    has_ac: Optional[bool] = None,
    rental_mode: Optional[str] = None,
    driver_available: Optional[bool] = None,
    provider_id: Optional[UUID] = None,
    available_only: bool = True,
    query_text: Optional[str] = None,
    sort_by: str = "recommended",
    page: int = 1,
    page_size: int = 12,
) -> dict[str, Any]:
    mkt: RentalMarketplaceSettings = await ensure_rental_marketplace_settings(db)
    if not mkt.is_marketplace_enabled:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "total_pages": 0}

    filters = [
        RentalVehicle.deleted_at.is_(None),
        RentalVehicle.status == RentalVehicleStatus.published.value,
        RentalVehicle.moderation_status == ModerationStatus.approved.value,
        RentalProvider.deleted_at.is_(None),
        RentalProvider.status == ProviderAccountStatus.approved.value,
    ]
    if available_only:
        filters.append(RentalVehicle.is_available_toggle.is_(True))
    if city_id is not None:
        filters.append(RentalVehicle.city_id == city_id)
    if category:
        filters.append(RentalVehicle.vehicle_category == category)
    if min_seats is not None:
        filters.append(RentalVehicle.seating_capacity >= min_seats)
    if transmission:
        filters.append(RentalVehicle.transmission == transmission)
    if fuel_type:
        filters.append(RentalVehicle.fuel_type == fuel_type)
    if has_ac is not None:
        filters.append(RentalVehicle.has_ac.is_(has_ac))
    if provider_id is not None:
        filters.append(RentalVehicle.provider_id == provider_id)
    if rental_mode == "self_drive":
        filters.append(RentalVehicle.supports_self_drive.is_(True))
    elif rental_mode == "with_driver":
        filters.append(
            and_(
                RentalVehicle.supports_with_driver.is_(True),
                RentalVehicle.driver_available.is_(True),
            )
        )
    if driver_available is True:
        filters.append(
            and_(
                RentalVehicle.supports_with_driver.is_(True),
                RentalVehicle.driver_available.is_(True),
            )
        )
    if min_budget_paise is not None:
        filters.append(RentalVehiclePricing.daily_rate_paise >= min_budget_paise)
    if max_budget_paise is not None:
        filters.append(RentalVehiclePricing.daily_rate_paise <= max_budget_paise)
    if query_text and query_text.strip():
        q = f"%{query_text.strip()}%"
        filters.append(
            or_(
                RentalVehicle.title.ilike(q),
                RentalVehicle.manufacturer.ilike(q),
                RentalVehicle.model.ilike(q),
                RentalVehicle.variant.ilike(q),
                RentalVehicle.pickup_location_address.ilike(q),
                RentalProvider.business_name.ilike(q),
            )
        )

    if start_at is not None and end_at is not None and available_only:
        s_utc = _ensure_utc(start_at)
        e_utc = _ensure_utc(end_at)
        if e_utc <= s_utc:
            raise HTTPException(status_code=400, detail="Return date/time must be after pickup date/time")
        overlapping_bookings = select(RentalBooking.id).where(
            RentalBooking.vehicle_id == RentalVehicle.id,
            RentalBooking.status.in_(CONFIRMED_RESERVATION_STATUSES),
            RentalBooking.start_at < e_utc,
            RentalBooking.end_at > s_utc,
        )
        overlapping_blocks = select(RentalAvailabilityBlock.id).where(
            RentalAvailabilityBlock.vehicle_id == RentalVehicle.id,
            RentalAvailabilityBlock.start_at < e_utc,
            RentalAvailabilityBlock.end_at > s_utc,
        )
        filters.append(~overlapping_bookings.exists())
        filters.append(~overlapping_blocks.exists())

    base_stmt = (
        select(RentalVehicle)
        .join(RentalProvider, RentalProvider.id == RentalVehicle.provider_id)
        .join(RentalVehiclePricing, RentalVehiclePricing.vehicle_id == RentalVehicle.id)
        .where(*filters)
    )

    total = (
        await db.execute(select(func.count()).select_from(base_stmt.subquery()))
    ).scalar() or 0

    if sort_by == "price_asc":
        order_clause = (RentalVehiclePricing.daily_rate_paise.asc(), RentalVehicle.created_at.desc())
    elif sort_by == "price_desc":
        order_clause = (RentalVehiclePricing.daily_rate_paise.desc(), RentalVehicle.created_at.desc())
    elif sort_by == "seats_desc":
        order_clause = (RentalVehicle.seating_capacity.desc(), RentalVehiclePricing.daily_rate_paise.asc())
    else:
        order_clause = (RentalVehicle.is_available_toggle.desc(), RentalVehicle.created_at.desc())

    offset = (page - 1) * page_size
    rows = (
        await db.execute(base_stmt.order_by(*order_clause).offset(offset).limit(page_size))
    ).scalars().all()

    items = await hydrate_vehicles_list(
        db,
        list(rows),
        include_private_fields=False,
        start_at=start_at,
        end_at=end_at,
    )
    return {
        "items": items,
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total > 0 else 0,
    }
