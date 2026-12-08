"""
Captain, CaptainDocument, Vehicle, and VehicleDocument models.

Money is stored in paise (1 INR = 100 paise) using BigInteger to avoid
floating-point precision issues with financial calculations.
"""

import uuid
import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum as SAEnum, Float,
    ForeignKey, Integer, LargeBinary, String, Text, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin


class CaptainStatus(str, enum.Enum):
    pending_verification = "pending_verification"
    approved = "approved"
    rejected = "rejected"
    suspended = "suspended"


class DocumentType(str, enum.Enum):
    profile_photo = "profile_photo"
    aadhaar_front = "aadhaar_front"
    aadhaar_back = "aadhaar_back"
    pan_card = "pan_card"
    driving_license_front = "driving_license_front"
    driving_license_back = "driving_license_back"
    vehicle_rc = "vehicle_rc"
    vehicle_insurance = "vehicle_insurance"
    vehicle_permit = "vehicle_permit"
    vehicle_fitness = "vehicle_fitness"
    other = "other"


class DocumentStatus(str, enum.Enum):
    not_submitted = "not_submitted"
    submitted = "submitted"
    under_review = "under_review"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"
    reverification_required = "reverification_required"


class VehicleDocumentType(str, enum.Enum):
    rc = "rc"
    insurance = "insurance"
    permit = "permit"
    fitness = "fitness"
    other = "other"


class Captain(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "captains"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    city_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    status: Mapped[str] = mapped_column(
        SAEnum(CaptainStatus, name="captain_status_enum", create_type=True),
        default=CaptainStatus.pending_verification, nullable=False, index=True,
    )
    is_online: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # Last known GPS location
    current_latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    location_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Statistics
    total_rides: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_earnings_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    outstanding_dues_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    rating_average: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rating_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # KYC / Driving Licence Status & Legal Declaration
    has_driving_license: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    no_license_sanction: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    no_license_statement: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    kyc_declaration_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    kyc_declaration_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    kyc_declaration_accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    kyc_declaration_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Relationships
    documents: Mapped[List["CaptainDocument"]] = relationship(
        "CaptainDocument", back_populates="captain", cascade="all, delete-orphan"
    )
    vehicles: Mapped[List["Vehicle"]] = relationship(
        "Vehicle", back_populates="captain", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Captain id={self.id} status={self.status} online={self.is_online}>"


class CaptainDocument(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "captain_documents"

    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    document_type: Mapped[str] = mapped_column(
        SAEnum(DocumentType, name="captain_document_type_enum", create_type=True),
        nullable=False,
    )
    file_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    status: Mapped[str] = mapped_column(
        SAEnum(DocumentStatus, name="document_status_enum", create_type=True),
        default=DocumentStatus.submitted, nullable=False, index=True,
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expiry_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    captain: Mapped["Captain"] = relationship("Captain", back_populates="documents")

    def __repr__(self) -> str:
        return f"<CaptainDocument id={self.id} type={self.document_type} status={self.status}>"


class Vehicle(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "vehicles"

    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    registration_number: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, index=True
    )
    make: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str] = mapped_column(String(50), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(50), default="motorcycle", nullable=False)
    vehicle_category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("vehicle_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approval_status: Mapped[str] = mapped_column(
        String(30), default="pending_verification", server_default="pending_verification", nullable=False, index=True
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    captain: Mapped["Captain"] = relationship("Captain", back_populates="vehicles")
    documents: Mapped[List["VehicleDocument"]] = relationship(
        "VehicleDocument", back_populates="vehicle", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Vehicle id={self.id} reg={self.registration_number}>"


class VehicleDocument(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "vehicle_documents"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    document_type: Mapped[str] = mapped_column(
        SAEnum(VehicleDocumentType, name="vehicle_document_type_enum", create_type=True),
        nullable=False,
    )
    file_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(DocumentStatus, name="document_status_enum", create_type=False),  # reuse enum
        default=DocumentStatus.submitted, nullable=False, index=True,
    )

    # Relationships
    vehicle: Mapped["Vehicle"] = relationship("Vehicle", back_populates="documents")

    def __repr__(self) -> str:
        return f"<VehicleDocument id={self.id} type={self.document_type} status={self.status}>"
