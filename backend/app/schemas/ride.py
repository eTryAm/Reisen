"""Ride, FareEstimate, History, Receipt, Rating, and Captain Summary Pydantic schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class RideEstimateRequest(BaseModel):
    pickup_latitude: float = Field(..., ge=-90, le=90)
    pickup_longitude: float = Field(..., ge=-180, le=180)
    destination_latitude: float = Field(..., ge=-90, le=90)
    destination_longitude: float = Field(..., ge=-180, le=180)
    city_id: Optional[UUID] = None
    promo_code: Optional[str] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category: Optional[str] = None


class RideEstimateResponse(BaseModel):
    is_serviceable: bool
    route_available: bool = True
    fare_type: str = "estimated"
    reason_code: str
    validation_message: str
    city_id: Optional[UUID] = None
    city_name: Optional[str] = None
    pickup_zone_id: Optional[UUID] = None
    pickup_zone_name: Optional[str] = None
    destination_zone_id: Optional[UUID] = None
    destination_zone_name: Optional[str] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: str = "bike"
    vehicle_category_name: str = "Bike"
    is_bookable: bool = True
    area_available: bool = True
    estimated_arrival_minutes: Optional[int] = None
    available_captains_count: int = 0
    estimated_distance_km: float
    estimated_duration_minutes: int
    distance_meters: Optional[int] = None
    duration_seconds: Optional[int] = None
    route_polyline: Optional[str] = None
    route_coordinates: Optional[List[List[float]]] = None
    route_geometry: Optional[Dict[str, Any]] = None
    distance_source: str = "openrouteservice"
    currency: str = "INR"
    fare_configuration_id: Optional[UUID] = None
    fare_configuration_name: Optional[str] = None
    pricing_scope: Optional[str] = None
    fare_config_version: int = 1
    base_fare_paise: int = 0
    distance_fare_paise: int = 0
    per_minute_fare_paise: int = 0
    time_fare_paise: int = 0
    booking_fee_paise: int = 0
    minimum_fare_paise: int = 0
    minimum_fare_adjustment_paise: int = 0
    min_distance_km: float = 0.0
    waiting_charge_per_min_paise: int = 0
    free_waiting_minutes: int = 0
    cancellation_charge_paise: int = 0
    rounding_unit_paise: int = 1
    surge_multiplier: float = 1.0
    promo_code: Optional[str] = None
    promo_discount_paise: int = 0
    promo_error: Optional[str] = None
    estimated_fare_paise: int = 0


class RideRequestCreate(BaseModel):
    pickup_latitude: float = Field(..., ge=-90, le=90)
    pickup_longitude: float = Field(..., ge=-180, le=180)
    pickup_address: Optional[str] = None
    destination_latitude: float = Field(..., ge=-90, le=90)
    destination_longitude: float = Field(..., ge=-180, le=180)
    destination_address: Optional[str] = None
    city_id: Optional[UUID] = None
    promo_code: Optional[str] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category: Optional[str] = None


class RideCancelRequest(BaseModel):
    reason: Optional[str] = None


class RideRatingRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=500)


class RideCaptainSummary(BaseModel):
    id: UUID
    full_name: Optional[str] = None
    mobile_number: Optional[str] = None
    rating_average: float = 0.0
    total_rides: int = 0
    current_latitude: Optional[float] = None
    current_longitude: Optional[float] = None
    location_updated_at: Optional[datetime] = None
    is_location_stale: bool = False
    vehicle_registration: Optional[str] = None
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    vehicle_color: Optional[str] = None
    vehicle_category_slug: Optional[str] = None
    vehicle_category_name: Optional[str] = None


class RideRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ride_id: Optional[UUID] = None
    passenger_id: UUID
    city_id: Optional[UUID] = None
    city_name: Optional[str] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: str = "bike"
    vehicle_category_name: str = "Bike"
    pickup_zone_id: Optional[UUID] = None
    pickup_zone_name: Optional[str] = None
    destination_zone_id: Optional[UUID] = None
    destination_zone_name: Optional[str] = None
    pickup_latitude: float
    pickup_longitude: float
    pickup_address: Optional[str] = None
    destination_latitude: float
    destination_longitude: float
    destination_address: Optional[str] = None
    estimated_distance_km: Optional[float] = None
    estimated_duration_minutes: Optional[int] = None
    estimated_fare_paise: Optional[int] = None
    final_fare_paise: Optional[int] = None
    fare_breakdown_snapshot: Optional[Dict[str, Any]] = None
    route_coordinates: Optional[List[List[float]]] = None
    status: str
    start_otp: Optional[str] = None
    captain: Optional[RideCaptainSummary] = None
    assigned_at: Optional[datetime] = None
    captain_arrived_at: Optional[datetime] = None
    ride_started_at: Optional[datetime] = None
    ride_completed_at: Optional[datetime] = None
    created_at: datetime
    expires_at: Optional[datetime] = None


class RideResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    request_id: UUID
    passenger_id: UUID
    captain_id: UUID
    assigned_at: Optional[datetime] = None
    captain_arrived_at: Optional[datetime] = None
    ride_started_at: Optional[datetime] = None
    ride_completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancel_reason: Optional[str] = None
    actual_distance_km: Optional[float] = None
    actual_duration_minutes: Optional[int] = None
    final_fare_paise: Optional[int] = None
    created_at: datetime


class RideHistoryItemResponse(BaseModel):
    id: UUID
    ride_id: Optional[UUID] = None
    status: str
    city_name: Optional[str] = None
    vehicle_category_slug: str = "bike"
    vehicle_category_name: str = "Bike"
    pickup_zone_name: Optional[str] = None
    destination_zone_name: Optional[str] = None
    pickup_address: Optional[str] = None
    destination_address: Optional[str] = None
    pickup_latitude: float
    pickup_longitude: float
    destination_latitude: float
    destination_longitude: float
    estimated_distance_km: Optional[float] = None
    actual_distance_km: Optional[float] = None
    estimated_duration_minutes: Optional[int] = None
    actual_duration_minutes: Optional[int] = None
    estimated_fare_paise: Optional[int] = None
    final_fare_paise: Optional[int] = None
    cancel_reason: Optional[str] = None
    created_at: datetime
    ride_completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None


class PaginatedRideHistoryResponse(BaseModel):
    items: List[RideHistoryItemResponse]
    total: int
    page: int
    size: int
    pages: int


class RideReceiptResponse(BaseModel):
    request_id: UUID
    ride_id: Optional[UUID] = None
    status: str
    city_name: Optional[str] = None
    vehicle_category_slug: str = "bike"
    vehicle_category_name: str = "Bike"
    pickup_address: Optional[str] = None
    destination_address: Optional[str] = None
    pickup_zone_name: Optional[str] = None
    destination_zone_name: Optional[str] = None
    distance_km: float = 0.0
    duration_minutes: int = 0
    pricing_policy_name: str = "Standard Bike Fare"
    base_fare_paise: int = 0
    distance_fare_paise: int = 0
    time_fare_paise: int = 0
    booking_fee_paise: int = 0
    waiting_fare_paise: int = 0
    minimum_fare_adjustment_paise: int = 0
    promo_discount_paise: int = 0
    final_fare_paise: int = 0
    currency: str = "INR"
    payment_method: str = "Cash"
    created_at: datetime
    ride_started_at: Optional[datetime] = None
    ride_completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    support_phone: str
    support_email: str
