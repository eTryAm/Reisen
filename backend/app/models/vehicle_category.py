"""
Dynamic Vehicle Category and Area-Specific Availability models.

Allows adding, activating, deactivating, and setting Coming Soon mode for
vehicle tiers (Bike, E-Rickshaw, Auto, etc.) without schema rewrites.
"""

import uuid
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base_model import TimestampMixin, UUIDMixin


DEFAULT_VEHICLE_CATEGORIES: tuple[dict, ...] = (
    {
        "slug": "bike",
        "name": "Bike",
        "display_name": "Bike",
        "tagline": "Fastest solo ride through traffic",
        "description": "Quick and affordable two-wheeler rides for solo urban travel.",
        "icon_key": "bike",
        "capacity": 1,
        "is_active": True,
        "is_coming_soon": False,
        "is_booking_enabled": True,
        "sort_order": 1,
        "required_documents": [
            "aadhaar_front",
            "aadhaar_back",
            "driving_license_or_declaration",
        ],
        "captain_eligibility_requirements": {
            "accepted_vehicle_types": ["motorcycle", "scooter", "bike"],
            "requires_driving_license": False,
            "allows_no_license_declaration": True,
            "min_model_year": 2010,
            "notes": "Two-wheeler captains need Aadhaar Front & Back plus Driving Licence or approved No-Licence Sanction & Statement.",
        },
        "metadata_": {
            "eta_speed_multiplier": 1.0,
            "default_eta_minutes": 3,
            "fare_defaults": {
                "name": "Standard Bike Fare",
                "base_fare_paise": 1500,
                "per_km_fare_paise": 700,
                "minimum_fare_paise": 2000,
                "per_minute_fare_paise": 0,
                "booking_fee_paise": 0,
                "min_distance_km": 0.0,
                "waiting_charge_per_min_paise": 100,
                "cancellation_charge_paise": 1500,
                "free_waiting_minutes": 3,
                "rounding_unit_paise": 1,
                "surge_multiplier": 1.0,
            },
        },
    },
    {
        "slug": "e_rickshaw",
        "name": "E-Rickshaw",
        "display_name": "E-Rickshaw",
        "tagline": "Eco-friendly local & shared-space travel",
        "description": "Zero-emission electric 3-wheeler rides ideal for short neighborhood, campus, and market commutes.",
        "icon_key": "e_rickshaw",
        "capacity": 4,
        "is_active": True,
        "is_coming_soon": False,
        "is_booking_enabled": True,
        "sort_order": 2,
        "required_documents": [
            "aadhaar_front",
            "aadhaar_back",
            "driving_license_or_declaration",
        ],
        "captain_eligibility_requirements": {
            "accepted_vehicle_types": ["e_rickshaw", "e-rickshaw", "erickshaw"],
            "requires_driving_license": False,
            "allows_no_license_declaration": True,
            "min_model_year": 2015,
            "notes": "E-Rickshaw captains require Aadhaar KYC, verified vehicle registration/ID, and completed indemnity declaration.",
        },
        "metadata_": {
            "eta_speed_multiplier": 1.25,
            "default_eta_minutes": 5,
            "fare_defaults": {
                "name": "Standard E-Rickshaw Fare",
                "base_fare_paise": 2000,
                "per_km_fare_paise": 900,
                "minimum_fare_paise": 3000,
                "per_minute_fare_paise": 50,
                "booking_fee_paise": 0,
                "min_distance_km": 0.5,
                "waiting_charge_per_min_paise": 150,
                "cancellation_charge_paise": 2000,
                "free_waiting_minutes": 3,
                "rounding_unit_paise": 100,
                "surge_multiplier": 1.0,
            },
        },
    },
    {
        "slug": "auto",
        "name": "Auto",
        "display_name": "Auto",
        "tagline": "Comfortable three-wheeler city rides",
        "description": "Reliable covered three-wheeler auto-rickshaws — launching soon across Reisen cities.",
        "icon_key": "auto",
        "capacity": 3,
        "is_active": False,
        "is_coming_soon": True,
        "is_booking_enabled": False,
        "sort_order": 3,
        "required_documents": [
            "aadhaar_front",
            "aadhaar_back",
            "driving_license_front",
            "vehicle_rc",
            "vehicle_permit",
        ],
        "captain_eligibility_requirements": {
            "accepted_vehicle_types": ["auto", "auto_rickshaw", "auto-rickshaw"],
            "requires_driving_license": True,
            "allows_no_license_declaration": False,
            "min_model_year": 2012,
            "notes": "Auto rickshaw partners require commercial Driving Licence, RC, and valid passenger permit.",
        },
        "metadata_": {
            "eta_speed_multiplier": 1.15,
            "default_eta_minutes": 4,
            "fare_defaults": {
                "name": "Standard Auto Fare",
                "base_fare_paise": 3000,
                "per_km_fare_paise": 1200,
                "minimum_fare_paise": 4000,
                "per_minute_fare_paise": 100,
                "booking_fee_paise": 0,
                "min_distance_km": 1.0,
                "waiting_charge_per_min_paise": 200,
                "cancellation_charge_paise": 2500,
                "free_waiting_minutes": 3,
                "rounding_unit_paise": 100,
                "surge_multiplier": 1.0,
            },
        },
    },
)


def resolve_category_slug_from_vehicle_type(raw_vehicle_type: Optional[str]) -> str:
    """Normalize legacy or user-submitted vehicle_type strings into canonical category slugs."""
    if not raw_vehicle_type:
        return "bike"
    norm = raw_vehicle_type.strip().lower().replace("-", "_").replace(" ", "_")
    if norm in {"motorcycle", "scooter", "bike", "two_wheeler", "twowheeler", "moto"}:
        return "bike"
    if norm in {"e_rickshaw", "erickshaw", "electric_rickshaw", "toto"}:
        return "e_rickshaw"
    if norm in {"auto", "auto_rickshaw", "autorickshaw", "three_wheeler", "threewheeler"}:
        return "auto"
    return norm


def resolve_default_vehicle_type_for_slug(slug: str) -> str:
    """Map canonical category slug back to legacy Vehicle.vehicle_type values cleanly."""
    norm = (slug or "bike").strip().lower()
    if norm == "bike":
        return "motorcycle"
    return norm


class VehicleCategory(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "vehicle_categories"

    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    tagline: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    icon_key: Mapped[str] = mapped_column(String(50), default="bike", nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_coming_soon: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_booking_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    required_documents: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    captain_eligibility_requirements: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)

    @property
    def is_bookable_globally(self) -> bool:
        return bool(self.is_active and self.is_booking_enabled and not self.is_coming_soon)

    def __repr__(self) -> str:
        return f"<VehicleCategory slug={self.slug} active={self.is_active} coming_soon={self.is_coming_soon}>"


class VehicleCategoryAvailability(Base, UUIDMixin, TimestampMixin):
    """Per-city or per-zone override controlling whether an active category operates in an area."""

    __tablename__ = "vehicle_category_availability"
    __table_args__ = (
        UniqueConstraint(
            "vehicle_category_id",
            "city_id",
            "zone_id",
            name="uq_vehicle_category_city_zone_availability",
        ),
    )

    vehicle_category_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("vehicle_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    city_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("cities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("service_zones.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    def __repr__(self) -> str:
        return (
            f"<VehicleCategoryAvailability cat={self.vehicle_category_id} "
            f"city={self.city_id} zone={self.zone_id} available={self.is_available}>"
        )
