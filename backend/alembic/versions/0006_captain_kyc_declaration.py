"""Store captain uploaded KYC bytes in PostgreSQL to eliminate ephemeral disk 404s and add KYC legal declaration fields.

Revision ID: 0006_captain_kyc_declaration
Revises: 0005_weekly_dispatch_qr
Create Date: 2026-12-01 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_captain_kyc_declaration"
down_revision: Union[str, None] = "0005_weekly_dispatch_qr"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("captain_documents", sa.Column("file_data", sa.LargeBinary(), nullable=True))

    op.add_column(
        "captains",
        sa.Column("has_driving_license", sa.Boolean(), nullable=False, server_default="true"),
    )
    op.add_column("captains", sa.Column("no_license_sanction", sa.String(length=255), nullable=True))
    op.add_column("captains", sa.Column("no_license_statement", sa.Text(), nullable=True))
    op.add_column(
        "captains",
        sa.Column("kyc_declaration_accepted", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("captains", sa.Column("kyc_declaration_text", sa.Text(), nullable=True))
    op.add_column(
        "captains",
        sa.Column("kyc_declaration_accepted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("captains", sa.Column("kyc_declaration_ip", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("captains", "kyc_declaration_ip")
    op.drop_column("captains", "kyc_declaration_accepted_at")
    op.drop_column("captains", "kyc_declaration_text")
    op.drop_column("captains", "kyc_declaration_accepted")
    op.drop_column("captains", "no_license_statement")
    op.drop_column("captains", "no_license_sanction")
    op.drop_column("captains", "has_driving_license")
    op.drop_column("captain_documents", "file_data")
