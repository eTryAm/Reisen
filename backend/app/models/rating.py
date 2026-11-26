"""
Rating and Review models.
"""

import uuid
import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean, DateTime, Enum as SAEnum, ForeignKey,
    SmallInteger, Text, UniqueConstraint, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin


class RatedEntityType(str, enum.Enum):
    captain = "captain"
    passenger = "passenger"


class Rating(Base, UUIDMixin):
    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint(
            "ride_id", "rater_id", "rated_entity_type",
            name="uq_rating_ride_rater_entity",
        ),
    )

    ride_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    rater_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    rated_entity_type: Mapped[str] = mapped_column(
        SAEnum(RatedEntityType, name="rated_entity_type_enum", create_type=True),
        nullable=False,
    )
    rated_entity_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    review: Mapped[Optional["Review"]] = relationship(
        "Review", back_populates="rating", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Rating ride_id={self.ride_id} score={self.score}>"


class Review(Base, UUIDMixin):
    __tablename__ = "reviews"

    rating_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("ratings.id", ondelete="CASCADE"),
        unique=True, nullable=False, index=True,
    )
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    rating: Mapped["Rating"] = relationship("Rating", back_populates="review")

    def __repr__(self) -> str:
        return f"<Review id={self.id} rating_id={self.rating_id}>"
