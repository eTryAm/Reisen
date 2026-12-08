"""Fare configuration endpoints with category scoping and audit trail."""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_admin, require_permission
from app.models.audit import AdminActionType
from app.models.fare import FareConfiguration
from app.models.user import User
from app.models.vehicle_category import VehicleCategory
from app.schemas.fare import FareConfigCreate, FareConfigResponse, FareConfigUpdate
from app.services.audit_service import record_admin_action, record_audit_log
from app.services.vehicle_category_service import (
    get_all_vehicle_categories,
    resolve_vehicle_category,
)

router = APIRouter()


def _serialize_fare_config(
    cfg: FareConfiguration,
    cats_by_id: dict[UUID, VehicleCategory],
    bike_cat: Optional[VehicleCategory],
) -> FareConfigResponse:
    resp = FareConfigResponse.model_validate(cfg)
    cat = cats_by_id.get(cfg.vehicle_category_id) if cfg.vehicle_category_id else bike_cat
    if cat is not None:
        resp.vehicle_category_id = cfg.vehicle_category_id or cat.id
        resp.vehicle_category_slug = cat.slug
        resp.vehicle_category_name = cat.display_name
    else:
        resp.vehicle_category_slug = "bike"
        resp.vehicle_category_name = "Bike"
    return resp


@router.get("/configurations", response_model=List[FareConfigResponse])
async def list_fare_configurations(
    vehicle_category_id: Optional[UUID] = Query(None),
    vehicle_category_slug: Optional[str] = Query(None),
    city_id: Optional[UUID] = Query(None),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List fare configurations (admin only), optionally filtered by vehicle category or city."""
    cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    cats_by_id = {c.id: c for c in cats}
    cats_by_slug = {c.slug.lower(): c for c in cats}
    bike_cat = cats_by_slug.get("bike")

    target_cat_id = vehicle_category_id
    if target_cat_id is None and vehicle_category_slug:
        matched = cats_by_slug.get(vehicle_category_slug.strip().lower())
        if matched:
            target_cat_id = matched.id

    stmt = select(FareConfiguration).order_by(FareConfiguration.created_at.desc())
    if city_id is not None:
        stmt = stmt.where(FareConfiguration.city_id == city_id)
    if target_cat_id is not None:
        if bike_cat and target_cat_id == bike_cat.id:
            stmt = stmt.where(
                (FareConfiguration.vehicle_category_id == target_cat_id)
                | (FareConfiguration.vehicle_category_id.is_(None))
            )
        else:
            stmt = stmt.where(FareConfiguration.vehicle_category_id == target_cat_id)

    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize_fare_config(cfg, cats_by_id, bike_cat) for cfg in rows]


@router.post("/configurations", response_model=FareConfigResponse, status_code=status.HTTP_201_CREATED)
async def create_fare_configuration(
    payload: FareConfigCreate,
    request: Request,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new category-aware fare configuration (requires fare.update permission)."""
    cat = await resolve_vehicle_category(
        db,
        category_id=payload.vehicle_category_id,
        category_slug=payload.vehicle_category_slug,
        fallback_slug="bike",
        raise_if_missing=True,
    )
    target_cat_id = cat.id if cat else None

    prior_count = (
        await db.execute(
            select(func.count(FareConfiguration.id)).where(
                FareConfiguration.city_id == payload.city_id
                if payload.city_id is not None
                else FareConfiguration.city_id.is_(None),
                FareConfiguration.zone_id == payload.zone_id
                if payload.zone_id is not None
                else FareConfiguration.zone_id.is_(None),
                FareConfiguration.vehicle_category_id == target_cat_id
                if target_cat_id is not None
                else FareConfiguration.vehicle_category_id.is_(None),
            )
        )
    ).scalar() or 0

    config = FareConfiguration(
        city_id=payload.city_id,
        zone_id=payload.zone_id,
        vehicle_category_id=target_cat_id,
        name=payload.name,
        base_fare_paise=payload.base_fare_paise,
        per_km_fare_paise=payload.per_km_fare_paise,
        per_minute_fare_paise=payload.per_minute_fare_paise,
        booking_fee_paise=payload.booking_fee_paise,
        minimum_fare_paise=payload.minimum_fare_paise,
        min_distance_km=payload.min_distance_km,
        waiting_charge_per_min_paise=payload.waiting_charge_per_min_paise,
        cancellation_charge_paise=payload.cancellation_charge_paise,
        free_waiting_minutes=payload.free_waiting_minutes,
        rounding_unit_paise=payload.rounding_unit_paise,
        surge_multiplier=payload.surge_multiplier,
        config_version=int(prior_count) + 1,
        extra_rules=payload.extra_rules,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        created_by=current_user.id,
    )
    db.add(config)
    await db.flush()
    await db.refresh(config)

    await record_audit_log(
        db,
        user_id=current_user.id,
        action="fare_config_create",
        resource_type="fare_configuration",
        resource_id=str(config.id),
        new_value={
            "name": config.name,
            "vehicle_category_slug": cat.slug if cat else "bike",
            "base_fare_paise": config.base_fare_paise,
            "per_km_fare_paise": config.per_km_fare_paise,
            "minimum_fare_paise": config.minimum_fare_paise,
            "config_version": config.config_version,
        },
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.fare_update,
        description=f"Created fare config '{config.name}' for {cat.display_name if cat else 'Bike'} (v{config.config_version})",
        affected_entity_type="fare_configuration",
        affected_entity_id=config.id,
        city_id=config.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(config)

    cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    return _serialize_fare_config(
        config,
        {c.id: c for c in cats},
        next((c for c in cats if c.slug == "bike"), None),
    )


@router.get("/configurations/{config_id}", response_model=FareConfigResponse)
async def get_fare_configuration(
    config_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get fare configuration details."""
    result = await db.execute(
        select(FareConfiguration).where(FareConfiguration.id == config_id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fare configuration not found")
    cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    return _serialize_fare_config(
        config,
        {c.id: c for c in cats},
        next((c for c in cats if c.slug == "bike"), None),
    )


@router.put("/configurations/{config_id}", response_model=FareConfigResponse)
async def update_fare_configuration(
    config_id: UUID,
    payload: FareConfigUpdate,
    request: Request,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Update a fare configuration (requires fare.update permission)."""
    result = await db.execute(
        select(FareConfiguration).where(FareConfiguration.id == config_id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fare configuration not found")

    old_val = {
        "name": config.name,
        "base_fare_paise": config.base_fare_paise,
        "per_km_fare_paise": config.per_km_fare_paise,
        "minimum_fare_paise": config.minimum_fare_paise,
        "is_active": config.is_active,
        "config_version": getattr(config, "config_version", 1),
    }

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(config, field, val)
    if any(
        k in updates
        for k in (
            "base_fare_paise",
            "per_km_fare_paise",
            "per_minute_fare_paise",
            "booking_fee_paise",
            "minimum_fare_paise",
            "surge_multiplier",
            "rounding_unit_paise",
        )
    ):
        config.config_version = int(getattr(config, "config_version", 1) or 1) + 1

    await db.flush()
    await db.refresh(config)

    await record_audit_log(
        db,
        user_id=current_user.id,
        action="fare_config_update",
        resource_type="fare_configuration",
        resource_id=str(config.id),
        old_value=old_val,
        new_value={
            "name": config.name,
            "base_fare_paise": config.base_fare_paise,
            "per_km_fare_paise": config.per_km_fare_paise,
            "minimum_fare_paise": config.minimum_fare_paise,
            "is_active": config.is_active,
            "config_version": config.config_version,
        },
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.fare_update,
        description=f"Updated fare config '{config.name}' (v{config.config_version}, active={config.is_active})",
        affected_entity_type="fare_configuration",
        affected_entity_id=config.id,
        city_id=config.city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(config)

    cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    return _serialize_fare_config(
        config,
        {c.id: c for c in cats},
        next((c for c in cats if c.slug == "bike"), None),
    )
