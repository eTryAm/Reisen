"""Add provider-agnostic push_subscriptions and notification_deliveries tables.

Revision ID: 0009_push_notifications
Revises: 0008_rent_a_car_marketplace
Create Date: 2026-12-28 18:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0009_push_notifications"
down_revision: Union[str, None] = "0008_rent_a_car_marketplace"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "push_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("app_scope", sa.String(length=16), nullable=False),
        sa.Column("environment", sa.String(length=16), nullable=False),
        sa.Column("origin", sa.String(length=255), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False, server_default="fcm"),
        sa.Column("platform", sa.String(length=24), nullable=False, server_default="android_twa_fcm"),
        sa.Column("android_package", sa.String(length=128), nullable=True),
        sa.Column("endpoint_or_token", sa.Text(), nullable=True),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("p256dh", sa.Text(), nullable=True),
        sa.Column("auth_secret", sa.Text(), nullable=True),
        sa.Column("vapid_key_id", sa.String(length=32), nullable=True),
        sa.Column("app_version", sa.String(length=64), nullable=True),
        sa.Column("device_label", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "environment",
            "app_scope",
            "provider",
            "token_sha256",
            name="uq_push_sub_env_scope_provider_hash",
        ),
        sa.CheckConstraint(
            "app_scope IN ('customer', 'captain')",
            name="ck_push_sub_app_scope",
        ),
        sa.CheckConstraint(
            "environment IN ('development', 'preview', 'production')",
            name="ck_push_sub_environment",
        ),
        sa.CheckConstraint(
            "provider IN ('fcm', 'web_push')",
            name="ck_push_sub_provider",
        ),
        sa.CheckConstraint(
            "is_active = false "
            "OR (provider = 'fcm' AND android_package IS NOT NULL "
            "AND endpoint_or_token IS NOT NULL AND p256dh IS NULL AND auth_secret IS NULL) "
            "OR (provider = 'web_push' AND endpoint_or_token IS NOT NULL "
            "AND p256dh IS NOT NULL AND auth_secret IS NOT NULL)",
            name="ck_push_sub_provider_fields",
        ),
    )
    op.create_index("ix_push_subscriptions_id", "push_subscriptions", ["id"])
    op.create_index("ix_push_subscriptions_user_id", "push_subscriptions", ["user_id"])
    op.create_index(
        "ix_push_subs_active_user_scope",
        "push_subscriptions",
        ["user_id", "app_scope", "environment"],
        postgresql_where=sa.text("is_active = true"),
        sqlite_where=sa.text("is_active = 1"),
    )
    op.create_index(
        "ix_push_subs_revoked_at",
        "push_subscriptions",
        ["revoked_at"],
        postgresql_where=sa.text("is_active = false"),
        sqlite_where=sa.text("is_active = 0"),
    )

    op.create_table(
        "notification_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "notification_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("notifications.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("push_subscriptions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("app_scope", sa.String(length=16), nullable=False),
        sa.Column("environment", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=True),
        sa.Column("token_fingerprint", sa.String(length=12), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=True),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("collapse_tag", sa.String(length=120), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="high"),
        sa.Column(
            "payload_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=64), nullable=True),
        sa.Column("lease_token", sa.String(length=64), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "idempotency_key",
            "subscription_id",
            name="uq_notif_deliv_idempotency_sub",
        ),
        sa.CheckConstraint(
            "app_scope IN ('customer', 'captain')",
            name="ck_notif_deliv_app_scope",
        ),
        sa.CheckConstraint(
            "environment IN ('development', 'preview', 'production')",
            name="ck_notif_deliv_environment",
        ),
        sa.CheckConstraint(
            "provider IS NULL OR provider IN ('fcm', 'web_push')",
            name="ck_notif_deliv_provider",
        ),
        sa.CheckConstraint(
            "priority IN ('high', 'normal')",
            name="ck_notif_deliv_priority",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'provider_accepted', "
            "'retrying', 'expired', 'cancelled', 'failed')",
            name="ck_notif_deliv_status",
        ),
    )
    op.create_index("ix_notification_deliveries_id", "notification_deliveries", ["id"])
    op.create_index(
        "ix_notif_deliv_claim",
        "notification_deliveries",
        ["next_attempt_at", "priority"],
        postgresql_where=sa.text("status IN ('pending', 'retrying')"),
        sqlite_where=sa.text("status IN ('pending', 'retrying')"),
    )
    op.create_index(
        "ix_notif_deliv_processing",
        "notification_deliveries",
        ["locked_at"],
        postgresql_where=sa.text("status = 'processing'"),
        sqlite_where=sa.text("status = 'processing'"),
    )
    op.create_index(
        "ix_notif_deliv_entity_pending",
        "notification_deliveries",
        ["entity_type", "entity_id"],
        postgresql_where=sa.text("status IN ('pending', 'retrying')"),
        sqlite_where=sa.text("status IN ('pending', 'retrying')"),
    )
    op.create_index("ix_notif_deliv_user_created", "notification_deliveries", ["user_id", "created_at"])
    op.create_index("ix_notif_deliv_subscription_id", "notification_deliveries", ["subscription_id"])
    op.create_index("ix_notif_deliv_notification_id", "notification_deliveries", ["notification_id"])
    op.create_index("ix_notif_deliv_created_at", "notification_deliveries", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_notif_deliv_created_at", table_name="notification_deliveries")
    op.drop_index("ix_notif_deliv_notification_id", table_name="notification_deliveries")
    op.drop_index("ix_notif_deliv_subscription_id", table_name="notification_deliveries")
    op.drop_index("ix_notif_deliv_user_created", table_name="notification_deliveries")
    op.drop_index("ix_notif_deliv_entity_pending", table_name="notification_deliveries")
    op.drop_index("ix_notif_deliv_processing", table_name="notification_deliveries")
    op.drop_index("ix_notif_deliv_claim", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_id", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")

    op.drop_index("ix_push_subs_revoked_at", table_name="push_subscriptions")
    op.drop_index("ix_push_subs_active_user_scope", table_name="push_subscriptions")
    op.drop_index("ix_push_subscriptions_user_id", table_name="push_subscriptions")
    op.drop_index("ix_push_subscriptions_id", table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
