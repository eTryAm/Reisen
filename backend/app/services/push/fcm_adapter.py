"""
Asynchronous Firebase Cloud Messaging (FCM HTTP v1) provider adapter.

Uses `google-auth` OAuth2 service-account credentials (never legacy FCM Server Keys)
and a shared `httpx.AsyncClient` with explicit connect/read timeouts and keep-alive
pooling. All outbound messages are sent as `data`-only payloads so Android
`FirebaseMessagingService` retains full control over notification channels, sound,
vibration, and silent cancellation.
"""

import asyncio
import base64
from datetime import datetime, timedelta, timezone
import json
import time
from typing import Any, Awaitable, Callable, Optional

import httpx
import structlog

from app.services.push.base import DeliveryOutcome, DeliveryResult, PushMessage

logger = structlog.get_logger()

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
FCM_ENDPOINT_TEMPLATE = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
TOKEN_REFRESH_BUFFER_SECONDS = 300
OAUTH_REFRESH_DEFAULT_TIMEOUT = (2.0, 5.0)
REQUIRED_SERVICE_ACCOUNT_FIELDS = ("type", "client_email", "private_key", "token_uri")


def _load_service_account_info(raw_json_or_b64: str) -> dict[str, Any]:
    raw = (raw_json_or_b64 or "").strip()
    if not raw:
        raise ValueError("FCM_SERVICE_ACCOUNT_JSON is not configured")
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    try:
        decoded = base64.b64decode(raw, validate=True).decode("utf-8")
        parsed = json.loads(decoded)
        if isinstance(parsed, dict):
            return parsed
    except Exception as exc:
        raise ValueError("FCM_SERVICE_ACCOUNT_JSON must be valid JSON or base64-encoded JSON") from exc
    raise ValueError("FCM_SERVICE_ACCOUNT_JSON must decode to a JSON object")


def validate_fcm_service_account_json(
    raw_json_or_b64: str,
    configured_project_id: str = "",
) -> str:
    """
    Validate FCM service-account JSON structure without logging or echoing secrets.
    Returns the resolved `project_id`.
    """
    info = _load_service_account_info(raw_json_or_b64)
    if str(info.get("type") or "").strip() != "service_account":
        raise ValueError("FCM_SERVICE_ACCOUNT_JSON must have type='service_account'")
    for key in REQUIRED_SERVICE_ACCOUNT_FIELDS:
        val = info.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"FCM_SERVICE_ACCOUNT_JSON is missing required field '{key}'")
    token_uri = info["token_uri"].strip().lower()
    if not token_uri.startswith("https://"):
        raise ValueError("FCM_SERVICE_ACCOUNT_JSON token_uri must use HTTPS")
    project_id = (configured_project_id or "").strip() or str(info.get("project_id") or "").strip()
    if not project_id:
        raise ValueError("FCM_PROJECT_ID or service-account project_id is required")
    return project_id


def _extract_fcm_error_info(response: httpx.Response) -> tuple[Optional[str], str]:
    """Return `(fcm_error_code, lowercase_message)` without leaking tokens."""
    try:
        body = response.json()
    except Exception:
        return None, ""

    err = body.get("error") if isinstance(body, dict) else None
    if not isinstance(err, dict):
        return None, ""

    message = str(err.get("message") or "").lower()
    details = err.get("details")
    if isinstance(details, list):
        for detail in details:
            if isinstance(detail, dict) and detail.get("errorCode"):
                return str(detail["errorCode"]).upper(), message
    status_str = err.get("status")
    return (str(status_str).upper() if status_str else None), message


class FcmHttpV1Adapter:
    """
    Async FCM HTTP v1 sender with:
    - Cached OAuth2 access tokens and single bounded retry after HTTP 401
    - Bounded timeout on synchronous `google-auth` token refreshes
    - Reusable shared `httpx.AsyncClient` with clean `aclose()` shutdown
    - Strict error classification and zero credential/token logging
    """

    def __init__(
        self,
        *,
        project_id: str = "",
        service_account_json: str = "",
        timeout_seconds: float = 5.0,
        connect_timeout_seconds: float = 2.0,
        oauth_refresh_timeout_seconds: Optional[float] = None,
        token_provider: Optional[Callable[[], Awaitable[tuple[str, float]]]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._configured_project_id = (project_id or "").strip()
        self._service_account_raw = service_account_json or ""
        self._project_id = self._configured_project_id
        self._connect_timeout = max(0.5, float(connect_timeout_seconds))
        self._read_timeout = max(0.5, float(timeout_seconds))
        self._oauth_refresh_timeout = (
            max(1.0, float(oauth_refresh_timeout_seconds))
            if oauth_refresh_timeout_seconds is not None
            else max(5.0, self._connect_timeout + self._read_timeout + 3.0)
        )
        self._timeout = httpx.Timeout(
            connect=self._connect_timeout,
            read=self._read_timeout,
            write=self._read_timeout,
            pool=self._connect_timeout,
        )
        self._token_provider = token_provider
        self._external_http_client = http_client
        self._owned_http_client: Optional[httpx.AsyncClient] = None
        self._client_lock = asyncio.Lock()
        self._credentials: Any = None
        self._cached_token: Optional[str] = None
        self._cached_expiry_ts: float = 0.0
        self._token_lock = asyncio.Lock()

    async def _get_http_client(self) -> httpx.AsyncClient:
        if self._external_http_client is not None:
            return self._external_http_client
        if self._owned_http_client is not None and not self._owned_http_client.is_closed:
            return self._owned_http_client
        async with self._client_lock:
            if self._owned_http_client is None or self._owned_http_client.is_closed:
                self._owned_http_client = httpx.AsyncClient(
                    timeout=self._timeout,
                    limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
                )
            return self._owned_http_client

    async def aclose(self) -> None:
        """Close the adapter-owned shared HTTP client (leaves caller-supplied clients open)."""
        async with self._client_lock:
            client = self._owned_http_client
            self._owned_http_client = None
        if client is not None and not client.is_closed:
            await client.aclose()

    @property
    def project_id(self) -> str:
        if not self._project_id and self._service_account_raw:
            self._project_id = validate_fcm_service_account_json(
                self._service_account_raw, self._configured_project_id
            )
        return self._project_id

    def _init_credentials_sync(self) -> Any:
        if self._credentials is not None:
            return self._credentials
        try:
            from google.oauth2 import service_account
        except ImportError as exc:
            raise RuntimeError(
                "google-auth package is required for FCM HTTP v1 authentication"
            ) from exc

        info = _load_service_account_info(self._service_account_raw)
        self._project_id = validate_fcm_service_account_json(
            self._service_account_raw, self._project_id
        )
        self._credentials = service_account.Credentials.from_service_account_info(
            info, scopes=[FCM_SCOPE]
        )
        return self._credentials

    def _refresh_credentials_sync(self) -> tuple[str, float]:
        from google.auth.transport.requests import Request as GoogleAuthRequest
        import requests

        creds = self._init_credentials_sync()
        default_timeout = (self._connect_timeout, self._read_timeout)

        class _BoundedSession(requests.Session):
            def request(self, *args, **kwargs):
                kwargs.setdefault("timeout", default_timeout)
                return super().request(*args, **kwargs)

        with _BoundedSession() as session:
            creds.refresh(GoogleAuthRequest(session=session))

        token = creds.token
        if not token:
            raise RuntimeError("FCM OAuth2 token refresh returned empty token")
        if creds.expiry is not None:
            exp = creds.expiry
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            expiry_ts = exp.timestamp()
        else:
            expiry_ts = (datetime.now(timezone.utc) + timedelta(minutes=55)).timestamp()
        return str(token), float(expiry_ts)

    async def _get_bearer_token(self) -> str:
        now_ts = time.time()
        if self._cached_token and (self._cached_expiry_ts - TOKEN_REFRESH_BUFFER_SECONDS) > now_ts:
            return self._cached_token

        async with self._token_lock:
            now_ts = time.time()
            if self._cached_token and (self._cached_expiry_ts - TOKEN_REFRESH_BUFFER_SECONDS) > now_ts:
                return self._cached_token

            if self._token_provider is not None:
                token, expiry_ts = await asyncio.wait_for(
                    self._token_provider(),
                    timeout=self._oauth_refresh_timeout,
                )
            else:
                token, expiry_ts = await asyncio.wait_for(
                    asyncio.to_thread(self._refresh_credentials_sync),
                    timeout=self._oauth_refresh_timeout,
                )
            if not token:
                raise RuntimeError("FCM OAuth2 token provider returned empty token")
            self._cached_token = str(token)
            self._cached_expiry_ts = float(expiry_ts)
            return self._cached_token

    async def _invalidate_bearer_token(self, failed_token: str) -> None:
        """Clear cached bearer only if it matches the rejected token (race-safe)."""
        async with self._token_lock:
            if self._cached_token == failed_token:
                self._cached_token = None
                self._cached_expiry_ts = 0.0

    def build_request_body(self, message: PushMessage) -> dict[str, Any]:
        """Build a data-only FCM HTTP v1 request body (all data values coerced to strings)."""
        data_map: dict[str, str] = {
            str(k): "" if v is None else str(v) for k, v in (message.data or {}).items()
        }
        if message.title:
            data_map.setdefault("title", message.title)
        if message.body:
            data_map.setdefault("body", message.body)
        if message.collapse_tag:
            data_map.setdefault("tag", message.collapse_tag)

        ttl = max(1, int(message.ttl_seconds))
        android_cfg: dict[str, Any] = {
            "priority": "HIGH" if message.priority == "high" else "NORMAL",
            "ttl": f"{ttl}s",
        }
        if message.collapse_tag:
            android_cfg["collapse_key"] = message.collapse_tag[:64]

        return {
            "message": {
                "token": message.token,
                "data": data_map,
                "android": android_cfg,
            }
        }

    def _classify_response(self, response: httpx.Response) -> DeliveryResult:
        status_code = response.status_code
        if 200 <= status_code < 300:
            msg_id: Optional[str] = None
            try:
                body = response.json()
                if isinstance(body, dict) and body.get("name"):
                    msg_id = str(body["name"])
            except Exception:
                msg_id = None
            return DeliveryResult(
                outcome=DeliveryOutcome.provider_accepted,
                provider_message_id=msg_id,
                http_status=status_code,
            )

        error_code, error_msg = _extract_fcm_error_info(response)

        if status_code == 404 or error_code == "UNREGISTERED":
            return DeliveryResult(
                outcome=DeliveryOutcome.permanent_invalid,
                http_status=status_code,
                error_code=error_code or "UNREGISTERED",
                revoke_subscription=True,
            )

        if error_code == "SENDER_ID_MISMATCH":
            return DeliveryResult(
                outcome=DeliveryOutcome.permanent_invalid,
                http_status=status_code,
                error_code="SENDER_ID_MISMATCH",
                revoke_subscription=True,
            )

        if status_code in (401, 403):
            return DeliveryResult(
                outcome=DeliveryOutcome.config_error,
                http_status=status_code,
                error_code=error_code or f"http_{status_code}",
                revoke_subscription=False,
            )

        if status_code == 400:
            is_bad_token = (
                error_code == "INVALID_ARGUMENT"
                and "registration token" in error_msg
            )
            return DeliveryResult(
                outcome=(
                    DeliveryOutcome.permanent_invalid
                    if is_bad_token
                    else DeliveryOutcome.config_error
                ),
                http_status=status_code,
                error_code=error_code or "INVALID_ARGUMENT",
                revoke_subscription=is_bad_token,
            )

        if status_code in (429, 500, 502, 503, 504) or error_code in (
            "QUOTA_EXCEEDED",
            "UNAVAILABLE",
            "INTERNAL",
        ):
            return DeliveryResult(
                outcome=DeliveryOutcome.transient_retry,
                http_status=status_code,
                error_code=error_code or f"http_{status_code}",
                revoke_subscription=False,
            )

        return DeliveryResult(
            outcome=DeliveryOutcome.config_error,
            http_status=status_code,
            error_code=error_code or f"http_{status_code}",
            revoke_subscription=False,
        )

    async def send(self, message: PushMessage) -> DeliveryResult:
        try:
            proj_id = self.project_id
            if not proj_id:
                return DeliveryResult(
                    outcome=DeliveryOutcome.config_error,
                    error_code="missing_project_id",
                    revoke_subscription=False,
                )
        except Exception as exc:
            logger.warning("FCM credential validation failed", error_type=type(exc).__name__)
            return DeliveryResult(
                outcome=DeliveryOutcome.config_error,
                error_code="credential_error",
                revoke_subscription=False,
            )

        url = FCM_ENDPOINT_TEMPLATE.format(project_id=proj_id)
        payload = self.build_request_body(message)
        client = await self._get_http_client()

        for attempt in range(2):
            try:
                bearer = await self._get_bearer_token()
            except Exception as exc:
                logger.warning("FCM credential acquisition failed", error_type=type(exc).__name__)
                return DeliveryResult(
                    outcome=DeliveryOutcome.config_error,
                    error_code="credential_error",
                    revoke_subscription=False,
                )

            headers = {
                "Authorization": f"Bearer {bearer}",
                "Content-Type": "application/json; charset=utf-8",
            }

            try:
                response = await client.post(
                    url, json=payload, headers=headers, timeout=self._timeout
                )
            except httpx.ConnectTimeout:
                return DeliveryResult(
                    outcome=DeliveryOutcome.transient_retry,
                    error_code="connect_timeout",
                    revoke_subscription=False,
                )
            except httpx.TimeoutException:
                return DeliveryResult(
                    outcome=DeliveryOutcome.transient_retry,
                    error_code="timeout",
                    revoke_subscription=False,
                )
            except httpx.RequestError:
                return DeliveryResult(
                    outcome=DeliveryOutcome.transient_retry,
                    error_code="network_error",
                    revoke_subscription=False,
                )

            if response.status_code == 401:
                await self._invalidate_bearer_token(bearer)
                if attempt == 0:
                    logger.warning("FCM OAuth token rejected (401); refreshing once")
                    continue

            return self._classify_response(response)

        return DeliveryResult(
            outcome=DeliveryOutcome.config_error,
            http_status=401,
            error_code="UNAUTHENTICATED",
            revoke_subscription=False,
        )
