"""Schemas for dynamic site contact/branding settings and GoatCounter analytics."""

from datetime import datetime
import re
from typing import Any, List, Optional
from urllib.parse import urlparse
from pydantic import BaseModel, Field, field_validator


def normalize_goatcounter_site_code(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    cleaned = raw.strip().rstrip("/")
    if not cleaned:
        return None
    if cleaned.endswith("/count"):
        cleaned = cleaned[:-6].rstrip("/")
    if cleaned.startswith(("http://", "https://")):
        parsed = urlparse(cleaned)
        if not parsed.netloc:
            raise ValueError("Enter a valid GoatCounter site code (e.g. 'reisen') or https:// URL")
        return f"{parsed.scheme}://{parsed.netloc}".lower()
    if re.match(r"^[a-zA-Z0-9][a-zA-Z0-9-]{0,62}$", cleaned):
        return cleaned.lower()
    if re.match(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", cleaned):
        return f"https://{cleaned.lower()}"
    raise ValueError("Enter your GoatCounter code (e.g. 'reisen') or full https:// URL")


def _clean_optional_url(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        raise ValueError("URL must start with https:// or http://")
    return cleaned


class PublicSiteConfigResponse(BaseModel):
    brand_name: str
    company_name: str
    support_phone: str
    support_email: str
    whatsapp_support_url: Optional[str] = None
    hero_badge_text: str
    hero_title: str
    hero_subtitle: str
    footer_tagline: str
    footer_note: str
    analytics_enabled: bool
    goatcounter_url: Optional[str] = None
    analytics_password_configured: bool = False


class AdminSiteSettingsResponse(PublicSiteConfigResponse):
    goatcounter_site_code: Optional[str] = None
    has_goatcounter_api_token: bool = False
    goatcounter_token_hint: Optional[str] = None
    has_analytics_password: bool = False
    updated_at: Optional[datetime] = None


class AdminSiteSettingsUpdate(BaseModel):
    brand_name: Optional[str] = Field(None, min_length=1, max_length=80)
    company_name: Optional[str] = Field(None, min_length=1, max_length=160)
    support_phone: Optional[str] = Field(None, min_length=5, max_length=40)
    support_email: Optional[str] = Field(None, min_length=4, max_length=255)
    whatsapp_support_url: Optional[str] = None

    hero_badge_text: Optional[str] = Field(None, min_length=2, max_length=120)
    hero_title: Optional[str] = Field(None, min_length=2, max_length=180)
    hero_subtitle: Optional[str] = Field(None, min_length=5, max_length=600)
    footer_tagline: Optional[str] = Field(None, min_length=5, max_length=400)
    footer_note: Optional[str] = Field(None, min_length=2, max_length=160)

    analytics_enabled: Optional[bool] = None
    goatcounter_site_code: Optional[str] = None
    goatcounter_api_token: Optional[str] = Field(None, max_length=512)
    clear_goatcounter_api_token: bool = False
    analytics_password: Optional[str] = Field(None, min_length=6, max_length=128)

    @field_validator("support_email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned):
            raise ValueError("Invalid support email address")
        return cleaned

    @field_validator("whatsapp_support_url")
    @classmethod
    def validate_whatsapp_url(cls, v: Optional[str]) -> Optional[str]:
        return _clean_optional_url(v)

    @field_validator("goatcounter_site_code")
    @classmethod
    def validate_goatcounter(cls, v: Optional[str]) -> Optional[str]:
        return normalize_goatcounter_site_code(v)


class AnalyticsUnlockRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class AnalyticsUnlockResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int = 28800


class AnalyticsTopPageItem(BaseModel):
    path: str
    title: str
    count: int


class AnalyticsBrowserItem(BaseModel):
    name: str
    count: int


class AnalyticsDailyItem(BaseModel):
    day: str
    count: int


class AnalyticsSummaryResponse(BaseModel):
    days: int
    goatcounter_configured: bool
    goatcounter_api_connected: bool
    goatcounter_url: Optional[str] = None
    goatcounter_error: Optional[str] = None
    total_pageviews: int = 0
    total_visitors: int = 0
    top_pages: List[AnalyticsTopPageItem] = []
    browsers: List[AnalyticsBrowserItem] = []
    daily_stats: List[AnalyticsDailyItem] = []
    platform_metrics: dict[str, Any] = {}


class PublicServiceCityItem(BaseModel):
    id: str
    name: str
    state: str
    slug: str
    status: str
    is_active: bool
    is_operationally_authorized: bool
    operating_hours_start: Optional[str] = None
    operating_hours_end: Optional[str] = None
    active_areas: List[str] = []
    active_zones_count: int = 0
