"""Notification endpoints: list, unread count, read, read-all, and admin broadcast."""

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import get_current_user, require_admin
from app.models.captain import Captain
from app.models.notification import Notification, NotificationStatus
from app.models.user import User, UserType
from app.api.v1.endpoints.push_notifications import router as push_router
from app.services.notification_service import create_and_push_notification
from app.websockets.manager import ws_manager

router = APIRouter()
router.include_router(push_router, prefix="/push")


class BroadcastNotificationRequest(BaseModel):
    target: Literal["all_passengers", "all_captains", "all_users"]
    city_id: Optional[UUID] = None
    subject: str = Field(..., min_length=1, max_length=255)
    body: str = Field(..., min_length=1)


@router.get("")
async def list_notifications(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get notifications for the authenticated user."""
    result = await db.execute(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(n.id),
            "channel": n.channel.value if hasattr(n.channel, "value") else str(n.channel),
            "subject": n.subject,
            "body": n.body,
            "status": n.status.value if hasattr(n.status, "value") else str(n.status),
            "read_at": n.read_at.isoformat() if n.read_at else None,
            "metadata": n.metadata_,
            "created_at": n.created_at.isoformat(),
        }
        for n in items
    ]


@router.get("/unread-count")
async def get_unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return unread notification count for the authenticated user."""
    count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.user_id == current_user.id,
                Notification.status != NotificationStatus.read,
            )
        )
    ).scalar() or 0
    return {"unread_count": int(count)}


@router.put("/read-all")
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark all unread notifications for the authenticated user as read."""
    now_utc = datetime.now(timezone.utc)
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.status != NotificationStatus.read,
        )
        .values(status=NotificationStatus.read, read_at=now_utc)
    )
    await db.flush()
    return {"message": "All notifications marked as read"}


@router.post("/broadcast", status_code=status.HTTP_201_CREATED)
async def broadcast_notification(
    payload: BroadcastNotificationRequest,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Broadcast an in-app notification + WebSocket event to passengers, captains, or all users."""
    user_ids: list[UUID] = []

    if payload.target == "all_captains":
        stmt = (
            select(User.id)
            .join(Captain, Captain.user_id == User.id)
            .where(User.deleted_at.is_(None), User.is_active.is_(True))
        )
        if payload.city_id is not None:
            stmt = stmt.where(Captain.city_id == payload.city_id)
        user_ids = list((await db.execute(stmt)).scalars().all())
    elif payload.target == "all_passengers":
        stmt = select(User.id).where(
            User.user_type == UserType.passenger,
            User.deleted_at.is_(None),
            User.is_active.is_(True),
        )
        user_ids = list((await db.execute(stmt)).scalars().all())
    else:  # all_users
        stmt = select(User.id).where(
            User.deleted_at.is_(None),
            User.is_active.is_(True),
        )
        user_ids = list((await db.execute(stmt)).scalars().all())

    pending_ws: list[tuple[UUID, dict]] = []
    for uid in user_ids:
        notif = await create_and_push_notification(
            db,
            user_id=uid,
            subject=payload.subject,
            body=payload.body,
            metadata={"broadcast_target": payload.target},
            commit=False,
            push_ws=False,
        )
        pending_ws.append(
            (
                uid,
                {
                    "type": "notification",
                    "id": str(notif.id),
                    "subject": payload.subject,
                    "body": payload.body,
                    "channel": notif.channel.value,
                    "created_at": notif.created_at.isoformat(),
                },
            )
        )
    await db.commit()
    for uid, frame in pending_ws:
        await ws_manager.send_to_user(uid, frame)

    return {
        "message": "Broadcast sent",
        "target": payload.target,
        "recipients_count": len(user_ids),
    }


@router.put("/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark a single notification as read."""
    notification = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if not notification:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    notification.status = NotificationStatus.read
    notification.read_at = datetime.now(timezone.utc)
    await db.flush()
    return {
        "id": str(notification.id),
        "status": notification.status.value if hasattr(notification.status, "value") else str(notification.status),
    }
