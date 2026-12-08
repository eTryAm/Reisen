"""
Dynamic Rent a Car Pricing & Quote Calculation Engine.

Calculates exact server-side breakdowns in paise across hourly, daily, weekly,
weekend, seasonal, peak-date, extra charges, independent driver charges, tax,
platform commission, and distinct refundable security deposits.
"""

from datetime import datetime, timedelta, timezone
import math
from typing import Any

from fastapi import HTTPException, status

from app.models.rental import (
    DriverChargeType,
    RentalMarketplaceSettings,
    RentalMode,
    RentalProvider,
    RentalVehicle,
    RentalVehiclePricing,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _match_date_rules(day_str: str, rules: list[dict] | None, base_daily_paise: int) -> int:
    """Return adjusted daily rate for a specific YYYY-MM-DD date matching seasonal/peak rules."""
    if not rules:
        return base_daily_paise
    rate = base_daily_paise
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        start_d = str(rule.get("start_date") or "")
        end_d = str(rule.get("end_date") or "")
        if start_d and end_d and start_d <= day_str <= end_d:
            if rule.get("daily_rate_paise") is not None:
                rate = int(rule["daily_rate_paise"])
            elif rule.get("multiplier") is not None:
                rate = int(round(base_daily_paise * float(rule["multiplier"])))
    return rate


def calculate_rental_quote(
    *,
    vehicle: RentalVehicle,
    pricing: RentalVehiclePricing,
    provider: RentalProvider,
    mkt_settings: RentalMarketplaceSettings,
    start_at: datetime,
    end_at: datetime,
    with_driver: bool,
) -> dict[str, Any]:
    """
    Validate rental window & mode, then compute complete itemized fare breakdown + immutable snapshot.
    """
    start_utc = _ensure_utc(start_at)
    end_utc = _ensure_utc(end_at)
    if end_utc <= start_utc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rental end time must be after pickup time",
        )

    duration_seconds = (end_utc - start_utc).total_seconds()
    duration_hours = round(duration_seconds / 3600.0, 2)
    min_hours = max(1, int(mkt_settings.min_rental_hours or 1))
    max_days = max(1, int(mkt_settings.max_rental_days or 90))

    if duration_hours < min_hours:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Minimum rental duration is {min_hours} hour(s)",
        )
    if duration_hours > max_days * 24:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum rental duration is {max_days} day(s)",
        )

    if with_driver:
        if not (vehicle.supports_with_driver and vehicle.driver_available):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Driver service is not enabled for this vehicle",
            )
        rental_mode = RentalMode.with_driver.value
    else:
        if not vehicle.supports_self_drive:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This vehicle requires a driver; self-drive is not supported",
            )
        rental_mode = RentalMode.self_drive.value

    billable_hours = max(1, int(math.ceil(duration_seconds / 3600.0)))
    billable_days = max(1, int(math.ceil(duration_seconds / 86400.0)))

    daily_rate = int(pricing.daily_rate_paise)
    hourly_rate = int(pricing.hourly_rate_paise) if pricing.hourly_rate_paise else None
    weekly_rate = int(pricing.weekly_rate_paise) if pricing.weekly_rate_paise else None
    weekend_rate = int(pricing.weekend_rate_paise) if pricing.weekend_rate_paise else None
    weekend_days_set = set(pricing.weekend_days if pricing.weekend_days is not None else [5, 6])

    base_rental_paise = 0
    weekend_peak_adjustment_paise = 0
    pricing_unit_applied = "daily"

    if hourly_rate is not None and duration_hours < 24 and hourly_rate * billable_hours < daily_rate:
        pricing_unit_applied = "hourly"
        base_rental_paise = hourly_rate * billable_hours
    elif weekly_rate is not None and billable_days >= 7:
        pricing_unit_applied = "weekly"
        full_weeks = billable_days // 7
        rem_days = billable_days % 7
        base_rental_paise = (full_weeks * weekly_rate) + (rem_days * daily_rate)
    else:
        pricing_unit_applied = "daily"
        base_rental_paise = billable_days * daily_rate

        # Day-by-day weekend / seasonal / peak adjustments only for standard daily schedules
        adjusted_total = 0
        for offset in range(billable_days):
            day_dt = start_utc + timedelta(days=offset)
            day_str = day_dt.strftime("%Y-%m-%d")
            day_rate = daily_rate
            if weekend_rate is not None and day_dt.weekday() in weekend_days_set:
                day_rate = weekend_rate
            day_rate = _match_date_rules(day_str, pricing.seasonal_rules, day_rate)
            day_rate = _match_date_rules(day_str, pricing.peak_date_rules, day_rate)
            adjusted_total += day_rate
        weekend_peak_adjustment_paise = adjusted_total - base_rental_paise

    # Independent Driver Charge
    driver_charge_paise = 0
    driver_rate = int(vehicle.driver_charge_paise or 0)
    driver_type = vehicle.driver_charge_type or DriverChargeType.per_day.value
    if with_driver and driver_rate > 0:
        if driver_type == DriverChargeType.per_booking.value:
            driver_charge_paise = driver_rate
        elif driver_type == DriverChargeType.per_hour.value:
            driver_charge_paise = driver_rate * billable_hours
        else:  # per_day
            driver_charge_paise = driver_rate * billable_days

    # Extra configured charges
    extra_charges_paise = 0
    extra_charges_items: list[dict[str, Any]] = []
    for item in pricing.extra_charges or []:
        if not isinstance(item, dict):
            continue
        amt = int(item.get("amount_paise") or 0)
        ctype = str(item.get("charge_type") or "per_booking")
        line_total = amt * billable_days if ctype == "per_day" else amt
        if line_total > 0:
            extra_charges_paise += line_total
            extra_charges_items.append(
                {
                    "label": str(item.get("label") or "Extra charge"),
                    "charge_type": ctype,
                    "unit_amount_paise": amt,
                    "total_paise": line_total,
                }
            )

    subtotal_rental = max(
        0,
        base_rental_paise
        + weekend_peak_adjustment_paise
        + driver_charge_paise
        + extra_charges_paise,
    )
    tax_percent = float(pricing.tax_percent or 0.0)
    tax_paise = int(round(subtotal_rental * (tax_percent / 100.0)))
    platform_fee_paise = 0
    discount_paise = 0

    total_rental_paise = max(0, subtotal_rental + tax_paise + platform_fee_paise - discount_paise)
    security_deposit_paise = max(0, int(pricing.security_deposit_paise or 0))
    total_payable_paise = total_rental_paise + security_deposit_paise

    commission_percent = float(
        provider.commission_rate_override_percent
        if provider.commission_rate_override_percent is not None
        else mkt_settings.default_commission_percent
    )
    platform_commission_paise = int(round(total_rental_paise * (commission_percent / 100.0)))
    provider_net_paise = max(0, total_rental_paise - platform_commission_paise)

    pricing_snapshot = {
        "pricing_version": int(pricing.pricing_version or 1),
        "pricing_unit_applied": pricing_unit_applied,
        "duration_hours": duration_hours,
        "billable_hours": billable_hours,
        "billable_days": billable_days,
        "hourly_rate_paise": hourly_rate,
        "daily_rate_paise": daily_rate,
        "weekly_rate_paise": weekly_rate,
        "weekend_rate_paise": weekend_rate,
        "included_km_per_day": pricing.included_km_per_day,
        "included_km_per_hour": pricing.included_km_per_hour,
        "extra_km_charge_paise": int(pricing.extra_km_charge_paise or 0),
        "rental_mode": rental_mode,
        "with_driver": with_driver,
        "driver_charge_type": driver_type,
        "driver_unit_rate_paise": driver_rate,
        "driver_charge_paise": driver_charge_paise,
        "driver_terms": vehicle.driver_terms,
        "extra_charges_items": extra_charges_items,
        "tax_percent": tax_percent,
        "tax_paise": tax_paise,
        "security_deposit_paise": security_deposit_paise,
        "commission_percent": commission_percent,
        "platform_commission_paise": platform_commission_paise,
        "provider_net_paise": provider_net_paise,
        "total_rental_paise": total_rental_paise,
        "total_payable_paise": total_payable_paise,
        "vehicle_snapshot": {
            "title": vehicle.title,
            "manufacturer": vehicle.manufacturer,
            "model": vehicle.model,
            "variant": vehicle.variant,
            "model_year": vehicle.model_year,
            "vehicle_category": vehicle.vehicle_category,
            "transmission": vehicle.transmission,
            "fuel_type": vehicle.fuel_type,
            "seating_capacity": vehicle.seating_capacity,
            "registration_masked": vehicle.registration_masked,
        },
        "provider_snapshot": {
            "provider_id": str(provider.id),
            "business_name": provider.business_name,
            "contact_phone": provider.contact_phone,
        },
    }

    return {
        "vehicle_id": vehicle.id,
        "start_at": start_utc,
        "end_at": end_utc,
        "duration_hours": duration_hours,
        "billable_days": billable_days,
        "pricing_unit_applied": pricing_unit_applied,
        "rental_mode": rental_mode,
        "with_driver": with_driver,
        "base_rental_paise": base_rental_paise,
        "weekend_peak_adjustment_paise": weekend_peak_adjustment_paise,
        "driver_charge_paise": driver_charge_paise,
        "extra_charges_paise": extra_charges_paise,
        "extra_charges_items": extra_charges_items,
        "tax_paise": tax_paise,
        "platform_fee_paise": platform_fee_paise,
        "discount_paise": discount_paise,
        "total_rental_paise": total_rental_paise,
        "security_deposit_paise": security_deposit_paise,
        "total_payable_paise": total_payable_paise,
        "platform_commission_paise": platform_commission_paise,
        "provider_net_paise": provider_net_paise,
        "pricing_version": int(pricing.pricing_version or 1),
        "pricing_snapshot": pricing_snapshot,
    }
