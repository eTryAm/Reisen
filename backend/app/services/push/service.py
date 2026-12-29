"""
Push subscription lifecycle management, idempotent transactional outbox helpers,
and durable async outbox worker.

Design notes:
- Never holds a DB transaction/connection open during outbound HTTP push requests.
- Never logs raw device tokens, endpoints, push encryption keys, or OAuth secrets.
- Uses `FOR UPDATE SKIP LOCKED` on PostgreSQL for safe multi-worker claiming.
- Uses a unique `lease_token` per claim so stale workers cannot overwrite newer leases.
- Increments `attempt_count` atomically at claim time so worker crashes before send
  remain strictly bounded by `max_attempts`.
- Delivery semantics are **at-least-once**: if FCM accepts a message and the worker
  crashes before persisting `provider_accepted`, lease recovery will re-send the
  message. `data.delivery_id` is always preserved for client-side deduplication.
- Marks gateway-accepted deliveries as `provider_accepted` (distinct from device display).
- Transient provider errors (`429`, `5xx`, timeouts, network errors) update
  observability counters atomically and NEVER auto-revoke valid subscriptions.
- Retention pruning (`prune_old_records`) is exposed for external scheduled
  maintenance jobs rather than running inside the hot dispatch loop.
"""

import asyncio
from datetime import datetime, timedelta, timezone
import random
from typing import Any, Iterable, Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import and_, delete, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
import structlog

from app.core.config import Settings, get_settings
from app.models.push_notification import (
    DeliveryStatus,
    NotificationDelivery,
    PushAppScope,
    PushProviderType,
    PushSubscription,
)
from app.models.user import User, UserType
from app.schemas.push_notification import PushSubscriptionCreate
from app.services.push.base import (
    DeliveryOutcome,
    PushMessage,
    PushProvider,
    hash_push_token,
    mask_token_hash,
    sanitize_push_payload,
    validate_web_push_endpoint,
)

logger = structlog.get_logger()

CUSTOMER_ANDROID_PACKAGE = "in.youthempowerment.reisen"
CAPTAIN_ANDROID_PACKAGE = "in.youthempowerment.reisen.captain"
ALLOWED_PACKAGE_BY_SCOPE = {
    PushAppScope.customer.value: CUSTOMER_ANDROID_PACKAGE,
    PushAppScope.captain.value: CAPTAIN_ANDROID_PACKAGE,
}

# Backoff schedules (seconds) before +/-20% jitter
OFFER_RETRY_BACKOFF_SECONDS = (2, 6, 15)
LIFECYCLE_RETRY_BACKOFF_SECONDS = (5, 20, 60, 180)

_wake_event: Optional[asyncio.Event] = None


def _get_wake_event() -> asyncio.Event:
    global _wake_event
    if _wake_event is None:
        _wake_event = asyncio.Event()
    return _wake_event


def notify_push_worker() -> None:
    """Signal the local outbox worker after DB commit for low-latency dispatch."""
    if _wake_event is not None:
        _wake_event.set()


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_user_app_scope(user: User) -> str:
    """Derive push `app_scope` strictly from authenticated `user.user_type`."""
    utype = user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)
    if utype == UserType.passenger.value:
        return PushAppScope.customer.value
    if utype == UserType.captain.value:
        return PushAppScope.captain.value
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Push subscriptions are only supported for passenger and captain accounts",
    )


def _allowed_origins_for_scope(app_scope: str, settings: Settings) -> list[str]:
    if app_scope == PushAppScope.customer.value:
        return settings.push_allowed_customer_origins_list
    return settings.push_allowed_captain_origins_list


def _validate_origin_if_present(
    origin_header: Optional[str],
    app_scope: str,
    settings: Settings,
) -> Optional[str]:
    if not origin_header:
        return None
    normalized = origin_header.strip().rstrip("/").lower()
    if not normalized:
        return None
    allowed = _allowed_origins_for_scope(app_scope, settings)
    if not allowed or normalized not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin is not allowed for this notification scope",
        )
    return normalized


async def register_or_refresh_subscription(
    db: AsyncSession,
    *,
    user: User,
    payload: PushSubscriptionCreate,
    origin_header: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> PushSubscription:
    """
    Validate and upsert a device push subscription scoped to `(environment, app_scope, provider, token_sha256)`.

    Reassigns `user_id` cleanly on shared-device account switches so the previous
    account stops receiving pushes immediately. Reactivates previously scrubbed rows
    matching the non-reversible `token_sha256`.
    """
    cfg = settings or get_settings()
    app_scope = resolve_user_app_scope(user)
    validated_origin = _validate_origin_if_present(origin_header, app_scope, cfg)

    if payload.provider == PushProviderType.web_push.value:
        if not cfg.WEB_PUSH_ENABLED:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Browser Web Push is currently disabled",
            )
        try:
            clean_endpoint = validate_web_push_endpoint(payload.endpoint_or_token)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        allowed_origins = _allowed_origins_for_scope(app_scope, cfg)
        if not validated_origin and not allowed_origins:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="No allowed Web Push origins are configured for this scope",
            )
        canonical_origin = validated_origin or allowed_origins[0]
        android_package = None
    else:
        expected_package = ALLOWED_PACKAGE_BY_SCOPE[app_scope]
        if payload.android_package != expected_package:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="android_package does not match authenticated account scope",
            )
        clean_endpoint = payload.endpoint_or_token
        android_package = expected_package
        canonical_origin = f"android://{expected_package}"

    token_hash = hash_push_token(clean_endpoint)
    now_utc = datetime.now(timezone.utc)
    env_value = cfg.PUSH_ENVIRONMENT

    existing = (
        await db.execute(
            select(PushSubscription).where(
                PushSubscription.environment == env_value,
                PushSubscription.app_scope == app_scope,
                PushSubscription.provider == payload.provider,
                PushSubscription.token_sha256 == token_hash,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        switched_user = existing.user_id != user.id
        if switched_user:
            # Cancel any unsent deliveries queued for the previous owner of this device.
            await db.execute(
                update(NotificationDelivery)
                .where(
                    NotificationDelivery.subscription_id == existing.id,
                    NotificationDelivery.status.in_(
                        [DeliveryStatus.pending.value, DeliveryStatus.retrying.value]
                    ),
                )
                .values(status=DeliveryStatus.cancelled.value, updated_at=now_utc)
            )
        existing.user_id = user.id
        existing.origin = canonical_origin
        existing.platform = payload.platform
        existing.android_package = android_package
        existing.endpoint_or_token = clean_endpoint
        existing.p256dh = payload.p256dh
        existing.auth_secret = payload.auth_secret
        existing.vapid_key_id = payload.vapid_key_id
        existing.app_version = payload.app_version
        existing.device_label = payload.device_label
        existing.is_active = True
        existing.failure_count = 0
        existing.last_error_code = None
        existing.last_failure_at = None
        existing.last_seen_at = now_utc
        existing.revoked_at = None
        existing.revocation_reason = None
        await db.flush()
        await db.refresh(existing)
        logger.info(
            "Push subscription refreshed",
            subscription_id=str(existing.id),
            user_id=str(user.id),
            app_scope=app_scope,
            provider=payload.provider,
            token_fp=mask_token_hash(token_hash),
            account_switched=switched_user,
        )
        return existing

    sub = PushSubscription(
        user_id=user.id,
        app_scope=app_scope,
        environment=env_value,
        origin=canonical_origin,
        provider=payload.provider,
        platform=payload.platform,
        android_package=android_package,
        endpoint_or_token=clean_endpoint,
        token_sha256=token_hash,
        p256dh=payload.p256dh,
        auth_secret=payload.auth_secret,
        vapid_key_id=payload.vapid_key_id,
        app_version=payload.app_version,
        device_label=payload.device_label,
        is_active=True,
        failure_count=0,
        last_seen_at=now_utc,
    )
    db.add(sub)
    await db.flush()
    await db.refresh(sub)
    logger.info(
        "Push subscription registered",
        subscription_id=str(sub.id),
        user_id=str(user.id),
        app_scope=app_scope,
        provider=payload.provider,
        token_fp=mask_token_hash(token_hash),
    )
    return sub


async def _deactivate_and_scrub_subscriptions(
    db: AsyncSession,
    *,
    sub_ids: list[UUID],
    reason: str,
    now_utc: datetime,
) -> None:
    """Deactivate subscriptions, scrub raw tokens/keys, and cancel unsent deliveries."""
    if not sub_ids:
        return
    await db.execute(
        update(PushSubscription)
        .where(PushSubscription.id.in_(sub_ids))
        .values(
            is_active=False,
            endpoint_or_token=None,
            p256dh=None,
            auth_secret=None,
            revoked_at=now_utc,
            revocation_reason=reason[:64],
            updated_at=now_utc,
        )
    )
    await db.execute(
        update(NotificationDelivery)
        .where(
            NotificationDelivery.subscription_id.in_(sub_ids),
            NotificationDelivery.status.in_(
                [DeliveryStatus.pending.value, DeliveryStatus.retrying.value]
            ),
        )
        .values(
            status=DeliveryStatus.cancelled.value,
            last_error_code="subscription_revoked",
            updated_at=now_utc,
        )
    )


async def revoke_subscription(
    db: AsyncSession,
    *,
    user_id: UUID,
    endpoint_or_token: Optional[str] = None,
    subscription_id: Optional[UUID] = None,
    reason: str = "logout",
) -> int:
    """
    Deactivate subscription(s) owned by `user_id`, scrub raw tokens/keys,
    and cancel their unsent outbox deliveries. Returns number deactivated.
    """
    filters = [
        PushSubscription.user_id == user_id,
        PushSubscription.is_active.is_(True),
    ]
    if subscription_id is not None:
        filters.append(PushSubscription.id == subscription_id)
    elif endpoint_or_token:
        filters.append(PushSubscription.token_sha256 == hash_push_token(endpoint_or_token))
    else:
        return 0

    sub_ids = list((await db.execute(select(PushSubscription.id).where(*filters))).scalars().all())
    if not sub_ids:
        return 0

    now_utc = datetime.now(timezone.utc)
    await _deactivate_and_scrub_subscriptions(
        db, sub_ids=sub_ids, reason=reason, now_utc=now_utc
    )
    await db.flush()
    logger.info(
        "Push subscriptions revoked",
        user_id=str(user_id),
        count=len(sub_ids),
        reason=reason,
    )
    return len(sub_ids)


async def deactivate_user_subscriptions(
    db: AsyncSession,
    *,
    user_id: UUID,
    reason: str = "user_suspended",
) -> int:
    """Deactivate and scrub all active push subscriptions for a user."""
    sub_ids = list(
        (
            await db.execute(
                select(PushSubscription.id).where(
                    PushSubscription.user_id == user_id,
                    PushSubscription.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if not sub_ids:
        return 0
    now_utc = datetime.now(timezone.utc)
    await _deactivate_and_scrub_subscriptions(
        db, sub_ids=sub_ids, reason=reason, now_utc=now_utc
    )
    await db.flush()
    return len(sub_ids)


async def enqueue_push_deliveries(
    db: AsyncSession,
    *,
    user_ids: Iterable[UUID],
    app_scope: str,
    event_type: str,
    idempotency_key: str,
    collapse_tag: str,
    payload: dict[str, Any],
    expires_at: datetime,
    priority: str = "high",
    notification_id: Optional[UUID] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[UUID] = None,
    max_attempts: int = 3,
    settings: Optional[Settings] = None,
    respect_flags: bool = True,
) -> int:
    """
    Idempotently enqueue `notification_deliveries` rows inside the caller's DB transaction.

    Respects feature flags (`FCM_ENABLED`, `WEB_PUSH_ENABLED`), ignores deleted/scrubbed
    subscriptions, stores non-sensitive audit snapshots (`provider`, `token_fingerprint`),
    and never throws on duplicate `(idempotency_key, subscription_id)`.
    """
    cfg = settings or get_settings()
    enabled_providers: list[str] = []
    if not respect_flags or cfg.FCM_ENABLED:
        enabled_providers.append(PushProviderType.fcm.value)
    if cfg.WEB_PUSH_ENABLED:
        enabled_providers.append(PushProviderType.web_push.value)
    if not enabled_providers:
        return 0

    uid_list = list(dict.fromkeys(user_ids))
    if not uid_list:
        return 0

    subs = list(
        (
            await db.execute(
                select(PushSubscription).where(
                    PushSubscription.user_id.in_(uid_list),
                    PushSubscription.app_scope == app_scope,
                    PushSubscription.environment == cfg.PUSH_ENVIRONMENT,
                    PushSubscription.provider.in_(enabled_providers),
                    PushSubscription.is_active.is_(True),
                    PushSubscription.endpoint_or_token.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if not subs:
        return 0

    sanitized_payload = sanitize_push_payload(payload)
    now_utc = datetime.now(timezone.utc)
    exp_utc = _as_utc(expires_at) or (now_utc + timedelta(minutes=2))
    prio = "high" if priority == "high" else "normal"
    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else "postgresql"

    rows = [
        {
            "notification_id": notification_id,
            "subscription_id": sub.id,
            "user_id": sub.user_id,
            "app_scope": app_scope,
            "environment": cfg.PUSH_ENVIRONMENT,
            "provider": sub.provider,
            "token_fingerprint": mask_token_hash(sub.token_sha256),
            "event_type": event_type[:64],
            "entity_type": entity_type[:32] if entity_type else None,
            "entity_id": entity_id,
            "idempotency_key": idempotency_key[:160],
            "collapse_tag": collapse_tag[:120],
            "priority": prio,
            "payload_json": sanitized_payload,
            "status": DeliveryStatus.pending.value,
            "attempt_count": 0,
            "max_attempts": max(1, int(max_attempts)),
            "next_attempt_at": now_utc,
            "expires_at": exp_utc,
        }
        for sub in subs
    ]

    insert_fn = pg_insert if dialect_name == "postgresql" else sqlite_insert
    stmt = (
        insert_fn(NotificationDelivery)
        .values(rows)
        .on_conflict_do_nothing(
            index_elements=["idempotency_key", "subscription_id"]
        )
    )
    result = await db.execute(stmt)
    await db.flush()
    inserted = int(result.rowcount or 0) if result.rowcount is not None and result.rowcount >= 0 else 0
    return inserted


async def cancel_pending_entity_deliveries(
    db: AsyncSession,
    *,
    entity_type: str,
    entity_id: UUID,
) -> int:
    """Cancel unsent `pending`/`retrying` deliveries linked to a ride/offer entity."""
    now_utc = datetime.now(timezone.utc)
    result = await db.execute(
        update(NotificationDelivery)
        .where(
            NotificationDelivery.entity_type == entity_type,
            NotificationDelivery.entity_id == entity_id,
            NotificationDelivery.status.in_(
                [DeliveryStatus.pending.value, DeliveryStatus.retrying.value]
            ),
        )
        .values(status=DeliveryStatus.cancelled.value, updated_at=now_utc)
    )
    await db.flush()
    return int(result.rowcount or 0)


def _compute_retry_delay_seconds(event_type: str, attempt_count: int) -> float:
    schedule = (
        OFFER_RETRY_BACKOFF_SECONDS
        if event_type in ("new_ride_offer", "cancel_offer")
        else LIFECYCLE_RETRY_BACKOFF_SECONDS
    )
    idx = min(max(0, attempt_count - 1), len(schedule) - 1)
    base = float(schedule[idx])
    jitter = random.uniform(-0.2, 0.2) * base
    return max(1.0, base + jitter)


class PushOutboxWorker:
    """
    Durable PostgreSQL-backed outbox worker with:
    - Lease fencing (`lease_token` + `locked_by` + `status='processing'`)
    - Claim-time atomic `attempt_count` increment (bounded retries even on crash)
    - Pre-claim bulk expiration of overdue queued rows
    - Bounded per-batch concurrency and per-delivery exception isolation
    - Atomic subscription transient-failure tracking (never auto-revokes on transient errors)
    - Immediate revocation + queued-row cancellation on permanent invalid tokens
    - At-least-once delivery semantics (crash after provider accept and before DB commit
      may re-send on lease recovery; `data.delivery_id` is included for client dedup)
    """

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        providers: dict[str, PushProvider],
        worker_id: str,
        environment: str,
        batch_size: int = 20,
        max_concurrency: int = 10,
        lease_seconds: int = 60,
        poll_seconds: float = 1.0,
    ) -> None:
        self._session_factory = session_factory
        self._providers = providers
        self._worker_id = worker_id[:64]
        self._environment = environment
        self._batch_size = max(1, batch_size)
        self._max_concurrency = max(1, max_concurrency)
        self._lease_seconds = max(10, lease_seconds)
        self._poll_seconds = max(0.2, poll_seconds)

    async def recover_stale_leases(
        self, db: AsyncSession, *, now_utc: Optional[datetime] = None
    ) -> int:
        """
        Reclaim rows stuck in `processing` past `lease_seconds`.
        Respects both `expires_at` and `max_attempts` so crash loops are strictly bounded.
        """
        now = now_utc or datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=self._lease_seconds)

        expired_res = await db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.environment == self._environment,
                NotificationDelivery.status == DeliveryStatus.processing.value,
                NotificationDelivery.locked_at < cutoff,
                NotificationDelivery.expires_at <= now,
            )
            .values(
                status=DeliveryStatus.expired.value,
                locked_at=None,
                locked_by=None,
                lease_token=None,
                last_error_code="lease_expired",
                updated_at=now,
            )
        )
        exhausted_res = await db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.environment == self._environment,
                NotificationDelivery.status == DeliveryStatus.processing.value,
                NotificationDelivery.locked_at < cutoff,
                NotificationDelivery.expires_at > now,
                NotificationDelivery.attempt_count >= NotificationDelivery.max_attempts,
            )
            .values(
                status=DeliveryStatus.failed.value,
                locked_at=None,
                locked_by=None,
                lease_token=None,
                last_error_code="lease_retry_exhausted",
                updated_at=now,
            )
        )
        reclaimed_res = await db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.environment == self._environment,
                NotificationDelivery.status == DeliveryStatus.processing.value,
                NotificationDelivery.locked_at < cutoff,
                NotificationDelivery.expires_at > now,
                NotificationDelivery.attempt_count < NotificationDelivery.max_attempts,
            )
            .values(
                status=DeliveryStatus.retrying.value,
                next_attempt_at=now,
                locked_at=None,
                locked_by=None,
                lease_token=None,
                last_error_code="lease_recovered",
                updated_at=now,
            )
        )
        await db.flush()
        return int(
            (expired_res.rowcount or 0)
            + (exhausted_res.rowcount or 0)
            + (reclaimed_res.rowcount or 0)
        )

    async def expire_overdue_deliveries(
        self, db: AsyncSession, *, now_utc: Optional[datetime] = None
    ) -> int:
        """Mark already-expired `pending`/`retrying` rows as `expired` before claiming."""
        now = now_utc or datetime.now(timezone.utc)
        res = await db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.environment == self._environment,
                NotificationDelivery.status.in_(
                    [DeliveryStatus.pending.value, DeliveryStatus.retrying.value]
                ),
                NotificationDelivery.expires_at <= now,
            )
            .values(
                status=DeliveryStatus.expired.value,
                last_error_code="expired_before_send",
                updated_at=now,
            )
        )
        await db.flush()
        return int(res.rowcount or 0)

    async def claim_batch(
        self,
        db: AsyncSession,
        *,
        now_utc: Optional[datetime] = None,
    ) -> list[dict[str, Any]]:
        """
        Atomically claim due, non-expired `pending`/`retrying` rows for this environment.
        Assigns a unique `lease_token` and increments `attempt_count` at claim time.
        Uses `FOR UPDATE SKIP LOCKED` on PostgreSQL for safe multi-worker scaling.
        """
        now = now_utc or datetime.now(timezone.utc)
        stmt = (
            select(NotificationDelivery)
            .where(
                NotificationDelivery.environment == self._environment,
                NotificationDelivery.status.in_(
                    [DeliveryStatus.pending.value, DeliveryStatus.retrying.value]
                ),
                NotificationDelivery.next_attempt_at <= now,
                NotificationDelivery.expires_at > now,
                NotificationDelivery.attempt_count < NotificationDelivery.max_attempts,
            )
            .order_by(
                NotificationDelivery.priority.asc(),  # 'high' sorts before 'normal'
                NotificationDelivery.next_attempt_at.asc(),
            )
            .limit(self._batch_size)
        )
        dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else "postgresql"
        if dialect_name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)

        rows = list((await db.execute(stmt)).scalars().all())
        if not rows:
            return []

        claimed: list[dict[str, Any]] = []
        for row in rows:
            lease_token = uuid4().hex
            new_attempt_count = int(row.attempt_count) + 1
            row.status = DeliveryStatus.processing.value
            row.locked_at = now
            row.locked_by = self._worker_id
            row.lease_token = lease_token
            row.attempt_count = new_attempt_count
            row.updated_at = now
            claimed.append(
                {
                    "id": row.id,
                    "subscription_id": row.subscription_id,
                    "app_scope": row.app_scope,
                    "event_type": row.event_type,
                    "collapse_tag": row.collapse_tag,
                    "priority": row.priority,
                    "payload_json": dict(row.payload_json or {}),
                    "attempt_count": new_attempt_count,
                    "max_attempts": int(row.max_attempts),
                    "expires_at": _as_utc(row.expires_at) or now,
                    "lease_token": lease_token,
                }
            )
        await db.flush()
        return claimed

    async def _finalize_delivery(
        self,
        item: dict[str, Any],
        *,
        status_value: str,
        now_utc: datetime,
        provider_message_id: Optional[str] = None,
        http_status: Optional[int] = None,
        error_code: Optional[str] = None,
        next_attempt_at: Optional[datetime] = None,
        revoke_sub: bool = False,
        record_sub_success: bool = False,
        record_sub_transient_failure: bool = False,
    ) -> bool:
        """
        Finalize a claimed delivery guarded by the claim's lease fence.
        Returns `True` if this worker still owned the lease and committed the update;
        returns `False` if the lease was recovered/superseded (no subscription side effects).
        """
        async with self._session_factory() as db:
            values: dict[str, Any] = {
                "status": status_value,
                "locked_at": None,
                "locked_by": None,
                "lease_token": None,
                "updated_at": now_utc,
            }
            if provider_message_id is not None:
                values["provider_message_id"] = provider_message_id[:255]
            if http_status is not None:
                values["last_http_status"] = http_status
            if error_code is not None:
                values["last_error_code"] = error_code[:64]
            if status_value == DeliveryStatus.provider_accepted.value:
                values["accepted_at"] = now_utc
            if next_attempt_at is not None:
                values["next_attempt_at"] = next_attempt_at

            res = await db.execute(
                update(NotificationDelivery)
                .where(
                    NotificationDelivery.id == item["id"],
                    NotificationDelivery.status == DeliveryStatus.processing.value,
                    NotificationDelivery.lease_token == item["lease_token"],
                    NotificationDelivery.locked_by == self._worker_id,
                )
                .values(**values)
            )
            if (res.rowcount or 0) != 1:
                await db.rollback()
                logger.warning(
                    "Stale push worker finalization ignored (lease lost)",
                    delivery_id=str(item["id"]),
                    event_type=item["event_type"],
                )
                return False

            sub_id = item.get("subscription_id")
            if sub_id is not None:
                if revoke_sub:
                    await _deactivate_and_scrub_subscriptions(
                        db,
                        sub_ids=[sub_id],
                        reason=(error_code or "permanent_invalid")[:64],
                        now_utc=now_utc,
                    )
                elif record_sub_success:
                    await db.execute(
                        update(PushSubscription)
                        .where(PushSubscription.id == sub_id)
                        .values(
                            failure_count=0,
                            last_error_code=None,
                            last_success_at=now_utc,
                            updated_at=now_utc,
                        )
                    )
                elif record_sub_transient_failure:
                    # Atomic SQL increment for observability only; NEVER revokes valid tokens.
                    await db.execute(
                        update(PushSubscription)
                        .where(PushSubscription.id == sub_id)
                        .values(
                            failure_count=PushSubscription.failure_count + 1,
                            last_error_code=(error_code or "transient_retry")[:64],
                            last_failure_at=now_utc,
                            updated_at=now_utc,
                        )
                    )

            await db.commit()
            return True

    async def _dispatch_one(
        self,
        item: dict[str, Any],
        sub_snapshot: Optional[dict[str, Any]],
        sem: asyncio.Semaphore,
        *,
        now_provider: Optional[Any] = None,
    ) -> str:
        async with sem:
            try:
                now_utc = now_provider() if now_provider else datetime.now(timezone.utc)
                if now_utc >= item["expires_at"]:
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.expired.value,
                        now_utc=now_utc,
                        error_code="expired_before_send",
                    )
                    return DeliveryStatus.expired.value if applied else "lease_lost"

                if (
                    not sub_snapshot
                    or not sub_snapshot["is_active"]
                    or sub_snapshot["user_id"] is None
                    or not sub_snapshot.get("user_is_active", False)
                    or not sub_snapshot["endpoint_or_token"]
                ):
                    error_code = (
                        "user_inactive"
                        if (
                            sub_snapshot
                            and sub_snapshot["user_id"] is not None
                            and not sub_snapshot.get("user_is_active", False)
                        )
                        else "subscription_inactive"
                    )
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.cancelled.value,
                        now_utc=now_utc,
                        error_code=error_code,
                    )
                    return DeliveryStatus.cancelled.value if applied else "lease_lost"

                provider = self._providers.get(sub_snapshot["provider"])
                if provider is None:
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.failed.value,
                        now_utc=now_utc,
                        error_code="provider_unavailable",
                    )
                    return DeliveryStatus.failed.value if applied else "lease_lost"

                ttl_seconds = max(1, int((item["expires_at"] - now_utc).total_seconds()))
                payload = item["payload_json"]
                data_map = {
                    str(k): "" if v is None else str(v)
                    for k, v in payload.items()
                    if k not in ("title", "body")
                }
                data_map.setdefault("event_type", item["event_type"])
                if item.get("app_scope"):
                    data_map.setdefault("app_scope", str(item["app_scope"]))
                # Preserved for client-side deduplication under at-least-once delivery.
                data_map.setdefault("delivery_id", str(item["id"]))

                msg = PushMessage(
                    token=sub_snapshot["endpoint_or_token"],
                    title=str(payload.get("title") or ""),
                    body=str(payload.get("body") or ""),
                    data=data_map,
                    priority=item["priority"],
                    ttl_seconds=ttl_seconds,
                    collapse_tag=item["collapse_tag"],
                    android_package=sub_snapshot["android_package"],
                    p256dh=sub_snapshot["p256dh"],
                    auth_secret=sub_snapshot["auth_secret"],
                )

                result = await provider.send(msg)
                done_at = now_provider() if now_provider else datetime.now(timezone.utc)
                attempt_num = int(item["attempt_count"])

                if result.outcome == DeliveryOutcome.provider_accepted:
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.provider_accepted.value,
                        now_utc=done_at,
                        provider_message_id=result.provider_message_id,
                        http_status=result.http_status,
                        record_sub_success=True,
                    )
                    if applied:
                        logger.info(
                            "Push delivery accepted by provider",
                            delivery_id=str(item["id"]),
                            event_type=item["event_type"],
                            provider=sub_snapshot["provider"],
                            token_fp=mask_token_hash(sub_snapshot["token_sha256"]),
                            message_id=result.provider_message_id,
                        )
                    return DeliveryStatus.provider_accepted.value if applied else "lease_lost"

                if result.outcome == DeliveryOutcome.permanent_invalid:
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.failed.value,
                        now_utc=done_at,
                        http_status=result.http_status,
                        error_code=result.error_code or "permanent_invalid",
                        revoke_sub=result.revoke_subscription,
                    )
                    if applied:
                        logger.info(
                            "Push delivery permanently failed",
                            delivery_id=str(item["id"]),
                            event_type=item["event_type"],
                            token_fp=mask_token_hash(sub_snapshot["token_sha256"]),
                            error_code=result.error_code,
                            revoked=result.revoke_subscription,
                        )
                    return DeliveryStatus.failed.value if applied else "lease_lost"

                if result.outcome == DeliveryOutcome.config_error:
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.failed.value,
                        now_utc=done_at,
                        http_status=result.http_status,
                        error_code=result.error_code or "config_error",
                    )
                    if applied:
                        logger.warning(
                            "Push delivery config error (not retrying)",
                            delivery_id=str(item["id"]),
                            event_type=item["event_type"],
                            http_status=result.http_status,
                            error_code=result.error_code,
                        )
                    return DeliveryStatus.failed.value if applied else "lease_lost"

                # Transient failure: retry only within max_attempts and before expires_at - 2s.
                delay = _compute_retry_delay_seconds(item["event_type"], attempt_num)
                next_at = done_at + timedelta(seconds=delay)
                can_retry = (
                    attempt_num < item["max_attempts"]
                    and next_at < (item["expires_at"] - timedelta(seconds=2))
                )
                if can_retry:
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.retrying.value,
                        now_utc=done_at,
                        http_status=result.http_status,
                        error_code=result.error_code or "transient_retry",
                        next_attempt_at=next_at,
                        record_sub_transient_failure=True,
                    )
                    return DeliveryStatus.retrying.value if applied else "lease_lost"

                terminal = (
                    DeliveryStatus.expired.value
                    if next_at >= (item["expires_at"] - timedelta(seconds=2))
                    else DeliveryStatus.failed.value
                )
                applied = await self._finalize_delivery(
                    item,
                    status_value=terminal,
                    now_utc=done_at,
                    http_status=result.http_status,
                    error_code=result.error_code or "retry_exhausted",
                    record_sub_transient_failure=True,
                )
                return terminal if applied else "lease_lost"
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Unexpected push delivery error (isolated)",
                    delivery_id=str(item["id"]),
                    event_type=item["event_type"],
                    error_type=type(exc).__name__,
                )
                try:
                    fail_at = now_provider() if now_provider else datetime.now(timezone.utc)
                    applied = await self._finalize_delivery(
                        item,
                        status_value=DeliveryStatus.failed.value,
                        now_utc=fail_at,
                        error_code="worker_exception",
                    )
                    return DeliveryStatus.failed.value if applied else "lease_lost"
                except Exception as finalize_exc:
                    logger.warning(
                        "Failed to record isolated push delivery error",
                        delivery_id=str(item["id"]),
                        error_type=type(finalize_exc).__name__,
                    )
                    return "worker_error"

    async def process_once(self, *, now_provider: Optional[Any] = None) -> dict[str, int]:
        """Recover stale leases, expire overdue rows, claim batch, release DB session, and send."""
        now_utc = now_provider() if now_provider else datetime.now(timezone.utc)
        async with self._session_factory() as db:
            recovered = await self.recover_stale_leases(db, now_utc=now_utc)
            expired = await self.expire_overdue_deliveries(db, now_utc=now_utc)
            claimed = await self.claim_batch(db, now_utc=now_utc)
            sub_map: dict[UUID, dict[str, Any]] = {}
            if claimed:
                sub_ids = list(
                    {
                        item["subscription_id"]
                        for item in claimed
                        if item["subscription_id"] is not None
                    }
                )
                if sub_ids:
                    subs = (
                        await db.execute(
                            select(PushSubscription, User.is_active, User.deleted_at)
                            .outerjoin(User, User.id == PushSubscription.user_id)
                            .where(PushSubscription.id.in_(sub_ids))
                        )
                    ).all()
                    for s, user_is_active, user_deleted_at in subs:
                        sub_map[s.id] = {
                            "id": s.id,
                            "user_id": s.user_id,
                            "user_is_active": bool(user_is_active) and user_deleted_at is None,
                            "provider": s.provider,
                            "endpoint_or_token": s.endpoint_or_token,
                            "token_sha256": s.token_sha256,
                            "android_package": s.android_package,
                            "p256dh": s.p256dh,
                            "auth_secret": s.auth_secret,
                            "is_active": s.is_active,
                        }
            await db.commit()

        counts: dict[str, int] = {
            "claimed": len(claimed),
            "recovered": recovered,
            "expired_before_claim": expired,
        }
        if not claimed:
            return counts

        sem = asyncio.Semaphore(self._max_concurrency)
        outcomes = await asyncio.gather(
            *[
                self._dispatch_one(
                    item, sub_map.get(item["subscription_id"]), sem, now_provider=now_provider
                )
                for item in claimed
            ],
            return_exceptions=True,
        )
        for out in outcomes:
            if isinstance(out, Exception):
                logger.warning("Push worker batch item escaped isolation", error_type=type(out).__name__)
                counts["worker_error"] = counts.get("worker_error", 0) + 1
            else:
                counts[out] = counts.get(out, 0) + 1
        return counts

    async def prune_old_records(
        self,
        db: AsyncSession,
        *,
        delivery_retention_days: int = 30,
        revoked_subscription_days: int = 90,
        now_utc: Optional[datetime] = None,
    ) -> dict[str, int]:
        """
        Retention maintenance helper (intended for external scheduled jobs/cron,
        not invoked inside the hot dispatch loop).

        - Deletes only terminal deliveries older than `delivery_retention_days`.
        - Deletes only revoked subscriptions older than `revoked_subscription_days`
          that have NO active (`pending`, `processing`, `retrying`) deliveries.
        - Remaining historical deliveries survive via `ON DELETE SET NULL`.
        """
        now = now_utc or datetime.now(timezone.utc)
        deliv_cutoff = now - timedelta(days=delivery_retention_days)
        sub_cutoff = now - timedelta(days=revoked_subscription_days)

        d_res = await db.execute(
            delete(NotificationDelivery).where(
                NotificationDelivery.created_at < deliv_cutoff,
                NotificationDelivery.status.in_(
                    [
                        DeliveryStatus.provider_accepted.value,
                        DeliveryStatus.expired.value,
                        DeliveryStatus.cancelled.value,
                        DeliveryStatus.failed.value,
                    ]
                ),
            )
        )
        has_active_delivery = exists(
            select(1).where(
                NotificationDelivery.subscription_id == PushSubscription.id,
                NotificationDelivery.status.in_(
                    [
                        DeliveryStatus.pending.value,
                        DeliveryStatus.processing.value,
                        DeliveryStatus.retrying.value,
                    ]
                ),
            )
        )
        s_res = await db.execute(
            delete(PushSubscription).where(
                PushSubscription.is_active.is_(False),
                ~has_active_delivery,
                or_(
                    and_(
                        PushSubscription.revoked_at.is_not(None),
                        PushSubscription.revoked_at < sub_cutoff,
                    ),
                    and_(
                        PushSubscription.revoked_at.is_(None),
                        PushSubscription.updated_at < sub_cutoff,
                    ),
                ),
            )
        )
        await db.flush()
        return {
            "deleted_deliveries": int(d_res.rowcount or 0),
            "deleted_subscriptions": int(s_res.rowcount or 0),
        }

    async def run_forever(self) -> None:
        wake = _get_wake_event()
        while True:
            try:
                stats = await self.process_once()
                if stats["claimed"] >= self._batch_size:
                    continue
                try:
                    await asyncio.wait_for(wake.wait(), timeout=self._poll_seconds)
                except asyncio.TimeoutError:
                    pass
                wake.clear()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Push outbox worker iteration failed", error=type(exc).__name__)
                await asyncio.sleep(self._poll_seconds)
