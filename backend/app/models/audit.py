"""
AuditLog and AdminActivityLog models for security and compliance auditing.
"""

import uuid
import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    DateTime, Enum as SAEnum, ForeignKey, JSON, String, Text, func
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base_model import UUIDMixin


class AdminActionType(str, enum.Enum):
    captain_approve = "captain_approve"
    captain_reject = "captain_reject"
    captain_suspend = "captain_suspend"
    city_create = "city_create"
    city_update = "city_update"
    city_authorize = "city_authorize"
    compliance_update = "compliance_update"
    city_admin_assign = "city_admin_assign"
    zone_manage = "zone_manage"
    fare_update = "fare_update"
    commission_update = "commission_update"
    settlement_manage = "settlement_manage"
    user_block = "user_block"
    role_assign = "role_assign"
    ticket_update = "ticket_update"
    other = "other"


class AuditLog(Base, UUIDMixin):
    __tablename__ = "audit_logs"

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    old_value: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    new_value: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<AuditLog action={self.action} resource={self.resource_type}>"


class AdminActivityLog(Base, UUIDMixin):
    __tablename__ = "admin_activity_logs"

    admin_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    action_type: Mapped[str] = mapped_column(
        SAEnum(AdminActionType, name="admin_action_type_enum", create_type=True),
        nullable=False, index=True,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    affected_entity_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    affected_entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    city_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cities.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<AdminActivityLog admin={self.admin_user_id} action={self.action_type}>"
