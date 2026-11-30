"""Public site configuration, dynamic branding/contact, and password-gated GoatCounter analytics endpoints."""

import hmac
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
import httpx
from jose import JWTError
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import optional_bearer_scheme
from app.core.redis import get_redis
from app.core.security import create_analytics_token, decode_token, verify_password
from app.models.user import User, UserType
from app.schemas.site_settings import (
    AnalyticsSummaryResponse,
    AnalyticsUnlockRequest,
    AnalyticsUnlockResponse,
    PublicServiceCityItem,
    PublicSiteConfigResponse,
)
from app.services.site_settings_service import (
    collect_platform_traffic_snapshot,
    fetch_goatcounter_stats,
    get_effective_site_config,
    get_or_create_platform_settings,
    list_public_service_cities,
    resolve_goatcounter_url,
)

router = APIRouter()
settings = get_settings()

ANALYTICS_UNLOCK_MAX_ATTEMPTS = 15
ANALYTICS_UNLOCK_WINDOW_SECONDS = 900


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def _require_analytics_access(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> str:
    """Authorize either an unlocked analytics viewer token or an active Admin user."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Analytics password or admin login required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials)
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Analytics session expired. Please enter the password again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_type = payload.get("type")
    if token_type == "analytics_viewer":
        return "viewer"

    if token_type == "access":
        raw_sub = payload.get("sub")
        try:
            user_id = UUID(str(raw_sub))
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid analytics credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user = (
            await db.execute(
                select(User).where(
                    User.id == user_id,
                    User.deleted_at.is_(None),
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if user is not None:
            utype = (
                user.user_type.value
                if hasattr(user.user_type, "value")
                else str(user.user_type)
            )
            if utype == UserType.admin.value:
                return "admin"

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied to site analytics",
    )


@router.get("/site-config", response_model=PublicSiteConfigResponse)
async def get_public_site_config(db: AsyncSession = Depends(get_db)):
    """Return dynamic branding, support contact details, landing copy, and public GoatCounter endpoint."""
    return await get_effective_site_config(db)


@router.get("/service-cities", response_model=list[PublicServiceCityItem])
async def get_public_service_cities(db: AsyncSession = Depends(get_db)):
    """Return live operational & newly planned cities with active service areas for user UI."""
    return await list_public_service_cities(db)


@router.post("/analytics/unlock", response_model=AnalyticsUnlockResponse)
async def unlock_analytics(
    body: AnalyticsUnlockRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Verify the site analytics password and return a time-limited analytics viewer JWT."""
    client_ip = _extract_client_ip(request)
    rate_key = f"analytics_unlock_rate:{client_ip}"
    attempts = await redis.get(rate_key)
    if attempts is not None and int(attempts) >= ANALYTICS_UNLOCK_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed analytics password attempts. Try again in 15 minutes.",
        )

    row = await get_or_create_platform_settings(db)
    env_pw = (settings.ANALYTICS_VIEWER_PASSWORD or "").strip()

    if row.analytics_password_hash:
        verified = verify_password(body.password, row.analytics_password_hash)
    elif env_pw:
        verified = hmac.compare_digest(body.password, env_pw)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Analytics password is not configured yet. Set it in Admin -> Site & Analytics.",
        )

    if not verified:
        pipe = redis.pipeline()
        pipe.incr(rate_key)
        pipe.expire(rate_key, ANALYTICS_UNLOCK_WINDOW_SECONDS)
        await pipe.execute()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid analytics password",
        )

    await redis.delete(rate_key)
    expires_minutes = 480
    return AnalyticsUnlockResponse(
        access_token=create_analytics_token(expires_minutes=expires_minutes),
        token_type="bearer",
        expires_in_seconds=expires_minutes * 60,
    )


@router.get("/analytics/summary", response_model=AnalyticsSummaryResponse)
async def get_analytics_summary(
    days: int = Query(30, ge=1, le=90),
    _access_role: str = Depends(_require_analytics_access),
    db: AsyncSession = Depends(get_db),
):
    """Return combined GoatCounter traffic analytics and live Reisen platform counts."""
    row = await get_or_create_platform_settings(db)
    platform_metrics = await collect_platform_traffic_snapshot(db)

    effective_code = (
        (row.goatcounter_site_code or "").strip()
        or (settings.GOATCOUNTER_SITE_CODE or "").strip()
        or None
    )
    effective_token = (
        (row.goatcounter_api_token or "").strip()
        or (settings.GOATCOUNTER_API_TOKEN or "").strip()
        or None
    )

    goatcounter_url: Optional[str] = None
    goatcounter_error: Optional[str] = None
    if effective_code:
        try:
            goatcounter_url = resolve_goatcounter_url(effective_code)
        except ValueError as exc:
            goatcounter_error = str(exc)

    if not goatcounter_url:
        return AnalyticsSummaryResponse(
            days=days,
            goatcounter_configured=False,
            goatcounter_api_connected=False,
            goatcounter_url=None,
            goatcounter_error=goatcounter_error
            or "GoatCounter site code is not configured yet. Add it in Admin -> Site & Analytics.",
            platform_metrics=platform_metrics,
        )

    if not effective_token:
        return AnalyticsSummaryResponse(
            days=days,
            goatcounter_configured=True,
            goatcounter_api_connected=False,
            goatcounter_url=goatcounter_url,
            goatcounter_error=(
                "GoatCounter page-view tracking is active, but a GoatCounter API token "
                "is required to load charts here. Add it in Admin -> Site & Analytics."
            ),
            platform_metrics=platform_metrics,
        )

    try:
        stats = await fetch_goatcounter_stats(goatcounter_url, effective_token, days=days)
    except httpx.HTTPError as exc:
        stats = {
            "connected": False,
            "error": f"Could not reach GoatCounter API: {exc}",
            "total_pageviews": 0,
            "total_visitors": 0,
            "top_pages": [],
            "browsers": [],
            "daily_stats": [],
        }

    return AnalyticsSummaryResponse(
        days=days,
        goatcounter_configured=True,
        goatcounter_api_connected=bool(stats.get("connected")),
        goatcounter_url=goatcounter_url,
        goatcounter_error=stats.get("error"),
        total_pageviews=int(stats.get("total_pageviews") or 0),
        total_visitors=int(stats.get("total_visitors") or 0),
        top_pages=stats.get("top_pages") or [],
        browsers=stats.get("browsers") or [],
        daily_stats=stats.get("daily_stats") or [],
        platform_metrics=platform_metrics,
    )
