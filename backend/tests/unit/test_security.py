"""Unit tests for security utilities (password, JWT, OTP, TOTP)."""

import base64
import pyotp
import pytest
from jose import JWTError

from app.core.security import (
    DEV_OTP,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_otp,
    generate_ride_otp,
    generate_totp_secret,
    get_totp_uri,
    hash_otp,
    hash_password,
    verify_otp,
    verify_password,
    verify_totp,
)


def test_hash_and_verify_password():
    plain = "SuperSecret#123"
    hashed = hash_password(plain)
    assert hashed != plain
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_create_and_decode_access_token():
    user_id = "123e4567-e89b-12d3-a456-426614174000"
    token = create_access_token(subject=user_id, extra_claims={"user_type": "passenger"})
    payload = decode_token(token)
    assert payload["sub"] == user_id
    assert payload["type"] == "access"
    assert payload["user_type"] == "passenger"


def test_decode_invalid_token_raises():
    with pytest.raises(JWTError):
        decode_token("not.a.valid.jwt")


def test_create_and_decode_refresh_token():
    user_id = "123e4567-e89b-12d3-a456-426614174000"
    token = create_refresh_token(subject=user_id)
    payload = decode_token(token)
    assert payload["sub"] == user_id
    assert payload["type"] == "refresh"
    assert "jti" in payload


def test_generate_otp_returns_dev_otp_in_development():
    otp = generate_otp()
    assert otp == DEV_OTP
    assert len(otp) == 6
    assert otp.isdigit()


def test_hash_and_verify_otp():
    otp = "123456"
    hashed = hash_otp(otp)
    assert hashed != otp
    assert verify_otp(otp, hashed) is True
    assert verify_otp("654321", hashed) is False


def test_generate_totp_secret_valid_base32():
    secret = generate_totp_secret()
    assert isinstance(secret, str)
    assert len(secret) >= 16
    # Should decode cleanly as base32
    decoded = base64.b32decode(secret)
    assert len(decoded) > 0


def test_verify_totp_valid_and_invalid_code():
    secret = generate_totp_secret()
    totp = pyotp.TOTP(secret)
    valid_code = totp.now()
    assert verify_totp(secret, valid_code) is True
    assert verify_totp(secret, "000000") is False or valid_code == "000000"

    uri = get_totp_uri(secret, "admin@reisen.in")
    assert "otpauth://totp/" in uri
    assert "admin%40reisen.in" in uri


def test_generate_ride_otp_format():
    code = generate_ride_otp()
    assert len(code) == 4
    assert code.isdigit()
    assert 1000 <= int(code) <= 9999
