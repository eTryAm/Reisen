"""
Vehicle Category Management & Public Discovery Endpoints.

- Public / Passenger: GET /vehicle-categories (optionally filtered by city_id / zone_id)
- Admin:
  - GET /vehicle-categories/admin
  - POST /vehicle-categories/admin
  - PUT/PATCH /vehicle-categories/admin/{category_id}
  - GET /vehicle-categories/admin/availability
  - PUT /vehicle-categories/admin/{category_id}/availability
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import (
    require_admin,
    require_permission,
    verify_city_access,
    verify_city_read_access,
)
from app.models.audit import AdminActionType
from app.models.city import City, ServiceZone
from app.models.vehicle_category import VehicleCategory, VehicleCategoryAvailability
from app.models.user import User
from app.schemas.vehicle_category import (
    VehicleCategoryAvailabilityResponse,
    VehicleCategoryAvailabilityUpsert,
    VehicleCategoryCreate,
    VehicleCategoryResponse,
    VehicleCategoryUpdate,
)
from app.services.audit_service import record_admin_action, record_audit_log
from app.services.fare_service import resolve_active_fare_config, get_system_default_fare_defaults
from app.services.vehicle_category_service import (
    check_category_area_availability,
    get_all_vehicle_categories,
    serialize_vehicle_category,
)

router = APIRouter()


async def _build_category_fare_summary(
    db: AsyncSession,
    cat: VehicleCategory,
    city_id: Optional[UUID] = None,
    zone_id: Optional[UUID] = None,
) -> dict:
    cfg, scope = await resolve_active_fare_config(
        db=db,
        city_id=city_id,
        pickup_zone_id=zone_id,
        vehicle_category_id=cat.id,
        vehicle_category_slug=cat.slug,
    )
    if cfg is not None:
        return {
            "fare_configuration_id": str(cfg.id),
            "pricing_scope": scope,
            "name": cfg.name,
            "base_fare_paise": cfg.base_fare_paise,
            "per_km_fare_paise": cfg.per_km_fare_paise,
            "per_minute_fare_paise": getattr(cfg, "per_minute_fare_paise", 0),
            "booking_fee_paise": getattr(cfg, "booking_fee_paise", 0),
            "minimum_fare_paise": cfg.minimum_fare_paise,
            "min_distance_km": float(getattr(cfg, "min_distance_km", 0.0) or 0.0),
            "waiting_charge_per_min_paise": cfg.waiting_charge_per_min_paise,
            "cancellation_charge_paise": cfg.cancellation_charge_paise,
            "free_waiting_minutes": cfg.free_waiting_minutes,
            "rounding_unit_paise": int(getattr(cfg, "rounding_unit_paise", 1) or 1),
            "surge_multiplier": float(getattr(cfg, "surge_multiplier", 1.0) or 1.0),
            "config_version": int(getattr(cfg, "config_version", 1) or 1),
        }
    return {
        "fare_configuration_id": None,
        "pricing_scope": scope,
        **get_system_default_fare_defaults(cat.slug),
    }


@router.get("", response_model=List[VehicleCategoryResponse])
async def list_public_vehicle_categories(
    city_id: Optional[UUID] = Query(None),
    zone_id: Optional[UUID] = Query(None),
    include_inactive: bool = Query(False),
    db: AsyncSession = Depends(get_db),
):
    """
    List vehicle categories ordered cleanly for Customer UI and Captain onboarding.
    By default returns active categories AND 'Coming Soon' preview categories (e.g. Auto).
    """
    categories = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    avail_rows = []
    if city_id is not None:
        avail_rows = list(
            (
                await db.execute(
                    select(VehicleCategoryAvailability).where(
                        VehicleCategoryAvailability.city_id == city_id
                    )
                )
            ).scalars().all()
        )

    results: list[dict] = []
    for cat in categories:
        if not include_inactive and not (cat.is_active or cat.is_coming_soon):
            continue
        ok, code, msg = await check_category_area_availability(
            db,
            cat,
            city_id=city_id,
            zone_id=zone_id,
            availability_rows=avail_rows,
        )
        fare_summary = await _build_category_fare_summary(db, cat, city_id=city_id, zone_id=zone_id)
        results.append(
            serialize_vehicle_category(
                cat,
                area_available=ok,
                availability_reason_code=code,
                availability_message=msg,
                fare_defaults=fare_summary,
            )
        )
    return results


@router.get("/admin", response_model=List[VehicleCategoryResponse])
async def list_admin_vehicle_categories(
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin endpoint listing ALL vehicle categories including hidden/disabled ones."""
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)

    categories = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    avail_rows = []
    if city_id is not None:
        avail_rows = list(
            (
                await db.execute(
                    select(VehicleCategoryAvailability).where(
                        VehicleCategoryAvailability.city_id == city_id
                    )
                )
            ).scalars().all()
        )

    results: list[dict] = []
    for cat in categories:
        ok, code, msg = await check_category_area_availability(
            db,
            cat,
            city_id=city_id,
            availability_rows=avail_rows,
        )
        fare_summary = await _build_category_fare_summary(db, cat, city_id=city_id)
        results.append(
            serialize_vehicle_category(
                cat,
                area_available=ok,
                availability_reason_code=code,
                availability_message=msg,
                fare_defaults=fare_summary,
            )
        )
    return results


@router.post("/admin", response_model=VehicleCategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_vehicle_category(
    payload: VehicleCategoryCreate,
    request: Request,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Create a dynamic vehicle category from Admin without code changes."""
    norm_slug = payload.slug.strip().lower()
    existing = (
        await db.execute(select(VehicleCategory).where(VehicleCategory.slug == norm_slug))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Vehicle category slug '{norm_slug}' already exists",
        )

    cat = VehicleCategory(
        slug=norm_slug,
        name=payload.name.strip(),
        display_name=(payload.display_name or payload.name).strip(),
        tagline=payload.tagline.strip() if payload.tagline else None,
        description=payload.description.strip() if payload.description else None,
        icon_key=payload.icon_key.strip().lower(),
        capacity=payload.capacity,
        is_active=payload.is_active,
        is_coming_soon=payload.is_coming_soon,
        is_booking_enabled=(False if payload.is_coming_soon else payload.is_booking_enabled),
        sort_order=payload.sort_order,
        required_documents=payload.required_documents or ["aadhaar_front", "aadhaar_back"],
        captain_eligibility_requirements=payload.captain_eligibility_requirements or {},
        metadata_=payload.metadata or {},
    )
    db.add(cat)
    await db.flush()
    await db.refresh(cat)

    await record_audit_log(
        db,
        user_id=current_user.id,
        action="vehicle_category_create",
        resource_type="vehicle_category",
        resource_id=str(cat.id),
        new_value={"slug": cat.slug, "display_name": cat.display_name, "is_active": cat.is_active},
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.other,
        description=f"Created vehicle category '{cat.display_name}' ({cat.slug})",
        affected_entity_type="vehicle_category",
        affected_entity_id=cat.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return serialize_vehicle_category(cat)


@router.put("/admin/{category_id}", response_model=VehicleCategoryResponse)
@router.patch("/admin/{category_id}", response_model=VehicleCategoryResponse)
async def update_vehicle_category(
    category_id: UUID,
    payload: VehicleCategoryUpdate,
    request: Request,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Toggle active/coming-soon flags or update configuration for any vehicle category."""
    cat = (
        await db.execute(select(VehicleCategory).where(VehicleCategory.id == category_id))
    ).scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle category not found")

    old_snapshot = {
        "display_name": cat.display_name,
        "is_active": cat.is_active,
        "is_coming_soon": cat.is_coming_soon,
        "is_booking_enabled": cat.is_booking_enabled,
        "capacity": cat.capacity,
    }

    updates = payload.model_dump(exclude_unset=True)
    if "metadata" in updates:
        merged_meta = dict(cat.metadata_ or {})
        if isinstance(updates["metadata"], dict):
            merged_meta.update(updates["metadata"])
        cat.metadata_ = merged_meta
        del updates["metadata"]

    for field, val in updates.items():
        if field in ("name", "display_name", "tagline", "description", "icon_key") and isinstance(val, str):
            setattr(cat, field, val.strip() or None if field in ("tagline", "description") else val.strip())
        else:
            setattr(cat, field, val)

    # Keep booking toggle consistent when flipping Coming Soon off & Active on
    if "is_coming_soon" in updates and not updates["is_coming_soon"] and "is_booking_enabled" not in updates:
        cat.is_booking_enabled = True
    if "is_coming_soon" in updates and updates["is_coming_soon"] and "is_booking_enabled" not in updates:
        cat.is_booking_enabled = False
    if "is_active" in updates and updates["is_active"] and "is_coming_soon" not in updates and cat.is_coming_soon:
        cat.is_coming_soon = False
        if "is_booking_enabled" not in updates:
            cat.is_booking_enabled = True

    await db.flush()
    await db.refresh(cat)

    new_snapshot = {
        "display_name": cat.display_name,
        "is_active": cat.is_active,
        "is_coming_soon": cat.is_coming_soon,
        "is_booking_enabled": cat.is_booking_enabled,
        "capacity": cat.capacity,
    }
    await record_audit_log(
        db,
        user_id=current_user.id,
        action="vehicle_category_update",
        resource_type="vehicle_category",
        resource_id=str(cat.id),
        old_value=old_snapshot,
        new_value=new_snapshot,
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.other,
        description=(
            f"Updated category '{cat.display_name}' "
            f"(active={cat.is_active}, coming_soon={cat.is_coming_soon}, booking={cat.is_booking_enabled})"
        ),
        affected_entity_type="vehicle_category",
        affected_entity_id=cat.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    fare_summary = await _build_category_fare_summary(db, cat)
    return serialize_vehicle_category(cat, fare_defaults=fare_summary)


@router.get("/admin/availability", response_model=List[VehicleCategoryAvailabilityResponse])
async def list_category_availability_rules(
    city_id: Optional[UUID] = Query(None),
    vehicle_category_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List city/zone-level availability overrides across vehicle categories."""
    if city_id is not None:
        await verify_city_read_access(current_user.id, city_id, db)

    stmt = (
        select(VehicleCategoryAvailability, City.name, ServiceZone.name)
        .join(City, City.id == VehicleCategoryAvailability.city_id)
        .outerjoin(ServiceZone, ServiceZone.id == VehicleCategoryAvailability.zone_id)
        .order_by(VehicleCategoryAvailability.updated_at.desc())
    )
    if city_id is not None:
        stmt = stmt.where(VehicleCategoryAvailability.city_id == city_id)
    if vehicle_category_id is not None:
        stmt = stmt.where(VehicleCategoryAvailability.vehicle_category_id == vehicle_category_id)

    rows = (await db.execute(stmt)).all()
    items = []
    for rule, c_name, z_name in rows:
        items.append(
            VehicleCategoryAvailabilityResponse(
                id=rule.id,
                vehicle_category_id=rule.vehicle_category_id,
                city_id=rule.city_id,
                zone_id=rule.zone_id,
                city_name=c_name,
                zone_name=z_name,
                is_available=rule.is_available,
                notes=rule.notes,
                created_at=rule.created_at,
                updated_at=rule.updated_at,
            )
        )
    return items


@router.put("/admin/{category_id}/availability", response_model=VehicleCategoryAvailabilityResponse)
async def upsert_category_area_availability(
    category_id: UUID,
    payload: VehicleCategoryAvailabilityUpsert,
    request: Request,
    current_user: User = Depends(require_permission("zone.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Enable or disable a vehicle category in a specific city or service zone."""
    await verify_city_access(current_user.id, payload.city_id, "zone.manage", db)

    cat = (
        await db.execute(select(VehicleCategory).where(VehicleCategory.id == category_id))
    ).scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle category not found")

    city = (
        await db.execute(select(City).where(City.id == payload.city_id, City.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found")

    zone_name = None
    if payload.zone_id is not None:
        zone = (
            await db.execute(
                select(ServiceZone).where(
                    ServiceZone.id == payload.zone_id,
                    ServiceZone.city_id == payload.city_id,
                    ServiceZone.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if not zone:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service zone not found in city")
        zone_name = zone.name

    rule_stmt = select(VehicleCategoryAvailability).where(
        VehicleCategoryAvailability.vehicle_category_id == category_id,
        VehicleCategoryAvailability.city_id == payload.city_id,
        VehicleCategoryAvailability.zone_id == payload.zone_id
        if payload.zone_id is not None
        else VehicleCategoryAvailability.zone_id.is_(None),
    )
    existing = (await db.execute(rule_stmt)).scalar_one_or_none()
    old_val = {"is_available": existing.is_available, "notes": existing.notes} if existing else None

    if existing:
        existing.is_available = payload.is_available
        existing.notes = payload.notes.strip() if payload.notes else None
        rule = existing
    else:
        rule = VehicleCategoryAvailability(
            vehicle_category_id=category_id,
            city_id=payload.city_id,
            zone_id=payload.zone_id,
            is_available=payload.is_available,
            notes=payload.notes.strip() if payload.notes else None,
        )
        db.add(rule)

    await db.flush()
    await db.refresh(rule)

    await record_audit_log(
        db,
        user_id=current_user.id,
        action="vehicle_category_area_availability",
        resource_type="vehicle_category_availability",
        resource_id=str(rule.id),
        old_value=old_val,
        new_value={"is_available": rule.is_available, "notes": rule.notes},
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.zone_manage,
        description=(
            f"Set '{cat.display_name}' availability in {city.name}"
            + (f" / {zone_name}" if zone_name else "")
            + f" -> {'enabled' if rule.is_available else 'disabled'}"
        ),
        affected_entity_type="vehicle_category_availability",
        affected_entity_id=rule.id,
        city_id=payload.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()

    return VehicleCategoryAvailabilityResponse(
        id=rule.id,
        vehicle_category_id=rule.vehicle_category_id,
        city_id=rule.city_id,
        zone_id=rule.zone_id,
        city_name=city.name,
        zone_name=zone_name,
        is_available=rule.is_available,
        notes=rule.notes,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )
