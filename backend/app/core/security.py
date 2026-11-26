"""
Security utilities: password hashing, JWT creation/verification, OTP generation.

Design principles:
- Passwords hashed with bcrypt (cost factor 12)
- JWTs signed with HS256 using SECRET_KEY from env
- OTPs are 6-digit, stored as bcrypt hash, expire in OTP_EXPIRE_MINUTES
- In development, OTP is always "123456" for easy testing
- In production, OTP is sent via SMS provider — NEVER logged
"""

import secrets
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Optional, Union

from jose import JWTError, jwt
from passlib.context import CryptContext
import pyotp

from app.core.config import get_settings

settings = get_settings()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


# ─── Password ─────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain-text password against its bcrypt hash."""
    return pwd_context.verify(plain, hashed)


# ─── JWT ──────────────────────────────────────────────────────────────────────

def create_access_token(subject: str, extra_claims: dict = None) -> str:
    """
    Create a short-lived JWT access token.

    Args:
        subject: The user's UUID as a string.
        extra_claims: Additional claims to embed (e.g., role, user_type).

    Returns:
        Signed JWT string.
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {
        "sub": subject,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(subject: str) -> str:
    """
    Create a long-lived refresh token.
    Stored securely (HttpOnly cookie or server-side store).
    """
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload = {
        "sub": subject,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "refresh",
        "jti": secrets.token_hex(16),   # unique token ID for revocation
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    """
    Decode and validate a JWT. Raises JWTError on failure.
    """
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


# ─── OTP ──────────────────────────────────────────────────────────────────────

DEV_OTP = "123456"   # Only usable in development environment


def generate_otp() -> str:
    """
    Generate a 6-digit OTP.

    In development: always returns DEV_OTP for easy testing.
    In production: returns a cryptographically random 6-digit code.

    IMPORTANT: Never log the OTP in production.
    """
    if settings.is_development:
        return DEV_OTP
    return str(secrets.randbelow(900000) + 100000)


def hash_otp(otp: str) -> str:
    """Hash an OTP for storage. We use bcrypt so timing attacks are impossible."""
    return pwd_context.hash(otp)


def verify_otp(plain_otp: str, hashed_otp: str) -> bool:
    """Verify a submitted OTP against its stored hash."""
    return pwd_context.verify(plain_otp, hashed_otp)


# ─── TOTP (Admin MFA) ─────────────────────────────────────────────────────────

def generate_totp_secret() -> str:
    """Generate a base32 secret for TOTP enrollment."""
    return pyotp.random_base32()


def get_totp_uri(secret: str, admin_email: str) -> str:
    """Generate TOTP provisioning URI for QR code display."""
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=admin_email, issuer_name=settings.TOTP_ISSUER)


def verify_totp(secret: str, code: str) -> bool:
    """Verify a TOTP code. Allows 1 step of drift (30-second window)."""
    totp = pyotp.TOTP(secret)
    return totp.verify(code, valid_window=1)


# ─── Ride start OTP ───────────────────────────────────────────────────────────

def generate_ride_otp() -> str:
    """Generate a 4-digit OTP for passenger to share with captain at ride start."""
    return str(secrets.randbelow(9000) + 1000)
