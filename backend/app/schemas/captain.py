"""Captain, Vehicle, Document, Offer, Active Ride, and Admin Captain schemas."""

from datetime import datetime
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import clean_indian_mobile


class CaptainProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    mobile_number: Optional[str] = None
    city_id: Optional[UUID] = None

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            return None
        return clean_indian_mobile(stripped)


class VehicleUpsertRequest(BaseModel):
    registration_number: str = Field(..., min_length=4, max_length=20)
    make: str = Field(..., min_length=1, max_length=100)
    model: str = Field(..., min_length=1, max_length=100)
    color: str = Field(..., min_length=1, max_length=50)
    year: int = Field(..., ge=1990, le=2035)
    vehicle_type: str = "motorcycle"
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: Optional[str] = None


class VehicleReviewRequest(BaseModel):
    status: str  # "approved" | "rejected"
    rejection_reason: Optional[str] = None


class AvailabilityUpdate(BaseModel):
    is_online: bool
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)


class CaptainLocationUpdateRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy_meters: Optional[float] = None
    speed_kmh: Optional[float] = None
    bearing: Optional[float] = None
    ride_id: Optional[UUID] = None


class StartRideOTPRequest(BaseModel):
    otp: str = Field(..., min_length=4, max_length=6)


class CompleteRideRequest(BaseModel):
    actual_distance_km: Optional[float] = Field(None, gt=0)


class CaptainCancelRideRequest(BaseModel):
    reason: Optional[str] = None


class CaptainDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_type: str
    file_url: str
    file_name: str
    mime_type: Optional[str] = None
    file_size_bytes: Optional[int] = None
    status: str
    rejection_reason: Optional[str] = None
    created_at: datetime


class CaptainKycDeclarationRequest(BaseModel):
    has_driving_license: bool = True
    no_license_sanction: Optional[str] = Field(None, max_length=255)
    no_license_statement: Optional[str] = Field(None, max_length=1500)
    no_license_declaration_accepted: Optional[bool] = None
    kyc_declaration_accepted: bool = False

    @field_validator("no_license_sanction", "no_license_statement")
    @classmethod
    def clean_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class DocumentReviewRequest(BaseModel):
    status: str  # "approved" | "rejected"
    rejection_reason: Optional[str] = None


class VehicleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    registration_number: str
    make: str
    model: str
    color: str
    year: int
    vehicle_type: str
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: Optional[str] = None
    vehicle_category_name: Optional[str] = None
    approval_status: str = "approved"
    rejection_reason: Optional[str] = None
    approved_at: Optional[datetime] = None
    is_active: bool


class CaptainResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    city_id: Optional[UUID] = None
    status: str
    is_online: bool
    is_available: bool
    current_latitude: Optional[float] = None
    current_longitude: Optional[float] = None
    total_rides: int
    total_earnings_paise: int
    outstanding_dues_paise: int
    rating_average: float
    rating_count: int
    created_at: datetime


class CaptainDetailResponse(CaptainResponse):
    city_name: Optional[str] = None
    full_name: Optional[str] = None
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    online_block_reason: Optional[str] = None
    has_driving_license: bool = True
    no_license_sanction: Optional[str] = None
    no_license_statement: Optional[str] = None
    kyc_declaration_accepted: bool = False
    kyc_declaration_text: Optional[str] = None
    kyc_declaration_accepted_at: Optional[datetime] = None
    kyc_declaration_ip: Optional[str] = None
    kyc_complete: bool = False
    documents: List[CaptainDocumentResponse] = []
    vehicles: List[VehicleResponse] = []


class AdminCaptainResponse(CaptainDetailResponse):
    documents_status: str = "not_submitted"


class CaptainOfferResponse(BaseModel):
    request_id: UUID
    city_name: Optional[str] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: str = "bike"
    vehicle_category_name: str = "Bike"
    pickup_zone_name: Optional[str] = None
    destination_zone_name: Optional[str] = None
    passenger_masked_name: str
    pickup_address: Optional[str] = None
    pickup_latitude: float
    pickup_longitude: float
    destination_address: Optional[str] = None
    destination_latitude: float
    destination_longitude: float
    estimated_distance_km: Optional[float] = None
    estimated_duration_minutes: Optional[int] = None
    estimated_fare_paise: Optional[int] = None
    estimated_earning_paise: Optional[int] = None
    route_coordinates: Optional[List[List[float]]] = None
    created_at: datetime
    expires_at: Optional[datetime] = None
    seconds_remaining: int = 0


class CaptainActiveRideResponse(BaseModel):
    ride_id: UUID
    request_id: UUID
    status: str
    city_name: Optional[str] = None
    vehicle_category_id: Optional[UUID] = None
    vehicle_category_slug: str = "bike"
    vehicle_category_name: str = "Bike"
    pickup_zone_name: Optional[str] = None
    destination_zone_name: Optional[str] = None
    passenger_masked_name: str
    passenger_mobile_number: Optional[str] = None
    passenger_rating: float = 0.0
    pickup_address: Optional[str] = None
    pickup_latitude: float
    pickup_longitude: float
    destination_address: Optional[str] = None
    destination_latitude: float
    destination_longitude: float
    estimated_distance_km: Optional[float] = None
    estimated_duration_minutes: Optional[int] = None
    estimated_fare_paise: Optional[int] = None
    final_fare_paise: Optional[int] = None
    commission_paise: Optional[int] = None
    captain_earning_paise: Optional[int] = None
    route_coordinates: Optional[List[List[float]]] = None
    assigned_at: Optional[datetime] = None
    captain_arrived_at: Optional[datetime] = None
    ride_started_at: Optional[datetime] = None
    ride_completed_at: Optional[datetime] = None


class CaptainRejectRequest(BaseModel):
    reason: str
