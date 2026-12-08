"""
FareConfiguration and FareBreakdown models.

All monetary values stored in paise (1 INR = 100 paise).
FareBreakdown stores a JSON snapshot of the config at calculation time
to handle future config changes without affecting historical records.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey,
    Integer, JSON, String, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin


class FareConfiguration(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "fare_configurations"

    # null = default for all cities; set to override for a specific city
    city_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    # null = city-level; set to override for a specific zone
    zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("service_zones.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    # Vehicle category scope (Bike, E-Rickshaw, Auto, etc.)
    vehicle_category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("vehicle_categories.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # All monetary fields in paise
    base_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    per_km_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    per_minute_fare_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    booking_fee_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    minimum_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    min_distance_km: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    waiting_charge_per_min_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    cancellation_charge_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    free_waiting_minutes: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    rounding_unit_paise: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    config_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    extra_rules: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Relationships
    breakdowns: Mapped[list["FareBreakdown"]] = relationship(
        "FareBreakdown", back_populates="fare_config"
    )

    def __repr__(self) -> str:
        return f"<FareConfiguration id={self.id} name={self.name} active={self.is_active}>"


class FareBreakdown(Base, UUIDMixin):
    __tablename__ = "fare_breakdowns"

    ride_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    fare_config_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("fare_configurations.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    vehicle_category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("vehicle_categories.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    # Breakdown components (all in paise)
    base_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    distance_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    per_minute_fare_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    booking_fee_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    waiting_fare_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    promo_discount_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    final_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    surge_multiplier: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    # Ride metrics
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    waiting_minutes: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    # Versioning & audit
    calculation_version: Mapped[str] = mapped_column(String(20), default="v1", nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Full copy of fare config at time of calculation — immutable audit trail
    snapshot_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Relationships
    ride: Mapped["Ride"] = relationship("Ride", back_populates="fare_breakdown")
    fare_config: Mapped[Optional["FareConfiguration"]] = relationship(
        "FareConfiguration", back_populates="breakdowns"
    )

    def __repr__(self) -> str:
        return f"<FareBreakdown ride_id={self.ride_id} final={self.final_fare_paise}p>"
