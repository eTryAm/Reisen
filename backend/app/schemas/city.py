"""City, ServiceZone, Compliance, Settings, Pricing, and Geography Pydantic schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class CitySettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    city_id: UUID
    default_language: str
    supported_languages: List[str]
    currency: str
    max_ride_distance_km: float
    min_ride_distance_km: float
    captain_search_radius_km: float
    request_expiry_seconds: int
    max_assignment_attempts: int
    allow_inter_zone_rides: bool


class CitySettingsUpdate(BaseModel):
    default_language: Optional[str] = None
    supported_languages: Optional[List[str]] = None
    currency: Optional[str] = None
    max_ride_distance_km: Optional[float] = Field(None, gt=0)
    min_ride_distance_km: Optional[float] = Field(None, ge=0)
    captain_search_radius_km: Optional[float] = Field(None, gt=0)
    request_expiry_seconds: Optional[int] = Field(None, ge=5, le=300)
    max_assignment_attempts: Optional[int] = Field(None, ge=1, le=20)
    allow_inter_zone_rides: Optional[bool] = None


class ComplianceSummary(BaseModel):
    required_total: int
    required_compliant: int
    expired_count: int
    ready_for_authorization: bool
    categories: Dict[str, bool] = {}


class CityCreate(BaseModel):
    name: str
    state: str
    country: str = "India"
    slug: str
    timezone: str = "Asia/Kolkata"
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None


class CityUpdate(BaseModel):
    name: Optional[str] = None
    state: Optional[str] = None
    timezone: Optional[str] = None
    is_active: Optional[bool] = None
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None


class CityAuthorizeRequest(BaseModel):
    activate: bool = False


class CityQuickLaunchRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    state: str = Field(..., min_length=2, max_length=120)
    slug: Optional[str] = None
    center_latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    center_longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    radius_km: float = Field(default=35.0, ge=5.0, le=80.0)
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None


class AutoMetroZoneRequest(BaseModel):
    center_latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    center_longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    radius_km: float = Field(default=35.0, ge=5.0, le=80.0)
    zone_name: Optional[str] = None


class CityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    state: str
    country: str
    slug: str
    timezone: str
    is_active: bool
    is_operationally_authorized: bool
    authorized_by: Optional[UUID] = None
    authorized_at: Optional[datetime] = None
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None
    created_at: datetime


class CityDetailResponse(CityResponse):
    zones_count: int = 0
    captains_count: int = 0
    active_rides_count: int = 0
    compliance_summary: ComplianceSummary
    settings: Optional[CitySettingsResponse] = None


class ComplianceRecordCreate(BaseModel):
    record_type: str
    title: str
    description: Optional[str] = None
    is_required: bool = True
    is_compliant: bool = False
    document_reference: Optional[str] = None
    document_url: Optional[str] = None
    approved_at: Optional[datetime] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    notes: Optional[str] = None


class ComplianceRecordUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    is_required: Optional[bool] = None
    is_compliant: Optional[bool] = None
    document_reference: Optional[str] = None
    document_url: Optional[str] = None
    approved_at: Optional[datetime] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    notes: Optional[str] = None


class ComplianceRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    city_id: UUID
    record_type: str
    title: str
    description: Optional[str] = None
    is_required: bool
    is_compliant: bool
    document_reference: Optional[str] = None
    document_url: Optional[str] = None
    approved_at: Optional[datetime] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    verified_by: Optional[UUID] = None
    verified_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CityAdminAssignRequest(BaseModel):
    user_id: Optional[UUID] = None
    email: Optional[str] = None
    role_name: str = "City Admin"


class CityAdminAssignmentResponse(BaseModel):
    id: UUID
    user_id: UUID
    email: Optional[str] = None
    full_name: Optional[str] = None
    role_id: UUID
    role_name: str
    city_id: Optional[UUID] = None
    assigned_at: datetime


class CityPerformanceResponse(BaseModel):
    city_id: UUID
    city_name: str
    total_captains: int
    online_captains: int
    approved_captains: int
    total_zones: int
    active_zones: int
    total_rides: int
    active_rides: int
    completed_rides: int
    total_revenue_paise: int


class CityFarePolicyUpdate(BaseModel):
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: Optional[str] = None
    name: str = "Standard City Fare"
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


class CityCommissionPolicyUpdate(BaseModel):
    commission_rate_percent: float = Field(..., ge=0, le=100)
    minimum_commission_paise: int = Field(0, ge=0)


class CommissionConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    city_id: Optional[UUID] = None
    commission_rate_percent: float
    minimum_commission_paise: int
    is_active: bool
    effective_from: datetime
    effective_until: Optional[datetime] = None
    created_at: datetime


class ZoneCreate(BaseModel):
    city_id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    coordinates: Optional[List[List[float]]] = None  # [[lng, lat], ...]
    allows_pickup: bool = True
    allows_dropoff: bool = True
    zone_type: str = "standard"
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None
    is_active: bool = True


class ZoneUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    coordinates: Optional[List[List[float]]] = None
    is_active: Optional[bool] = None
    allows_pickup: Optional[bool] = None
    allows_dropoff: Optional[bool] = None
    zone_type: Optional[str] = None
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None


class ZoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    city_id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    is_active: bool
    allows_pickup: bool
    allows_dropoff: bool
    zone_type: str
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None
    coordinates: Optional[List[List[float]]] = None
    geojson: Optional[Dict[str, Any]] = None
    created_at: datetime


class ZoneCaptainAvailabilityResponse(BaseModel):
    zone_id: UUID
    zone_name: str
    zone_type: str
    is_active: bool
    online_captains: int
    available_captains: int


class TripGeographyValidationRequest(BaseModel):
    pickup_latitude: float = Field(..., ge=-90, le=90)
    pickup_longitude: float = Field(..., ge=-180, le=180)
    dropoff_latitude: float = Field(..., ge=-90, le=90)
    dropoff_longitude: float = Field(..., ge=-180, le=180)


class TripGeographyValidationResponse(BaseModel):
    is_valid: bool
    reason_code: str
    message: str
    city_id: Optional[UUID] = None
    city_name: Optional[str] = None
    pickup_zone_id: Optional[UUID] = None
    pickup_zone_name: Optional[str] = None
    destination_zone_id: Optional[UUID] = None
    destination_zone_name: Optional[str] = None
    straight_line_distance_km: float
