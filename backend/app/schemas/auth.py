"""Authentication Pydantic schemas."""

import re
from typing import Optional
from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator


def clean_indian_mobile(v: str) -> str:
    cleaned = re.sub(r"[\s\-\+\(\)]", "", v)
    if cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = cleaned[1:]
    if not re.match(r"^[6-9]\d{9}$", cleaned):
        raise ValueError("Invalid Indian mobile number")
    return cleaned


def _normalize_optional_email(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    cleaned = v.strip().lower()
    if not cleaned:
        return None
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned):
        raise ValueError("Invalid email address")
    return cleaned


class OTPRequest(BaseModel):
    mobile_number: str

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return clean_indian_mobile(v)


class OTPVerify(BaseModel):
    mobile_number: str
    otp: str

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return clean_indian_mobile(v)


class OTPResponse(BaseModel):
    message: str
    dev_otp: Optional[str] = None


class AdminLogin(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class PasswordRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    mobile_number: Optional[str] = None
    email: Optional[str] = None
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Please enter your full name")
        return cleaned

    @field_validator("mobile_number")
    @classmethod
    def validate_optional_mobile(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return clean_indian_mobile(v)

    @field_validator("email")
    @classmethod
    def validate_optional_email(cls, v: Optional[str]) -> Optional[str]:
        return _normalize_optional_email(v)

    @model_validator(mode="after")
    def require_mobile_or_email(self):
        if not self.mobile_number and not self.email:
            raise ValueError("Please enter a 10-digit mobile number or email address")
        return self


class PasswordLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("identifier")
    @classmethod
    def clean_identifier(cls, v: str) -> str:
        return v.strip()


class GoogleAuthRequest(BaseModel):
    id_token: Optional[str] = Field(
        default=None,
        min_length=10,
        validation_alias=AliasChoices("id_token", "credential"),
    )
    access_token: Optional[str] = Field(default=None, min_length=10)

    @model_validator(mode="after")
    def require_token(self):
        if not self.id_token and not self.access_token:
            raise ValueError("Google credential or access token is required")
        return self


class CompleteOnboardingRequest(BaseModel):
    mobile_number: str
    full_name: Optional[str] = Field(None, max_length=120)
    password: Optional[str] = Field(None, min_length=6, max_length=128)

    @field_validator("mobile_number")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        return clean_indian_mobile(v)


class SetPasswordRequest(BaseModel):
    current_password: Optional[str] = None
    new_password: str = Field(..., min_length=6, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str
    push_token: Optional[str] = Field(default=None, max_length=4096)


class AuthProvidersResponse(BaseModel):
    google_enabled: bool
    google_client_id: Optional[str] = None
    otp_enabled: bool
    password_enabled: bool = True


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_type: str
    user_id: str
    needs_mobile_number: bool = False
    has_password: bool = False
    full_name: Optional[str] = None
    profile_photo_url: Optional[str] = None
