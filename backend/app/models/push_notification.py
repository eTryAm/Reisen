"""
Provider-agnostic push notification subscription and transactional outbox models.

Supports native Android FCM (`provider='fcm'`) as primary delivery and deferred
VAPID Web Push (`provider='web_push'`) without future schema changes.

Retention policy:
- `push_subscriptions.user_id`, `notification_deliveries.subscription_id`, and
  `notification_deliveries.user_id` are nullable with `ON DELETE SET NULL` so
  historical delivery records survive subscription pruning and user erasure.
- Revoked subscriptions scrub raw device tokens and Web Push secrets while
  retaining `token_sha256` for safe re-registration matching.
- Deliveries retain non-reversible `provider` and `token_fingerprint` snapshots
  for audit readability after subscription deletion.
"""

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base_model import TimestampMixin, UUIDMixin


class PushProviderType(str, enum.Enum):
    fcm = "fcm"
    web_push = "web_push"


class PushAppScope(str, enum.Enum):
    customer = "customer"
    captain = "captain"


class PushEnvironment(str, enum.Enum):
    development = "development"
    preview = "preview"
    production = "production"


class DeliveryStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    provider_accepted = "provider_accepted"
    retrying = "retrying"
    expired = "expired"
    cancelled = "cancelled"
    failed = "failed"


class PushSubscription(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "push_subscriptions"
    __table_args__ = (
        UniqueConstraint(
            "environment",
            "app_scope",
            "provider",
            "token_sha256",
            name="uq_push_sub_env_scope_provider_hash",
        ),
        CheckConstraint(
            "app_scope IN ('customer', 'captain')",
            name="ck_push_sub_app_scope",
        ),
        CheckConstraint(
            "environment IN ('development', 'preview', 'production')",
            name="ck_push_sub_environment",
        ),
        CheckConstraint(
            "provider IN ('fcm', 'web_push')",
            name="ck_push_sub_provider",
        ),
        # Revoked rows may scrub raw tokens/keys to NULL; active rows must carry required fields.
        CheckConstraint(
            "is_active = false "
            "OR (provider = 'fcm' AND android_package IS NOT NULL "
            "AND endpoint_or_token IS NOT NULL AND p256dh IS NULL AND auth_secret IS NULL) "
            "OR (provider = 'web_push' AND endpoint_or_token IS NOT NULL "
            "AND p256dh IS NOT NULL AND auth_secret IS NOT NULL)",
            name="ck_push_sub_provider_fields",
        ),
        Index(
            "ix_push_subs_active_user_scope",
            "user_id",
            "app_scope",
            "environment",
            postgresql_where=text("is_active = true"),
            sqlite_where=text("is_active = 1"),
        ),
        Index(
            "ix_push_subs_revoked_at",
            "revoked_at",
            postgresql_where=text("is_active = false"),
            sqlite_where=text("is_active = 0"),
        ),
    )

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    app_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    origin: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(
        String(16), nullable=False, default=PushProviderType.fcm.value
    )
    platform: Mapped[str] = mapped_column(
        String(24), nullable=False, default="android_twa_fcm"
    )
    android_package: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    # Nullable so revoked/erased rows can scrub raw device tokens and push endpoints.
    endpoint_or_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    p256dh: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    auth_secret: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    vapid_key_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    app_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    device_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Observability counter for consecutive transient failures (never triggers auto-revocation).
    failure_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_failure_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_success_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revocation_reason: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    def __repr__(self) -> str:
        short_hash = self.token_sha256[:12] if self.token_sha256 else ""
        return (
            f"<PushSubscription id={self.id} user_id={self.user_id} "
            f"provider={self.provider} scope={self.app_scope} "
            f"token_sha256={short_hash}... active={self.is_active}>"
        )


class NotificationDelivery(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        # Standard UNIQUE treats NULL subscription_id as distinct, so active rows
        # remain strictly idempotent while retained history rows never collide.
        UniqueConstraint(
            "idempotency_key",
            "subscription_id",
            name="uq_notif_deliv_idempotency_sub",
        ),
        CheckConstraint(
            "app_scope IN ('customer', 'captain')",
            name="ck_notif_deliv_app_scope",
        ),
        CheckConstraint(
            "environment IN ('development', 'preview', 'production')",
            name="ck_notif_deliv_environment",
        ),
        CheckConstraint(
            "provider IS NULL OR provider IN ('fcm', 'web_push')",
            name="ck_notif_deliv_provider",
        ),
        CheckConstraint(
            "priority IN ('high', 'normal')",
            name="ck_notif_deliv_priority",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'provider_accepted', "
            "'retrying', 'expired', 'cancelled', 'failed')",
            name="ck_notif_deliv_status",
        ),
        Index(
            "ix_notif_deliv_claim",
            "next_attempt_at",
            "priority",
            postgresql_where=text("status IN ('pending', 'retrying')"),
            sqlite_where=text("status IN ('pending', 'retrying')"),
        ),
        Index(
            "ix_notif_deliv_processing",
            "locked_at",
            postgresql_where=text("status = 'processing'"),
            sqlite_where=text("status = 'processing'"),
        ),
        Index(
            "ix_notif_deliv_entity_pending",
            "entity_type",
            "entity_id",
            postgresql_where=text("status IN ('pending', 'retrying')"),
            sqlite_where=text("status IN ('pending', 'retrying')"),
        ),
        Index("ix_notif_deliv_user_created", "user_id", "created_at"),
        Index("ix_notif_deliv_subscription_id", "subscription_id"),
        Index("ix_notif_deliv_notification_id", "notification_id"),
        Index("ix_notif_deliv_created_at", "created_at"),
    )

    notification_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="SET NULL"),
        nullable=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("push_subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    app_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    token_fingerprint: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    collapse_tag: Mapped[str] = mapped_column(String(120), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="high")
    payload_json: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DeliveryStatus.pending.value
    )
    provider_message_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    locked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    locked_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    lease_token: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    last_error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    def __repr__(self) -> str:
        return (
            f"<NotificationDelivery id={self.id} event={self.event_type} "
            f"status={self.status} attempts={self.attempt_count}/{self.max_attempts}>"
        )
