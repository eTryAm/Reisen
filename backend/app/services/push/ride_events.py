"""
Ride lifecycle push-event helpers built on top of the Stage 2A outbox.

Design guarantees:
- Reuses `enqueue_push_deliveries()` and `cancel_pending_entity_deliveries()` directly.
- Runs inside SQL savepoints (`db.begin_nested()`) BEFORE the caller's `db.commit()`:
  - If the outer ride transaction rolls back, zero outbox rows persist.
  - If an unexpected push-outbox error occurs, only the savepoint rolls back and the
    ride transaction itself is never aborted.
- Callers invoke `notify_push_worker()` ONLY after `await db.commit()` succeeds.
- Fast-paths to zero DB queries when both `FCM_ENABLED` and `WEB_PUSH_ENABLED` are false.
- Minimal non-sensitive payloads only (no phone numbers, OTPs, names, or street addresses).
- Uses distinct `entity_type` values (`ride_offer` for Captain offers vs `ride` for
  Customer lifecycle updates) so offer expiry/cancellation never cancels Customer updates.
- Deterministic idempotency keys prevent duplicates when ride events are retried.
"""

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.core.config import Settings, get_settings
from app.models.captain import Captain, CaptainStatus
from app.models.passenger import Passenger
from app.models.push_notification import PushAppScope
from app.models.user import User
from app.services.push.service import (
    cancel_pending_entity_deliveries,
    enqueue_push_deliveries,
)

logger = structlog.get_logger()

RIDE_OFFER_ENTITY_TYPE = "ride_offer"
RIDE_STATUS_ENTITY_TYPE = "ride"

_CUSTOMER_STATUS_SPECS: dict[str, dict[str, object]] = {
    "CAPTAIN_ASSIGNED": {
        "event_type": "ride_accepted",
        "title": "Captain Assigned",
        "body": "A captain accepted your ride and is preparing to depart.",
        "route": "/ride",
        "priority": "high",
        "ttl_seconds": 600,
    },
    "CAPTAIN_ARRIVING": {
        "event_type": "captain_arriving",
        "title": "Captain Arriving",
        "body": "Your captain is on the way to your pickup point.",
        "route": "/ride",
        "priority": "high",
        "ttl_seconds": 600,
    },
    "CAPTAIN_ARRIVED": {
        "event_type": "captain_arrived",
        "title": "Captain Arrived",
        "body": "Your captain has arrived at the pickup point.",
        "route": "/ride",
        "priority": "high",
        "ttl_seconds": 600,
    },
    "IN_PROGRESS": {
        "event_type": "ride_started",
        "title": "Ride Started",
        "body": "Your Reisen ride is now in progress.",
        "route": "/ride",
        "priority": "normal",
        "ttl_seconds": 900,
    },
    "COMPLETED": {
        "event_type": "ride_completed",
        "title": "Ride Completed",
        "body": "Your Reisen ride is complete. Thanks for riding with us.",
        "route": "/ride/history",
        "priority": "normal",
        "ttl_seconds": 900,
    },
    "CANCELLED_BY_CAPTAIN": {
        "event_type": "ride_cancelled",
        "title": "Ride Cancelled",
        "body": "Your captain cancelled the ride. You can request another ride.",
        "route": "/ride",
        "priority": "high",
        "ttl_seconds": 600,
    },
    "CANCELLED_BY_PASSENGER": {
        "event_type": "ride_cancelled",
        "title": "Ride Cancelled",
        "body": "Your ride request has been cancelled.",
        "route": "/ride",
        "priority": "normal",
        "ttl_seconds": 600,
    },
    "CANCELLED_BY_ADMIN": {
        "event_type": "ride_cancelled",
        "title": "Ride Cancelled",
        "body": "Your ride was cancelled by Reisen support.",
        "route": "/ride",
        "priority": "high",
        "ttl_seconds": 600,
    },
}


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_any_push_enabled(cfg: Settings) -> bool:
    return bool(cfg.FCM_ENABLED or cfg.WEB_PUSH_ENABLED)


async def _filter_active_user_ids(db: AsyncSession, user_ids: Iterable[UUID]) -> list[UUID]:
    unique_ids = list(dict.fromkeys(user_ids))
    if not unique_ids:
        return []
    rows = (
        await db.execute(
            select(User.id).where(
                User.id.in_(unique_ids),
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    return list(rows)


async def _filter_eligible_available_captain_user_ids(
    db: AsyncSession, user_ids: Iterable[UUID]
) -> list[UUID]:
    """Keep only active, non-deleted, approved, online, and available Captains."""
    unique_ids = list(dict.fromkeys(user_ids))
    if not unique_ids:
        return []
    rows = (
        await db.execute(
            select(Captain.user_id)
            .join(User, User.id == Captain.user_id)
            .where(
                Captain.user_id.in_(unique_ids),
                Captain.status == CaptainStatus.approved,
                Captain.is_online.is_(True),
                Captain.is_available.is_(True),
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    return list(dict.fromkeys(rows))


def _is_postgres(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


async def enqueue_captain_ride_offer_push(
    db: AsyncSession,
    *,
    request_id: UUID,
    captain_user_ids: Iterable[UUID],
    expires_at: datetime,
    vehicle_category_name: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> int:
    """
    Enqueue a minimal high-priority ride-offer push for eligible active online captains.
    Must be called inside the ride-creation transaction BEFORE `db.commit()`.
    """
    cfg = settings or get_settings()
    if not _is_any_push_enabled(cfg):
        return 0

    exp_utc = _as_utc(expires_at)
    if exp_utc <= datetime.now(timezone.utc):
        return 0

    category_label = (vehicle_category_name or "ride").strip()[:32]
    payload: dict[str, object] = {
        "title": "New Ride Request",
        "body": f"New {category_label} ride request available nearby.",
        "route": "/captain",
        "request_id": str(request_id),
        "expires_at": exp_utc.isoformat(),
    }

    async def _run() -> int:
        eligible_captains = await _filter_eligible_available_captain_user_ids(
            db, captain_user_ids
        )
        if not eligible_captains:
            return 0
        return await enqueue_push_deliveries(
            db,
            user_ids=eligible_captains,
            app_scope=PushAppScope.captain.value,
            event_type="new_ride_offer",
            idempotency_key=f"ride_offer:{request_id}",
            collapse_tag=f"ride-offer:{request_id}",
            payload=payload,
            expires_at=exp_utc,
            priority="high",
            entity_type=RIDE_OFFER_ENTITY_TYPE,
            entity_id=request_id,
            max_attempts=3,
            settings=cfg,
            respect_flags=True,
        )

    try:
        if _is_postgres(db):
            async with db.begin_nested():
                return await _run()
        return await _run()
    except Exception as exc:
        logger.warning(
            "Failed to enqueue captain ride-offer push (savepoint rolled back)",
            request_id=str(request_id),
            error_type=type(exc).__name__,
        )
        return 0


async def cancel_pending_ride_offer_pushes(
    db: AsyncSession,
    *,
    request_id: UUID,
) -> int:
    """
    Cancel unsent `pending`/`retrying` Captain offer pushes for `request_id`
    (on acceptance by another captain, cancellation, or offer expiry).
    """
    try:
        if _is_postgres(db):
            async with db.begin_nested():
                return await cancel_pending_entity_deliveries(
                    db,
                    entity_type=RIDE_OFFER_ENTITY_TYPE,
                    entity_id=request_id,
                )
        return await cancel_pending_entity_deliveries(
            db,
            entity_type=RIDE_OFFER_ENTITY_TYPE,
            entity_id=request_id,
        )
    except Exception as exc:
        logger.warning(
            "Failed to cancel pending ride-offer pushes (savepoint rolled back)",
            request_id=str(request_id),
            error_type=type(exc).__name__,
        )
        return 0


async def enqueue_customer_ride_status_push(
    db: AsyncSession,
    *,
    request_id: UUID,
    status_str: str,
    passenger_user_id: Optional[UUID] = None,
    passenger_id: Optional[UUID] = None,
    ride_id: Optional[UUID] = None,
    settings: Optional[Settings] = None,
) -> int:
    """
    Enqueue a minimal Customer ride lifecycle push inside the caller's DB transaction.
    Must be called BEFORE `db.commit()`.
    """
    cfg = settings or get_settings()
    if not _is_any_push_enabled(cfg):
        return 0

    spec = _CUSTOMER_STATUS_SPECS.get(status_str)
    if spec is None:
        return 0

    now_utc = datetime.now(timezone.utc)
    expires_at = now_utc + timedelta(seconds=int(spec["ttl_seconds"]))
    payload: dict[str, object] = {
        "title": str(spec["title"]),
        "body": str(spec["body"]),
        "route": str(spec["route"]),
        "request_id": str(request_id),
        "status": status_str,
    }
    if ride_id is not None:
        payload["ride_id"] = str(ride_id)

    async def _run() -> int:
        target_uid = passenger_user_id
        if target_uid is None and passenger_id is not None:
            target_uid = (
                await db.execute(
                    select(Passenger.user_id).where(Passenger.id == passenger_id)
                )
            ).scalar_one_or_none()
        if target_uid is None:
            return 0
        active_users = await _filter_active_user_ids(db, [target_uid])
        if not active_users:
            return 0
        return await enqueue_push_deliveries(
            db,
            user_ids=active_users,
            app_scope=PushAppScope.customer.value,
            event_type=str(spec["event_type"]),
            idempotency_key=f"ride_status:{request_id}:{status_str}",
            collapse_tag=f"ride:{request_id}",
            payload=payload,
            expires_at=expires_at,
            priority=str(spec["priority"]),
            entity_type=RIDE_STATUS_ENTITY_TYPE,
            entity_id=ride_id or request_id,
            max_attempts=3,
            settings=cfg,
            respect_flags=True,
        )

    try:
        if _is_postgres(db):
            async with db.begin_nested():
                return await _run()
        return await _run()
    except Exception as exc:
        logger.warning(
            "Failed to enqueue customer ride-status push (savepoint rolled back)",
            request_id=str(request_id),
            status=status_str,
            error_type=type(exc).__name__,
        )
        return 0
