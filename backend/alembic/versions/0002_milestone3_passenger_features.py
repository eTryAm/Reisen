"""Milestone 3 passenger saved locations, recent searches, SOS alerts, and ride fare snapshot.

Revision ID: 0002_milestone3_passenger_features
Revises: 0001_initial_schema
Create Date: 2026-11-25 02:22:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_m3_passenger_features"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "passenger_saved_locations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column(
            "location_type",
            sa.Enum("home", "work", "other", name="saved_location_type_enum"),
            nullable=False,
        ),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("place_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_passenger_saved_locations_id", "passenger_saved_locations", ["id"])
    op.create_index("ix_passenger_saved_locations_passenger_id", "passenger_saved_locations", ["passenger_id"])

    op.create_table(
        "passenger_recent_searches",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("query_text", sa.String(length=255), nullable=False),
        sa.Column("formatted_address", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("place_id", sa.String(length=255), nullable=True),
        sa.Column("searched_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_passenger_recent_searches_id", "passenger_recent_searches", ["id"])
    op.create_index("ix_passenger_recent_searches_passenger_id", "passenger_recent_searches", ["passenger_id"])
    op.create_index("ix_passenger_recent_searches_searched_at", "passenger_recent_searches", ["searched_at"])

    op.create_table(
        "passenger_sos_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="recorded_no_external_dispatch",
            nullable=False,
        ),
        sa.Column("notified_contacts_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ride_request_id"], ["ride_requests.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_passenger_sos_alerts_id", "passenger_sos_alerts", ["id"])
    op.create_index("ix_passenger_sos_alerts_passenger_id", "passenger_sos_alerts", ["passenger_id"])
    op.create_index("ix_passenger_sos_alerts_ride_request_id", "passenger_sos_alerts", ["ride_request_id"])
    op.create_index("ix_passenger_sos_alerts_created_at", "passenger_sos_alerts", ["created_at"])

    op.add_column("ride_requests", sa.Column("fare_breakdown_snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("ride_requests", "fare_breakdown_snapshot")
    op.drop_table("passenger_sos_alerts")
    op.drop_table("passenger_recent_searches")
    op.drop_table("passenger_saved_locations")
    op.execute("DROP TYPE IF EXISTS saved_location_type_enum;")
