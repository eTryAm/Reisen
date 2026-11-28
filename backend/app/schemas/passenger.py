"""Passenger, SavedLocation, RecentSearch, EmergencyContact, and SOS Pydantic schemas."""

from datetime import datetime
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

from app.models.passenger import SavedLocationType


class PassengerProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    gender: Optional[str] = None
    date_of_birth: Optional[datetime] = None


class PassengerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    total_rides: int
    rating_average: float
    rating_count: int
    is_blocked: bool
    created_at: datetime


class PassengerDetailResponse(PassengerResponse):
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    full_name: Optional[str] = None
    gender: Optional[str] = None
    date_of_birth: Optional[datetime] = None
    profile_photo_url: Optional[str] = None


class EmergencyContactCreate(BaseModel):
    name: str
    mobile_number: str
    relationship: str


class EmergencyContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    name: str
    mobile_number: str
    relationship: str = Field(validation_alias="contact_relationship")
    created_at: datetime


class SavedLocationCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=100)
    location_type: SavedLocationType = SavedLocationType.other
    address: str = Field(..., min_length=1)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    place_id: Optional[str] = None


class SavedLocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    passenger_id: UUID
    label: str
    location_type: str
    address: str
    latitude: float
    longitude: float
    place_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class RecentSearchCreate(BaseModel):
    query_text: str = Field(..., min_length=1, max_length=255)
    formatted_address: str = Field(..., min_length=1)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    place_id: Optional[str] = None


class RecentSearchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    query_text: str
    formatted_address: str
    latitude: float
    longitude: float
    place_id: Optional[str] = None
    searched_at: datetime


class SOSCreateRequest(BaseModel):
    ride_request_id: Optional[UUID] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    notes: Optional[str] = None


class EmergencyHelpline(BaseModel):
    name: str
    number: str


class SOSAlertResponse(BaseModel):
    id: UUID
    status: str
    alert_delivered: bool
    message: str
    emergency_helplines: List[EmergencyHelpline]
    recorded_contacts_count: int
    created_at: datetime
