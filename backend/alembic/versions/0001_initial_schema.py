"""Initial schema for Reisen platform.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-25 01:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import geoalchemy2

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

    # 1. users
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mobile_number", sa.String(length=15), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("hashed_password", sa.String(length=255), nullable=True),
        sa.Column("totp_secret", sa.String(length=64), nullable=True),
        sa.Column(
            "user_type",
            sa.Enum("passenger", "captain", "admin", name="user_type_enum"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_mobile_number", "users", ["mobile_number"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_user_type", "users", ["user_type"])
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"])

    # 2. user_profiles
    op.create_table(
        "user_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("profile_photo_url", sa.String(length=1024), nullable=True),
        sa.Column("date_of_birth", sa.DateTime(timezone=True), nullable=True),
        sa.Column("gender", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_profiles_id", "user_profiles", ["id"])
    op.create_index("ix_user_profiles_user_id", "user_profiles", ["user_id"], unique=True)

    # 3. roles
    op.create_table(
        "roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system_role", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_roles_id", "roles", ["id"])
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    # 4. permissions
    op.create_table(
        "permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("module", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_permissions_id", "permissions", ["id"])
    op.create_index("ix_permissions_code", "permissions", ["code"], unique=True)
    op.create_index("ix_permissions_module", "permissions", ["module"])

    # 5. cities
    op.create_table(
        "cities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("state", sa.String(length=255), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False, server_default="India"),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("timezone", sa.String(length=50), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_operationally_authorized", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("authorized_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("operating_hours_start", sa.String(length=10), nullable=True),
        sa.Column("operating_hours_end", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["authorized_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cities_id", "cities", ["id"])
    op.create_index("ix_cities_slug", "cities", ["slug"], unique=True)
    op.create_index("ix_cities_is_active", "cities", ["is_active"])
    op.create_index("ix_cities_deleted_at", "cities", ["deleted_at"])

    # 6. user_roles
    op.create_table(
        "user_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_roles_id", "user_roles", ["id"])
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"])
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])
    op.create_index("ix_user_roles_city_id", "user_roles", ["city_id"])

    # 7. role_permissions
    op.create_table(
        "role_permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )
    op.create_index("ix_role_permissions_id", "role_permissions", ["id"])
    op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    # 8. service_zones
    op.create_table(
        "service_zones",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "boundary",
            geoalchemy2.types.Geometry(geometry_type="POLYGON", srid=4326, from_text="ST_GeomFromEWKT", name="geometry"),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allows_pickup", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allows_dropoff", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "zone_type",
            sa.Enum("standard", "airport", "restricted", name="zone_type_enum"),
            nullable=False,
        ),
        sa.Column("operating_hours_start", sa.String(length=10), nullable=True),
        sa.Column("operating_hours_end", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("city_id", "slug", name="uq_zone_city_slug"),
    )
    op.create_index("ix_service_zones_id", "service_zones", ["id"])
    op.create_index("ix_service_zones_city_id", "service_zones", ["city_id"])
    op.create_index("ix_service_zones_slug", "service_zones", ["slug"])
    op.create_index("ix_service_zones_is_active", "service_zones", ["is_active"])
    op.create_index("ix_service_zones_deleted_at", "service_zones", ["deleted_at"])

    # 9. city_settings
    op.create_table(
        "city_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("default_language", sa.String(length=10), nullable=False, server_default="en"),
        sa.Column("supported_languages", sa.JSON(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="INR"),
        sa.Column("max_ride_distance_km", sa.Float(), nullable=False, server_default=sa.text("50.0")),
        sa.Column("min_ride_distance_km", sa.Float(), nullable=False, server_default=sa.text("0.5")),
        sa.Column("captain_search_radius_km", sa.Float(), nullable=False, server_default=sa.text("5.0")),
        sa.Column("request_expiry_seconds", sa.Integer(), nullable=False, server_default=sa.text("30")),
        sa.Column("max_assignment_attempts", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("allow_inter_zone_rides", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_city_settings_id", "city_settings", ["id"])
    op.create_index("ix_city_settings_city_id", "city_settings", ["city_id"], unique=True)

    # 10. compliance_records
    op.create_table(
        "compliance_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "record_type",
            sa.Enum(
                "aggregator_license",
                "motorcycle_permit",
                "vehicle_eligibility",
                "insurance_requirement",
                "captain_eligibility",
                "safety_requirement",
                "operational_restriction",
                "other",
                name="compliance_record_type_enum",
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_compliant", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("document_reference", sa.String(length=255), nullable=True),
        sa.Column("document_url", sa.String(length=1024), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_compliance_records_id", "compliance_records", ["id"])
    op.create_index("ix_compliance_records_city_id", "compliance_records", ["city_id"])

    # 11. captains
    op.create_table(
        "captains",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum("pending_verification", "approved", "rejected", "suspended", name="captain_status_enum"),
            nullable=False,
        ),
        sa.Column("is_online", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("current_latitude", sa.Float(), nullable=True),
        sa.Column("current_longitude", sa.Float(), nullable=True),
        sa.Column("location_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_rides", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_earnings_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("outstanding_dues_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("rating_average", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("rating_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_captains_id", "captains", ["id"])
    op.create_index("ix_captains_user_id", "captains", ["user_id"], unique=True)
    op.create_index("ix_captains_city_id", "captains", ["city_id"])
    op.create_index("ix_captains_status", "captains", ["status"])
    op.create_index("ix_captains_is_online", "captains", ["is_online"])
    op.create_index("ix_captains_is_available", "captains", ["is_available"])

    # 12. captain_documents
    op.create_table(
        "captain_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "document_type",
            sa.Enum(
                "profile_photo",
                "aadhaar_front",
                "aadhaar_back",
                "pan_card",
                "driving_license_front",
                "driving_license_back",
                "vehicle_rc",
                "vehicle_insurance",
                "vehicle_permit",
                "vehicle_fitness",
                "other",
                name="captain_document_type_enum",
            ),
            nullable=False,
        ),
        sa.Column("file_url", sa.String(length=1024), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "not_submitted",
                "submitted",
                "under_review",
                "approved",
                "rejected",
                "expired",
                "reverification_required",
                name="document_status_enum",
            ),
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expiry_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_captain_documents_id", "captain_documents", ["id"])
    op.create_index("ix_captain_documents_captain_id", "captain_documents", ["captain_id"])
    op.create_index("ix_captain_documents_status", "captain_documents", ["status"])

    # 13. vehicles
    op.create_table(
        "vehicles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("registration_number", sa.String(length=20), nullable=False),
        sa.Column("make", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=50), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("vehicle_type", sa.String(length=50), nullable=False, server_default="motorcycle"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vehicles_id", "vehicles", ["id"])
    op.create_index("ix_vehicles_captain_id", "vehicles", ["captain_id"])
    op.create_index("ix_vehicles_registration_number", "vehicles", ["registration_number"], unique=True)

    # 14. vehicle_documents
    op.create_table(
        "vehicle_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "document_type",
            sa.Enum("rc", "insurance", "permit", "fitness", "other", name="vehicle_document_type_enum"),
            nullable=False,
        ),
        sa.Column("file_url", sa.String(length=1024), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "not_submitted",
                "submitted",
                "under_review",
                "approved",
                "rejected",
                "expired",
                "reverification_required",
                name="document_status_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vehicle_documents_id", "vehicle_documents", ["id"])
    op.create_index("ix_vehicle_documents_vehicle_id", "vehicle_documents", ["vehicle_id"])
    op.create_index("ix_vehicle_documents_status", "vehicle_documents", ["status"])

    # 15. passengers
    op.create_table(
        "passengers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("total_rides", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("rating_average", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("rating_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_blocked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("block_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_passengers_id", "passengers", ["id"])
    op.create_index("ix_passengers_user_id", "passengers", ["user_id"], unique=True)
    op.create_index("ix_passengers_is_blocked", "passengers", ["is_blocked"])

    # 16. emergency_contacts
    op.create_table(
        "emergency_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("mobile_number", sa.String(length=15), nullable=False),
        sa.Column("relationship", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_emergency_contacts_id", "emergency_contacts", ["id"])
    op.create_index("ix_emergency_contacts_passenger_id", "emergency_contacts", ["passenger_id"])

    # 17. fare_configurations
    op.create_table(
        "fare_configurations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("zone_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("base_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("per_km_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("minimum_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("waiting_charge_per_min_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("cancellation_charge_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("free_waiting_minutes", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["zone_id"], ["service_zones.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fare_configurations_id", "fare_configurations", ["id"])
    op.create_index("ix_fare_configurations_city_id", "fare_configurations", ["city_id"])
    op.create_index("ix_fare_configurations_zone_id", "fare_configurations", ["zone_id"])
    op.create_index("ix_fare_configurations_is_active", "fare_configurations", ["is_active"])

    # 18. promotions
    op.create_table(
        "promotions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "discount_type",
            sa.Enum("fixed", "percentage", name="discount_type_enum"),
            nullable=False,
        ),
        sa.Column("discount_value_paise", sa.BigInteger(), nullable=True),
        sa.Column("discount_percent", sa.Float(), nullable=True),
        sa.Column("minimum_fare_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("maximum_discount_paise", sa.BigInteger(), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column("usage_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_promotions_id", "promotions", ["id"])
    op.create_index("ix_promotions_code", "promotions", ["code"], unique=True)
    op.create_index("ix_promotions_city_id", "promotions", ["city_id"])
    op.create_index("ix_promotions_is_active", "promotions", ["is_active"])

    # 19. ride_requests
    op.create_table(
        "ride_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pickup_latitude", sa.Float(), nullable=False),
        sa.Column("pickup_longitude", sa.Float(), nullable=False),
        sa.Column("pickup_address", sa.Text(), nullable=True),
        sa.Column("destination_latitude", sa.Float(), nullable=False),
        sa.Column("destination_longitude", sa.Float(), nullable=False),
        sa.Column("destination_address", sa.Text(), nullable=True),
        sa.Column("pickup_zone_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("destination_zone_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("estimated_distance_km", sa.Float(), nullable=True),
        sa.Column("estimated_duration_minutes", sa.Integer(), nullable=True),
        sa.Column("estimated_fare_paise", sa.BigInteger(), nullable=True),
        sa.Column("fare_configuration_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("promo_code_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "searching",
                "assigned",
                "captain_arrived",
                "in_progress",
                "completed",
                "cancelled",
                "expired",
                "no_captain_found",
                name="ride_request_status_enum",
            ),
            nullable=False,
        ),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["destination_zone_id"], ["service_zones.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["fare_configuration_id"], ["fare_configurations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pickup_zone_id"], ["service_zones.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["promo_code_id"], ["promotions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ride_requests_id", "ride_requests", ["id"])
    op.create_index("ix_ride_requests_passenger_id", "ride_requests", ["passenger_id"])
    op.create_index("ix_ride_requests_status", "ride_requests", ["status"])
    op.create_index("ix_ride_requests_city_id", "ride_requests", ["city_id"])

    # 20. rides
    op.create_table(
        "rides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("captain_arrived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ride_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ride_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column(
            "cancelled_by",
            sa.Enum("passenger", "captain", "admin", "system", name="cancelled_by_enum"),
            nullable=True,
        ),
        sa.Column("actual_distance_km", sa.Float(), nullable=True),
        sa.Column("actual_duration_minutes", sa.Integer(), nullable=True),
        sa.Column("final_fare_paise", sa.BigInteger(), nullable=True),
        sa.Column("start_otp", sa.String(length=255), nullable=True),
        sa.Column("otp_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["request_id"], ["ride_requests.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rides_id", "rides", ["id"])
    op.create_index("ix_rides_request_id", "rides", ["request_id"], unique=True)
    op.create_index("ix_rides_passenger_id", "rides", ["passenger_id"])
    op.create_index("ix_rides_captain_id", "rides", ["captain_id"])

    # 21. ride_assignments
    op.create_table(
        "ride_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("offered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "response",
            sa.Enum("pending", "accepted", "rejected", "timeout", name="assignment_response_enum"),
            nullable=False,
        ),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ride_request_id"], ["ride_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_request_id", "captain_id", name="uq_assignment_captain"),
    )
    op.create_index("ix_ride_assignments_id", "ride_assignments", ["id"])
    op.create_index("ix_ride_assignments_ride_request_id", "ride_assignments", ["ride_request_id"])
    op.create_index("ix_ride_assignments_captain_id", "ride_assignments", ["captain_id"])
    op.create_index("ix_ride_assignments_response", "ride_assignments", ["response"])

    # 22. ride_status_history
    op.create_table(
        "ride_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_status", sa.String(length=50), nullable=True),
        sa.Column("new_status", sa.String(length=50), nullable=False),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("changed_by_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ride_request_id"], ["ride_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ride_status_history_id", "ride_status_history", ["id"])
    op.create_index("ix_ride_status_history_ride_request_id", "ride_status_history", ["ride_request_id"])

    # 23. location_updates
    op.create_table(
        "location_updates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy_meters", sa.Float(), nullable=True),
        sa.Column("speed_kmh", sa.Float(), nullable=True),
        sa.Column("bearing", sa.Float(), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_stale", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_location_updates_id", "location_updates", ["id"])
    op.create_index("ix_location_updates_captain_id", "location_updates", ["captain_id"])
    op.create_index("ix_location_updates_ride_id", "location_updates", ["ride_id"])
    op.create_index("ix_location_updates_timestamp", "location_updates", ["timestamp"])

    # 24. ride_otps
    op.create_table(
        "ride_otps",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("otp_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_used", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ride_otps_id", "ride_otps", ["id"])
    op.create_index("ix_ride_otps_ride_id", "ride_otps", ["ride_id"], unique=True)

    # 25. fare_breakdowns
    op.create_table(
        "fare_breakdowns",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fare_config_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("base_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("distance_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("waiting_fare_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("promo_discount_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("final_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("waiting_minutes", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("calculation_version", sa.String(length=20), nullable=False, server_default="v1"),
        sa.Column("calculated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("snapshot_config", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["fare_config_id"], ["fare_configurations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fare_breakdowns_id", "fare_breakdowns", ["id"])
    op.create_index("ix_fare_breakdowns_ride_id", "fare_breakdowns", ["ride_id"], unique=True)
    op.create_index("ix_fare_breakdowns_fare_config_id", "fare_breakdowns", ["fare_config_id"])

    # 26. commission_configurations
    op.create_table(
        "commission_configurations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("commission_rate_percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("minimum_commission_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_commission_configurations_id", "commission_configurations", ["id"])
    op.create_index("ix_commission_configurations_city_id", "commission_configurations", ["city_id"])

    # 27. financial_ledger
    op.create_table(
        "financial_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "entity_type",
            sa.Enum("captain", "passenger", "platform", name="ledger_entity_type_enum"),
            nullable=False,
        ),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "transaction_type",
            sa.Enum(
                "ride_earning",
                "commission",
                "settlement",
                "adjustment",
                "refund",
                "penalty",
                name="ledger_transaction_type_enum",
            ),
            nullable=False,
        ),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("balance_after_paise", sa.BigInteger(), nullable=False),
        sa.Column("reference_id", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_financial_ledger_id", "financial_ledger", ["id"])
    op.create_index("ix_financial_ledger_entity_type", "financial_ledger", ["entity_type"])
    op.create_index("ix_financial_ledger_entity_id", "financial_ledger", ["entity_id"])
    op.create_index("ix_financial_ledger_transaction_type", "financial_ledger", ["transaction_type"])
    op.create_index("ix_financial_ledger_ride_id", "financial_ledger", ["ride_id"])
    op.create_index("ix_financial_ledger_created_at", "financial_ledger", ["created_at"])

    # 28. cash_collections
    op.create_table(
        "cash_collections",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("total_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("commission_paise", sa.BigInteger(), nullable=False),
        sa.Column("captain_earning_paise", sa.BigInteger(), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cash_collections_id", "cash_collections", ["id"])
    op.create_index("ix_cash_collections_ride_id", "cash_collections", ["ride_id"], unique=True)
    op.create_index("ix_cash_collections_captain_id", "cash_collections", ["captain_id"])
    op.create_index("ix_cash_collections_passenger_id", "cash_collections", ["passenger_id"])

    # 29. settlements
    op.create_table(
        "settlements",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_rides", sa.Integer(), nullable=False),
        sa.Column("total_fare_paise", sa.BigInteger(), nullable=False),
        sa.Column("total_commission_paise", sa.BigInteger(), nullable=False),
        sa.Column("total_adjustments_paise", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("net_payable_paise", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "confirmed", "paid", name="settlement_status_enum"),
            nullable=False,
        ),
        sa.Column("settled_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["settled_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_settlements_id", "settlements", ["id"])
    op.create_index("ix_settlements_captain_id", "settlements", ["captain_id"])
    op.create_index("ix_settlements_status", "settlements", ["status"])

    # 30. payments
    op.create_table(
        "payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("settlement_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column(
            "payment_method",
            sa.Enum("cash", "bank_transfer", "adjustment", name="payment_method_enum"),
            nullable=False,
        ),
        sa.Column("reference_number", sa.String(length=255), nullable=True),
        sa.Column(
            "status",
            sa.Enum("pending", "completed", "failed", name="payment_status_enum"),
            nullable=False,
        ),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["settlement_id"], ["settlements.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payments_id", "payments", ["id"])
    op.create_index("ix_payments_settlement_id", "payments", ["settlement_id"])
    op.create_index("ix_payments_ride_id", "payments", ["ride_id"])
    op.create_index("ix_payments_status", "payments", ["status"])

    # 31. ratings
    op.create_table(
        "ratings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rater_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "rated_entity_type",
            sa.Enum("captain", "passenger", name="rated_entity_type_enum"),
            nullable=False,
        ),
        sa.Column("rated_entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["rater_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ride_id", "rater_id", "rated_entity_type", name="uq_rating_ride_rater_entity"),
    )
    op.create_index("ix_ratings_id", "ratings", ["id"])
    op.create_index("ix_ratings_ride_id", "ratings", ["ride_id"])
    op.create_index("ix_ratings_rater_id", "ratings", ["rater_id"])
    op.create_index("ix_ratings_rated_entity_id", "ratings", ["rated_entity_id"])

    # 32. reviews
    op.create_table(
        "reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rating_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["rating_id"], ["ratings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reviews_id", "reviews", ["id"])
    op.create_index("ix_reviews_rating_id", "reviews", ["rating_id"], unique=True)

    # 33. promotion_usages
    op.create_table(
        "promotion_usages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("promotion_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("discount_applied_paise", sa.BigInteger(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["promotion_id"], ["promotions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_promotion_usages_id", "promotion_usages", ["id"])
    op.create_index("ix_promotion_usages_promotion_id", "promotion_usages", ["promotion_id"])
    op.create_index("ix_promotion_usages_passenger_id", "promotion_usages", ["passenger_id"])
    op.create_index("ix_promotion_usages_ride_id", "promotion_usages", ["ride_id"])

    # 34. support_tickets
    op.create_table(
        "support_tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_number", sa.String(length=50), nullable=False),
        sa.Column("passenger_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("captain_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ride_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "category",
            sa.Enum(
                "payment_dispute",
                "lost_item",
                "safety_concern",
                "driver_behavior",
                "app_issue",
                "other",
                name="ticket_category_enum",
            ),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            sa.Enum("open", "in_progress", "resolved", "closed", name="ticket_status_enum"),
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.Enum("low", "medium", "high", "urgent", name="ticket_priority_enum"),
            nullable=False,
        ),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["captain_id"], ["captains.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["passenger_id"], ["passengers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ride_id"], ["rides.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_support_tickets_id", "support_tickets", ["id"])
    op.create_index("ix_support_tickets_ticket_number", "support_tickets", ["ticket_number"], unique=True)
    op.create_index("ix_support_tickets_passenger_id", "support_tickets", ["passenger_id"])
    op.create_index("ix_support_tickets_captain_id", "support_tickets", ["captain_id"])
    op.create_index("ix_support_tickets_ride_id", "support_tickets", ["ride_id"])
    op.create_index("ix_support_tickets_status", "support_tickets", ["status"])
    op.create_index("ix_support_tickets_priority", "support_tickets", ["priority"])

    # 35. ticket_messages
    op.create_table(
        "ticket_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_internal_note", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_id"], ["support_tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ticket_messages_id", "ticket_messages", ["id"])
    op.create_index("ix_ticket_messages_ticket_id", "ticket_messages", ["ticket_id"])

    # 36. notification_templates
    op.create_table(
        "notification_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "channel",
            sa.Enum("sms", "push", "email", "in_app", name="notification_channel_enum"),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("body_template", sa.Text(), nullable=False),
        sa.Column("variables", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notification_templates_id", "notification_templates", ["id"])
    op.create_index("ix_notification_templates_code", "notification_templates", ["code"], unique=True)

    # 37. notifications
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "channel",
            postgresql.ENUM("sms", "push", "email", "in_app", name="notification_channel_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "sent", "failed", "read", name="notification_status_enum"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["template_id"], ["notification_templates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_id", "notifications", ["id"])
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_status", "notifications", ["status"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])

    # 38. audit_logs
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=100), nullable=False),
        sa.Column("resource_id", sa.String(length=255), nullable=True),
        sa.Column("old_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_id", "audit_logs", ["id"])
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource_type", "audit_logs", ["resource_type"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    # 39. admin_activity_logs
    op.create_table(
        "admin_activity_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("admin_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "action_type",
            sa.Enum(
                "captain_approve",
                "captain_reject",
                "captain_suspend",
                "city_create",
                "city_update",
                "city_authorize",
                "compliance_update",
                "city_admin_assign",
                "zone_manage",
                "fare_update",
                "commission_update",
                "settlement_manage",
                "user_block",
                "role_assign",
                "ticket_update",
                "other",
                name="admin_action_type_enum",
            ),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("affected_entity_type", sa.String(length=100), nullable=True),
        sa.Column("affected_entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("city_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["admin_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_activity_logs_id", "admin_activity_logs", ["id"])
    op.create_index("ix_admin_activity_logs_admin_user_id", "admin_activity_logs", ["admin_user_id"])
    op.create_index("ix_admin_activity_logs_action_type", "admin_activity_logs", ["action_type"])
    op.create_index("ix_admin_activity_logs_city_id", "admin_activity_logs", ["city_id"])
    op.create_index("ix_admin_activity_logs_created_at", "admin_activity_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("admin_activity_logs")
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("notification_templates")
    op.drop_table("ticket_messages")
    op.drop_table("support_tickets")
    op.drop_table("promotion_usages")
    op.drop_table("reviews")
    op.drop_table("ratings")
    op.drop_table("payments")
    op.drop_table("settlements")
    op.drop_table("cash_collections")
    op.drop_table("financial_ledger")
    op.drop_table("commission_configurations")
    op.drop_table("fare_breakdowns")
    op.drop_table("ride_otps")
    op.drop_table("location_updates")
    op.drop_table("ride_status_history")
    op.drop_table("ride_assignments")
    op.drop_table("rides")
    op.drop_table("ride_requests")
    op.drop_table("promotions")
    op.drop_table("fare_configurations")
    op.drop_table("emergency_contacts")
    op.drop_table("passengers")
    op.drop_table("vehicle_documents")
    op.drop_table("vehicles")
    op.drop_table("captain_documents")
    op.drop_table("captains")
    op.drop_table("compliance_records")
    op.drop_table("city_settings")
    op.drop_table("service_zones")
    op.drop_table("role_permissions")
    op.drop_table("user_roles")
    op.drop_table("cities")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("user_profiles")
    op.drop_table("users")

    for enum_name in (
        "admin_action_type_enum",
        "notification_status_enum",
        "notification_channel_enum",
        "ticket_priority_enum",
        "ticket_status_enum",
        "ticket_category_enum",
        "rated_entity_type_enum",
        "payment_status_enum",
        "payment_method_enum",
        "settlement_status_enum",
        "ledger_transaction_type_enum",
        "ledger_entity_type_enum",
        "assignment_response_enum",
        "cancelled_by_enum",
        "ride_request_status_enum",
        "discount_type_enum",
        "vehicle_document_type_enum",
        "document_status_enum",
        "captain_document_type_enum",
        "captain_status_enum",
        "compliance_record_type_enum",
        "zone_type_enum",
        "user_type_enum",
    ):
        op.execute(f"DROP TYPE IF EXISTS {enum_name};")
