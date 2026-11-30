"""Service layer for singleton PlatformSettings and GoatCounter REST API stats."""

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.captain import Captain, CaptainStatus
from app.models.city import City, ServiceZone, ZoneType
from app.models.passenger import Passenger
from app.models.ride import RideRequest
from app.models.site_settings import PlatformSettings
from app.schemas.site_settings import (
    AdminSiteSettingsResponse,
    AnalyticsBrowserItem,
    AnalyticsDailyItem,
    AnalyticsTopPageItem,
    PublicServiceCityItem,
    PublicSiteConfigResponse,
    normalize_goatcounter_site_code,
)

settings = get_settings()

DEFAULT_HERO_SUBTITLE = (
    "Skip gridlock and cut your daily commute in half. Affordable, "
    "helmet-safe bike rides across Indian cities — ready in minutes at "
    "your doorstep."
)
DEFAULT_FOOTER_TAGLINE = (
    "Fast, reliable, and safe bike-only ride hailing built for Indian cities."
)


def resolve_goatcounter_url(raw_code: Optional[str]) -> Optional[str]:
    """Turn a GoatCounter code ('reisen') or host into an https:// base URL."""
    normalized = normalize_goatcounter_site_code(raw_code)
    if not normalized:
        return None
    if normalized.startswith(("http://", "https://")):
        return normalized.rstrip("/")
    return f"https://{normalized}.goatcounter.com"


async def get_or_create_platform_settings(db: AsyncSession) -> PlatformSettings:
    """Return the singleton PlatformSettings row, creating defaults if missing."""
    row = (
        await db.execute(
            select(PlatformSettings).order_by(PlatformSettings.created_at.asc()).limit(1)
        )
    ).scalar_one_or_none()
    if row is not None:
        return row

    default_phone = (settings.SUPPORT_PHONE or "").strip()
    if default_phone in ("", "+91-9999999999"):
        default_phone = "+91 80 4568 9000"

    row = PlatformSettings(
        brand_name="reisen",
        company_name="Reisen Mobility Pvt. Ltd.",
        support_phone=default_phone,
        support_email=(settings.SUPPORT_EMAIL or "support@reisen.in").strip() or "support@reisen.in",
        hero_badge_text="India's Bike-Only Ride Platform",
        hero_title="Your City. Your Ride.",
        hero_subtitle=DEFAULT_HERO_SUBTITLE,
        footer_tagline=DEFAULT_FOOTER_TAGLINE,
        footer_note="Bike-Only Urban Mobility • India",
        analytics_enabled=True,
        goatcounter_site_code=None,
    )
    db.add(row)
    await db.flush()
    return row


def build_public_site_config(row: PlatformSettings) -> PublicSiteConfigResponse:
    """Serialize public branding/contact config (never leaks tokens or password hashes)."""
    effective_code = (
        (row.goatcounter_site_code or "").strip()
        or (settings.GOATCOUNTER_SITE_CODE or "").strip()
        or None
    )
    goatcounter_url: Optional[str] = None
    if effective_code:
        try:
            goatcounter_url = resolve_goatcounter_url(effective_code)
        except ValueError:
            goatcounter_url = None

    has_pw = bool(row.analytics_password_hash or (settings.ANALYTICS_VIEWER_PASSWORD or "").strip())

    return PublicSiteConfigResponse(
        brand_name=row.brand_name,
        company_name=row.company_name,
        support_phone=row.support_phone,
        support_email=row.support_email,
        whatsapp_support_url=row.whatsapp_support_url,
        hero_badge_text=row.hero_badge_text,
        hero_title=row.hero_title,
        hero_subtitle=row.hero_subtitle,
        footer_tagline=row.footer_tagline,
        footer_note=row.footer_note,
        analytics_enabled=row.analytics_enabled,
        goatcounter_url=goatcounter_url,
        analytics_password_configured=has_pw,
    )


def build_admin_site_settings(row: PlatformSettings) -> AdminSiteSettingsResponse:
    public = build_public_site_config(row)
    raw_token = (row.goatcounter_api_token or "").strip() or (settings.GOATCOUNTER_API_TOKEN or "").strip()
    token_hint = f"••••{raw_token[-4:]}" if len(raw_token) >= 4 else ("••••" if raw_token else None)
    effective_code = (
        (row.goatcounter_site_code or "").strip()
        or (settings.GOATCOUNTER_SITE_CODE or "").strip()
        or None
    )
    return AdminSiteSettingsResponse(
        **public.model_dump(),
        goatcounter_site_code=effective_code,
        has_goatcounter_api_token=bool(raw_token),
        goatcounter_token_hint=token_hint,
        has_analytics_password=public.analytics_password_configured,
        updated_at=row.updated_at,
    )


async def get_effective_site_config(db: AsyncSession) -> PublicSiteConfigResponse:
    row = await get_or_create_platform_settings(db)
    return build_public_site_config(row)


async def collect_platform_traffic_snapshot(db: AsyncSession) -> dict[str, int]:
    """Compute live Reisen entity counts directly from PostgreSQL."""
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    total_passengers = (await db.execute(select(func.count(Passenger.id)))).scalar() or 0
    total_captains = (await db.execute(select(func.count(Captain.id)))).scalar() or 0
    approved_captains = (
        await db.execute(select(func.count(Captain.id)).where(Captain.status == CaptainStatus.approved))
    ).scalar() or 0
    active_cities = (
        await db.execute(
            select(func.count(City.id)).where(City.is_active.is_(True), City.deleted_at.is_(None))
        )
    ).scalar() or 0
    total_rides = (await db.execute(select(func.count(RideRequest.id)))).scalar() or 0
    rides_today = (
        await db.execute(
            select(func.count(RideRequest.id)).where(RideRequest.created_at >= today_start)
        )
    ).scalar() or 0

    return {
        "total_passengers": int(total_passengers),
        "total_captains": int(total_captains),
        "approved_captains": int(approved_captains),
        "active_cities": int(active_cities),
        "total_rides": int(total_rides),
        "rides_today": int(rides_today),
    }


def _extract_total_views(payload: dict[str, Any]) -> tuple[int, list[AnalyticsDailyItem]]:
    total = int(payload.get("total") or payload.get("total_utc") or 0)
    daily: list[AnalyticsDailyItem] = []
    for entry in payload.get("stats") or []:
        if not isinstance(entry, dict):
            continue
        day = str(entry.get("day") or "")
        daily_val = entry.get("daily")
        count = sum(daily_val) if isinstance(daily_val, list) else int(entry.get("count") or 0)
        if day:
            daily.append(AnalyticsDailyItem(day=day, count=int(count)))
    if total == 0 and daily:
        total = sum(d.count for d in daily)
    return total, daily


async def fetch_goatcounter_stats(
    site_base_url: str,
    api_token: str,
    days: int = 30,
) -> dict[str, Any]:
    """Query GoatCounter API v0 stats endpoints safely with Bearer token."""
    end_dt = datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(days=max(1, days))
    params = {
        "start": start_dt.strftime("%Y-%m-%dT00:00:00Z"),
        "end": end_dt.strftime("%Y-%m-%dT23:59:59Z"),
    }
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=12.0) as client:
        hits_resp = await client.get(
            f"{site_base_url}/api/v0/stats/hits",
            params={**params, "limit": 15},
            headers=headers,
        )
        if hits_resp.status_code in (401, 403):
            return {
                "connected": False,
                "error": "GoatCounter rejected the API token. Verify it has 'Stats (read)' permission.",
                "total_pageviews": 0,
                "total_visitors": 0,
                "top_pages": [],
                "browsers": [],
                "daily_stats": [],
            }
        if hits_resp.status_code >= 400:
            return {
                "connected": False,
                "error": f"GoatCounter returned HTTP {hits_resp.status_code}. Check your site code.",
                "total_pageviews": 0,
                "total_visitors": 0,
                "top_pages": [],
                "browsers": [],
                "daily_stats": [],
            }

        hits_data = hits_resp.json()

        total_resp = await client.get(
            f"{site_base_url}/api/v0/stats/total",
            params=params,
            headers=headers,
        )
        total_data = total_resp.json() if total_resp.status_code == 200 else {}

        browser_resp = await client.get(
            f"{site_base_url}/api/v0/stats/browsers",
            params={**params, "limit": 8},
            headers=headers,
        )
        if browser_resp.status_code == 404:
            browser_resp = await client.get(
                f"{site_base_url}/api/v0/stats/browser",
                params={**params, "limit": 8},
                headers=headers,
            )
        browser_data = browser_resp.json() if browser_resp.status_code == 200 else {}

    top_pages: list[AnalyticsTopPageItem] = []
    raw_hits = hits_data.get("hits") if isinstance(hits_data, dict) else hits_data
    for item in raw_hits or []:
        if not isinstance(item, dict):
            continue
        top_pages.append(
            AnalyticsTopPageItem(
                path=str(item.get("path") or "/"),
                title=str(item.get("title") or item.get("path") or "/"),
                count=int(item.get("count") or 0),
            )
        )

    total_pageviews, daily_stats = _extract_total_views(
        total_data if isinstance(total_data, dict) else {}
    )
    if total_pageviews == 0 and isinstance(hits_data, dict):
        total_pageviews = int(hits_data.get("total") or sum(p.count for p in top_pages))
    total_visitors = int(
        (total_data.get("total_events") if isinstance(total_data, dict) else 0)
        or (hits_data.get("total_events") if isinstance(hits_data, dict) else 0)
        or total_pageviews
    )

    browsers: list[AnalyticsBrowserItem] = []
    raw_browsers = browser_data.get("stats") if isinstance(browser_data, dict) else browser_data
    for item in raw_browsers or []:
        if not isinstance(item, dict):
            continue
        browsers.append(
            AnalyticsBrowserItem(
                name=str(item.get("name") or item.get("id") or "Other"),
                count=int(item.get("count") or 0),
            )
        )

    return {
        "connected": True,
        "error": None,
        "total_pageviews": total_pageviews,
        "total_visitors": total_visitors,
        "top_pages": top_pages,
        "browsers": browsers,
        "daily_stats": daily_stats,
    }


async def list_public_service_cities(db: AsyncSession) -> list[PublicServiceCityItem]:
    """Return live operational cities and their active non-restricted service areas."""
    cities = (
        await db.execute(
            select(City)
            .where(City.deleted_at.is_(None))
            .order_by(City.name.asc())
        )
    ).scalars().all()

    if not cities:
        return []

    city_ids = [c.id for c in cities]
    zone_rows = (
        await db.execute(
            select(ServiceZone.city_id, ServiceZone.name)
            .where(
                ServiceZone.city_id.in_(city_ids),
                ServiceZone.deleted_at.is_(None),
                ServiceZone.is_active.is_(True),
                ServiceZone.zone_type != ZoneType.restricted,
                or_(
                    ServiceZone.allows_pickup.is_(True),
                    ServiceZone.allows_dropoff.is_(True),
                ),
            )
            .order_by(ServiceZone.name.asc())
        )
    ).all()

    areas_by_city: dict[Any, list[str]] = {}
    for cid, zname in zone_rows:
        areas_by_city.setdefault(cid, []).append(zname)

    active_items: list[PublicServiceCityItem] = []
    upcoming_items: list[PublicServiceCityItem] = []

    for c in cities:
        is_operational = bool(c.is_active and c.is_operationally_authorized)
        is_newly_planned = bool(
            not c.is_active and not c.is_operationally_authorized and c.authorized_at is None
        )
        if not is_operational and not is_newly_planned:
            # Paused or revoked by admin -> do not advertise as currently serving
            continue

        areas = areas_by_city.get(c.id, [])
        item = PublicServiceCityItem(
            id=str(c.id),
            name=c.name,
            state=c.state,
            slug=c.slug,
            status="Active" if is_operational else "Coming Soon",
            is_active=bool(c.is_active),
            is_operationally_authorized=bool(c.is_operationally_authorized),
            operating_hours_start=c.operating_hours_start,
            operating_hours_end=c.operating_hours_end,
            active_areas=areas,
            active_zones_count=len(areas),
        )
        if is_operational:
            active_items.append(item)
        else:
            upcoming_items.append(item)

    return [*active_items, *upcoming_items]
