"""
Financial models: CommissionConfiguration, FinancialLedger,
CashCollection, Settlement, Payment.

All monetary values in paise (1 INR = 100 paise).
Positive ledger entries = credit; negative = debit.
"""

import uuid
import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Enum as SAEnum, Float,
    ForeignKey, Integer, Numeric, String, Text, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base_model import UUIDMixin, TimestampMixin


class LedgerEntityType(str, enum.Enum):
    captain = "captain"
    passenger = "passenger"
    platform = "platform"


class LedgerTransactionType(str, enum.Enum):
    ride_earning = "ride_earning"
    commission = "commission"
    settlement = "settlement"
    adjustment = "adjustment"
    refund = "refund"
    penalty = "penalty"


class SettlementStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    paid = "paid"


class PaymentMethod(str, enum.Enum):
    cash = "cash"
    bank_transfer = "bank_transfer"
    adjustment = "adjustment"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    completed = "completed"
    failed = "failed"


class DispatchSubmissionStatus(str, enum.Enum):
    submitted = "submitted"
    approved = "approved"
    rejected = "rejected"


class CommissionConfiguration(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "commission_configurations"

    # null = platform-wide default
    city_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="CASCADE"),
        nullable=True, index=True,
    )
    commission_rate_percent: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    minimum_commission_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    def __repr__(self) -> str:
        return f"<CommissionConfig id={self.id} rate={self.commission_rate_percent}%>"


class FinancialLedger(Base, UUIDMixin):
    __tablename__ = "financial_ledger"

    entity_type: Mapped[str] = mapped_column(
        SAEnum(LedgerEntityType, name="ledger_entity_type_enum", create_type=True),
        nullable=False, index=True,
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False, index=True
    )
    transaction_type: Mapped[str] = mapped_column(
        SAEnum(LedgerTransactionType, name="ledger_transaction_type_enum", create_type=True),
        nullable=False, index=True,
    )
    ride_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    # Positive = credit, negative = debit
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reference_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<FinancialLedger {self.entity_type}:{self.entity_id} amount={self.amount_paise}p>"


class CashCollection(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "cash_collections"

    ride_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="RESTRICT"),
        unique=True, nullable=False, index=True,
    )
    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    passenger_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("passengers.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    total_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    commission_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    captain_earning_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<CashCollection ride_id={self.ride_id} total={self.total_fare_paise}p>"


class Settlement(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "settlements"

    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("captains.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_rides: Mapped[int] = mapped_column(Integer, nullable=False)
    total_fare_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_commission_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_adjustments_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    net_payable_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        SAEnum(SettlementStatus, name="settlement_status_enum", create_type=True),
        default=SettlementStatus.pending, nullable=False, index=True,
    )
    settled_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    settled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    payments: Mapped[List["Payment"]] = relationship(
        "Payment", back_populates="settlement"
    )

    def __repr__(self) -> str:
        return f"<Settlement id={self.id} captain_id={self.captain_id} status={self.status}>"


class Payment(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "payments"

    settlement_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("settlements.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    ride_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("rides.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_method: Mapped[str] = mapped_column(
        SAEnum(PaymentMethod, name="payment_method_enum", create_type=True),
        nullable=False,
    )
    reference_number: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        SAEnum(PaymentStatus, name="payment_status_enum", create_type=True),
        default=PaymentStatus.pending, nullable=False, index=True,
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # Relationships
    settlement: Mapped[Optional["Settlement"]] = relationship("Settlement", back_populates="payments")

    def __repr__(self) -> str:
        return f"<Payment id={self.id} amount={self.amount_paise}p status={self.status}>"


class WeeklyCommissionDispatch(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "weekly_commission_dispatches"

    captain_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("captains.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    settlement_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("settlements.id", ondelete="SET NULL"),
        nullable=True,
    )
    week_key: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    week_label: Mapped[str] = mapped_column(String(80), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_confirmed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    utr_reference: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(32), default="upi_qr", nullable=False)
    proof_image_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    captain_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        SAEnum(
            DispatchSubmissionStatus,
            name="dispatch_submission_status_enum",
            create_type=True,
        ),
        default=DispatchSubmissionStatus.submitted,
        nullable=False,
        index=True,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reviewed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<WeeklyCommissionDispatch id={self.id} captain_id={self.captain_id} "
            f"week={self.week_key} amount={self.amount_paise}p status={self.status}>"
        )
