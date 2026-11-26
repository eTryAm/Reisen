"""
Passenger, EmergencyContact, PassengerSavedLocation,
PassengerRecentSearch, and PassengerSOSAlert models.
"""

import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean, DateTime, Enum as SAEnum, Float, ForeignKey,
    Integer, String, Text, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin


class SavedLocationType(str, enum.Enum):
    home = "home"
    work = "work"
    other = "other"


class Passenger(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "passengers"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    total_rides: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rating_average: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rating_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    block_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    emergency_contacts: Mapped[List["EmergencyContact"]] = relationship(
        "EmergencyContact", back_populates="passenger", cascade="all, delete-orphan"
    )
    saved_locations: Mapped[List["PassengerSavedLocation"]] = relationship(
        "PassengerSavedLocation", back_populates="passenger", cascade="all, delete-orphan"
    )
    recent_searches: Mapped[List["PassengerRecentSearch"]] = relationship(
        "PassengerRecentSearch", back_populates="passenger", cascade="all, delete-orphan"
    )
    sos_alerts: Mapped[List["PassengerSOSAlert"]] = relationship(
        "PassengerSOSAlert", back_populates="passenger", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Passenger id={self.id} user_id={self.user_id}>"


class EmergencyContact(Base, UUIDMixin):
    __tablename__ = "emergency_contacts"

    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(15), nullable=False)
    contact_relationship: Mapped[str] = mapped_column("relationship", String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    passenger: Mapped["Passenger"] = relationship("Passenger", back_populates="emergency_contacts")

    def __repr__(self) -> str:
        return f"<EmergencyContact id={self.id} name={self.name}>"


class PassengerSavedLocation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "passenger_saved_locations"

    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    location_type: Mapped[str] = mapped_column(
        SAEnum(SavedLocationType, name="saved_location_type_enum", create_type=True),
        default=SavedLocationType.other,
        nullable=False,
    )
    address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    place_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    passenger: Mapped["Passenger"] = relationship("Passenger", back_populates="saved_locations")

    def __repr__(self) -> str:
        return f"<PassengerSavedLocation id={self.id} type={self.location_type}>"


class PassengerRecentSearch(Base, UUIDMixin):
    __tablename__ = "passenger_recent_searches"

    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    query_text: Mapped[str] = mapped_column(String(255), nullable=False)
    formatted_address: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    place_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    searched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Relationships
    passenger: Mapped["Passenger"] = relationship("Passenger", back_populates="recent_searches")

    def __repr__(self) -> str:
        return f"<PassengerRecentSearch id={self.id} query={self.query_text}>"


class PassengerSOSAlert(Base, UUIDMixin):
    __tablename__ = "passenger_sos_alerts"

    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    ride_request_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("ride_requests.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), default="recorded_no_external_dispatch", nullable=False
    )
    notified_contacts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Relationships
    passenger: Mapped["Passenger"] = relationship("Passenger", back_populates="sos_alerts")

    def __repr__(self) -> str:
        return f"<PassengerSOSAlert id={self.id} status={self.status}>"
