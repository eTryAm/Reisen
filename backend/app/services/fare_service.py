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

from app.models.fare import FareConfiguration
from app.models.promotion import DiscountType, Promotion
from app.services.geo_service import validate_trip_geography
from app.services.maps_service import RoutingService

SYSTEM_DEFAULT_BASE_FARE_PAISE = 1500
SYSTEM_DEFAULT_PER_KM_FARE_PAISE = 700
SYSTEM_DEFAULT_MINIMUM_FARE_PAISE = 2000
SYSTEM_DEFAULT_WAITING_CHARGE_PER_MIN_PAISE = 100
SYSTEM_DEFAULT_CANCELLATION_CHARGE_PAISE = 1500
SYSTEM_DEFAULT_FREE_WAITING_MINUTES = 3


@dataclass(frozen=True)
class FareCalculationResult:
    base_fare_paise: int
    distance_fare_paise: int
    waiting_fare_paise: int
    promo_discount_paise: int
    subtotal_paise: int
    final_fare_paise: int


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
) -> FareCalculationResult:
    """
    Calculate ride fare in paise.

    Formula:
        distance_fare = round(max(0, distance_km) * per_km_fare_paise)
        billable_wait = max(0.0, waiting_minutes - free_waiting_minutes)
        waiting_fare  = round(billable_wait * waiting_charge_per_min_paise)
        subtotal      = max(minimum_fare_paise, base_fare_paise + distance_fare + waiting_fare)
        final_fare    = max(0, subtotal - max(0, promo_discount_paise))
    """
    if distance_km < 0:
        raise ValueError("distance_km must be non-negative")
    if waiting_minutes < 0:
        raise ValueError("waiting_minutes must be non-negative")

    distance_fare_paise = round(distance_km * per_km_fare_paise)
    billable_wait_minutes = max(0.0, waiting_minutes - free_waiting_minutes)
    waiting_fare_paise = round(billable_wait_minutes * waiting_charge_per_min_paise)

    raw_total = base_fare_paise + distance_fare_paise + waiting_fare_paise
    subtotal_paise = max(minimum_fare_paise, raw_total)

    applied_discount = min(subtotal_paise, max(0, promo_discount_paise))
    final_fare_paise = subtotal_paise - applied_discount

    return FareCalculationResult(
        base_fare_paise=base_fare_paise,
        distance_fare_paise=distance_fare_paise,
        waiting_fare_paise=waiting_fare_paise,
        promo_discount_paise=applied_discount,
        subtotal_paise=subtotal_paise,
        final_fare_paise=final_fare_paise,
    )


async def resolve_active_fare_config(
    db: AsyncSession,
    city_id: Optional[UUID],
    pickup_zone_id: Optional[UUID] = None,
    destination_zone_id: Optional[UUID] = None,
    now_utc: Optional[datetime] = None,
) -> tuple[Optional[FareConfiguration], str]:
    """
    Resolve active FareConfiguration using strict priority:
    1. Zone override (pickup_zone_id or destination_zone_id) -> "zone"
    2. City config (city_id match, zone_id IS NULL) -> "city"
    3. Platform default (city_id IS NULL, zone_id IS NULL) -> "platform_default"
    4. System fallback constants -> (None, "system_default")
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

    # 1. Zone-level override (pickup zone takes priority over destination zone)
    for target_zone_id in (pickup_zone_id, destination_zone_id):
        if target_zone_id is not None:
            for cfg in valid_configs:
                if cfg.zone_id == target_zone_id:
                    return cfg, "zone"

    # 2. City-level policy
    if city_id is not None:
        for cfg in valid_configs:
            if cfg.city_id == city_id and cfg.zone_id is None:
                return cfg, "city"

    # 3. Platform default
    for cfg in valid_configs:
        if cfg.city_id is None and cfg.zone_id is None:
            return cfg, "platform_default"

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
        "base_fare_paise": 0,
        "distance_fare_paise": 0,
        "minimum_fare_paise": 0,
        "minimum_fare_adjustment_paise": 0,
        "waiting_charge_per_min_paise": 0,
        "free_waiting_minutes": 0,
        "cancellation_charge_paise": 0,
        "promo_code": promo_code.strip().upper() if promo_code else None,
        "promo_code_id": None,
        "promo_discount_paise": 0,
        "promo_error": None,
        "estimated_fare_paise": 0,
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
) -> dict[str, Any]:
    """
    Validate trip geography, calculate road distance & route via RoutingService,
    resolve FareConfiguration, evaluate optional promo code, and return complete estimate.

    Never silently falls back to straight-line distance when road routing fails.
    """
    geo = await validate_trip_geography(
        pickup_lat=pickup_lat,
        pickup_lng=pickup_lng,
        dropoff_lat=dropoff_lat,
        dropoff_lng=dropoff_lng,
        db=db,
    )

    if not geo["is_valid"]:
        return _unserviceable_estimate(
            reason_code=geo["reason_code"],
            validation_message=geo["message"],
            geo=geo,
            promo_code=promo_code,
            distance_source="unavailable",
            route_available=False,
        )

    # Calculate road route strictly via configured RoutingService (never silent haversine fallback)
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
        return _unserviceable_estimate(
            reason_code="ROUTE_UNAVAILABLE",
            validation_message=str(exc.detail or "Unable to calculate road route between selected locations."),
            geo=geo,
            promo_code=promo_code,
            distance_source="unavailable",
            route_available=False,
        )
    except Exception:
        return _unserviceable_estimate(
            reason_code="ROUTE_UNAVAILABLE",
            validation_message="Road routing service is currently unavailable. Please retry in a moment.",
            geo=geo,
            promo_code=promo_code,
            distance_source="unavailable",
            route_available=False,
        )

    distance_km = float(route["distance_km"])
    duration_minutes = int(route["duration_minutes"])
    if distance_km <= 0:
        return _unserviceable_estimate(
            reason_code="ROUTE_UNAVAILABLE",
            validation_message="Routing provider could not determine a valid road distance.",
            geo=geo,
            promo_code=promo_code,
            distance_source="unavailable",
            route_available=False,
        )

    route_polyline = route.get("polyline")
    route_coordinates = route.get("route_coordinates") or [
        [pickup_lat, pickup_lng],
        [dropoff_lat, dropoff_lng],
    ]
    distance_source = str(route.get("provider", "openrouteservice"))

    fare_cfg, pricing_scope = await resolve_active_fare_config(
        db=db,
        city_id=geo.get("city_id"),
        pickup_zone_id=geo.get("pickup_zone_id"),
        destination_zone_id=geo.get("destination_zone_id"),
    )

    if fare_cfg is not None:
        base_fare = fare_cfg.base_fare_paise
        per_km = fare_cfg.per_km_fare_paise
        min_fare = fare_cfg.minimum_fare_paise
        wait_per_min = fare_cfg.waiting_charge_per_min_paise
        cancel_charge = fare_cfg.cancellation_charge_paise
        free_wait = fare_cfg.free_waiting_minutes
        cfg_id = fare_cfg.id
        cfg_name = fare_cfg.name
    else:
        base_fare = SYSTEM_DEFAULT_BASE_FARE_PAISE
        per_km = SYSTEM_DEFAULT_PER_KM_FARE_PAISE
        min_fare = SYSTEM_DEFAULT_MINIMUM_FARE_PAISE
        wait_per_min = SYSTEM_DEFAULT_WAITING_CHARGE_PER_MIN_PAISE
        cancel_charge = SYSTEM_DEFAULT_CANCELLATION_CHARGE_PAISE
        free_wait = SYSTEM_DEFAULT_FREE_WAITING_MINUTES
        cfg_id = None
        cfg_name = "System Default Bike Fare"

    base_calc = calculate_fare(
        distance_km=distance_km,
        base_fare_paise=base_fare,
        per_km_fare_paise=per_km,
        minimum_fare_paise=min_fare,
        waiting_minutes=0.0,
        free_waiting_minutes=free_wait,
        waiting_charge_per_min_paise=wait_per_min,
        promo_discount_paise=0,
    )
    min_fare_adjustment = max(
        0, min_fare - (base_calc.base_fare_paise + base_calc.distance_fare_paise)
    )

    promo_obj, promo_discount, promo_error = await evaluate_promotion_discount(
        db=db,
        promo_code=promo_code,
        passenger_id=passenger_id,
        city_id=geo.get("city_id"),
        subtotal_paise=base_calc.subtotal_paise,
    )

    final_fare_paise = max(0, base_calc.subtotal_paise - promo_discount)

    return {
        "is_serviceable": True,
        "route_available": True,
        "fare_type": "estimated",
        "reason_code": geo["reason_code"],
        "validation_message": geo["message"],
        "city_id": geo.get("city_id"),
        "city_name": geo.get("city_name"),
        "pickup_zone_id": geo.get("pickup_zone_id"),
        "pickup_zone_name": geo.get("pickup_zone_name"),
        "destination_zone_id": geo.get("destination_zone_id"),
        "destination_zone_name": geo.get("destination_zone_name"),
        "estimated_distance_km": distance_km,
        "estimated_duration_minutes": duration_minutes,
        "distance_meters": route.get("distanceMeters"),
        "duration_seconds": route.get("durationSeconds"),
        "route_polyline": route_polyline,
        "route_coordinates": route_coordinates,
        "route_geometry": route.get("geometry"),
        "distance_source": distance_source,
        "currency": "INR",
        "fare_configuration_id": cfg_id,
        "fare_configuration_name": cfg_name,
        "pricing_scope": pricing_scope,
        "base_fare_paise": base_calc.base_fare_paise,
        "distance_fare_paise": base_calc.distance_fare_paise,
        "minimum_fare_paise": min_fare,
        "minimum_fare_adjustment_paise": min_fare_adjustment,
        "waiting_charge_per_min_paise": wait_per_min,
        "free_waiting_minutes": free_wait,
        "cancellation_charge_paise": cancel_charge,
        "promo_code": promo_obj.code if promo_obj else (promo_code.strip().upper() if promo_code else None),
        "promo_code_id": promo_obj.id if promo_obj else None,
        "promo_discount_paise": promo_discount,
        "promo_error": promo_error,
        "estimated_fare_paise": final_fare_paise,
    }


class FareCalculationService:
    """Modular fare calculation facade for ride estimation & final billing."""

    calculate_fare = staticmethod(calculate_fare)
    resolve_active_fare_config = staticmethod(resolve_active_fare_config)
    evaluate_promotion_discount = staticmethod(evaluate_promotion_discount)
    build_ride_estimate = staticmethod(build_ride_estimate)
