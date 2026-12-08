"""
Fare calculation and pricing resolution engine.

All monetary values are calculated and returned in paise (1 INR = 100 paise)
to avoid floating-point precision errors.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.captain import Captain, CaptainStatus, Vehicle
from app.models.fare import FareConfiguration
from app.models.promotion import DiscountType, Promotion
from app.models.vehicle_category import DEFAULT_VEHICLE_CATEGORIES, VehicleCategory
from app.services.geo_service import haversine_km, validate_trip_geography
from app.services.maps_service import RoutingService
from app.services.vehicle_category_service import (
    check_category_area_availability,
    compute_captain_eligible_category_slugs,
    get_all_vehicle_categories,
    resolve_vehicle_category,
)

SYSTEM_DEFAULT_BASE_FARE_PAISE = 1500
SYSTEM_DEFAULT_PER_KM_FARE_PAISE = 700
SYSTEM_DEFAULT_MINIMUM_FARE_PAISE = 2000
SYSTEM_DEFAULT_WAITING_CHARGE_PER_MIN_PAISE = 100
SYSTEM_DEFAULT_CANCELLATION_CHARGE_PAISE = 1500
SYSTEM_DEFAULT_FREE_WAITING_MINUTES = 3


def get_system_default_fare_defaults(category_slug: Optional[str] = "bike") -> dict[str, Any]:
    norm = (category_slug or "bike").strip().lower()
    for spec in DEFAULT_VEHICLE_CATEGORIES:
        if spec["slug"] == norm:
            fare_def = dict((spec.get("metadata_") or {}).get("fare_defaults") or {})
            if fare_def:
                return fare_def
    return {
        "name": "System Default Bike Fare",
        "base_fare_paise": SYSTEM_DEFAULT_BASE_FARE_PAISE,
        "per_km_fare_paise": SYSTEM_DEFAULT_PER_KM_FARE_PAISE,
        "minimum_fare_paise": SYSTEM_DEFAULT_MINIMUM_FARE_PAISE,
        "per_minute_fare_paise": 0,
        "booking_fee_paise": 0,
        "min_distance_km": 0.0,
        "waiting_charge_per_min_paise": SYSTEM_DEFAULT_WAITING_CHARGE_PER_MIN_PAISE,
        "cancellation_charge_paise": SYSTEM_DEFAULT_CANCELLATION_CHARGE_PAISE,
        "free_waiting_minutes": SYSTEM_DEFAULT_FREE_WAITING_MINUTES,
        "rounding_unit_paise": 1,
        "surge_multiplier": 1.0,
    }


@dataclass(frozen=True)
class FareCalculationResult:
    base_fare_paise: int
    distance_fare_paise: int
    waiting_fare_paise: int
    promo_discount_paise: int
    subtotal_paise: int
    final_fare_paise: int
    time_fare_paise: int = 0
    booking_fee_paise: int = 0
    surge_multiplier: float = 1.0
    minimum_fare_adjustment_paise: int = 0


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def calculate_fare(
    distance_km: float,
    base_fare_paise: int,
    per_km_fare_paise: int,
    minimum_fare_paise: int,
    waiting_minutes: float = 0.0,
    free_waiting_minutes: int = 3,
    waiting_charge_per_min_paise: int = 0,
    promo_discount_paise: int = 0,
    *,
    duration_minutes: float = 0.0,
    per_minute_fare_paise: int = 0,
    booking_fee_paise: int = 0,
    min_distance_km: float = 0.0,
    rounding_unit_paise: int = 1,
    surge_multiplier: float = 1.0,
) -> FareCalculationResult:
    """
    Calculate ride fare in paise.

    Formula:
        billable_dist = max(distance_km, min_distance_km) if distance_km > 0 and min_distance_km > 0 else distance_km
        distance_fare = round(billable_dist * per_km_fare_paise)
        time_fare     = round(max(0, duration_minutes) * max(0, per_minute_fare_paise))
        waiting_fare  = round(max(0, waiting_minutes - free_waiting_minutes) * waiting_charge_per_min_paise)
        surged_total  = round((base_fare + distance_fare + time_fare + waiting_fare + booking_fee) * surge_multiplier)
        subtotal      = max(minimum_fare_paise, surged_total), rounded to `rounding_unit_paise` if > 1
        final_fare    = max(0, subtotal - max(0, promo_discount_paise))
    """
    if distance_km < 0:
        raise ValueError("distance_km must be non-negative")
    if waiting_minutes < 0:
        raise ValueError("waiting_minutes must be non-negative")

    billable_dist_km = (
        max(distance_km, float(min_distance_km))
        if (distance_km > 0 and min_distance_km and min_distance_km > 0)
        else distance_km
    )
    distance_fare_paise = round(billable_dist_km * per_km_fare_paise)
    time_fare_paise = round(max(0.0, float(duration_minutes)) * max(0, int(per_minute_fare_paise)))
    billable_wait_minutes = max(0.0, waiting_minutes - free_waiting_minutes)
    waiting_fare_paise = round(billable_wait_minutes * waiting_charge_per_min_paise)
    booking_fee_clean = max(0, int(booking_fee_paise))
    surge = max(1.0, float(surge_multiplier or 1.0))

    raw_total = base_fare_paise + distance_fare_paise + time_fare_paise + waiting_fare_paise + booking_fee_clean
    surged_total = raw_total if abs(surge - 1.0) < 1e-6 else round(raw_total * surge)
    subtotal_paise = max(minimum_fare_paise, surged_total)

    if rounding_unit_paise and rounding_unit_paise > 1:
        rounded = int(round(subtotal_paise / rounding_unit_paise) * rounding_unit_paise)
        subtotal_paise = max(minimum_fare_paise, rounded)

    min_fare_adjustment = max(0, subtotal_paise - surged_total)
    applied_discount = min(subtotal_paise, max(0, promo_discount_paise))
    final_fare_paise = subtotal_paise - applied_discount

    return FareCalculationResult(
        base_fare_paise=base_fare_paise,
        distance_fare_paise=distance_fare_paise,
        waiting_fare_paise=waiting_fare_paise,
        promo_discount_paise=applied_discount,
        subtotal_paise=subtotal_paise,
        final_fare_paise=final_fare_paise,
        time_fare_paise=time_fare_paise,
        booking_fee_paise=booking_fee_clean,
        surge_multiplier=surge,
        minimum_fare_adjustment_paise=min_fare_adjustment,
    )


def _match_configs_by_scope(
    valid_configs: list[FareConfiguration],
    city_id: Optional[UUID],
    pickup_zone_id: Optional[UUID],
    destination_zone_id: Optional[UUID],
) -> tuple[Optional[FareConfiguration], Optional[str]]:
    for target_zone_id in (pickup_zone_id, destination_zone_id):
        if target_zone_id is not None:
            for cfg in valid_configs:
                if cfg.zone_id == target_zone_id:
                    return cfg, "zone"
    if city_id is not None:
        for cfg in valid_configs:
            if cfg.city_id == city_id and cfg.zone_id is None:
                return cfg, "city"
    for cfg in valid_configs:
        if cfg.city_id is None and cfg.zone_id is None:
            return cfg, "platform_default"
    return None, None


async def resolve_active_fare_config(
    db: AsyncSession,
    city_id: Optional[UUID],
    pickup_zone_id: Optional[UUID] = None,
    destination_zone_id: Optional[UUID] = None,
    now_utc: Optional[datetime] = None,
    vehicle_category_id: Optional[UUID] = None,
    vehicle_category_slug: Optional[str] = None,
) -> tuple[Optional[FareConfiguration], str]:
    """
    Resolve active FareConfiguration using strict category + geographic hierarchy:
    1. Category-matched Zone override -> "zone"
    2. Category-matched City override -> "city"
    3. Category-matched Platform default -> "platform_default"
    4. Legacy untyped (vehicle_category_id IS NULL) fallback ONLY when category is Bike or unspecified
    5. System fallback constants -> (None, "system_default")
    """
    ref_now = _as_utc(now_utc) or datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(FareConfiguration)
            .where(FareConfiguration.is_active.is_(True))
            .order_by(FareConfiguration.created_at.desc())
        )
    ).scalars().all()

    valid_configs: list[FareConfiguration] = []
    for cfg in rows:
        eff_from = _as_utc(cfg.effective_from)
        eff_until = _as_utc(cfg.effective_until)
        if eff_from is not None and eff_from > ref_now:
            continue
        if eff_until is not None and eff_until <= ref_now:
            continue
        valid_configs.append(cfg)

    target_cat_id = vehicle_category_id
    target_slug = (vehicle_category_slug or "").strip().lower() or None
    if target_cat_id is None and target_slug:
        cat = (
            await db.execute(select(VehicleCategory).where(VehicleCategory.slug == target_slug))
        ).scalar_one_or_none()
        if cat:
            target_cat_id = cat.id
    elif target_cat_id is not None and not target_slug:
        cat = (
            await db.execute(select(VehicleCategory).where(VehicleCategory.id == target_cat_id))
        ).scalar_one_or_none()
        if cat:
            target_slug = cat.slug

    # First pass: exact category match
    if target_cat_id is not None:
        cat_configs = [c for c in valid_configs if c.vehicle_category_id == target_cat_id]
        cfg, scope = _match_configs_by_scope(cat_configs, city_id, pickup_zone_id, destination_zone_id)
        if cfg is not None and scope is not None:
            return cfg, scope

    # Second pass: legacy untyped configs apply ONLY to bike or unspecified category lookups
    if target_slug in (None, "bike"):
        legacy_configs = [c for c in valid_configs if c.vehicle_category_id is None]
        cfg, scope = _match_configs_by_scope(legacy_configs, city_id, pickup_zone_id, destination_zone_id)
        if cfg is not None and scope is not None:
            return cfg, scope

    return None, "system_default"


async def evaluate_promotion_discount(
    db: AsyncSession,
    promo_code: Optional[str],
    passenger_id: Optional[UUID],
    city_id: Optional[UUID],
    subtotal_paise: int,
    now_utc: Optional[datetime] = None,
) -> tuple[Optional[Promotion], int, Optional[str]]:
    """
    Validate a promo code and compute its discount in paise.
    Returns (Promotion | None, discount_paise, error_message | None).
    """
    if not promo_code or not promo_code.strip():
        return None, 0, None

    code_upper = promo_code.strip().upper()
    promo = (
        await db.execute(
            select(Promotion).where(func.upper(Promotion.code) == code_upper)
        )
    ).scalar_one_or_none()

    if promo is None:
        return None, 0, "Invalid promo code"
    if not promo.is_active:
        return None, 0, "Promo code is inactive"

    ref_now = _as_utc(now_utc) or datetime.now(timezone.utc)
    start_at = _as_utc(promo.start_at)
    end_at = _as_utc(promo.end_at)
    if (start_at and ref_now < start_at) or (end_at and ref_now > end_at):
        return None, 0, "Promo code has expired or is not active yet"

    if promo.city_id is not None and city_id != promo.city_id:
        return None, 0, "Promo code is not valid in this city"

    if promo.usage_limit is not None and promo.usage_count >= promo.usage_limit:
        return None, 0, "Promo code usage limit reached"

    if subtotal_paise < promo.minimum_fare_paise:
        return (
            None,
            0,
            f"Minimum fare of ₹{promo.minimum_fare_paise / 100:.0f} required for this promo",
        )

    dtype = promo.discount_type.value if hasattr(promo.discount_type, "value") else str(promo.discount_type)
    if dtype == DiscountType.fixed.value:
        raw_discount = int(promo.discount_value_paise or 0)
    else:
        pct = float(promo.discount_percent or 0.0)
        raw_discount = round(subtotal_paise * (pct / 100.0))

    if promo.maximum_discount_paise is not None:
        raw_discount = min(raw_discount, int(promo.maximum_discount_paise))

    discount_paise = min(subtotal_paise, max(0, raw_discount))
    return promo, discount_paise, None


def _unserviceable_estimate(
    *,
    reason_code: str,
    validation_message: str,
    geo: dict[str, Any],
    promo_code: Optional[str] = None,
    distance_source: str = "unavailable",
    route_available: bool = False,
    category: Optional[VehicleCategory] = None,
) -> dict[str, Any]:
    return {
        "is_serviceable": False,
        "route_available": route_available,
        "fare_type": "unavailable",
        "reason_code": reason_code,
        "validation_message": validation_message,
        "city_id": geo.get("city_id"),
        "city_name": geo.get("city_name"),
        "pickup_zone_id": geo.get("pickup_zone_id"),
        "pickup_zone_name": geo.get("pickup_zone_name"),
        "destination_zone_id": geo.get("destination_zone_id"),
        "destination_zone_name": geo.get("destination_zone_name"),
        "vehicle_category_id": category.id if category else None,
        "vehicle_category_slug": category.slug if category else "bike",
        "vehicle_category_name": category.display_name if category else "Bike",
        "is_bookable": False,
        "area_available": False,
        "estimated_arrival_minutes": None,
        "available_captains_count": 0,
        "estimated_distance_km": 0.0,
        "estimated_duration_minutes": 0,
        "distance_meters": None,
        "duration_seconds": None,
        "route_polyline": None,
        "route_coordinates": None,
        "route_geometry": None,
        "distance_source": distance_source,
        "currency": "INR",
        "fare_configuration_id": None,
        "fare_configuration_name": None,
        "pricing_scope": None,
        "fare_config_version": 1,
        "base_fare_paise": 0,
        "distance_fare_paise": 0,
        "per_minute_fare_paise": 0,
        "time_fare_paise": 0,
        "booking_fee_paise": 0,
        "minimum_fare_paise": 0,
        "minimum_fare_adjustment_paise": 0,
        "min_distance_km": 0.0,
        "waiting_charge_per_min_paise": 0,
        "free_waiting_minutes": 0,
        "cancellation_charge_paise": 0,
        "rounding_unit_paise": 1,
        "surge_multiplier": 1.0,
        "promo_code": promo_code.strip().upper() if promo_code else None,
        "promo_code_id": None,
        "promo_discount_paise": 0,
        "promo_error": None,
        "estimated_fare_paise": 0,
    }


async def _prepare_trip_route_and_geo(
    db: AsyncSession,
    *,
    pickup_lat: float,
    pickup_lng: float,
    dropoff_lat: float,
    dropoff_lng: float,
    redis: Any = None,
    actor_key: str = "system",
) -> dict[str, Any]:
    geo = await validate_trip_geography(
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        db=db,
    )
    if not geo["is_valid"]:
        return {
            "ok": False,
            "reason_code": geo["reason_code"],
            "validation_message": geo["message"],
            "geo": geo,
            "distance_source": "unavailable",
            "route_available": False,
        }

    try:
        route = await RoutingService.calculate_route(
            pickup_lat,
            pickup_lng,
            dropoff_lat,
            dropoff_lng,
            redis=redis,
            actor_key=actor_key,
            enforce_rate_limit=False,
        )
    except HTTPException as exc:
        return {
            "ok": False,
            "reason_code": "ROUTE_UNAVAILABLE",
            "validation_message": str(
                exc.detail or "Unable to calculate road route between selected locations."
            ),
            "geo": geo,
            "distance_source": "unavailable",
            "route_available": False,
        }
    except Exception:
        return {
            "ok": False,
            "reason_code": "ROUTE_UNAVAILABLE",
            "validation_message": "Road routing service is currently unavailable. Please retry in a moment.",
            "geo": geo,
            "distance_source": "unavailable",
            "route_available": False,
        }

    distance_km = float(route["distance_km"])
    duration_minutes = int(route["duration_minutes"])
    if distance_km <= 0:
        return {
            "ok": False,
            "reason_code": "ROUTE_UNAVAILABLE",
            "validation_message": "Routing provider could not determine a valid road distance.",
            "geo": geo,
            "distance_source": "unavailable",
            "route_available": False,
        }

    return {
        "ok": True,
        "geo": geo,
        "route": route,
        "distance_km": distance_km,
        "duration_minutes": duration_minutes,
        "route_polyline": route.get("polyline"),
        "route_coordinates": route.get("route_coordinates")
        or [[pickup_lat, pickup_lng], [dropoff_lat, dropoff_lng]],
        "distance_source": str(route.get("provider", "openrouteservice")),
    }


async def _collect_city_captain_proximity(
    db: AsyncSession,
    *,
    city_id: Optional[UUID],
    pickup_lat: float,
    pickup_lng: float,
    all_categories: list[VehicleCategory],
) -> dict[str, list[float]]:
    """Group online available captain distances (km) near pickup by eligible category slug."""
    by_slug: dict[str, list[float]] = {c.slug: [] for c in all_categories}
    if city_id is None:
        return by_slug

    caps = (
        await db.execute(
            select(Captain).where(
                Captain.city_id == city_id,
                Captain.status == CaptainStatus.approved,
                Captain.is_online.is_(True),
                Captain.is_available.is_(True),
            )
        )
    ).scalars().all()
    if not caps:
        return by_slug

    cap_ids = [c.id for c in caps]
    v_rows = (
        await db.execute(select(Vehicle).where(Vehicle.captain_id.in_(cap_ids)))
    ).scalars().all()
    v_map: dict[UUID, list[Vehicle]] = {cid: [] for cid in cap_ids}
    for v in v_rows:
        v_map.setdefault(v.captain_id, []).append(v)

    cats_by_id = {c.id: c for c in all_categories}
    cats_by_slug = {c.slug.lower(): c for c in all_categories}

    for cap in caps:
        eligible = await compute_captain_eligible_category_slugs(
            db,
            cap,
            vehicles=v_map.get(cap.id, []),
            categories_by_id=cats_by_id,
            categories_by_slug=cats_by_slug,
        )
        dist = 2.0
        if cap.current_latitude is not None and cap.current_longitude is not None:
            dist = haversine_km(pickup_lat, pickup_lng, cap.current_latitude, cap.current_longitude)
        for slug in eligible:
            if dist <= 15.0:
                by_slug.setdefault(slug, []).append(dist)
    return by_slug


async def _compute_category_fare_quote(
    db: AsyncSession,
    *,
    category: VehicleCategory,
    geo: dict[str, Any],
    distance_km: float,
    base_duration_minutes: int,
    passenger_id: Optional[UUID] = None,
    promo_code: Optional[str] = None,
    nearby_distances_km: Optional[list[float]] = None,
) -> dict[str, Any]:
    meta = dict(category.metadata_ or {})
    speed_mult = float(meta.get("eta_speed_multiplier", 1.0) or 1.0)
    est_duration_min = max(1, round(base_duration_minutes * speed_mult))

    is_area_ok, avail_code, avail_msg = await check_category_area_availability(
        db,
        category,
        city_id=geo.get("city_id"),
        zone_id=geo.get("pickup_zone_id"),
    )

    fare_cfg, pricing_scope = await resolve_active_fare_config(
        db=db,
        city_id=geo.get("city_id"),
        pickup_zone_id=geo.get("pickup_zone_id"),
        destination_zone_id=geo.get("destination_zone_id"),
        vehicle_category_id=category.id,
        vehicle_category_slug=category.slug,
    )

    if fare_cfg is not None:
        base_fare = fare_cfg.base_fare_paise
        per_km = fare_cfg.per_km_fare_paise
        per_min = getattr(fare_cfg, "per_minute_fare_paise", 0)
        booking_fee = getattr(fare_cfg, "booking_fee_paise", 0)
        min_fare = fare_cfg.minimum_fare_paise
        min_dist_km = float(getattr(fare_cfg, "min_distance_km", 0.0) or 0.0)
        wait_per_min = fare_cfg.waiting_charge_per_min_paise
        cancel_charge = fare_cfg.cancellation_charge_paise
        free_wait = fare_cfg.free_waiting_minutes
        rounding_unit = int(getattr(fare_cfg, "rounding_unit_paise", 1) or 1)
        surge = float(getattr(fare_cfg, "surge_multiplier", 1.0) or 1.0)
        cfg_version = int(getattr(fare_cfg, "config_version", 1) or 1)
        cfg_id = fare_cfg.id
        cfg_name = fare_cfg.name
    else:
        defaults = get_system_default_fare_defaults(category.slug)
        base_fare = int(defaults["base_fare_paise"])
        per_km = int(defaults["per_km_fare_paise"])
        per_min = int(defaults.get("per_minute_fare_paise", 0))
        booking_fee = int(defaults.get("booking_fee_paise", 0))
        min_fare = int(defaults["minimum_fare_paise"])
        min_dist_km = float(defaults.get("min_distance_km", 0.0))
        wait_per_min = int(defaults["waiting_charge_per_min_paise"])
        cancel_charge = int(defaults["cancellation_charge_paise"])
        free_wait = int(defaults["free_waiting_minutes"])
        rounding_unit = int(defaults.get("rounding_unit_paise", 1))
        surge = float(defaults.get("surge_multiplier", 1.0))
        cfg_version = 1
        cfg_id = None
        cfg_name = defaults.get("name", f"Standard {category.display_name} Fare")

    base_calc = calculate_fare(
        distance_km=distance_km,
        base_fare_paise=base_fare,
        per_km_fare_paise=per_km,
        minimum_fare_paise=min_fare,
        waiting_minutes=0.0,
        free_waiting_minutes=free_wait,
        waiting_charge_per_min_paise=wait_per_min,
        promo_discount_paise=0,
        duration_minutes=float(est_duration_min),
        per_minute_fare_paise=per_min,
        booking_fee_paise=booking_fee,
        min_distance_km=min_dist_km,
        rounding_unit_paise=rounding_unit,
        surge_multiplier=surge,
    )

    promo_obj, promo_discount, promo_error = await evaluate_promotion_discount(
        db=db,
        promo_code=promo_code,
        passenger_id=passenger_id,
        city_id=geo.get("city_id"),
        subtotal_paise=base_calc.subtotal_paise,
    )

    final_fare_paise = max(0, base_calc.subtotal_paise - promo_discount)

    distances = nearby_distances_km or []
    available_count = len(distances) if is_area_ok else 0
    arrival_min: Optional[int] = None
    if is_area_ok:
        if distances:
            nearest_km = min(distances)
            arrival_min = max(2, min(15, round(nearest_km * 3.0 * speed_mult) + 1))
        else:
            arrival_min = int(meta.get("default_eta_minutes", 4))

    return {
        "vehicle_category_id": category.id,
        "vehicle_category_slug": category.slug,
        "vehicle_category_name": category.display_name,
        "name": category.name,
        "display_name": category.display_name,
        "tagline": category.tagline,
        "description": category.description,
        "icon_key": category.icon_key,
        "capacity": category.capacity,
        "is_active": category.is_active,
        "is_coming_soon": category.is_coming_soon,
        "is_bookable": bool(is_area_ok),
        "area_available": bool(is_area_ok),
        "availability_reason_code": avail_code,
        "availability_message": avail_msg,
        "sort_order": category.sort_order,
        "estimated_arrival_minutes": arrival_min,
        "available_captains_count": available_count,
        "estimated_distance_km": distance_km,
        "estimated_duration_minutes": est_duration_min,
        "fare_configuration_id": cfg_id,
        "fare_configuration_name": cfg_name,
        "pricing_scope": pricing_scope,
        "fare_config_version": cfg_version,
        "currency": "INR",
        "base_fare_paise": base_calc.base_fare_paise,
        "distance_fare_paise": base_calc.distance_fare_paise,
        "per_km_fare_paise": per_km,
        "per_minute_fare_paise": per_min,
        "time_fare_paise": base_calc.time_fare_paise,
        "booking_fee_paise": booking_fee,
        "minimum_fare_paise": min_fare,
        "minimum_fare_adjustment_paise": base_calc.minimum_fare_adjustment_paise,
        "min_distance_km": min_dist_km,
        "waiting_charge_per_min_paise": wait_per_min,
        "free_waiting_minutes": free_wait,
        "cancellation_charge_paise": cancel_charge,
        "rounding_unit_paise": rounding_unit,
        "surge_multiplier": surge,
        "promo_code": promo_obj.code if promo_obj else (promo_code.strip().upper() if promo_code else None),
        "promo_code_id": promo_obj.id if promo_obj else None,
        "promo_discount_paise": promo_discount,
        "promo_error": promo_error,
        "estimated_fare_paise": final_fare_paise,
    }


async def build_ride_estimate(
    db: AsyncSession,
    pickup_lat: float,
    pickup_lng: float,
    dropoff_lat: float,
    dropoff_lng: float,
    passenger_id: Optional[UUID] = None,
    promo_code: Optional[str] = None,
    redis: Any = None,
    actor_key: str = "system",
    vehicle_category_id: Optional[UUID] = None,
    vehicle_category: Optional[str] = None,
) -> dict[str, Any]:
    """
    Validate trip geography, calculate road distance & route via RoutingService,
    resolve category-specific FareConfiguration, evaluate promo code, and return estimate.
    """
    target_cat = await resolve_vehicle_category(
        db,
        category_id=vehicle_category_id,
        category_slug=vehicle_category,
        fallback_slug="bike",
        raise_if_missing=True,
    )

    prep = await _prepare_trip_route_and_geo(
        db,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        redis=redis,
        actor_key=actor_key,
    )
    if not prep["ok"]:
        return _unserviceable_estimate(
            reason_code=prep["reason_code"],
            validation_message=prep["validation_message"],
            geo=prep["geo"],
            promo_code=promo_code,
            distance_source=prep["distance_source"],
            route_available=prep["route_available"],
            category=target_cat,
        )

    geo = prep["geo"]
    route = prep["route"]
    all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    prox = await _collect_city_captain_proximity(
        db,
        city_id=geo.get("city_id"),
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        all_categories=all_cats,
    )

    assert target_cat is not None
    quote = await _compute_category_fare_quote(
        db,
        category=target_cat,
        geo=geo,
        distance_km=prep["distance_km"],
        base_duration_minutes=prep["duration_minutes"],
        passenger_id=passenger_id,
        promo_code=promo_code,
        nearby_distances_km=prox.get(target_cat.slug, []),
    )

    is_bookable = bool(quote["is_bookable"])
    reason_code = geo["reason_code"] if is_bookable else str(quote["availability_reason_code"]).upper()
    validation_msg = geo["message"] if is_bookable else str(quote["availability_message"])

    return {
        "is_serviceable": is_bookable,
        "route_available": True,
        "fare_type": "estimated" if is_bookable else "unavailable",
        "reason_code": reason_code,
        "validation_message": validation_msg,
        "city_id": geo.get("city_id"),
        "city_name": geo.get("city_name"),
        "pickup_zone_id": geo.get("pickup_zone_id"),
        "pickup_zone_name": geo.get("pickup_zone_name"),
        "destination_zone_id": geo.get("destination_zone_id"),
        "destination_zone_name": geo.get("destination_zone_name"),
        "distance_meters": route.get("distanceMeters"),
        "duration_seconds": route.get("durationSeconds"),
        "route_polyline": prep["route_polyline"],
        "route_coordinates": prep["route_coordinates"],
        "route_geometry": route.get("geometry"),
        "distance_source": prep["distance_source"],
        **quote,
    }


async def build_multi_category_estimates(
    db: AsyncSession,
    pickup_lat: float,
    pickup_lng: float,
    dropoff_lat: float,
    dropoff_lng: float,
    passenger_id: Optional[UUID] = None,
    promo_code: Optional[str] = None,
    redis: Any = None,
    actor_key: str = "system",
    include_hidden_inactive: bool = False,
) -> dict[str, Any]:
    """
    Compute route once and return independent fare estimates + availability status
    for every visible vehicle category (e.g. Bike, E-Rickshaw, Auto Coming Soon).
    """
    prep = await _prepare_trip_route_and_geo(
        db,
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        redis=redis,
        actor_key=actor_key,
    )
    if not prep["ok"]:
        geo = prep["geo"]
        return {
            "is_serviceable": False,
            "route_available": prep["route_available"],
            "reason_code": prep["reason_code"],
            "validation_message": prep["validation_message"],
            "city_id": geo.get("city_id"),
            "city_name": geo.get("city_name"),
            "pickup_zone_id": geo.get("pickup_zone_id"),
            "pickup_zone_name": geo.get("pickup_zone_name"),
            "destination_zone_id": geo.get("destination_zone_id"),
            "destination_zone_name": geo.get("destination_zone_name"),
            "estimated_distance_km": 0.0,
            "estimated_duration_minutes": 0,
            "distance_meters": None,
            "duration_seconds": None,
            "route_polyline": None,
            "route_coordinates": None,
            "route_geometry": None,
            "distance_source": prep["distance_source"],
            "currency": "INR",
            "categories": [],
        }

    geo = prep["geo"]
    route = prep["route"]
    all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    visible_cats = [
        c
        for c in all_cats
        if include_hidden_inactive or c.is_active or c.is_coming_soon
    ]
    prox = await _collect_city_captain_proximity(
        db,
        city_id=geo.get("city_id"),
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        all_categories=visible_cats,
    )

    items: list[dict[str, Any]] = []
    for cat in visible_cats:
        quote = await _compute_category_fare_quote(
            db,
            category=cat,
            geo=geo,
            distance_km=prep["distance_km"],
            base_duration_minutes=prep["duration_minutes"],
            passenger_id=passenger_id,
            promo_code=promo_code,
            nearby_distances_km=prox.get(cat.slug, []),
        )
        items.append(quote)

    return {
        "is_serviceable": True,
        "route_available": True,
        "reason_code": geo["reason_code"],
        "validation_message": geo["message"],
        "city_id": geo.get("city_id"),
        "city_name": geo.get("city_name"),
        "pickup_zone_id": geo.get("pickup_zone_id"),
        "pickup_zone_name": geo.get("pickup_zone_name"),
        "destination_zone_id": geo.get("destination_zone_id"),
        "destination_zone_name": geo.get("destination_zone_name"),
        "estimated_distance_km": prep["distance_km"],
        "estimated_duration_minutes": prep["duration_minutes"],
        "distance_meters": route.get("distanceMeters"),
        "duration_seconds": route.get("durationSeconds"),
        "route_polyline": prep["route_polyline"],
        "route_coordinates": prep["route_coordinates"],
        "route_geometry": route.get("geometry"),
        "distance_source": prep["distance_source"],
        "currency": "INR",
        "categories": items,
    }


class FareCalculationService:
    """Modular fare calculation facade for ride estimation & final billing."""

    calculate_fare = staticmethod(calculate_fare)
    resolve_active_fare_config = staticmethod(resolve_active_fare_config)
    evaluate_promotion_discount = staticmethod(evaluate_promotion_discount)
    build_ride_estimate = staticmethod(build_ride_estimate)
    build_multi_category_estimates = staticmethod(build_multi_category_estimates)
