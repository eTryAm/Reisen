"""Support nullable mobile_number, Google OAuth subject, and auth_provider on users.

Revision ID: 0003_google_auth_mobile
Revises: 0002_m3_passenger_features
Create Date: 2026-11-28 14:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_google_auth_mobile"
down_revision: Union[str, None] = "0002_m3_passenger_features"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "users",
        "mobile_number",
        existing_type=sa.String(length=15),
        nullable=True,
    )
    op.add_column("users", sa.Column("google_sub", sa.String(length=255), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "auth_provider",
            sa.String(length=32),
            nullable=False,
            server_default="mobile_otp",
        ),
    )
    op.create_index("ix_users_google_sub", "users", ["google_sub"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_google_sub", table_name="users")
    op.drop_column("users", "auth_provider")
    op.drop_column("users", "google_sub")
    op.alter_column(
        "users",
        "mobile_number",
        existing_type=sa.String(length=15),
        nullable=False,
    )
