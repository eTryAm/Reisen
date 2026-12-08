"""
Rent a Car Multi-Provider Marketplace SQLAlchemy ORM models.

Completely isolated from Bike / E-Rickshaw ride-hailing tables (`ride_requests`, `rides`,
`captains`, `vehicles`), while cleanly reusing shared `users`, `cities`, `notifications`,
and `audit_logs`.

All monetary values are stored in paise (`BigInteger`, 1 INR = 100 paise).
All images and verification documents store metadata & storage keys only — never large
binaries in the relational database.
"""

import enum
import uuid
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import SoftDeleteMixin, TimestampMixin, UUIDMixin


# ─── Canonical Enumerations ───────────────────────────────────────────────────


class ProviderBusinessType(str, enum.Enum):
    individual = "individual"
    agency = "agency"
    fleet_operator = "fleet_operator"


class ProviderApplicationStatus(str, enum.Enum):
    pending = "pending"
    under_review = "under_review"
    additional_info_required = "additional_info_required"
    approved = "approved"
    rejected = "rejected"
    suspended = "suspended"


class ProviderAccountStatus(str, enum.Enum):
    pending_activation = "pending_activation"
    approved = "approved"
    suspended = "suspended"


class ProviderDocumentType(str, enum.Enum):
    identity_aadhaar = "identity_aadhaar"
    pan_card = "pan_card"
    business_registration = "business_registration"
    gst_certificate = "gst_certificate"
    address_proof = "address_proof"
    fleet_insurance = "fleet_insurance"
    other = "other"


class RentalVehicleCategory(str, enum.Enum):
    hatchback = "hatchback"
    sedan = "sedan"
    compact_suv = "compact_suv"
    suv = "suv"
    mpv = "mpv"
    luxury = "luxury"
    ev = "ev"


class TransmissionType(str, enum.Enum):
    manual = "manual"
    automatic = "automatic"


class FuelType(str, enum.Enum):
    petrol = "petrol"
    diesel = "diesel"
    cng = "cng"
    electric = "electric"
    hybrid = "hybrid"


class DriverChargeType(str, enum.Enum):
    per_day = "per_day"
    per_booking = "per_booking"
    per_hour = "per_hour"


class RentalVehicleStatus(str, enum.Enum):
    draft = "draft"
    published = "published"
    paused = "paused"
    suspended = "suspended"


class ModerationStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    flagged = "flagged"


class RentalImageCategory(str, enum.Enum):
    cover = "cover"
    exterior = "exterior"
    interior = "interior"
    dashboard = "dashboard"
    other = "other"


class RentalAvailabilityBlockType(str, enum.Enum):
    manual_block = "manual_block"
    maintenance = "maintenance"


class RentalMode(str, enum.Enum):
    self_drive = "self_drive"
    with_driver = "with_driver"


class RentalBookingStatus(str, enum.Enum):
    booking_requested = "booking_requested"
    pending_provider_confirmation = "pending_provider_confirmation"
    confirmed = "confirmed"
    payment_pending = "payment_pending"
    payment_confirmed = "payment_confirmed"
    ready_for_pickup = "ready_for_pickup"
    rental_active = "rental_active"
    completed = "completed"
    cancellation_requested = "cancellation_requested"
    cancelled = "cancelled"
    rejected = "rejected"
    disputed = "disputed"


class RentalPaymentMethod(str, enum.Enum):
    pay_at_pickup_cash = "pay_at_pickup_cash"
    provider_direct_upi = "provider_direct_upi"
    platform_online_verified = "platform_online_verified"
    bank_transfer = "bank_transfer"


class RentalPaymentStatus(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    partially_paid = "partially_paid"
    refunded = "refunded"
    failed = "failed"


class RentalPaymentRecordType(str, enum.Enum):
    rental_charge = "rental_charge"
    security_deposit = "security_deposit"
    deposit_refund = "deposit_refund"
    rental_refund = "rental_refund"
    provider_settlement = "provider_settlement"


class RentalDisputeCategory(str, enum.Enum):
    pricing_dispute = "pricing_dispute"
    vehicle_condition = "vehicle_condition"
    driver_issue = "driver_issue"
    deposit_refund = "deposit_refund"
    cancellation_dispute = "cancellation_dispute"
    other = "other"


class RentalDisputeStatus(str, enum.Enum):
    open = "open"
    under_review = "under_review"
    resolved = "resolved"
    closed = "closed"


# Statuses that hold vehicle availability against double-booking
CONFIRMED_RESERVATION_STATUSES: tuple[str, ...] = (
    RentalBookingStatus.confirmed.value,
    RentalBookingStatus.payment_pending.value,
    RentalBookingStatus.payment_confirmed.value,
    RentalBookingStatus.ready_for_pickup.value,
    RentalBookingStatus.rental_active.value,
)

# Upcoming/active statuses subject to driver-disable conflict checks
ACTIVE_BOOKING_STATUSES: tuple[str, ...] = (
    RentalBookingStatus.booking_requested.value,
    RentalBookingStatus.pending_provider_confirmation.value,
    *CONFIRMED_RESERVATION_STATUSES,
)


def mask_registration_number(raw: Optional[str]) -> Optional[str]:
    """Return privacy-safe registration mask (e.g. KA01 •••• 4321) for customer display."""
    if not raw:
        return None
    cleaned = "".join(ch for ch in raw.strip().upper() if ch.isalnum())
    if len(cleaned) <= 4:
        return f"••{cleaned}"
    if len(cleaned) <= 6:
        return f"{cleaned[:2]} •• {cleaned[-2:]}"
    return f"{cleaned[:4]} •••• {cleaned[-4:]}"


# ─── 1. Provider Applications & Provisioned Tenants ───────────────────────────


class RentalProviderApplication(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_provider_applications"

    application_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    applicant_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    primary_city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    business_name: Mapped[str] = mapped_column(String(180), nullable=False)
    business_type: Mapped[str] = mapped_column(String(40), default="agency", nullable=False)
    owner_name: Mapped[str] = mapped_column(String(160), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    business_address: Mapped[str] = mapped_column(Text, nullable=False)
    service_areas: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    operating_city_ids: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    years_in_operation: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fleet_size_estimate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gst_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    pan_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    operational_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Scoped SHA-256 token hash so applicants can upload/resubmit KYC documents securely before activation
    upload_token_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    status: Mapped[str] = mapped_column(
        String(40), default=ProviderApplicationStatus.pending.value, nullable=False, index=True
    )
    review_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    info_request_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    documents: Mapped[List["RentalProviderDocument"]] = relationship(
        "RentalProviderDocument",
        back_populates="application",
        cascade="all, delete-orphan",
    )
    status_history: Mapped[List["RentalProviderStatusHistory"]] = relationship(
        "RentalProviderStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="RentalProviderStatusHistory.created_at.desc()",
    )


class RentalProvider(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "rental_providers"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False, index=True
    )
    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_provider_applications.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
        index=True,
    )
    primary_city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    business_name: Mapped[str] = mapped_column(String(180), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    business_type: Mapped[str] = mapped_column(String(40), default="agency", nullable=False)
    owner_name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    business_address: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    logo_storage_backend: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    logo_storage_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    operating_hours: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    service_areas: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    pickup_drop_policy: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_policy: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gst_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    pan_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    status: Mapped[str] = mapped_column(
        String(40), default=ProviderAccountStatus.pending_activation.value, nullable=False, index=True
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_reverification: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    suspension_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    commission_rate_override_percent: Mapped[Optional[float]] = mapped_column(Numeric(5, 2), nullable=True)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)

    service_cities: Mapped[List["RentalProviderServiceCity"]] = relationship(
        "RentalProviderServiceCity", back_populates="provider", cascade="all, delete-orphan"
    )
    documents: Mapped[List["RentalProviderDocument"]] = relationship(
        "RentalProviderDocument", back_populates="provider"
    )
    vehicles: Mapped[List["RentalVehicle"]] = relationship(
        "RentalVehicle", back_populates="provider", cascade="all, delete-orphan"
    )


class RentalProviderServiceCity(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_provider_service_cities"
    __table_args__ = (
        UniqueConstraint("provider_id", "city_id", name="uq_rental_provider_city"),
    )

    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_areas: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    provider: Mapped["RentalProvider"] = relationship("RentalProvider", back_populates="service_cities")


class RentalProviderDocument(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_provider_documents"

    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_provider_applications.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_providers.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    document_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(30), default="local", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    status: Mapped[str] = mapped_column(String(30), default="submitted", nullable=False, index=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    application: Mapped[Optional["RentalProviderApplication"]] = relationship(
        "RentalProviderApplication", back_populates="documents"
    )
    provider: Mapped[Optional["RentalProvider"]] = relationship(
        "RentalProvider", back_populates="documents"
    )


class RentalProviderActivationToken(Base, UUIDMixin):
    __tablename__ = "rental_provider_activation_tokens"

    application_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_provider_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_providers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RentalProviderStatusHistory(Base, UUIDMixin):
    __tablename__ = "rental_provider_status_history"

    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_provider_applications.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    provider_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_providers.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    application: Mapped[Optional["RentalProviderApplication"]] = relationship(
        "RentalProviderApplication", back_populates="status_history"
    )


# ─── 2. Provider-Owned Car Inventory, Images, Pricing & Calendar ──────────────


class RentalVehicle(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "rental_vehicles"
    __table_args__ = (
        Index(
            "ix_rental_vehicles_discovery",
            "city_id",
            "status",
            "moderation_status",
            "is_available_toggle",
            "vehicle_category",
        ),
        Index("ix_rental_vehicles_provider_status", "provider_id", "status"),
    )

    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(String(180), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    variant: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    model_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    vehicle_category: Mapped[str] = mapped_column(String(40), default="hatchback", nullable=False, index=True)
    color: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Full registration kept for provider/admin audit only; registration_masked exposed publicly
    registration_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    registration_masked: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    seating_capacity: Mapped[int] = mapped_column(Integer, default=5, nullable=False, index=True)
    luggage_capacity: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    transmission: Mapped[str] = mapped_column(String(30), default="manual", nullable=False, index=True)
    fuel_type: Mapped[str] = mapped_column(String(30), default="petrol", nullable=False, index=True)
    has_ac: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    mileage_info: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Rental Modes & Independent Driver Availability Option
    supports_self_drive: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    supports_with_driver: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    driver_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    driver_charge_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    driver_charge_type: Mapped[str] = mapped_column(String(30), default="per_day", nullable=False)
    driver_availability_hours: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    driver_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Pickup & Terms
    pickup_location_address: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pickup_longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pickup_drop_instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_policy: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rental_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Lifecycle & Moderation
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False, index=True)
    moderation_status: Mapped[str] = mapped_column(String(30), default="approved", nullable=False, index=True)
    moderation_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_available_toggle: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    provider: Mapped["RentalProvider"] = relationship("RentalProvider", back_populates="vehicles")
    images: Mapped[List["RentalVehicleImage"]] = relationship(
        "RentalVehicleImage",
        back_populates="vehicle",
        cascade="all, delete-orphan",
        order_by="RentalVehicleImage.sort_order.asc()",
    )
    pricing: Mapped[Optional["RentalVehiclePricing"]] = relationship(
        "RentalVehiclePricing", back_populates="vehicle", uselist=False, cascade="all, delete-orphan"
    )
    availability_blocks: Mapped[List["RentalAvailabilityBlock"]] = relationship(
        "RentalAvailabilityBlock", back_populates="vehicle", cascade="all, delete-orphan"
    )


class RentalVehicleImage(Base, UUIDMixin):
    __tablename__ = "rental_vehicle_images"
    __table_args__ = (Index("ix_rental_vehicle_images_vehicle_sort", "vehicle_id", "sort_order"),)

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    image_category: Mapped[str] = mapped_column(String(30), default="exterior", nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(30), default="local", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    thumb_storage_key: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_cover: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hidden_by_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    moderation_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    vehicle: Mapped["RentalVehicle"] = relationship("RentalVehicle", back_populates="images")


class RentalVehiclePricing(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_vehicle_pricing"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rental_vehicles.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )

    hourly_rate_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    daily_rate_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    weekly_rate_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    weekend_rate_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    weekend_days: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)  # e.g. [5, 6] Sat/Sun (0=Mon)
    seasonal_rules: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    peak_date_rules: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)

    included_km_per_day: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    included_km_per_hour: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    extra_km_charge_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    security_deposit_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    tax_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0, nullable=False)
    extra_charges: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    pricing_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    vehicle: Mapped["RentalVehicle"] = relationship("RentalVehicle", back_populates="pricing")


class RentalAvailabilityBlock(Base, UUIDMixin):
    __tablename__ = "rental_availability_blocks"
    __table_args__ = (
        Index("ix_rental_avail_blocks_window", "vehicle_id", "start_at", "end_at"),
    )

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    block_type: Mapped[str] = mapped_column(String(30), default="manual_block", nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    vehicle: Mapped["RentalVehicle"] = relationship("RentalVehicle", back_populates="availability_blocks")


# ─── 3. Bookings, Financial Records, Disputes & Marketplace Settings ──────────


class RentalBooking(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_bookings"
    __table_args__ = (
        UniqueConstraint("customer_user_id", "idempotency_key", name="uq_rental_booking_idempotency"),
        Index("ix_rental_bookings_vehicle_window", "vehicle_id", "status", "start_at", "end_at"),
        Index("ix_rental_bookings_provider_status", "provider_id", "status", "created_at"),
        Index("ix_rental_bookings_customer_created", "customer_user_id", "created_at"),
    )

    booking_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    customer_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rental_mode: Mapped[str] = mapped_column(String(30), default="self_drive", nullable=False)
    with_driver: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pricing_unit_applied: Mapped[str] = mapped_column(String(20), default="daily", nullable=False)

    pickup_type: Mapped[str] = mapped_column(String(30), default="provider_hub", nullable=False)
    pickup_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dropoff_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    special_requests: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(40), default=RentalBookingStatus.booking_requested.value, nullable=False, index=True
    )
    payment_method: Mapped[str] = mapped_column(
        String(40), default=RentalPaymentMethod.pay_at_pickup_cash.value, nullable=False
    )
    payment_status: Mapped[str] = mapped_column(
        String(30), default=RentalPaymentStatus.pending.value, nullable=False, index=True
    )

    # All monetary components frozen at booking creation in paise
    base_rental_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    weekend_peak_adjustment_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    driver_charge_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    extra_charges_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    tax_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    platform_fee_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    discount_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    security_deposit_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_rental_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_payable_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    platform_commission_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    provider_net_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    # Immutable snapshots protecting historical bookings from subsequent edits
    pricing_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    policy_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancelled_by: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    pickup_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_driver_disabled_conflict: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    status_history: Mapped[List["RentalBookingStatusHistory"]] = relationship(
        "RentalBookingStatusHistory",
        back_populates="booking",
        cascade="all, delete-orphan",
        order_by="RentalBookingStatusHistory.created_at.asc()",
    )
    payment_records: Mapped[List["RentalPaymentRecord"]] = relationship(
        "RentalPaymentRecord",
        back_populates="booking",
        cascade="all, delete-orphan",
        order_by="RentalPaymentRecord.created_at.asc()",
    )


class RentalBookingStatusHistory(Base, UUIDMixin):
    __tablename__ = "rental_booking_status_history"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    booking: Mapped["RentalBooking"] = relationship("RentalBooking", back_populates="status_history")


class RentalPaymentRecord(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_payments"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    record_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    external_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    verified_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    booking: Mapped["RentalBooking"] = relationship("RentalBooking", back_populates="payment_records")


class RentalDispute(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_disputes"

    dispute_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rental_providers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    raised_by_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    raised_by_role: Mapped[str] = mapped_column(String(30), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False, index=True)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class RentalMarketplaceSettings(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "rental_marketplace_settings"

    is_marketplace_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_commission_percent: Mapped[float] = mapped_column(Numeric(5, 2), default=10.0, nullable=False)
    require_vehicle_moderation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_images_per_vehicle: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    max_image_size_mb: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    allowed_categories: Mapped[Optional[list]] = mapped_column(
        JSON,
        default=lambda: ["hatchback", "sedan", "compact_suv", "suv", "mpv", "luxury", "ev"],
        nullable=True,
    )
    default_cancellation_policy: Mapped[str] = mapped_column(
        Text,
        default=(
            "Free cancellation up to 24 hours before pickup. Cancellations within 24 hours "
            "may be subject to provider policy terms shown at booking."
        ),
        nullable=False,
    )
    activation_link_ttl_hours: Mapped[int] = mapped_column(Integer, default=72, nullable=False)
    min_rental_hours: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_rental_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
