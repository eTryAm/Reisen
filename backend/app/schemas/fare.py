"""Fare configuration Pydantic schemas."""

from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict


class FareConfigCreate(BaseModel):
    city_id: Optional[UUID] = None
    zone_id: Optional[UUID] = None
    name: str
    base_fare_paise: int
    per_km_fare_paise: int
    minimum_fare_paise: int
    waiting_charge_per_min_paise: int = 0
    cancellation_charge_paise: int = 0
    free_waiting_minutes: int = 3
    effective_from: datetime
    effective_until: Optional[datetime] = None


class FareConfigUpdate(BaseModel):
    name: Optional[str] = None
    base_fare_paise: Optional[int] = None
    per_km_fare_paise: Optional[int] = None
    minimum_fare_paise: Optional[int] = None
    waiting_charge_per_min_paise: Optional[int] = None
    cancellation_charge_paise: Optional[int] = None
    free_waiting_minutes: Optional[int] = None
    is_active: Optional[bool] = None
    effective_until: Optional[datetime] = None


class FareConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    city_id: Optional[UUID] = None
    zone_id: Optional[UUID] = None
    name: str
    base_fare_paise: int
    per_km_fare_paise: int
    minimum_fare_paise: int
    waiting_charge_per_min_paise: int
    cancellation_charge_paise: int
    free_waiting_minutes: int
    is_active: bool
    effective_from: datetime
    effective_until: Optional[datetime] = None
    created_at: datetime
