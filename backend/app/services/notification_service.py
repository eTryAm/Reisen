"""
Notification persistence and real-time WebSocket push helper.
"""

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.websockets.manager import ws_manager


async def create_and_push_notification(
    db: AsyncSession,
    *,
    user_id: UUID,
    subject: str,
    body: str,
    channel: NotificationChannel = NotificationChannel.in_app,
    metadata: Optional[dict[str, Any]] = None,
    commit: bool = True,
    push_ws: bool = True,
) -> Notification:
    """Persist a Notification row, commit if requested, and optionally push a WebSocket `notification` event."""
    now_utc = datetime.now(timezone.utc)
    notif = Notification(
        user_id=user_id,
        channel=channel,
        subject=subject,
        body=body,
        status=NotificationStatus.sent,
        sent_at=now_utc,
        metadata_=metadata,
    )
    db.add(notif)
    await db.flush()
    await db.refresh(notif)
    if commit:
        await db.commit()

    if push_ws:
        await ws_manager.send_to_user(
            user_id,
            {
                "type": "notification",
                "id": str(notif.id),
                "subject": subject,
                "body": body,
                "channel": channel.value,
                "created_at": notif.created_at.isoformat(),
            },
        )
    return notif
