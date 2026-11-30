"""Add QR commission configuration columns on platform_settings and weekly_commission_dispatches table.

Revision ID: 0005_weekly_dispatch_qr
Revises: 0004_platform_settings
Create Date: 2026-12-01 01:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_weekly_dispatch_qr"
down_revision: Union[str, None] = "0004_platform_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("platform_settings", sa.Column("commission_qr_image_data", sa.Text(), nullable=True))
    op.add_column("platform_settings", sa.Column("commission_upi_id", sa.String(length=160), nullable=True))
    op.add_column("platform_settings", sa.Column("commission_payee_name", sa.String(length=160), nullable=True))
    op.add_column("platform_settings", sa.Column("commission_payment_note", sa.Text(), nullable=True))

    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE dispatch_submission_status_enum AS ENUM ('submitted', 'approved', 'rejected'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$;"
    )

    status_enum = postgresql.ENUM(
        "submitted",
        "approved",
        "rejected",
        name="dispatch_submission_status_enum",
        create_type=False,
    )

    op.create_table(
        "weekly_commission_dispatches",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("settlement_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("week_key", sa.String(length=20), nullable=False),
        sa.Column("week_label", sa.String(length=80), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("paid_confirmed", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("utr_reference", sa.String(length=64), nullable=False),
        sa.Column("payment_method", sa.String(length=32), nullable=False, server_default="upi_qr"),
        sa.Column("proof_image_data", sa.Text(), nullable=True),
        sa.Column("captain_note", sa.Text(), nullable=True),
        sa.Column("status", status_enum, nullable=False, server_default="submitted"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["settlement_id"], ["settlements.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index("ix_weekly_dispatches_captain_id", "weekly_commission_dispatches", ["captain_id"])
    op.create_index("ix_weekly_dispatches_week_key", "weekly_commission_dispatches", ["week_key"])
    op.create_index("ix_weekly_dispatches_utr", "weekly_commission_dispatches", ["utr_reference"])
    op.create_index("ix_weekly_dispatches_status", "weekly_commission_dispatches", ["status"])

    op.execute(
        "CREATE UNIQUE INDEX uq_weekly_dispatch_active_utr "
        "ON weekly_commission_dispatches (utr_reference) "
        "WHERE status IN ('submitted', 'approved')"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_weekly_dispatch_captain_week_submitted "
        "ON weekly_commission_dispatches (captain_id, week_key) "
        "WHERE status = 'submitted'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_weekly_dispatch_captain_week_submitted")
    op.execute("DROP INDEX IF EXISTS uq_weekly_dispatch_active_utr")
    op.drop_index("ix_weekly_dispatches_status", table_name="weekly_commission_dispatches")
    op.drop_index("ix_weekly_dispatches_utr", table_name="weekly_commission_dispatches")
    op.drop_index("ix_weekly_dispatches_week_key", table_name="weekly_commission_dispatches")
    op.drop_index("ix_weekly_dispatches_captain_id", table_name="weekly_commission_dispatches")
    op.drop_table("weekly_commission_dispatches")
    op.execute("DROP TYPE IF EXISTS dispatch_submission_status_enum")
    op.drop_column("platform_settings", "commission_payment_note")
    op.drop_column("platform_settings", "commission_payee_name")
    op.drop_column("platform_settings", "commission_upi_id")
    op.drop_column("platform_settings", "commission_qr_image_data")
