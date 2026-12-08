"""Add multi-vehicle category architecture, independent category fares, area availability,
and category-scoped vehicles and ride requests.

Revision ID: 0007_multi_vehicle_categories
Revises: 0006_captain_kyc_declaration
Create Date: 2026-12-08 14:30:00.000000

"""
from datetime import datetime, timezone
import json
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_multi_vehicle_categories"
down_revision: Union[str, None] = "0006_captain_kyc_declaration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _seed_categories_data() -> list[dict]:
    from app.models.vehicle_category import DEFAULT_VEHICLE_CATEGORIES

    return [dict(item) for item in DEFAULT_VEHICLE_CATEGORIES]


def upgrade() -> None:
    op.create_table(
        "vehicle_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("tagline", sa.String(length=160), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("icon_key", sa.String(length=50), nullable=False, server_default="bike"),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_coming_soon", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_booking_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("required_documents", sa.JSON(), nullable=True),
        sa.Column("captain_eligibility_requirements", sa.JSON(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_vehicle_categories_slug", "vehicle_categories", ["slug"], unique=True)
    op.create_index("ix_vehicle_categories_is_active", "vehicle_categories", ["is_active"], unique=False)

    op.create_table(
        "vehicle_category_availability",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "vehicle_category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicle_categories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "zone_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("service_zones.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "vehicle_category_id",
            "city_id",
            "zone_id",
            name="uq_vehicle_category_city_zone_availability",
        ),
    )
    op.create_index(
        "ix_vehicle_category_availability_category",
        "vehicle_category_availability",
        ["vehicle_category_id"],
        unique=False,
    )
    op.create_index(
        "ix_vehicle_category_availability_city",
        "vehicle_category_availability",
        ["city_id"],
        unique=False,
    )
    op.create_index(
        "ix_vehicle_category_availability_zone",
        "vehicle_category_availability",
        ["zone_id"],
        unique=False,
    )

    # Extend fare_configurations
    op.add_column(
        "fare_configurations",
        sa.Column(
            "vehicle_category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicle_categories.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_fare_configurations_vehicle_category_id",
        "fare_configurations",
        ["vehicle_category_id"],
        unique=False,
    )
    op.add_column(
        "fare_configurations",
        sa.Column("per_minute_fare_paise", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "fare_configurations",
        sa.Column("booking_fee_paise", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "fare_configurations",
        sa.Column("min_distance_km", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "fare_configurations",
        sa.Column("rounding_unit_paise", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "fare_configurations",
        sa.Column("surge_multiplier", sa.Float(), nullable=False, server_default="1.0"),
    )
    op.add_column(
        "fare_configurations",
        sa.Column("config_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("fare_configurations", sa.Column("extra_rules", sa.JSON(), nullable=True))

    # Extend fare_breakdowns
    op.add_column(
        "fare_breakdowns",
        sa.Column(
            "vehicle_category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicle_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_fare_breakdowns_vehicle_category_id",
        "fare_breakdowns",
        ["vehicle_category_id"],
        unique=False,
    )
    op.add_column(
        "fare_breakdowns",
        sa.Column("per_minute_fare_paise", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "fare_breakdowns",
        sa.Column("booking_fee_paise", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column(
        "fare_breakdowns",
        sa.Column("surge_multiplier", sa.Float(), nullable=False, server_default="1.0"),
    )

    # Extend vehicles
    op.add_column(
        "vehicles",
        sa.Column(
            "vehicle_category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicle_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_vehicles_vehicle_category_id",
        "vehicles",
        ["vehicle_category_id"],
        unique=False,
    )
    op.add_column(
        "vehicles",
        sa.Column(
            "approval_status",
            sa.String(length=30),
            nullable=False,
            server_default="pending_verification",
        ),
    )
    op.create_index("ix_vehicles_approval_status", "vehicles", ["approval_status"], unique=False)
    op.add_column("vehicles", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.add_column(
        "vehicles",
        sa.Column(
            "approved_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("vehicles", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))

    # Extend ride_requests
    op.add_column(
        "ride_requests",
        sa.Column(
            "vehicle_category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicle_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_ride_requests_vehicle_category_id",
        "ride_requests",
        ["vehicle_category_id"],
        unique=False,
    )
    op.add_column(
        "ride_requests",
        sa.Column("vehicle_category_slug", sa.String(length=50), nullable=False, server_default="bike"),
    )
    op.create_index(
        "ix_ride_requests_vehicle_category_slug",
        "ride_requests",
        ["vehicle_category_slug"],
        unique=False,
    )

    # Seed initial vehicle categories + backfill legacy records + default category fares
    conn = op.get_bind()
    now_utc = datetime.now(timezone.utc)
    category_ids: dict[str, uuid.UUID] = {}

    for spec in _seed_categories_data():
        existing_id = conn.execute(
            sa.text("SELECT id FROM vehicle_categories WHERE slug = :slug"),
            {"slug": spec["slug"]},
        ).scalar_one_or_none()
        if existing_id is None:
            cat_id = uuid.uuid4()
            conn.execute(
                sa.text(
                    """
                    INSERT INTO vehicle_categories (
                        id, slug, name, display_name, tagline, description,
                        icon_key, capacity, is_active, is_coming_soon,
                        is_booking_enabled, sort_order, required_documents,
                        captain_eligibility_requirements, metadata,
                        created_at, updated_at
                    ) VALUES (
                        :id, :slug, :name, :display_name, :tagline, :description,
                        :icon_key, :capacity, :is_active, :is_coming_soon,
                        :is_booking_enabled, :sort_order, CAST(:required_documents AS JSON),
                        CAST(:captain_eligibility_requirements AS JSON), CAST(:metadata AS JSON),
                        :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": str(cat_id),
                    "slug": spec["slug"],
                    "name": spec["name"],
                    "display_name": spec["display_name"],
                    "tagline": spec["tagline"],
                    "description": spec["description"],
                    "icon_key": spec["icon_key"],
                    "capacity": spec["capacity"],
                    "is_active": spec["is_active"],
                    "is_coming_soon": spec["is_coming_soon"],
                    "is_booking_enabled": spec["is_booking_enabled"],
                    "sort_order": spec["sort_order"],
                    "required_documents": json.dumps(spec["required_documents"]),
                    "captain_eligibility_requirements": json.dumps(
                        spec["captain_eligibility_requirements"]
                    ),
                    "metadata": json.dumps(spec["metadata_"]),
                    "created_at": now_utc,
                    "updated_at": now_utc,
                },
            )
            category_ids[spec["slug"]] = cat_id
        else:
            category_ids[spec["slug"]] = uuid.UUID(str(existing_id))

    bike_id = str(category_ids["bike"])
    erickshaw_id = str(category_ids["e_rickshaw"])
    auto_id = str(category_ids["auto"])

    conn.execute(
        sa.text(
            "UPDATE fare_configurations SET vehicle_category_id = CAST(:bike_id AS uuid) "
            "WHERE vehicle_category_id IS NULL"
        ),
        {"bike_id": bike_id},
    )
    conn.execute(
        sa.text(
            "UPDATE fare_breakdowns SET vehicle_category_id = CAST(:bike_id AS uuid) "
            "WHERE vehicle_category_id IS NULL"
        ),
        {"bike_id": bike_id},
    )
    conn.execute(
        sa.text(
            "UPDATE ride_requests SET vehicle_category_id = CAST(:bike_id AS uuid), "
            "vehicle_category_slug = 'bike' "
            "WHERE vehicle_category_id IS NULL"
        ),
        {"bike_id": bike_id},
    )
    conn.execute(
        sa.text(
            """
            UPDATE vehicles
            SET vehicle_category_id = CASE
                WHEN LOWER(REPLACE(COALESCE(vehicle_type, ''), '-', '_')) IN ('e_rickshaw', 'erickshaw', 'electric_rickshaw') THEN CAST(:erickshaw_id AS uuid)
                WHEN LOWER(REPLACE(COALESCE(vehicle_type, ''), '-', '_')) IN ('auto', 'auto_rickshaw', 'autorickshaw') THEN CAST(:auto_id AS uuid)
                ELSE CAST(:bike_id AS uuid)
            END
            WHERE vehicle_category_id IS NULL
            """
        ),
        {"bike_id": bike_id, "erickshaw_id": erickshaw_id, "auto_id": auto_id},
    )
    conn.execute(
        sa.text(
            """
            UPDATE vehicles
            SET approval_status = 'approved'
            WHERE EXISTS (
                SELECT 1 FROM captains c
                WHERE c.id = vehicles.captain_id AND CAST(c.status AS TEXT) = 'approved'
            )
            """
        )
    )

    # Seed platform-default category fare configurations if none exist yet
    for spec in _seed_categories_data():
        cat_id = str(category_ids[spec["slug"]])
        fare_def = spec["metadata_"]["fare_defaults"]
        has_cfg = conn.execute(
            sa.text(
                "SELECT id FROM fare_configurations WHERE vehicle_category_id = CAST(:cid AS uuid) "
                "AND city_id IS NULL AND zone_id IS NULL LIMIT 1"
            ),
            {"cid": cat_id},
        ).scalar_one_or_none()
        if has_cfg is None:
            conn.execute(
                sa.text(
                    """
                    INSERT INTO fare_configurations (
                        id, city_id, zone_id, vehicle_category_id, name,
                        base_fare_paise, per_km_fare_paise, per_minute_fare_paise,
                        booking_fee_paise, minimum_fare_paise, min_distance_km,
                        waiting_charge_per_min_paise, cancellation_charge_paise,
                        free_waiting_minutes, rounding_unit_paise, surge_multiplier,
                        config_version, is_active, effective_from, created_at, updated_at
                    ) VALUES (
                        CAST(:id AS uuid), NULL, NULL, CAST(:cid AS uuid), :name,
                        :base_fare, :per_km, :per_min,
                        :booking_fee, :min_fare, :min_dist,
                        :wait_fee, :cancel_fee,
                        :free_wait, :round_unit, :surge,
                        1, TRUE, :eff_from, :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "cid": cat_id,
                    "name": fare_def["name"],
                    "base_fare": fare_def["base_fare_paise"],
                    "per_km": fare_def["per_km_fare_paise"],
                    "per_min": fare_def["per_minute_fare_paise"],
                    "booking_fee": fare_def["booking_fee_paise"],
                    "min_fare": fare_def["minimum_fare_paise"],
                    "min_dist": fare_def["min_distance_km"],
                    "wait_fee": fare_def["waiting_charge_per_min_paise"],
                    "cancel_fee": fare_def["cancellation_charge_paise"],
                    "free_wait": fare_def["free_waiting_minutes"],
                    "round_unit": fare_def["rounding_unit_paise"],
                    "surge": fare_def["surge_multiplier"],
                    "eff_from": now_utc,
                    "created_at": now_utc,
                    "updated_at": now_utc,
                },
            )


def downgrade() -> None:
    op.drop_index("ix_ride_requests_vehicle_category_slug", table_name="ride_requests")
    op.drop_index("ix_ride_requests_vehicle_category_id", table_name="ride_requests")
    op.drop_column("ride_requests", "vehicle_category_slug")
    op.drop_column("ride_requests", "vehicle_category_id")

    op.drop_index("ix_vehicles_approval_status", table_name="vehicles")
    op.drop_index("ix_vehicles_vehicle_category_id", table_name="vehicles")
    op.drop_column("vehicles", "approved_at")
    op.drop_column("vehicles", "approved_by")
    op.drop_column("vehicles", "rejection_reason")
    op.drop_column("vehicles", "approval_status")
    op.drop_column("vehicles", "vehicle_category_id")

    op.drop_index("ix_fare_breakdowns_vehicle_category_id", table_name="fare_breakdowns")
    op.drop_column("fare_breakdowns", "surge_multiplier")
    op.drop_column("fare_breakdowns", "booking_fee_paise")
    op.drop_column("fare_breakdowns", "per_minute_fare_paise")
    op.drop_column("fare_breakdowns", "vehicle_category_id")

    op.drop_index("ix_fare_configurations_vehicle_category_id", table_name="fare_configurations")
    op.drop_column("fare_configurations", "extra_rules")
    op.drop_column("fare_configurations", "config_version")
    op.drop_column("fare_configurations", "surge_multiplier")
    op.drop_column("fare_configurations", "rounding_unit_paise")
    op.drop_column("fare_configurations", "min_distance_km")
    op.drop_column("fare_configurations", "booking_fee_paise")
    op.drop_column("fare_configurations", "per_minute_fare_paise")
    op.drop_column("fare_configurations", "vehicle_category_id")

    op.drop_index("ix_vehicle_category_availability_zone", table_name="vehicle_category_availability")
    op.drop_index("ix_vehicle_category_availability_city", table_name="vehicle_category_availability")
    op.drop_index("ix_vehicle_category_availability_category", table_name="vehicle_category_availability")
    op.drop_table("vehicle_category_availability")

    op.drop_index("ix_vehicle_categories_is_active", table_name="vehicle_categories")
    op.drop_index("ix_vehicle_categories_slug", table_name="vehicle_categories")
    op.drop_table("vehicle_categories")
