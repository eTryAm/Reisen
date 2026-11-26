"""
Promotion and PromotionUsage models.
"""

import uuid
import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum as SAEnum, Float,
    ForeignKey, Integer, String, Text, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin


class DiscountType(str, enum.Enum):
    fixed = "fixed"
    percentage = "percentage"


class Promotion(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "promotions"

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    discount_type: Mapped[str] = mapped_column(
        SAEnum(DiscountType, name="discount_type_enum", create_type=True),
        nullable=False,
    )
    discount_value_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    discount_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    minimum_fare_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    maximum_discount_paise: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usage_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    usage_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    city_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    usages: Mapped[List["PromotionUsage"]] = relationship(
        "PromotionUsage", back_populates="promotion", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Promotion code={self.code} active={self.is_active}>"


class PromotionUsage(Base, UUIDMixin):
    __tablename__ = "promotion_usages"

    promotion_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("promotions.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    ride_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    discount_applied_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    promotion: Mapped["Promotion"] = relationship("Promotion", back_populates="usages")

    def __repr__(self) -> str:
        return f"<PromotionUsage promotion_id={self.promotion_id} passenger_id={self.passenger_id}>"
