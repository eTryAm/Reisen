"""
Provider-agnostic push delivery primitives, hashing, SSRF validation, and payload sanitization.
"""

from dataclasses import dataclass, field
import enum
import hashlib
import ipaddress
from typing import Any, Optional, Protocol
from urllib.parse import urlparse

ALLOWED_WEB_PUSH_EXACT_HOSTS = frozenset(
    {
        "fcm.googleapis.com",
        "android.googleapis.com",
        "updates.push.services.mozilla.com",
    }
)
ALLOWED_WEB_PUSH_SUFFIXES = (
    ".push.apple.com",
    ".notify.windows.com",
    ".push.services.mozilla.com",
)

# Forbidden keys stripped from push payloads to prevent secret/PII leakage on lock screens.
FORBIDDEN_PAYLOAD_KEYS = frozenset(
    {
        "otp",
        "pin",
        "start_otp",
        "ride_otp",
        "phone",
        "mobile",
        "mobile_number",
        "passenger_phone",
        "captain_phone",
        "password",
        "access_token",
        "refresh_token",
        "token",
        "push_token",
        "authorization",
        "p256dh",
        "auth_secret",
        "endpoint",
        "endpoint_or_token",
    }
)


class DeliveryOutcome(str, enum.Enum):
    provider_accepted = "provider_accepted"
    permanent_invalid = "permanent_invalid"
    transient_retry = "transient_retry"
    config_error = "config_error"


@dataclass(frozen=True)
class PushMessage:
    token: str
    title: str
    body: str
    data: dict[str, str] = field(default_factory=dict)
    priority: str = "high"
    ttl_seconds: int = 120
    collapse_tag: str = ""
    android_package: Optional[str] = None
    p256dh: Optional[str] = None
    auth_secret: Optional[str] = None


@dataclass(frozen=True)
class DeliveryResult:
    outcome: DeliveryOutcome
    provider_message_id: Optional[str] = None
    http_status: Optional[int] = None
    error_code: Optional[str] = None
    revoke_subscription: bool = False


class PushProvider(Protocol):
    async def send(self, message: PushMessage) -> DeliveryResult: ...


def hash_push_token(raw_token: str) -> str:
    """Return lowercase SHA-256 hex digest of an endpoint or registration token."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def mask_token_hash(token_sha256: str) -> str:
    """Return short non-reversible identifier safe for structured logs."""
    return (token_sha256 or "")[:12]


def validate_web_push_endpoint(raw_url: str) -> str:
    """
    Strict SSRF guard for deferred Web Push subscription endpoints.

    Allows HTTPS URLs on port 443 (or omitted) targeting verified browser push
    service hostnames only; rejects credentials, IP literals, private targets,
    control characters, and arbitrary hosts.
    """
    url = (raw_url or "").strip()
    if not url or any(ord(ch) < 33 or ord(ch) == 127 for ch in url):
        raise ValueError("Invalid Web Push endpoint URL")

    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise ValueError("Web Push endpoint must use HTTPS")
    if parsed.username or parsed.password:
        raise ValueError("Web Push endpoint must not contain credentials")
    if parsed.port not in (None, 443):
        raise ValueError("Web Push endpoint must use default HTTPS port 443")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("Web Push endpoint is missing a hostname")

    # Reject any raw IPv4/IPv6 literal (including loopback/private/metadata IPs).
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise ValueError("Web Push endpoint must not be an IP address")

    if hostname == "localhost" or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise ValueError("Web Push endpoint host is not allowed")

    allowed = hostname in ALLOWED_WEB_PUSH_EXACT_HOSTS or any(
        hostname.endswith(suffix) and len(hostname) > len(suffix)
        for suffix in ALLOWED_WEB_PUSH_SUFFIXES
    )
    if not allowed:
        raise ValueError("Web Push endpoint host is not an allowlisted push service")

    if not parsed.path or parsed.path == "/":
        raise ValueError("Web Push endpoint must include a subscription path")

    return url


def sanitize_push_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Strip sensitive/PII keys recursively from push payloads before persistence or send.
    """
    clean: dict[str, Any] = {}
    for key, value in (payload or {}).items():
        key_str = str(key)
        if key_str.lower() in FORBIDDEN_PAYLOAD_KEYS:
            continue
        if isinstance(value, dict):
            nested = sanitize_push_payload(value)
            if nested:
                clean[key_str] = nested
        elif isinstance(value, (str, int, float, bool)) or value is None:
            clean[key_str] = value
        else:
            clean[key_str] = str(value)
    return clean
