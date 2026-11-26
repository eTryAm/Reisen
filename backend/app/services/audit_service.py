"""
Audit & Admin Activity logging service.

Records all sensitive administrative mutations (city creation/updates/authorization,
compliance verification, zone changes, city admin assignment, fare/commission policy changes)
into AdminActivityLog and AuditLog.
"""

from typing import Any, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AdminActionType, AdminActivityLog, AuditLog


async def record_admin_action(
    db: AsyncSession,
    admin_user_id: UUID,
    action_type: AdminActionType,
    description: str,
    affected_entity_type: Optional[str] = None,
    affected_entity_id: Optional[UUID] = None,
    city_id: Optional[UUID] = None,
    metadata: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AdminActivityLog:
    """Create an AdminActivityLog row in the current DB session."""
    entry = AdminActivityLog(
        admin_user_id=admin_user_id,
        action_type=action_type,
        description=description,
        affected_entity_type=affected_entity_type,
        affected_entity_id=affected_entity_id,
        city_id=city_id,
        metadata_=metadata,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


async def record_audit_log(
    db: AsyncSession,
    user_id: Optional[UUID],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    old_value: Optional[dict[str, Any]] = None,
    new_value: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuditLog:
    """Create an AuditLog row capturing before/after resource snapshots."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        old_value=old_value,
        new_value=new_value,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(entry)
    return entry
