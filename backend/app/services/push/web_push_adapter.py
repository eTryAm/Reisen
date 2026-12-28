"""
Asynchronous VAPID Web Push provider adapter (RFC 8292 + RFC 8291 `aes128gcm`).

Implemented directly with `cryptography` and `httpx.AsyncClient` (zero extra
dependencies, non-blocking async I/O, shared keep-alive connection pool).

Security notes:
- Re-validates subscription endpoints via `validate_web_push_endpoint()` before send
  (defense-in-depth SSRF protection) and disables HTTP redirect following.
- Never logs private keys, VAPID JWTs, subscription endpoints, `p256dh`, `auth_secret`,
  or notification payload contents.
- Uses static error messages so credential material is never echoed in exceptions.
"""

import asyncio
import base64
import hashlib
import json
import os
import re
import struct
import time
from typing import Any, Optional
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
import httpx
import structlog

from app.services.push.base import (
    DeliveryOutcome,
    DeliveryResult,
    PushMessage,
    validate_web_push_endpoint,
)

logger = structlog.get_logger()

DEFAULT_RECORD_SIZE = 4096
# RFC 8188 single-record limit: rs - 16-byte GCM tag - 1-byte delimiter (0x02) - 1 safety byte.
MAX_PLAINTEXT_BYTES = DEFAULT_RECORD_SIZE - 18
DEFAULT_VAPID_EXP_SECONDS = 12 * 3600
MAX_VAPID_EXP_SECONDS = 24 * 3600
_TOPIC_SAFE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise ValueError("Empty base64url value")
    padding = "=" * (-len(cleaned) % 4)
    return base64.urlsafe_b64decode((cleaned + padding).encode("ascii"))


def _load_vapid_public_key_bytes(raw_public_key: str) -> bytes:
    """Decode and validate an uncompressed P-256 VAPID public key (65 bytes, prefix 0x04)."""
    cleaned = (raw_public_key or "").strip()
    if not cleaned:
        raise ValueError("VAPID_PUBLIC_KEY is not configured")
    try:
        key_bytes = _b64url_decode(cleaned)
    except Exception as exc:
        raise ValueError("VAPID_PUBLIC_KEY must be valid base64url") from exc
    if len(key_bytes) != 65 or key_bytes[0] != 0x04:
        raise ValueError("VAPID_PUBLIC_KEY must be a 65-byte uncompressed P-256 public key")
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), key_bytes)
    except Exception as exc:
        raise ValueError("VAPID_PUBLIC_KEY is not a valid P-256 point") from exc
    return key_bytes


def _load_vapid_private_key(raw_private_key: str) -> ec.EllipticCurvePrivateKey:
    """
    Load an EC P-256 VAPID private key from either:
    - Raw 32-byte base64url scalar (standard `web-push` / `py_vapid` format), or
    - PEM (literal or base64-encoded PKCS#8 / SEC1 EC private key).
    """
    cleaned = (raw_private_key or "").strip()
    if not cleaned:
        raise ValueError("VAPID_PRIVATE_KEY is not configured")

    # Normalize literal `\n` escapes often present in single-line env vars.
    pem_candidate = cleaned.replace("\\n", "\n")
    if "BEGIN " in pem_candidate:
        try:
            key = serialization.load_pem_private_key(
                pem_candidate.encode("utf-8"), password=None
            )
        except Exception as exc:
            raise ValueError("VAPID_PRIVATE_KEY PEM could not be parsed") from exc
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise ValueError("VAPID_PRIVATE_KEY must be an EC P-256 private key")
        return key

    try:
        raw_bytes = _b64url_decode(cleaned)
    except Exception as exc:
        raise ValueError("VAPID_PRIVATE_KEY must be base64url or PEM") from exc

    if len(raw_bytes) == 32:
        try:
            private_value = int.from_bytes(raw_bytes, "big")
            return ec.derive_private_key(private_value, ec.SECP256R1())
        except Exception as exc:
            raise ValueError("VAPID_PRIVATE_KEY scalar is invalid") from exc

    # Support base64-encoded PEM as a fallback.
    try:
        decoded_text = raw_bytes.decode("utf-8")
        if "BEGIN " in decoded_text:
            key = serialization.load_pem_private_key(
                decoded_text.encode("utf-8"), password=None
            )
            if isinstance(key, ec.EllipticCurvePrivateKey) and isinstance(
                key.curve, ec.SECP256R1
            ):
                return key
    except Exception:
        pass

    raise ValueError("VAPID_PRIVATE_KEY must be a 32-byte P-256 scalar or P-256 PEM")


def _validate_vapid_subject(subject: str) -> str:
    cleaned = (subject or "").strip()
    if not cleaned:
        raise ValueError("VAPID_SUBJECT is not configured")
    low = cleaned.lower()
    if low.startswith("mailto:"):
        addr = cleaned[7:].strip()
        if "@" not in addr or " " in addr:
            raise ValueError("VAPID_SUBJECT mailto address is invalid")
        return cleaned
    if low.startswith("https://"):
        parsed = urlparse(cleaned)
        if not parsed.hostname:
            raise ValueError("VAPID_SUBJECT HTTPS URL is invalid")
        return cleaned
    raise ValueError("VAPID_SUBJECT must start with 'mailto:' or 'https://'")


def validate_vapid_settings(
    *,
    public_key: str,
    private_key: str,
    subject: str,
    key_id: str = "",
) -> tuple[str, str]:
    """
    Validate VAPID key pair, matching public point, subject, and optional key_id.
    Never echoes private keys in error messages. Returns `(normalized_public_key, subject)`.
    """
    pub_bytes = _load_vapid_public_key_bytes(public_key)
    priv_key = _load_vapid_private_key(private_key)
    derived_pub = priv_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    if derived_pub != pub_bytes:
        raise ValueError("VAPID_PUBLIC_KEY does not match VAPID_PRIVATE_KEY")
    clean_subject = _validate_vapid_subject(subject)
    if key_id is not None and len(str(key_id).strip()) > 32:
        raise ValueError("VAPID_KEY_ID must be at most 32 characters")
    return _b64url_encode(pub_bytes), clean_subject


def encrypt_web_push_payload(
    *,
    plaintext: bytes,
    p256dh_b64url: str,
    auth_b64url: str,
    salt: Optional[bytes] = None,
) -> bytes:
    """
    Encrypt a Web Push payload per RFC 8291 (`aes128gcm` content encoding).
    """
    if len(plaintext) > MAX_PLAINTEXT_BYTES:
        raise ValueError("Web Push payload exceeds single-record aes128gcm limit")

    ua_public_bytes = _b64url_decode(p256dh_b64url)
    if len(ua_public_bytes) != 65 or ua_public_bytes[0] != 0x04:
        raise ValueError("Invalid subscription p256dh key")
    ua_public_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), ua_public_bytes
    )

    auth_secret = _b64url_decode(auth_b64url)
    if len(auth_secret) != 16:
        raise ValueError("Invalid subscription auth_secret length")

    as_private = ec.generate_private_key(ec.SECP256R1())
    as_public_bytes = as_private.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    ecdh_secret = as_private.exchange(ec.ECDH(), ua_public_key)

    key_info = b"WebPush: info\x00" + ua_public_bytes + as_public_bytes
    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=key_info,
    ).derive(ecdh_secret)

    msg_salt = salt if salt is not None else os.urandom(16)
    if len(msg_salt) != 16:
        raise ValueError("Salt must be 16 bytes")

    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=msg_salt,
        info=b"Content-Encoding: aes128gcm\x00",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=msg_salt,
        info=b"Content-Encoding: nonce\x00",
    ).derive(ikm)

    padded = plaintext + b"\x02"
    ciphertext = AESGCM(cek).encrypt(nonce, padded, None)
    header = msg_salt + struct.pack(">I", DEFAULT_RECORD_SIZE) + bytes([len(as_public_bytes)]) + as_public_bytes
    return header + ciphertext


def _build_vapid_jwt(
    *,
    endpoint_url: str,
    private_key: ec.EllipticCurvePrivateKey,
    subject: str,
    exp_seconds: int = DEFAULT_VAPID_EXP_SECONDS,
    now_ts: Optional[int] = None,
) -> str:
    parsed = urlparse(endpoint_url)
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower().rstrip(".")
    port = parsed.port
    if (
        port is None
        or (scheme == "https" and port == 443)
        or (scheme == "http" and port == 80)
    ):
        audience = f"{scheme}://{hostname}"
    else:
        audience = f"{scheme}://{hostname}:{port}"
    issued = int(now_ts if now_ts is not None else time.time())
    lifetime = min(MAX_VAPID_EXP_SECONDS, max(60, int(exp_seconds)))
    header_b64 = _b64url_encode(
        json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(
            {"aud": audience, "exp": issued + lifetime, "sub": subject},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    der_sig = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"{header_b64}.{payload_b64}.{_b64url_encode(raw_sig)}"


def _sanitize_topic_header(collapse_tag: str) -> Optional[str]:
    """Return an RFC 8030 Topic token (1..32 URL-safe base64 chars) or None."""
    tag = (collapse_tag or "").strip()
    if not tag:
        return None
    if _TOPIC_SAFE_RE.match(tag):
        return tag
    digest = hashlib.sha256(tag.encode("utf-8")).digest()[:24]
    return _b64url_encode(digest)


class WebPushAdapter:
    """
    Async VAPID Web Push sender implementing `PushProvider` with:
    - RFC 8292 ES256 VAPID Authorization headers
    - RFC 8291 `aes128gcm` payload encryption
    - Defense-in-depth SSRF validation and redirects disabled
    - Reusable shared `httpx.AsyncClient` with clean `aclose()` shutdown
    - Accurate error mapping (`404`/`410` revoke, `429`/`5xx`/timeouts retry, `4xx` config_error)
    """

    def __init__(
        self,
        *,
        vapid_public_key: str = "",
        vapid_private_key: str = "",
        vapid_subject: str = "",
        vapid_key_id: str = "",
        timeout_seconds: float = 5.0,
        connect_timeout_seconds: float = 2.0,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._raw_public_key = vapid_public_key or ""
        self._raw_private_key = vapid_private_key or ""
        self._raw_subject = vapid_subject or ""
        self._key_id = (vapid_key_id or "").strip()
        self._connect_timeout = max(0.5, float(connect_timeout_seconds))
        self._read_timeout = max(0.5, float(timeout_seconds))
        self._timeout = httpx.Timeout(
            connect=self._connect_timeout,
            read=self._read_timeout,
            write=self._read_timeout,
            pool=self._connect_timeout,
        )
        self._external_http_client = http_client
        self._owned_http_client: Optional[httpx.AsyncClient] = None
        self._client_lock = asyncio.Lock()
        self._loaded_public_key_b64: Optional[str] = None
        self._loaded_private_key: Optional[ec.EllipticCurvePrivateKey] = None
        self._loaded_subject: Optional[str] = None

    def _ensure_vapid_keys(self) -> tuple[str, ec.EllipticCurvePrivateKey, str]:
        if (
            self._loaded_public_key_b64 is not None
            and self._loaded_private_key is not None
            and self._loaded_subject is not None
        ):
            return (
                self._loaded_public_key_b64,
                self._loaded_private_key,
                self._loaded_subject,
            )
        pub_b64, clean_subject = validate_vapid_settings(
            public_key=self._raw_public_key,
            private_key=self._raw_private_key,
            subject=self._raw_subject,
            key_id=self._key_id,
        )
        priv_key = _load_vapid_private_key(self._raw_private_key)
        self._loaded_public_key_b64 = pub_b64
        self._loaded_private_key = priv_key
        self._loaded_subject = clean_subject
        return pub_b64, priv_key, clean_subject

    async def _get_http_client(self) -> httpx.AsyncClient:
        if self._external_http_client is not None:
            return self._external_http_client
        if self._owned_http_client is not None and not self._owned_http_client.is_closed:
            return self._owned_http_client
        async with self._client_lock:
            if self._owned_http_client is None or self._owned_http_client.is_closed:
                self._owned_http_client = httpx.AsyncClient(
                    timeout=self._timeout,
                    follow_redirects=False,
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

    def build_payload_bytes(self, message: PushMessage) -> bytes:
        body: dict[str, Any] = {
            "title": message.title,
            "body": message.body,
            "data": dict(message.data or {}),
        }
        if message.collapse_tag:
            body["tag"] = message.collapse_tag
        return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def _classify_response(self, response: httpx.Response) -> DeliveryResult:
        code = response.status_code
        if 200 <= code < 300:
            msg_id = response.headers.get("location") or None
            return DeliveryResult(
                outcome=DeliveryOutcome.provider_accepted,
                provider_message_id=msg_id[:255] if msg_id else None,
                http_status=code,
            )

        if code in (404, 410):
            return DeliveryResult(
                outcome=DeliveryOutcome.permanent_invalid,
                http_status=code,
                error_code="SUBSCRIPTION_GONE" if code == 410 else "SUBSCRIPTION_NOT_FOUND",
                revoke_subscription=True,
            )

        if code in (429, 500, 502, 503, 504):
            return DeliveryResult(
                outcome=DeliveryOutcome.transient_retry,
                http_status=code,
                error_code="RATE_LIMITED" if code == 429 else f"http_{code}",
                revoke_subscription=False,
            )

        if code == 413:
            return DeliveryResult(
                outcome=DeliveryOutcome.config_error,
                http_status=code,
                error_code="PAYLOAD_TOO_LARGE",
                revoke_subscription=False,
            )

        if code in (400, 401, 403):
            return DeliveryResult(
                outcome=DeliveryOutcome.config_error,
                http_status=code,
                error_code=f"http_{code}",
                revoke_subscription=False,
            )

        return DeliveryResult(
            outcome=DeliveryOutcome.config_error,
            http_status=code,
            error_code=f"http_{code}",
            revoke_subscription=False,
        )

    async def send(self, message: PushMessage) -> DeliveryResult:
        try:
            endpoint_url = validate_web_push_endpoint(message.token)
        except ValueError:
            return DeliveryResult(
                outcome=DeliveryOutcome.permanent_invalid,
                error_code="invalid_endpoint",
                revoke_subscription=True,
            )

        try:
            pub_b64, priv_key, subject = self._ensure_vapid_keys()
        except Exception as exc:
            logger.warning("Web Push VAPID configuration invalid", error_type=type(exc).__name__)
            return DeliveryResult(
                outcome=DeliveryOutcome.config_error,
                error_code="vapid_config_error",
                revoke_subscription=False,
            )

        if not message.p256dh or not message.auth_secret:
            return DeliveryResult(
                outcome=DeliveryOutcome.permanent_invalid,
                error_code="missing_subscription_keys",
                revoke_subscription=True,
            )

        plaintext = self.build_payload_bytes(message)
        if len(plaintext) > MAX_PLAINTEXT_BYTES:
            return DeliveryResult(
                outcome=DeliveryOutcome.config_error,
                error_code="PAYLOAD_TOO_LARGE",
                revoke_subscription=False,
            )

        try:
            encrypted_body = encrypt_web_push_payload(
                plaintext=plaintext,
                p256dh_b64url=message.p256dh,
                auth_b64url=message.auth_secret,
            )
        except Exception:
            return DeliveryResult(
                outcome=DeliveryOutcome.permanent_invalid,
                error_code="invalid_subscription_keys",
                revoke_subscription=True,
            )

        jwt_token = _build_vapid_jwt(
            endpoint_url=endpoint_url,
            private_key=priv_key,
            subject=subject,
        )
        ttl = max(1, int(message.ttl_seconds))
        headers: dict[str, str] = {
            "Authorization": f"vapid t={jwt_token}, k={pub_b64}",
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(ttl),
            "Urgency": "high" if message.priority == "high" else "normal",
        }
        topic = _sanitize_topic_header(message.collapse_tag)
        if topic:
            headers["Topic"] = topic

        client = await self._get_http_client()
        try:
            response = await client.post(
                endpoint_url,
                content=encrypted_body,
                headers=headers,
                timeout=self._timeout,
                follow_redirects=False,
            )
            return self._classify_response(response)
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
