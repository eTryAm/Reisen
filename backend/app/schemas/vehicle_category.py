"""Pydantic schemas for Vehicle Categories, Area Availability, and Multi-Category Pricing."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class VehicleCategoryAvailabilityUpsert(BaseModel):
    city_id: UUID
    zone_id: Optional[UUID] = None
    is_available: bool = True
    notes: Optional[str] = Field(None, max_length=255)


class VehicleCategoryAvailabilityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    vehicle_category_id: UUID
    city_id: UUID
    zone_id: Optional[UUID] = None
    city_name: Optional[str] = None
    zone_name: Optional[str] = None
    is_available: bool
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class VehicleCategoryCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9_]+$")
    name: str = Field(..., min_length=2, max_length=100)
    display_name: Optional[str] = Field(None, min_length=2, max_length=120)
    tagline: Optional[str] = Field(None, max_length=160)
    description: Optional[str] = None
    icon_key: str = Field("bike", max_length=50)
    capacity: int = Field(1, ge=1, le=20)
    is_active: bool = True
    is_coming_soon: bool = False
    is_booking_enabled: bool = True
    sort_order: int = Field(10, ge=0, le=1000)
    required_documents: Optional[List[str]] = None
    captain_eligibility_requirements: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class VehicleCategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    display_name: Optional[str] = Field(None, min_length=2, max_length=120)
    tagline: Optional[str] = Field(None, max_length=160)
    description: Optional[str] = None
    icon_key: Optional[str] = Field(None, max_length=50)
    capacity: Optional[int] = Field(None, ge=1, le=20)
    is_active: Optional[bool] = None
    is_coming_soon: Optional[bool] = None
    is_booking_enabled: Optional[bool] = None
    sort_order: Optional[int] = Field(None, ge=0, le=1000)
    required_documents: Optional[List[str]] = None
    captain_eligibility_requirements: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class VehicleCategoryResponse(BaseModel):
    id: UUID
    slug: str
    name: str
    display_name: str
    tagline: Optional[str] = None
    description: Optional[str] = None
    icon_key: str
    capacity: int
    is_active: bool
    is_coming_soon: bool
    is_booking_enabled: bool
    is_bookable: bool = True
    area_available: bool = True
    availability_reason_code: Optional[str] = None
    availability_message: Optional[str] = None
    sort_order: int
    required_documents: List[str] = []
    captain_eligibility_requirements: Dict[str, Any] = {}
    default_eta_minutes: int = 4
    eta_speed_multiplier: float = 1.0
    fare_defaults: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime


class RideCategoryEstimateItem(BaseModel):
    vehicle_category_id: UUID
    vehicle_category_slug: str
    name: str
    display_name: str
    tagline: Optional[str] = None
    description: Optional[str] = None
    icon_key: str
    capacity: int
    is_active: bool
    is_coming_soon: bool
    is_bookable: bool
    area_available: bool
    availability_reason_code: str
    availability_message: str
    sort_order: int
    estimated_arrival_minutes: Optional[int] = None
    available_captains_count: int = 0
    estimated_distance_km: float = 0.0
    estimated_duration_minutes: int = 0
    fare_configuration_id: Optional[UUID] = None
    fare_configuration_name: Optional[str] = None
    pricing_scope: Optional[str] = None
    fare_config_version: int = 1
    currency: str = "INR"
    base_fare_paise: int = 0
    distance_fare_paise: int = 0
    per_minute_fare_paise: int = 0
    time_fare_paise: int = 0
    booking_fee_paise: int = 0
    minimum_fare_paise: int = 0
    minimum_fare_adjustment_paise: int = 0
    min_distance_km: float = 0.0
    waiting_charge_per_min_paise: int = 0
    free_waiting_minutes: int = 3
    cancellation_charge_paise: int = 0
    rounding_unit_paise: int = 1
    surge_multiplier: float = 1.0
    promo_code: Optional[str] = None
    promo_discount_paise: int = 0
    promo_error: Optional[str] = None
    estimated_fare_paise: int = 0


class MultiCategoryRideEstimatesResponse(BaseModel):
    is_serviceable: bool
    route_available: bool = True
    reason_code: str
    validation_message: str
    city_id: Optional[UUID] = None
    city_name: Optional[str] = None
    pickup_zone_id: Optional[UUID] = None
    pickup_zone_name: Optional[str] = None
    destination_zone_id: Optional[UUID] = None
    destination_zone_name: Optional[str] = None
    estimated_distance_km: float = 0.0
    estimated_duration_minutes: int = 0
    distance_meters: Optional[int] = None
    duration_seconds: Optional[int] = None
    route_polyline: Optional[str] = None
    route_coordinates: Optional[List[List[float]]] = None
    route_geometry: Optional[Dict[str, Any]] = None
    distance_source: str = "openrouteservice"
    currency: str = "INR"
    categories: List[RideCategoryEstimateItem] = []
