"""
Dynamic Vehicle Category Service.

Centralizes category catalog resolution, area availability rules (city/zone overrides),
default category & pricing bootstrap, captain category eligibility evaluation, and
validation gates before fare calculation, booking, or dispatch.
"""

from datetime import datetime, timezone
from typing import Any, Iterable, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.captain import Captain, CaptainStatus, Vehicle
from app.models.fare import FareConfiguration
from app.models.vehicle_category import (
    DEFAULT_VEHICLE_CATEGORIES,
    VehicleCategory,
    VehicleCategoryAvailability,
    resolve_category_slug_from_vehicle_type,
)


async def ensure_default_vehicle_categories(
    db: AsyncSession,
    *,
    seed_default_fares: bool = True,
) -> dict[str, VehicleCategory]:
    """
    Idempotently ensure core vehicle categories (`bike`, `e_rickshaw`, `auto`) exist.
    Optionally seeds platform-default active FareConfiguration rows when missing.
    """
    existing_rows = (
        await db.execute(select(VehicleCategory).order_by(VehicleCategory.sort_order.asc()))
    ).scalars().all()
    by_slug: dict[str, VehicleCategory] = {c.slug: c for c in existing_rows}

    created_any = False
    for spec in DEFAULT_VEHICLE_CATEGORIES:
        slug = spec["slug"]
        if slug not in by_slug:
            cat = VehicleCategory(**spec)
            db.add(cat)
            by_slug[slug] = cat
            created_any = True

    if created_any:
        await db.flush()

    if seed_default_fares:
        now_utc = datetime.now(timezone.utc)
        for spec in DEFAULT_VEHICLE_CATEGORIES:
            cat = by_slug[spec["slug"]]
            existing_cfg = (
                await db.execute(
                    select(FareConfiguration.id).where(
                        FareConfiguration.vehicle_category_id == cat.id,
                        FareConfiguration.city_id.is_(None),
                        FareConfiguration.zone_id.is_(None),
                    ).limit(1)
                )
            ).scalar_one_or_none()
            if existing_cfg is None:
                fare_def = (spec.get("metadata_") or {}).get("fare_defaults")
                if fare_def:
                    db.add(
                        FareConfiguration(
                            city_id=None,
                            zone_id=None,
                            vehicle_category_id=cat.id,
                            name=fare_def["name"],
                            base_fare_paise=fare_def["base_fare_paise"],
                            per_km_fare_paise=fare_def["per_km_fare_paise"],
                            per_minute_fare_paise=fare_def.get("per_minute_fare_paise", 0),
                            booking_fee_paise=fare_def.get("booking_fee_paise", 0),
                            minimum_fare_paise=fare_def["minimum_fare_paise"],
                            min_distance_km=fare_def.get("min_distance_km", 0.0),
                            waiting_charge_per_min_paise=fare_def["waiting_charge_per_min_paise"],
                            cancellation_charge_paise=fare_def["cancellation_charge_paise"],
                            free_waiting_minutes=fare_def["free_waiting_minutes"],
                            rounding_unit_paise=fare_def.get("rounding_unit_paise", 1),
                            surge_multiplier=fare_def.get("surge_multiplier", 1.0),
                            config_version=1,
                            is_active=True,
                            effective_from=now_utc,
                        )
                    )
        await db.flush()

    return by_slug


async def get_all_vehicle_categories(
    db: AsyncSession,
    *,
    auto_seed_if_empty: bool = True,
) -> list[VehicleCategory]:
    """Return ordered list of vehicle categories, auto-seeding core tiers if table is empty."""
    rows = (
        await db.execute(
            select(VehicleCategory).order_by(
                VehicleCategory.sort_order.asc(),
                VehicleCategory.created_at.asc(),
            )
        )
    ).scalars().all()
    if not rows and auto_seed_if_empty:
        await ensure_default_vehicle_categories(db, seed_default_fares=False)
        rows = (
            await db.execute(
                select(VehicleCategory).order_by(
                    VehicleCategory.sort_order.asc(),
                    VehicleCategory.created_at.asc(),
                )
            )
        ).scalars().all()
    return list(rows)


async def resolve_vehicle_category(
    db: AsyncSession,
    *,
    category_id: Optional[UUID] = None,
    category_slug: Optional[str] = None,
    vehicle_type: Optional[str] = None,
    fallback_slug: Optional[str] = "bike",
    raise_if_missing: bool = True,
) -> Optional[VehicleCategory]:
    """
    Resolve a VehicleCategory by explicit ID, slug, or legacy vehicle_type string.
    Falls back cleanly to `fallback_slug` ("bike") when no category selector was provided.
    """
    categories = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    by_id = {c.id: c for c in categories}
    by_slug = {c.slug.lower(): c for c in categories}

    if category_id is not None:
        cat = by_id.get(category_id)
        if cat is None and raise_if_missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vehicle category not found",
            )
        return cat

    if category_slug is not None and category_slug.strip():
        norm = resolve_category_slug_from_vehicle_type(category_slug)
        cat = by_slug.get(norm)
        if cat is None and raise_if_missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown vehicle category '{category_slug}'",
            )
        return cat

    if vehicle_type is not None and vehicle_type.strip():
        norm = resolve_category_slug_from_vehicle_type(vehicle_type)
        cat = by_slug.get(norm)
        if cat is not None:
            return cat

    if fallback_slug:
        return by_slug.get(fallback_slug.lower())
    return None


async def check_category_area_availability(
    db: AsyncSession,
    category: VehicleCategory,
    *,
    city_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
    availability_rows: Optional[Iterable[VehicleCategoryAvailability]] = None,
) -> tuple[bool, str, str]:
    """
    Evaluate whether `category` can currently be booked in `(city_id, zone_id)`.
    Returns `(is_available, reason_code, user_message)`.
    """
    if category.is_coming_soon:
        return (
            False,
            "category_coming_soon",
            f"{category.display_name} rides are coming soon and not yet open for booking.",
        )
    if not category.is_active or not category.is_booking_enabled:
        return (
            False,
            "category_inactive",
            f"{category.display_name} rides are currently unavailable.",
        )

    if city_id is None:
        return (True, "available", f"{category.display_name} is available.")

    if availability_rows is None:
        rows = (
            await db.execute(
                select(VehicleCategoryAvailability).where(
                    VehicleCategoryAvailability.vehicle_category_id == category.id,
                    VehicleCategoryAvailability.city_id == city_id,
                )
            )
        ).scalars().all()
    else:
        rows = [
            r
            for r in availability_rows
            if r.vehicle_category_id == category.id and r.city_id == city_id
        ]

    # 1. Zone-level override has highest priority
    if zone_id is not None:
        zone_rule = next((r for r in rows if r.zone_id == zone_id), None)
        if zone_rule is not None:
            if not zone_rule.is_available:
                return (
                    False,
                    "category_unavailable_in_zone",
                    zone_rule.notes
                    or f"{category.display_name} is currently unavailable in this pickup zone.",
                )
            return (True, "available", f"{category.display_name} is available in this zone.")

    # 2. City-level override
    city_rule = next((r for r in rows if r.zone_id is None), None)
    if city_rule is not None and not city_rule.is_available:
        return (
            False,
            "category_unavailable_in_city",
            city_rule.notes
            or f"{category.display_name} is not active in this city yet.",
        )

    return (True, "available", f"{category.display_name} is available.")


async def validate_category_bookable(
    db: AsyncSession,
    category: VehicleCategory,
    *,
    city_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
) -> None:
    """Enforce server-side category & area booking eligibility, rejecting Coming Soon/disabled tiers."""
    ok, _code, message = await check_category_area_availability(
        db,
        category,
        city_id=city_id,
        zone_id=zone_id,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message,
        )


def serialize_vehicle_category(
    cat: VehicleCategory,
    *,
    area_available: Optional[bool] = None,
    availability_reason_code: Optional[str] = None,
    availability_message: Optional[str] = None,
    fare_defaults: Optional[dict] = None,
) -> dict[str, Any]:
    meta = dict(cat.metadata_ or {})
    return {
        "id": cat.id,
        "slug": cat.slug,
        "name": cat.name,
        "display_name": cat.display_name,
        "tagline": cat.tagline,
        "description": cat.description,
        "icon_key": cat.icon_key,
        "capacity": cat.capacity,
        "is_active": cat.is_active,
        "is_coming_soon": cat.is_coming_soon,
        "is_booking_enabled": cat.is_booking_enabled,
        "is_bookable": bool(cat.is_bookable_globally if area_available is None else area_available),
        "area_available": True if area_available is None else bool(area_available),
        "availability_reason_code": availability_reason_code,
        "availability_message": availability_message,
        "sort_order": cat.sort_order,
        "required_documents": cat.required_documents or [],
        "captain_eligibility_requirements": cat.captain_eligibility_requirements or {},
        "default_eta_minutes": meta.get("default_eta_minutes", 4),
        "eta_speed_multiplier": float(meta.get("eta_speed_multiplier", 1.0)),
        "fare_defaults": fare_defaults or meta.get("fare_defaults"),
        "metadata": meta,
        "created_at": cat.created_at,
        "updated_at": cat.updated_at,
    }


async def compute_captain_eligible_category_slugs(
    db: AsyncSession,
    captain: Captain,
    *,
    vehicles: Optional[list[Vehicle]] = None,
    categories_by_id: Optional[dict[UUID, VehicleCategory]] = None,
    categories_by_slug: Optional[dict[str, VehicleCategory]] = None,
) -> set[str]:
    """
    Determine which active, bookable vehicle category slugs a captain may receive/accept rides for.
    - Must be an approved captain.
    - If captain has registered vehicles: ONLY approved, active vehicles whose category is bookable.
    - Legacy fast-track compatibility: if an approved captain has 0 registered Vehicle rows, allow `"bike"` only.
    """
    cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
    if cap_status != CaptainStatus.approved.value:
        return set()

    if categories_by_id is None or categories_by_slug is None:
        all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
        categories_by_id = {c.id: c for c in all_cats}
        categories_by_slug = {c.slug.lower(): c for c in all_cats}

    if vehicles is None:
        vehicles = list(
            (
                await db.execute(
                    select(Vehicle)
                    .where(Vehicle.captain_id == captain.id)
                    .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
                )
            ).scalars().all()
        )

    if not vehicles:
        bike_cat = categories_by_slug.get("bike")
        if bike_cat is None or bike_cat.is_bookable_globally:
            return {"bike"}
        return set()

    eligible: set[str] = set()
    for v in vehicles:
        if not v.is_active:
            continue
        v_status = getattr(v, "approval_status", "approved") or "approved"
        if v_status != "approved":
            continue
        cat = categories_by_id.get(v.vehicle_category_id) if v.vehicle_category_id else None
        if cat is None:
            cat = categories_by_slug.get(resolve_category_slug_from_vehicle_type(v.vehicle_type))
        if cat is not None:
            if cat.is_bookable_globally:
                eligible.add(cat.slug)
        else:
            slug = resolve_category_slug_from_vehicle_type(v.vehicle_type)
            if slug != "auto":
                eligible.add(slug)
    return eligible


async def get_captain_active_vehicle_info(
    db: AsyncSession,
    captain_id: UUID,
    *,
    preferred_category_slug: Optional[str] = None,
) -> dict[str, Any]:
    """Return active/best vehicle summary and category labels for captain & ride serialization."""
    vehicles = list(
        (
            await db.execute(
                select(Vehicle)
                .where(Vehicle.captain_id == captain_id)
                .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
            )
        ).scalars().all()
    )
    all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    by_id = {c.id: c for c in all_cats}
    by_slug = {c.slug.lower(): c for c in all_cats}

    chosen: Optional[Vehicle] = None
    if preferred_category_slug:
        for v in vehicles:
            cat = by_id.get(v.vehicle_category_id) if v.vehicle_category_id else None
            slug = cat.slug if cat else resolve_category_slug_from_vehicle_type(v.vehicle_type)
            if slug == preferred_category_slug and v.is_active:
                chosen = v
                break
    if chosen is None:
        chosen = next((v for v in vehicles if v.is_active), None) or (vehicles[0] if vehicles else None)

    cat: Optional[VehicleCategory] = None
    if chosen is not None:
        cat = by_id.get(chosen.vehicle_category_id) if chosen.vehicle_category_id else None
        if cat is None:
            cat = by_slug.get(resolve_category_slug_from_vehicle_type(chosen.vehicle_type))

    if cat is None:
        cat = by_slug.get(preferred_category_slug or "bike") or by_slug.get("bike")

    return {
        "vehicle": chosen,
        "category": cat,
        "category_slug": cat.slug if cat else (preferred_category_slug or "bike"),
        "category_name": cat.display_name if cat else "Bike",
        "icon_key": cat.icon_key if cat else "bike",
    }
