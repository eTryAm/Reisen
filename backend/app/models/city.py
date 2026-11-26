"""
City, ServiceZone, CitySettings, and ComplianceRecord models.

Cities are the top-level operational units. A city must be explicitly
authorized (is_operationally_authorized=True) before rides can happen,
and newly created cities default to is_active=False.
ServiceZones use PostGIS POLYGON geometry for geofencing.
"""

import uuid
import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean, DateTime, Enum as SAEnum, Float, ForeignKey,
    Integer, JSON, String, Text, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin, SoftDeleteMixin


class ZoneType(str, enum.Enum):
    standard = "standard"
    airport = "airport"
    restricted = "restricted"


class ComplianceRecordType(str, enum.Enum):
    aggregator_license = "aggregator_license"
    motorcycle_permit = "motorcycle_permit"
    vehicle_eligibility = "vehicle_eligibility"
    insurance_requirement = "insurance_requirement"
    captain_eligibility = "captain_eligibility"
    safety_requirement = "safety_requirement"
    operational_restriction = "operational_restriction"
    other = "other"


class City(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "cities"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    state: Mapped[str] = mapped_column(String(255), nullable=False)
    country: Mapped[str] = mapped_column(String(100), default="India", nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    timezone: Mapped[str] = mapped_column(String(50), default="Asia/Kolkata", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # Safety gate: city won't go live until admin explicitly authorizes
    is_operationally_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    authorized_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    authorized_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    operating_hours_start: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # "06:00"
    operating_hours_end: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)    # "23:00"

    # Relationships
    zones: Mapped[List["ServiceZone"]] = relationship(
        "ServiceZone", back_populates="city", cascade="all, delete-orphan"
    )
    settings: Mapped[Optional["CitySettings"]] = relationship(
        "CitySettings", back_populates="city", uselist=False, cascade="all, delete-orphan"
    )
    compliance_records: Mapped[List["ComplianceRecord"]] = relationship(
        "ComplianceRecord", back_populates="city", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<City id={self.id} name={self.name} slug={self.slug}>"


class ServiceZone(Base, UUIDMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "service_zones"
    __table_args__ = (
        UniqueConstraint("city_id", "slug", name="uq_zone_city_slug"),
    )

    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # PostGIS POLYGON for geofencing
    boundary: Mapped[Optional[object]] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    allows_pickup: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allows_dropoff: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    zone_type: Mapped[str] = mapped_column(
        SAEnum(ZoneType, name="zone_type_enum", create_type=True),
        default=ZoneType.standard, nullable=False,
    )
    operating_hours_start: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    operating_hours_end: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # Relationships
    city: Mapped["City"] = relationship("City", back_populates="zones")

    def __repr__(self) -> str:
        return f"<ServiceZone id={self.id} name={self.name} city_id={self.city_id}>"


class CitySettings(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "city_settings"

    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    default_language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    supported_languages: Mapped[list] = mapped_column(
        JSON, default=lambda: ["en", "hi"], nullable=False
    )
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    max_ride_distance_km: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    min_ride_distance_km: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    captain_search_radius_km: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    request_expiry_seconds: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_assignment_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    allow_inter_zone_rides: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relationships
    city: Mapped["City"] = relationship("City", back_populates="settings")

    def __repr__(self) -> str:
        return f"<CitySettings city_id={self.city_id}>"


class ComplianceRecord(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "compliance_records"

    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    record_type: Mapped[str] = mapped_column(
        SAEnum(ComplianceRecordType, name="compliance_record_type_enum", create_type=True),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_compliant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    document_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    document_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_from: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Relationships
    city: Mapped["City"] = relationship("City", back_populates="compliance_records")

    def __repr__(self) -> str:
        return f"<ComplianceRecord id={self.id} city_id={self.city_id} type={self.record_type}>"
