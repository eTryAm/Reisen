"""Fare configuration endpoints."""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_admin, require_permission
from app.models.fare import FareConfiguration
from app.models.user import User
from app.schemas.fare import FareConfigCreate, FareConfigResponse, FareConfigUpdate

router = APIRouter()


@router.get("/configurations", response_model=List[FareConfigResponse])
async def list_fare_configurations(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all fare configurations (admin only)."""
    result = await db.execute(
        select(FareConfiguration).order_by(FareConfiguration.created_at.desc())
    )
    return result.scalars().all()


@router.post("/configurations", response_model=FareConfigResponse, status_code=status.HTTP_201_CREATED)
async def create_fare_configuration(
    payload: FareConfigCreate,
    current_user: User = Depends(require_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new fare configuration (requires fare.update permission)."""
    config = FareConfiguration(
        city_id=payload.city_id,
        zone_id=payload.zone_id,
        name=payload.name,
        base_fare_paise=payload.base_fare_paise,
        per_km_fare_paise=payload.per_km_fare_paise,
        minimum_fare_paise=payload.minimum_fare_paise,
        waiting_charge_per_min_paise=payload.waiting_charge_per_min_paise,
        cancellation_charge_paise=payload.cancellation_charge_paise,
        free_waiting_minutes=payload.free_waiting_minutes,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        created_by=current_user.id,
    )
    db.add(config)
    await db.flush()
    return config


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
    return config


@router.put("/configurations/{config_id}", response_model=FareConfigResponse)
async def update_fare_configuration(
    config_id: UUID,
    payload: FareConfigUpdate,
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

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(config, field, val)
    await db.flush()
    return config
