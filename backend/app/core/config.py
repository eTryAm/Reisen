"""
Application configuration loaded from environment variables.

We use Pydantic Settings to validate config at startup.
Every secret is read from the environment — never hardcoded.
"""

from functools import lru_cache
import ipaddress
from typing import List, Literal, Optional
from urllib.parse import urlparse
from pydantic import field_validator, AnyHttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Reisen"
    ENVIRONMENT: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Security & Cookies
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 90
    COOKIE_SECURE: Optional[bool] = None
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"

    # Google Sign-In (OAuth 2.0 / Google Identity Services)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CERTS_URL: str = "https://www.googleapis.com/oauth2/v3/certs"

    # Database
    DATABASE_URL: str         # async (asyncpg)
    SYNC_DATABASE_URL: str = ""    # sync (psycopg2) for Alembic; derived from DATABASE_URL when omitted

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # OpenStreetMap / Geoapify / OpenRouteService Mapping & Tracking
    MAPS_PROVIDER: Literal["auto", "geoapify_ors", "osm", "dev"] = "auto"
    GEOAPIFY_API_KEY: str = ""
    OPENROUTESERVICE_API_KEY: str = ""
    OPENROUTESERVICE_BASE_URL: str = "https://api.heigit.org/openrouteservice/v2"
    # ORS standard v2 exposes driving-car/driving-hgv/cycling-*/foot-*; no dedicated motorcycle profile.
    OPENROUTESERVICE_PROFILE: str = "driving-car"
    MAP_TILE_URL: str = ""
    MAP_TILE_ATTRIBUTION: str = "&copy; OpenStreetMap contributors"
    MAPS_CACHE_TTL_SEARCH_SECONDS: int = 600
    MAPS_CACHE_TTL_REVERSE_SECONDS: int = 3600
    MAPS_CACHE_TTL_ROUTE_SECONDS: int = 900
    MAPS_RATE_LIMIT_PER_MINUTE: int = 60
    ROUTES_RATE_LIMIT_PER_MINUTE: int = 30
    CAPTAIN_LOCATION_INTERVAL_SECONDS: int = 8
    CAPTAIN_LOCATION_MIN_MOVE_METERS: float = 25.0
    CAPTAIN_LOCATION_DB_WRITE_SECONDS: int = 20
    CAPTAIN_LOCATION_STALE_SECONDS: int = 45
    MAX_CAPTAIN_SPEED_KMH: float = 160.0

    # OTP & Notification Delivery (disabled until credentials + template/DLT are supplied)
    OTP_PROVIDER: Literal[
        "disabled", "development", "fast2sms", "fast2sms_whatsapp", "msg91", "twilio"
    ] = "disabled"
    # Legacy alias kept backward-compatible for existing configs/tests; overrides OTP_PROVIDER when set.
    SMS_PROVIDER: Optional[
        Literal["disabled", "development", "twilio", "msg91", "fast2sms", "fast2sms_whatsapp"]
    ] = None
    SMS_API_KEY: str = ""
    DLT_ENTITY_ID: str = ""
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""
    MSG91_AUTH_KEY: str = ""
    MSG91_TEMPLATE_ID: str = ""
    MSG91_SENDER_ID: str = "REISEN"
    FAST2SMS_API_KEY: str = ""
    FAST2SMS_SENDER_ID: str = ""
    FAST2SMS_TEMPLATE_ID: str = ""
    FAST2SMS_ROUTE: Literal["dlt", "otp", "q"] = "dlt"
    FAST2SMS_WHATSAPP_PHONE_NUMBER_ID: str = ""
    FAST2SMS_WHATSAPP_MESSAGE_ID: str = ""
    FAST2SMS_WHATSAPP_TEMPLATE_NAME: str = ""
    FAST2SMS_WHATSAPP_LANGUAGE: str = "en"
    FAST2SMS_WHATSAPP_API_VERSION: str = "v26.0"
    FAST2SMS_WHATSAPP_INCLUDE_BUTTON_OTP: bool = True
    OTP_EXPIRE_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 3
    OTP_RATE_LIMIT_PER_HOUR: int = 5
    RIDE_EXPIRY_SWEEP_SECONDS: int = 15

    # File uploads & Media Storage (Local disk or optional Supabase Storage)
    MAX_FILE_SIZE_MB: int = 10
    UPLOAD_DIR: str = "uploads"
    MEDIA_STORAGE_BACKEND: Literal["auto", "local", "supabase"] = "auto"
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_RENTAL_MEDIA_BUCKET: str = "reisen-rental-media"
    SUPABASE_PROVIDER_DOCS_BUCKET: str = "reisen-provider-docs"

    # Optional SMTP Email Delivery (provider activation links & rental notifications)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    FRONTEND_PUBLIC_URL: str = "https://reisen.youthempowerment.in"

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        origins: List[str] = []
        for raw in self.CORS_ORIGINS.split(","):
            cleaned = raw.strip().strip('"').strip("'").rstrip("/")
            if cleaned:
                origins.append(cleaned)
        return origins

    # Support & Public Analytics (GoatCounter)
    SUPPORT_PHONE: str = "+91-9999999999"
    SUPPORT_EMAIL: str = "support@reisen.in"
    GOATCOUNTER_SITE_CODE: str = ""
    GOATCOUNTER_API_TOKEN: str = ""
    ANALYTICS_VIEWER_PASSWORD: str = ""

    # Push Notifications (Hybrid: both providers disabled by default)
    FCM_ENABLED: bool = False
    WEB_PUSH_ENABLED: bool = False
    PUSH_ENVIRONMENT: Literal["development", "preview", "production"] = "development"
    FCM_PROJECT_ID: str = ""
    FCM_SERVICE_ACCOUNT_JSON: str = ""
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = ""
    VAPID_KEY_ID: str = ""
    PUSH_ALLOWED_CUSTOMER_ORIGINS: str = "https://reisen.youthempowerment.in"
    PUSH_ALLOWED_CAPTAIN_ORIGINS: str = (
        "https://captain.reisen.youthempowerment.in,https://reisen.youthempowerment.in"
    )
    ADMIN_ALLOWED_ORIGINS: str = "https://reisen.youthempowerment.in"
    PUSH_OUTBOX_POLL_SECONDS: float = 1.0
    PUSH_OUTBOX_BATCH_SIZE: int = 20
    PUSH_OUTBOX_MAX_CONCURRENCY: int = 10
    PUSH_OUTBOX_LEASE_SECONDS: int = 60
    PUSH_HTTP_TIMEOUT_SECONDS: float = 5.0
    PUSH_HTTP_CONNECT_TIMEOUT_SECONDS: float = 2.0

    # WebSocket Origin Protection:
    # - Production rejects missing Origin and forbids WS_ALLOW_MISSING_ORIGIN=true.
    # - Non-production (development/testing) permits missing Origin for local tooling/tests.
    # - Legitimate non-browser/native clients must use a dedicated authenticated ticket/header
    #   handshake rather than enabling a global missing-Origin exception.
    WS_ALLOW_MISSING_ORIGIN: bool = False

    @property
    def push_allowed_customer_origins_list(self) -> List[str]:
        return [
            raw.strip().strip('"').strip("'").rstrip("/").lower()
            for raw in self.PUSH_ALLOWED_CUSTOMER_ORIGINS.split(",")
            if raw.strip().strip('"').strip("'")
        ]

    @property
    def push_allowed_captain_origins_list(self) -> List[str]:
        return [
            raw.strip().strip('"').strip("'").rstrip("/").lower()
            for raw in self.PUSH_ALLOWED_CAPTAIN_ORIGINS.split(",")
            if raw.strip().strip('"').strip("'")
        ]

    @property
    def admin_allowed_origins_list(self) -> List[str]:
        return [
            raw.strip().strip('"').strip("'").rstrip("/").lower()
            for raw in self.ADMIN_ALLOWED_ORIGINS.split(",")
            if raw.strip().strip('"').strip("'")
        ]

    @property
    def effective_otp_provider(self) -> str:
        legacy = (self.SMS_PROVIDER or "").strip().lower()
        if legacy:
            return legacy
        return (self.OTP_PROVIDER or "disabled").strip().lower()

    @property
    def effective_cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.is_production

    @property
    def google_client_ids(self) -> List[str]:
        ids: List[str] = []
        for raw in (self.GOOGLE_CLIENT_ID or "").split(","):
            cleaned = raw.strip().strip('"').strip("'")
            if cleaned and not _is_placeholder_secret(cleaned):
                ids.append(cleaned)
        return ids

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT == "development"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"


@lru_cache()
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


def _is_placeholder_secret(val: str) -> bool:
    low = (val or "").strip().lower()
    return (
        not low
        or "replace_with" in low
        or "dev-secret-key" in low
        or "changeme" in low
        or "your-" in low
    )


def _validate_production_origin_list(name: str, origins: List[str], errors: list[str]) -> None:
    """Validate production origin allowlists fail closed on unsafe entries."""
    if not origins:
        errors.append(f"{name} must contain at least one explicit HTTPS origin in production")
        return
    for raw in origins:
        val = (raw or "").strip().lower().rstrip("/")
        if "*" in val:
            errors.append(f"{name} cannot contain wildcard '*' entries in production")
            continue
        parsed = urlparse(val)
        if parsed.scheme != "https":
            errors.append(f"{name} must use HTTPS origins only in production")
            continue
        if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
            errors.append(f"{name} must contain bare HTTPS origins without credentials or paths")
            continue
        hostname = (parsed.hostname or "").strip().lower().rstrip(".")
        if not hostname:
            errors.append(f"{name} contains an origin with no hostname")
            continue
        is_loopback_ip = False
        try:
            ip = ipaddress.ip_address(hostname)
            is_loopback_ip = ip.is_loopback or ip.is_unspecified
        except ValueError:
            pass
        if (
            is_loopback_ip
            or hostname == "localhost"
            or hostname.endswith(".localhost")
            or hostname.endswith(".local")
            or hostname.endswith(".internal")
        ):
            errors.append(f"{name} cannot contain localhost or loopback origins in production")


def validate_production_settings(settings: Settings) -> None:
    """Fail fast on insecure or unconfigured runtime settings when ENVIRONMENT=production."""
    if not settings.is_production:
        return

    errors: list[str] = []
    if len(settings.SECRET_KEY.strip()) < 32 or _is_placeholder_secret(settings.SECRET_KEY):
        errors.append("SECRET_KEY must be a non-placeholder random string of at least 32 characters")

    otp_provider = settings.effective_otp_provider
    if otp_provider == "development":
        errors.append(
            "OTP_PROVIDER / SMS_PROVIDER=development is forbidden in production "
            "(use 'disabled' until credentials and Indian DLT are ready, or configure fast2sms, msg91, or twilio)"
        )

    if settings.MAPS_PROVIDER == "dev":
        errors.append("MAPS_PROVIDER=dev is forbidden in production (configure geoapify_ors or auto)")

    if settings.MAPS_PROVIDER in ("auto", "geoapify_ors", "osm"):
        if _is_placeholder_secret(settings.GEOAPIFY_API_KEY):
            errors.append("GEOAPIFY_API_KEY is required in production for OpenStreetMap geocoding/autocomplete")
        if _is_placeholder_secret(settings.OPENROUTESERVICE_API_KEY):
            errors.append("OPENROUTESERVICE_API_KEY is required in production for road routing")
        tile_url = (settings.MAP_TILE_URL or "").strip()
        if _is_placeholder_secret(tile_url):
            errors.append("MAP_TILE_URL is required in production (do not rely on unrestricted public OSM tiles)")
        elif "tile.openstreetmap.org" in tile_url.lower():
            errors.append("MAP_TILE_URL cannot point to the public tile.openstreetmap.org server in production")

    _validate_production_origin_list("CORS_ORIGINS", settings.cors_origins_list, errors)
    _validate_production_origin_list(
        "PUSH_ALLOWED_CUSTOMER_ORIGINS", settings.push_allowed_customer_origins_list, errors
    )
    _validate_production_origin_list(
        "PUSH_ALLOWED_CAPTAIN_ORIGINS", settings.push_allowed_captain_origins_list, errors
    )
    _validate_production_origin_list(
        "ADMIN_ALLOWED_ORIGINS", settings.admin_allowed_origins_list, errors
    )
    if settings.PUSH_ENVIRONMENT != "production":
        errors.append(
            "PUSH_ENVIRONMENT must be set to 'production' when ENVIRONMENT=production"
        )
    if settings.WS_ALLOW_MISSING_ORIGIN:
        errors.append("WS_ALLOW_MISSING_ORIGIN cannot be true when ENVIRONMENT=production")
    if not settings.effective_cookie_secure:
        errors.append("COOKIE_SECURE cannot be false when ENVIRONMENT=production")

    if settings.FCM_ENABLED:
        if _is_placeholder_secret(settings.FCM_SERVICE_ACCOUNT_JSON):
            errors.append("FCM_SERVICE_ACCOUNT_JSON is required when FCM_ENABLED=true in production")
        else:
            from app.services.push.fcm_adapter import validate_fcm_service_account_json

            try:
                validate_fcm_service_account_json(
                    settings.FCM_SERVICE_ACCOUNT_JSON, settings.FCM_PROJECT_ID
                )
            except ValueError as exc:
                errors.append(str(exc))

    if settings.WEB_PUSH_ENABLED:
        if (
            _is_placeholder_secret(settings.VAPID_PUBLIC_KEY)
            or _is_placeholder_secret(settings.VAPID_PRIVATE_KEY)
            or _is_placeholder_secret(settings.VAPID_SUBJECT)
        ):
            errors.append(
                "VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, and VAPID_SUBJECT are required when WEB_PUSH_ENABLED=true in production"
            )
        else:
            from app.services.push.web_push_adapter import validate_vapid_settings

            try:
                validate_vapid_settings(
                    public_key=settings.VAPID_PUBLIC_KEY,
                    private_key=settings.VAPID_PRIVATE_KEY,
                    subject=settings.VAPID_SUBJECT,
                    key_id=settings.VAPID_KEY_ID,
                )
            except ValueError as exc:
                errors.append(str(exc))

    if errors:
        raise RuntimeError("Invalid production configuration: " + "; ".join(errors))
