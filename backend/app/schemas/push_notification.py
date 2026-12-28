"""Pydantic schemas for provider-agnostic push notification subscription APIs."""

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class PushConfigResponse(BaseModel):
    fcm_enabled: bool
    web_push_enabled: bool
    vapid_public_key: Optional[str] = None
    environment: str


class PushSubscriptionCreate(BaseModel):
    provider: Literal["fcm", "web_push"] = "fcm"
    platform: Literal["android_twa_fcm", "web", "ios_native"] = "android_twa_fcm"
    android_package: Optional[str] = Field(default=None, max_length=128)
    endpoint_or_token: str = Field(..., min_length=20, max_length=4096)
    p256dh: Optional[str] = Field(default=None, max_length=512)
    auth_secret: Optional[str] = Field(default=None, max_length=256)
    vapid_key_id: Optional[str] = Field(default=None, max_length=32)
    app_version: Optional[str] = Field(default=None, max_length=64)
    device_label: Optional[str] = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_provider_fields(self):
        token = self.endpoint_or_token.strip()
        if not token or any(ch.isspace() for ch in token):
            raise ValueError("endpoint_or_token must not contain whitespace")
        self.endpoint_or_token = token

        if self.provider == "fcm":
            if self.p256dh is not None or self.auth_secret is not None:
                raise ValueError("p256dh and auth_secret must be omitted for FCM subscriptions")
            if not self.android_package or not self.android_package.strip():
                raise ValueError("android_package is required for FCM subscriptions")
            self.android_package = self.android_package.strip()
        else:
            if not self.p256dh or not self.auth_secret:
                raise ValueError("p256dh and auth_secret are required for Web Push subscriptions")
            self.p256dh = self.p256dh.strip()
            self.auth_secret = self.auth_secret.strip()
            self.android_package = None

        if self.device_label is not None:
            self.device_label = self.device_label.strip()[:120] or None
        if self.app_version is not None:
            self.app_version = self.app_version.strip()[:64] or None
        return self


class PushSubscriptionResponse(BaseModel):
    id: UUID
    app_scope: str
    environment: str
    provider: str
    platform: str
    android_package: Optional[str] = None
    is_active: bool
    last_seen_at: datetime


class PushSubscriptionListItem(BaseModel):
    """Redacted subscription view — never exposes raw tokens, endpoints, or push keys."""

    id: UUID
    app_scope: str
    provider: str
    platform: str
    android_package: Optional[str] = None
    device_label: Optional[str] = None
    app_version: Optional[str] = None
    token_fingerprint: str
    is_active: bool
    failure_count: int
    last_error_code: Optional[str] = None
    last_seen_at: datetime
    last_success_at: Optional[datetime] = None


class PushSubscriptionDeleteRequest(BaseModel):
    endpoint_or_token: Optional[str] = Field(default=None, min_length=20, max_length=4096)
    subscription_id: Optional[UUID] = None

    @model_validator(mode="after")
    def require_identifier(self):
        if not self.endpoint_or_token and self.subscription_id is None:
            raise ValueError("Provide either endpoint_or_token or subscription_id")
        if self.endpoint_or_token is not None:
            self.endpoint_or_token = self.endpoint_or_token.strip()
        return self


class PushTestRequest(BaseModel):
    title: str = Field(default="Reisen Test Alert", min_length=1, max_length=80)
    body: str = Field(
        default="Notifications are active on this device.",
        min_length=1,
        max_length=200,
    )


class PushTestResponse(BaseModel):
    enqueued_count: int
    environment: str
    app_scope: str
