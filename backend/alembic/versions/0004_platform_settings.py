"""Add platform_settings table for dynamic site contact details, copy, and GoatCounter analytics.

Revision ID: 0004_platform_settings
Revises: 0003_google_auth_mobile
Create Date: 2026-11-30 15:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_platform_settings"
down_revision: Union[str, None] = "0003_google_auth_mobile"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "platform_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_name", sa.String(length=80), nullable=False, server_default="reisen"),
        sa.Column(
            "company_name",
            sa.String(length=160),
            nullable=False,
            server_default="Reisen Mobility Pvt. Ltd.",
        ),
        sa.Column(
            "support_phone",
            sa.String(length=40),
            nullable=False,
            server_default="+91 80 4568 9000",
        ),
        sa.Column(
            "support_email",
            sa.String(length=255),
            nullable=False,
            server_default="support@reisen.in",
        ),
        sa.Column("whatsapp_support_url", sa.String(length=512), nullable=True),
        sa.Column(
            "hero_badge_text",
            sa.String(length=120),
            nullable=False,
            server_default="India's Bike-Only Ride Platform",
        ),
        sa.Column(
            "hero_title",
            sa.String(length=180),
            nullable=False,
            server_default="Your City. Your Ride.",
        ),
        sa.Column("hero_subtitle", sa.Text(), nullable=False),
        sa.Column("footer_tagline", sa.Text(), nullable=False),
        sa.Column(
            "footer_note",
            sa.String(length=160),
            nullable=False,
            server_default="Bike-Only Urban Mobility • India",
        ),
        sa.Column(
            "analytics_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("goatcounter_site_code", sa.String(length=180), nullable=True),
        sa.Column("goatcounter_api_token", sa.String(length=512), nullable=True),
        sa.Column("analytics_password_hash", sa.String(length=255), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_platform_settings_id", "platform_settings", ["id"])


def downgrade() -> None:
    op.drop_index("ix_platform_settings_id", table_name="platform_settings")
    op.drop_table("platform_settings")
