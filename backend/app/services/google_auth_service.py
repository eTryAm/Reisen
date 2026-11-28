"""
Google Sign-In (OAuth 2.0 / Google Identity Services) ID token verifier.

Verifies Google-signed RS256 ID tokens against Google's official JWKS public keys
(`https://www.googleapis.com/oauth2/v3/certs`) with key-rotation retry support.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Any, Optional

from fastapi import HTTPException, status
import httpx
from jose import JWTError, jwt

from app.core.config import get_settings


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    email_verified: bool
    full_name: Optional[str] = None
    picture_url: Optional[str] = None


_jwks_cache: dict[str, Any] = {
    "keys": [],
    "expires_at": datetime.min.replace(tzinfo=timezone.utc),
}


def _parse_max_age(cache_control: str) -> int:
    match = re.search(r"max-age=(\d+)", cache_control or "", flags=re.IGNORECASE)
    if not match:
        return 3600
    return max(300, min(int(match.group(1)), 86400))


async def _fetch_google_jwks(force_refresh: bool = False) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    if not force_refresh and _jwks_cache["keys"] and now < _jwks_cache["expires_at"]:
        return _jwks_cache["keys"]

    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(settings.GOOGLE_CERTS_URL)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach Google authentication servers. Please try again.",
        ) from exc

    keys = payload.get("keys")
    if not isinstance(keys, list) or not keys:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google verification keys are currently unavailable.",
        )

    ttl_seconds = _parse_max_age(resp.headers.get("cache-control", ""))
    _jwks_cache["keys"] = keys
    _jwks_cache["expires_at"] = now + timedelta(seconds=ttl_seconds)
    return keys


async def verify_google_id_token(id_token: str) -> GoogleIdentity:
    """Verify a Google Identity Services RS256 ID token and extract verified identity."""
    settings = get_settings()
    allowed_client_ids = settings.google_client_ids
    if not allowed_client_ids:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Continue with Google is not configured yet. Configure GOOGLE_CLIENT_ID to enable it.",
        )

    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google credential header.",
        ) from exc

    kid = header.get("kid")
    alg = header.get("alg") or "RS256"
    if not kid or alg not in ("RS256", "RS384", "RS512"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported Google token algorithm or key.",
        )

    keys = await _fetch_google_jwks(force_refresh=False)
    signing_key = next((k for k in keys if k.get("kid") == kid), None)
    if signing_key is None:
        # Handle key rotation cleanly once
        keys = await _fetch_google_jwks(force_refresh=True)
        signing_key = next((k for k in keys if k.get("kid") == kid), None)

    if signing_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google signing key mismatch. Please sign in again.",
        )

    try:
        claims = jwt.decode(
            id_token,
            signing_key,
            algorithms=[alg],
            options={"verify_aud": False, "verify_at_hash": False},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google session expired or invalid. Please continue with Google again.",
        ) from exc

    audience = claims.get("aud")
    if audience not in allowed_client_ids:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience does not match this application.",
        )

    issuer = claims.get("iss")
    if issuer not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google token issuer.",
        )

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    email_verified = claims.get("email_verified") in (True, "true", "True")

    if not sub or not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account must have a verified email address.",
        )

    name = str(claims.get("name") or "").strip() or None
    picture = str(claims.get("picture") or "").strip() or None
    return GoogleIdentity(
        sub=sub,
        email=email,
        email_verified=True,
        full_name=name,
        picture_url=picture,
    )


async def verify_google_access_token(access_token: str) -> GoogleIdentity:
    """Verify a Google OAuth2 access token against tokeninfo + userinfo endpoints."""
    settings = get_settings()
    allowed_client_ids = settings.google_client_ids
    if not allowed_client_ids:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Continue with Google is not configured yet. Configure GOOGLE_CLIENT_ID to enable it.",
        )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            tokeninfo_resp = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"access_token": access_token},
            )
            if tokeninfo_resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google access token expired or invalid. Please continue with Google again.",
                )
            tokeninfo = tokeninfo_resp.json()

            aud = str(tokeninfo.get("aud") or tokeninfo.get("azp") or "").strip()
            if aud not in allowed_client_ids:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Google token audience does not match this application.",
                )

            userinfo_resp = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_resp.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Unable to load Google profile details. Please try again.",
                )
            claims = userinfo_resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach Google authentication servers. Please try again.",
        ) from exc

    sub = str(claims.get("sub") or tokeninfo.get("sub") or "").strip()
    email = str(claims.get("email") or tokeninfo.get("email") or "").strip().lower()
    email_verified = (
        claims.get("email_verified") in (True, "true", "True")
        or tokeninfo.get("email_verified") in (True, "true", "True")
    )

    if not sub or not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account must have a verified email address.",
        )

    name = str(claims.get("name") or "").strip() or None
    picture = str(claims.get("picture") or "").strip() or None
    return GoogleIdentity(
        sub=sub,
        email=email,
        email_verified=True,
        full_name=name,
        picture_url=picture,
    )
