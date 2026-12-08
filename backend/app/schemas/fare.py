"""Fare configuration Pydantic schemas."""

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class FareConfigCreate(BaseModel):
    city_id: Optional[UUID] = None
    zone_id: Optional[UUID] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: Optional[str] = None
    name: str
    base_fare_paise: int = Field(..., ge=0)
    per_km_fare_paise: int = Field(..., ge=0)
    per_minute_fare_paise: int = Field(0, ge=0)
    booking_fee_paise: int = Field(0, ge=0)
    minimum_fare_paise: int = Field(..., ge=0)
    min_distance_km: float = Field(0.0, ge=0)
    waiting_charge_per_min_paise: int = Field(0, ge=0)
    cancellation_charge_paise: int = Field(0, ge=0)
    free_waiting_minutes: int = Field(3, ge=0)
    rounding_unit_paise: int = Field(1, ge=1, le=5000)
    surge_multiplier: float = Field(1.0, ge=1.0, le=5.0)
    extra_rules: Optional[Dict[str, Any]] = None
    effective_from: datetime
    effective_until: Optional[datetime] = None


class FareConfigUpdate(BaseModel):
    vehicle_category_id: Optional[UUID] = None
    name: Optional[str] = None
    base_fare_paise: Optional[int] = Field(None, ge=0)
    per_km_fare_paise: Optional[int] = Field(None, ge=0)
    per_minute_fare_paise: Optional[int] = Field(None, ge=0)
    booking_fee_paise: Optional[int] = Field(None, ge=0)
    minimum_fare_paise: Optional[int] = Field(None, ge=0)
    min_distance_km: Optional[float] = Field(None, ge=0)
    waiting_charge_per_min_paise: Optional[int] = Field(None, ge=0)
    cancellation_charge_paise: Optional[int] = Field(None, ge=0)
    free_waiting_minutes: Optional[int] = Field(None, ge=0)
    rounding_unit_paise: Optional[int] = Field(None, ge=1, le=5000)
    surge_multiplier: Optional[float] = Field(None, ge=1.0, le=5.0)
    extra_rules: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    effective_until: Optional[datetime] = None


class FareConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    city_id: Optional[UUID] = None
    zone_id: Optional[UUID] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: Optional[str] = None
    vehicle_category_name: Optional[str] = None
    name: str
    base_fare_paise: int
    per_km_fare_paise: int
    per_minute_fare_paise: int = 0
    booking_fee_paise: int = 0
    minimum_fare_paise: int
    min_distance_km: float = 0.0
    waiting_charge_per_min_paise: int
    cancellation_charge_paise: int
    free_waiting_minutes: int
    rounding_unit_paise: int = 1
    surge_multiplier: float = 1.0
    config_version: int = 1
    extra_rules: Optional[Dict[str, Any]] = None
    is_active: bool
    effective_from: datetime
    effective_until: Optional[datetime] = None
    created_at: datetime
