"""Push notification configuration, subscription lifecycle, and test endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import get_current_user
from app.core.redis import get_redis
from app.models.push_notification import PushSubscription
from app.models.user import User
from app.schemas.push_notification import (
    PushConfigResponse,
    PushSubscriptionCreate,
    PushSubscriptionDeleteRequest,
    PushSubscriptionListItem,
    PushSubscriptionResponse,
    PushTestRequest,
    PushTestResponse,
)
from app.services.push.base import mask_token_hash
from app.services.push.service import (
    enqueue_push_deliveries,
    notify_push_worker,
    register_or_refresh_subscription,
    resolve_user_app_scope,
    revoke_subscription,
)

router = APIRouter()


async def _enforce_rate_limit(
    redis: Optional[aioredis.Redis],
    key: str,
    *,
    limit: int,
    window_seconds: int = 60,
) -> None:
    if redis is None:
        return
    try:
        current = await redis.incr(key)
        if current == 1:
            await redis.expire(key, window_seconds)
        if int(current) > limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many push notification requests. Please try again shortly.",
            )
    except HTTPException:
        raise
    except Exception:
        # Fail open on rate limiter cache outage rather than blocking auth/subscription flow.
        return


@router.get("/config", response_model=PushConfigResponse)
async def get_push_config(
    request: Request,
    redis: aioredis.Redis = Depends(get_redis),
):
    """Public push capability flags (never exposes credentials or private keys)."""
    client_ip = request.client.host if request.client else "unknown"
    await _enforce_rate_limit(redis, f"rl:push:cfg:{client_ip}", limit=60)
    cfg = get_settings()
    vapid_pub = (cfg.VAPID_PUBLIC_KEY or "").strip() or None
    return PushConfigResponse(
        fcm_enabled=bool(cfg.FCM_ENABLED),
        web_push_enabled=bool(cfg.WEB_PUSH_ENABLED),
        vapid_public_key=vapid_pub if cfg.WEB_PUSH_ENABLED else None,
        environment=cfg.PUSH_ENVIRONMENT,
    )


@router.post("/subscriptions", response_model=PushSubscriptionResponse)
async def upsert_push_subscription(
    payload: PushSubscriptionCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Register or refresh a device push token scoped strictly to the authenticated user."""
    await _enforce_rate_limit(redis, f"rl:push:reg:{current_user.id}", limit=20)
    cfg = get_settings()
    sub = await register_or_refresh_subscription(
        db,
        user=current_user,
        payload=payload,
        origin_header=request.headers.get("origin"),
        settings=cfg,
    )
    await db.commit()
    await db.refresh(sub)
    return PushSubscriptionResponse(
        id=sub.id,
        app_scope=sub.app_scope,
        environment=sub.environment,
        provider=sub.provider,
        platform=sub.platform,
        android_package=sub.android_package,
        is_active=sub.is_active,
        last_seen_at=sub.last_seen_at,
    )


@router.get("/subscriptions/me", response_model=list[PushSubscriptionListItem])
async def list_my_push_subscriptions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Return caller's subscriptions without exposing raw tokens, endpoints, or keys."""
    await _enforce_rate_limit(redis, f"rl:push:list:{current_user.id}", limit=30)
    app_scope = resolve_user_app_scope(current_user)
    cfg = get_settings()
    rows = (
        await db.execute(
            select(PushSubscription)
            .where(
                PushSubscription.user_id == current_user.id,
                PushSubscription.app_scope == app_scope,
                PushSubscription.environment == cfg.PUSH_ENVIRONMENT,
            )
            .order_by(PushSubscription.last_seen_at.desc())
        )
    ).scalars().all()
    return [
        PushSubscriptionListItem(
            id=r.id,
            app_scope=r.app_scope,
            provider=r.provider,
            platform=r.platform,
            android_package=r.android_package,
            device_label=r.device_label,
            app_version=r.app_version,
            token_fingerprint=mask_token_hash(r.token_sha256),
            is_active=r.is_active,
            failure_count=r.failure_count,
            last_error_code=r.last_error_code,
            last_seen_at=r.last_seen_at,
            last_success_at=r.last_success_at,
        )
        for r in rows
    ]


@router.delete("/subscriptions", status_code=status.HTTP_204_NO_CONTENT)
async def delete_push_subscription(
    payload: Optional[PushSubscriptionDeleteRequest] = None,
    subscription_id: Optional[UUID] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Deactivate a subscription owned by the authenticated user and cancel pending deliveries."""
    await _enforce_rate_limit(redis, f"rl:push:del:{current_user.id}", limit=20)
    target_id = subscription_id if subscription_id is not None else (
        payload.subscription_id if payload else None
    )
    target_token = payload.endpoint_or_token if payload else None
    if target_id is None and not target_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide subscription_id or endpoint_or_token",
        )

    await revoke_subscription(
        db,
        user_id=current_user.id,
        endpoint_or_token=target_token,
        subscription_id=target_id,
        reason="logout",
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/subscriptions/test", response_model=PushTestResponse)
async def enqueue_test_push(
    payload: PushTestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """
    Enqueue a test notification strictly to the caller's active devices.
    Disabled in production environments to prevent accidental user pings.
    """
    await _enforce_rate_limit(redis, f"rl:push:test:{current_user.id}", limit=3)
    cfg = get_settings()
    if cfg.is_production or cfg.PUSH_ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Test push endpoint is disabled in production",
        )
    app_scope = resolve_user_app_scope(current_user)
    now_utc = datetime.now(timezone.utc)
    enqueued = await enqueue_push_deliveries(
        db,
        user_ids=[current_user.id],
        app_scope=app_scope,
        event_type="test_notification",
        idempotency_key=f"test:{current_user.id}:{int(now_utc.timestamp())}",
        collapse_tag="reisen-test",
        payload={
            "title": payload.title,
            "body": payload.body,
            "route": "/captain" if app_scope == "captain" else "/ride",
        },
        expires_at=now_utc + timedelta(minutes=2),
        priority="normal",
        max_attempts=2,
        settings=cfg,
    )
    await db.commit()
    if enqueued > 0:
        notify_push_worker()
    return PushTestResponse(
        enqueued_count=enqueued,
        environment=cfg.PUSH_ENVIRONMENT,
        app_scope=app_scope,
    )
