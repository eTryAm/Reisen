"""
Ride models: RideRequest, Ride, RideAssignment, RideStatusHistory,
LocationUpdate, RideOTP.

All monetary values stored in paise (1 INR = 100 paise).
"""

import uuid
import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum as SAEnum, Float,
    ForeignKey, Integer, JSON, SmallInteger, String, Text, UniqueConstraint, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin


class RideRequestStatus(str, enum.Enum):
    pending = "pending"
    searching = "searching"
    assigned = "assigned"
    captain_arrived = "captain_arrived"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"
    expired = "expired"
    no_captain_found = "no_captain_found"


class CancelledBy(str, enum.Enum):
    passenger = "passenger"
    captain = "captain"
    admin = "admin"
    system = "system"


class AssignmentResponse(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"
    timeout = "timeout"


class RideRequest(Base, UUIDMixin):
    __tablename__ = "ride_requests"

    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    # Pickup
    pickup_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Destination
    destination_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    destination_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    destination_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Zone refs (nullable — zones may not cover all points)
    pickup_zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("service_zones.id", ondelete="SET NULL"), nullable=True
    )
    destination_zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("service_zones.id", ondelete="SET NULL"), nullable=True
    )
    # Estimates
    estimated_distance_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    estimated_fare_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    fare_configuration_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("fare_configurations.id", ondelete="SET NULL"), nullable=True
    )
    vehicle_category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("vehicle_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    vehicle_category_slug: Mapped[str] = mapped_column(
        String(50), default="bike", server_default="bike", nullable=False, index=True
    )
    promo_code_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("promotions.id", ondelete="SET NULL"), nullable=True
    )
    fare_breakdown_snapshot: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        SAEnum(RideRequestStatus, name="ride_request_status_enum", create_type=True),
        default=RideRequestStatus.pending, nullable=False, index=True,
    )
    city_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    ride: Mapped[Optional["Ride"]] = relationship(
        "Ride", back_populates="request", uselist=False
    )
    assignments: Mapped[List["RideAssignment"]] = relationship(
        "RideAssignment", back_populates="ride_request", cascade="all, delete-orphan"
    )
    status_history: Mapped[List["RideStatusHistory"]] = relationship(
        "RideStatusHistory", back_populates="ride_request", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<RideRequest id={self.id} status={self.status}>"


class Ride(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rides"

    request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("ride_requests.id", ondelete="RESTRICT"),
        unique=True, nullable=False, index=True,
    )
    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    # Timeline
    assigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    captain_arrived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ride_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ride_completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancelled_by: Mapped[Optional[str]] = mapped_column(
        SAEnum(CancelledBy, name="cancelled_by_enum", create_type=True), nullable=True
    )
    # Actuals
    actual_distance_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    actual_duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    final_fare_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    # OTP for ride start (hashed)
    start_otp: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # bcrypt hash
    otp_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    request: Mapped["RideRequest"] = relationship("RideRequest", back_populates="ride")
    otp: Mapped[Optional["RideOTP"]] = relationship(
        "RideOTP", back_populates="ride", uselist=False, cascade="all, delete-orphan"
    )
    location_updates: Mapped[List["LocationUpdate"]] = relationship(
        "LocationUpdate", back_populates="ride"
    )
    fare_breakdown: Mapped[Optional["FareBreakdown"]] = relationship(
        "FareBreakdown", back_populates="ride", uselist=False
    )

    def __repr__(self) -> str:
        return f"<Ride id={self.id} request_id={self.request_id}>"


class RideAssignment(Base, UUIDMixin):
    __tablename__ = "ride_assignments"
    __table_args__ = (
        UniqueConstraint("ride_request_id", "captain_id", name="uq_assignment_captain"),
    )

    ride_request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("ride_requests.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    offered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    response: Mapped[str] = mapped_column(
        SAEnum(AssignmentResponse, name="assignment_response_enum", create_type=True),
        default=AssignmentResponse.pending, nullable=False, index=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Relationships
    ride_request: Mapped["RideRequest"] = relationship("RideRequest", back_populates="assignments")

    def __repr__(self) -> str:
        return f"<RideAssignment id={self.id} captain_id={self.captain_id} response={self.response}>"


class RideStatusHistory(Base, UUIDMixin):
    __tablename__ = "ride_status_history"

    ride_request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("ride_requests.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    previous_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    new_status: Mapped[str] = mapped_column(String(50), nullable=False)
    changed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changed_by_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    ride_request: Mapped["RideRequest"] = relationship("RideRequest", back_populates="status_history")

    def __repr__(self) -> str:
        return f"<RideStatusHistory {self.previous_status}->{self.new_status}>"


class LocationUpdate(Base, UUIDMixin):
    __tablename__ = "location_updates"

    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    ride_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_meters: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    speed_kmh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bearing: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    ride: Mapped[Optional["Ride"]] = relationship("Ride", back_populates="location_updates")

    def __repr__(self) -> str:
        return f"<LocationUpdate captain_id={self.captain_id} lat={self.latitude} lng={self.longitude}>"


class RideOTP(Base, UUIDMixin):
    __tablename__ = "ride_otps"

    ride_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    otp_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    ride: Mapped["Ride"] = relationship("Ride", back_populates="otp")

    def __repr__(self) -> str:
        return f"<RideOTP ride_id={self.ride_id} is_used={self.is_used}>"


# Forward reference for FareBreakdown — defined in fare.py
from app.models.fare import FareBreakdown  # noqa: E402, F401
