"""Authentication Pydantic schemas."""

import re
from typing import Optional
from pydantic import BaseModel, field_validator


def _clean_indian_mobile(v: str) -> str:
    cleaned = re.sub(r"[\s\-\+]", "", v)
    if cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    if not re.match(r"^[6-9]\d{9}$", cleaned):
        raise ValueError("Invalid Indian mobile number")
    return cleaned


class OTPRequest(BaseModel):
    mobile_number: str

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return _clean_indian_mobile(v)


class OTPVerify(BaseModel):
    mobile_number: str
    otp: str

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return _clean_indian_mobile(v)


class OTPResponse(BaseModel):
    message: str
    dev_otp: Optional[str] = None


class AdminLogin(BaseModel):
    email: str
    password: str
    totp_code: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_type: str
    user_id: str
