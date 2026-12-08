"""Add multi-provider Rent a Car marketplace tables and car_provider user type.

Revision ID: 0008_rent_a_car_marketplace
Revises: 0007_multi_vehicle_categories
Create Date: 2026-12-08 18:30:00.000000

"""
from datetime import datetime, timezone
from typing import Sequence, Union
import json
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008_rent_a_car_marketplace"
down_revision: Union[str, None] = "0007_multi_vehicle_categories"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PostgreSQL requires ALTER TYPE ADD VALUE outside a multi-statement transaction block
    with op.get_context().autocommit_block():
        op.execute(sa.text("ALTER TYPE user_type_enum ADD VALUE IF NOT EXISTS 'car_provider'"))

    # 1. rental_provider_applications
    op.create_table(
        "rental_provider_applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("application_code", sa.String(length=40), nullable=False),
        sa.Column(
            "applicant_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "primary_city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("business_name", sa.String(length=180), nullable=False),
        sa.Column("business_type", sa.String(length=40), nullable=False, server_default="agency"),
        sa.Column("owner_name", sa.String(length=160), nullable=False),
        sa.Column("mobile_number", sa.String(length=20), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("business_address", sa.Text(), nullable=False),
        sa.Column("service_areas", sa.JSON(), nullable=True),
        sa.Column("operating_city_ids", sa.JSON(), nullable=True),
        sa.Column("years_in_operation", sa.Integer(), nullable=True),
        sa.Column("fleet_size_estimate", sa.Integer(), nullable=True),
        sa.Column("gst_number", sa.String(length=40), nullable=True),
        sa.Column("pan_number", sa.String(length=30), nullable=True),
        sa.Column("operational_notes", sa.Text(), nullable=True),
        sa.Column("upload_token_hash", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("info_request_message", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_provider_applications_code", "rental_provider_applications", ["application_code"], unique=True)
    op.create_index("ix_rental_provider_applications_status", "rental_provider_applications", ["status"])
    op.create_index("ix_rental_provider_applications_city", "rental_provider_applications", ["primary_city_id"])
    op.create_index("ix_rental_provider_applications_email", "rental_provider_applications", ["email"])
    op.create_index("ix_rental_provider_applications_mobile", "rental_provider_applications", ["mobile_number"])

    # 2. rental_providers
    op.create_table(
        "rental_providers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "application_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_provider_applications.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "primary_city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("business_name", sa.String(length=180), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("business_type", sa.String(length=40), nullable=False, server_default="agency"),
        sa.Column("owner_name", sa.String(length=160), nullable=False),
        sa.Column("contact_phone", sa.String(length=20), nullable=False),
        sa.Column("contact_email", sa.String(length=255), nullable=False),
        sa.Column("business_address", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("logo_storage_backend", sa.String(length=30), nullable=True),
        sa.Column("logo_storage_key", sa.String(length=512), nullable=True),
        sa.Column("operating_hours", sa.JSON(), nullable=True),
        sa.Column("service_areas", sa.JSON(), nullable=True),
        sa.Column("pickup_drop_policy", sa.Text(), nullable=True),
        sa.Column("cancellation_policy", sa.Text(), nullable=True),
        sa.Column("gst_number", sa.String(length=40), nullable=True),
        sa.Column("pan_number", sa.String(length=30), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="pending_activation"),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("requires_reverification", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("suspension_reason", sa.Text(), nullable=True),
        sa.Column(
            "approved_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("commission_rate_override_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_providers_user_id", "rental_providers", ["user_id"], unique=True)
    op.create_index("ix_rental_providers_application_id", "rental_providers", ["application_id"], unique=True)
    op.create_index("ix_rental_providers_slug", "rental_providers", ["slug"], unique=True)
    op.create_index("ix_rental_providers_status", "rental_providers", ["status"])
    op.create_index("ix_rental_providers_primary_city_id", "rental_providers", ["primary_city_id"])

    # 3. rental_provider_service_cities
    op.create_table(
        "rental_provider_service_cities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("service_areas", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("provider_id", "city_id", name="uq_rental_provider_city"),
    )
    op.create_index("ix_rental_provider_service_cities_provider", "rental_provider_service_cities", ["provider_id"])
    op.create_index("ix_rental_provider_service_cities_city", "rental_provider_service_cities", ["city_id"])

    # 4. rental_provider_documents
    op.create_table(
        "rental_provider_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "application_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_provider_applications.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("document_type", sa.String(length=50), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_backend", sa.String(length=30), nullable=False, server_default="local"),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="submitted"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_provider_docs_app", "rental_provider_documents", ["application_id"])
    op.create_index("ix_rental_provider_docs_provider", "rental_provider_documents", ["provider_id"])
    op.create_index("ix_rental_provider_docs_status", "rental_provider_documents", ["status"])

    # 5. rental_provider_activation_tokens
    op.create_table(
        "rental_provider_activation_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "application_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_provider_applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_activation_token_hash", "rental_provider_activation_tokens", ["token_hash"], unique=True)
    op.create_index("ix_rental_activation_provider", "rental_provider_activation_tokens", ["provider_id"])
    op.create_index("ix_rental_activation_expires", "rental_provider_activation_tokens", ["expires_at"])

    # 6. rental_provider_status_history
    op.create_table(
        "rental_provider_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "application_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_provider_applications.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("previous_status", sa.String(length=40), nullable=True),
        sa.Column("new_status", sa.String(length=40), nullable=False),
        sa.Column(
            "changed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_provider_hist_app", "rental_provider_status_history", ["application_id"])
    op.create_index("ix_rental_provider_hist_provider", "rental_provider_status_history", ["provider_id"])

    # 7. rental_vehicles
    op.create_table(
        "rental_vehicles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("manufacturer", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("variant", sa.String(length=100), nullable=True),
        sa.Column("model_year", sa.Integer(), nullable=True),
        sa.Column("vehicle_category", sa.String(length=40), nullable=False, server_default="hatchback"),
        sa.Column("color", sa.String(length=50), nullable=True),
        sa.Column("registration_number", sa.String(length=30), nullable=True),
        sa.Column("registration_masked", sa.String(length=30), nullable=True),
        sa.Column("seating_capacity", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("luggage_capacity", sa.String(length=80), nullable=True),
        sa.Column("transmission", sa.String(length=30), nullable=False, server_default="manual"),
        sa.Column("fuel_type", sa.String(length=30), nullable=False, server_default="petrol"),
        sa.Column("has_ac", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("mileage_info", sa.String(length=80), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("supports_self_drive", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("supports_with_driver", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("driver_available", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("driver_charge_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("driver_charge_type", sa.String(length=30), nullable=False, server_default="per_day"),
        sa.Column("driver_availability_hours", sa.String(length=120), nullable=True),
        sa.Column("driver_terms", sa.Text(), nullable=True),
        sa.Column("pickup_location_address", sa.Text(), nullable=False),
        sa.Column("pickup_latitude", sa.Float(), nullable=True),
        sa.Column("pickup_longitude", sa.Float(), nullable=True),
        sa.Column("pickup_drop_instructions", sa.Text(), nullable=True),
        sa.Column("cancellation_policy", sa.Text(), nullable=True),
        sa.Column("rental_terms", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("moderation_status", sa.String(length=30), nullable=False, server_default="approved"),
        sa.Column("moderation_note", sa.Text(), nullable=True),
        sa.Column("is_available_toggle", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_rental_vehicles_discovery",
        "rental_vehicles",
        ["city_id", "status", "moderation_status", "is_available_toggle", "vehicle_category"],
    )
    op.create_index("ix_rental_vehicles_provider_status", "rental_vehicles", ["provider_id", "status"])
    op.create_index("ix_rental_vehicles_deleted_at", "rental_vehicles", ["deleted_at"])

    # 8. rental_vehicle_images
    op.create_table(
        "rental_vehicle_images",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("image_category", sa.String(length=30), nullable=False, server_default="exterior"),
        sa.Column("storage_backend", sa.String(length=30), nullable=False, server_default="local"),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("thumb_storage_key", sa.String(length=512), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_cover", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_hidden_by_admin", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("moderation_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_vehicle_images_vehicle_sort", "rental_vehicle_images", ["vehicle_id", "sort_order"])
    op.create_index("ix_rental_vehicle_images_provider", "rental_vehicle_images", ["provider_id"])

    # 9. rental_vehicle_pricing
    op.create_table(
        "rental_vehicle_pricing",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hourly_rate_paise", sa.BigInteger(), nullable=True),
        sa.Column("daily_rate_paise", sa.BigInteger(), nullable=False),
        sa.Column("weekly_rate_paise", sa.BigInteger(), nullable=True),
        sa.Column("weekend_rate_paise", sa.BigInteger(), nullable=True),
        sa.Column("weekend_days", sa.JSON(), nullable=True),
        sa.Column("seasonal_rules", sa.JSON(), nullable=True),
        sa.Column("peak_date_rules", sa.JSON(), nullable=True),
        sa.Column("included_km_per_day", sa.Integer(), nullable=True),
        sa.Column("included_km_per_hour", sa.Integer(), nullable=True),
        sa.Column("extra_km_charge_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("security_deposit_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_percent", sa.Numeric(5, 2), nullable=False, server_default="0"),
        sa.Column("extra_charges", sa.JSON(), nullable=True),
        sa.Column("pricing_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_vehicle_pricing_vehicle_id", "rental_vehicle_pricing", ["vehicle_id"], unique=True)
    op.create_index("ix_rental_vehicle_pricing_daily_rate", "rental_vehicle_pricing", ["daily_rate_paise"])

    # 10. rental_availability_blocks
    op.create_table(
        "rental_availability_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("block_type", sa.String(length=30), nullable=False, server_default="manual_block"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_avail_blocks_window", "rental_availability_blocks", ["vehicle_id", "start_at", "end_at"])

    # 11. rental_bookings
    op.create_table(
        "rental_bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("booking_code", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column(
            "customer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_vehicles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rental_mode", sa.String(length=30), nullable=False, server_default="self_drive"),
        sa.Column("with_driver", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("pricing_unit_applied", sa.String(length=20), nullable=False, server_default="daily"),
        sa.Column("pickup_type", sa.String(length=30), nullable=False, server_default="provider_hub"),
        sa.Column("pickup_address", sa.Text(), nullable=True),
        sa.Column("dropoff_address", sa.Text(), nullable=True),
        sa.Column("customer_name", sa.String(length=160), nullable=False),
        sa.Column("customer_phone", sa.String(length=20), nullable=False),
        sa.Column("customer_email", sa.String(length=255), nullable=True),
        sa.Column("special_requests", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="booking_requested"),
        sa.Column("payment_method", sa.String(length=40), nullable=False, server_default="pay_at_pickup_cash"),
        sa.Column("payment_status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("base_rental_paise", sa.BigInteger(), nullable=False),
        sa.Column("weekend_peak_adjustment_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("driver_charge_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("extra_charges_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("platform_fee_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("discount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("security_deposit_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_rental_paise", sa.BigInteger(), nullable=False),
        sa.Column("total_payable_paise", sa.BigInteger(), nullable=False),
        sa.Column("platform_commission_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("provider_net_paise", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("pricing_snapshot", sa.JSON(), nullable=False),
        sa.Column("policy_snapshot", sa.JSON(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("cancelled_by", sa.String(length=30), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provider_driver_disabled_conflict", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("customer_user_id", "idempotency_key", name="uq_rental_booking_idempotency"),
    )
    op.create_index("ix_rental_bookings_code", "rental_bookings", ["booking_code"], unique=True)
    op.create_index("ix_rental_bookings_vehicle_window", "rental_bookings", ["vehicle_id", "status", "start_at", "end_at"])
    op.create_index("ix_rental_bookings_provider_status", "rental_bookings", ["provider_id", "status", "created_at"])
    op.create_index("ix_rental_bookings_customer_created", "rental_bookings", ["customer_user_id", "created_at"])

    # 12. rental_booking_status_history
    op.create_table(
        "rental_booking_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("previous_status", sa.String(length=40), nullable=True),
        sa.Column("new_status", sa.String(length=40), nullable=False),
        sa.Column(
            "changed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_role", sa.String(length=30), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_booking_hist_booking", "rental_booking_status_history", ["booking_id", "created_at"])

    # 13. rental_payments
    op.create_table(
        "rental_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("record_type", sa.String(length=40), nullable=False),
        sa.Column("payment_method", sa.String(length=40), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("external_reference", sa.String(length=255), nullable=True),
        sa.Column(
            "verified_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_payments_booking", "rental_payments", ["booking_id"])
    op.create_index("ix_rental_payments_provider", "rental_payments", ["provider_id"])

    # 14. rental_disputes
    op.create_table(
        "rental_disputes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("dispute_code", sa.String(length=40), nullable=False),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_bookings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_providers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "raised_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("raised_by_role", sa.String(length=30), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="open"),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column(
            "resolved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rental_disputes_code", "rental_disputes", ["dispute_code"], unique=True)
    op.create_index("ix_rental_disputes_booking", "rental_disputes", ["booking_id"])
    op.create_index("ix_rental_disputes_status", "rental_disputes", ["status"])

    # 15. rental_marketplace_settings + initial singleton seed
    op.create_table(
        "rental_marketplace_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("is_marketplace_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("default_commission_percent", sa.Numeric(5, 2), nullable=False, server_default="10.00"),
        sa.Column("require_vehicle_moderation", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("max_images_per_vehicle", sa.Integer(), nullable=False, server_default="12"),
        sa.Column("max_image_size_mb", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("allowed_categories", sa.JSON(), nullable=True),
        sa.Column(
            "default_cancellation_policy",
            sa.Text(),
            nullable=False,
            server_default="Free cancellation up to 24 hours before pickup.",
        ),
        sa.Column("activation_link_ttl_hours", sa.Integer(), nullable=False, server_default="72"),
        sa.Column("min_rental_hours", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_rental_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    conn = op.get_bind()
    existing_settings = conn.execute(
        sa.text("SELECT id FROM rental_marketplace_settings LIMIT 1")
    ).scalar_one_or_none()
    if existing_settings is None:
        now_utc = datetime.now(timezone.utc)
        conn.execute(
            sa.text(
                """
                INSERT INTO rental_marketplace_settings (
                    id, is_marketplace_enabled, default_commission_percent,
                    require_vehicle_moderation, max_images_per_vehicle, max_image_size_mb,
                    allowed_categories, default_cancellation_policy,
                    activation_link_ttl_hours, min_rental_hours, max_rental_days,
                    created_at, updated_at
                ) VALUES (
                    CAST(:id AS uuid), TRUE, 10.00,
                    FALSE, 12, 8,
                    CAST(:categories AS JSON), :policy,
                    72, 1, 90,
                    :created_at, :updated_at
                )
                """
            ),
            {
                "id": str(uuid.uuid4()),
                "categories": json.dumps(["hatchback", "sedan", "compact_suv", "suv", "mpv", "luxury", "ev"]),
                "policy": (
                    "Free cancellation up to 24 hours before pickup. Cancellations within 24 hours "
                    "may be subject to provider policy terms shown at booking."
                ),
                "created_at": now_utc,
                "updated_at": now_utc,
            },
        )


def downgrade() -> None:
    op.drop_table("rental_marketplace_settings")
    op.drop_index("ix_rental_disputes_status", table_name="rental_disputes")
    op.drop_index("ix_rental_disputes_booking", table_name="rental_disputes")
    op.drop_index("ix_rental_disputes_code", table_name="rental_disputes")
    op.drop_table("rental_disputes")

    op.drop_index("ix_rental_payments_provider", table_name="rental_payments")
    op.drop_index("ix_rental_payments_booking", table_name="rental_payments")
    op.drop_table("rental_payments")

    op.drop_index("ix_rental_booking_hist_booking", table_name="rental_booking_status_history")
    op.drop_table("rental_booking_status_history")

    op.drop_index("ix_rental_bookings_customer_created", table_name="rental_bookings")
    op.drop_index("ix_rental_bookings_provider_status", table_name="rental_bookings")
    op.drop_index("ix_rental_bookings_vehicle_window", table_name="rental_bookings")
    op.drop_index("ix_rental_bookings_code", table_name="rental_bookings")
    op.drop_table("rental_bookings")

    op.drop_index("ix_rental_avail_blocks_window", table_name="rental_availability_blocks")
    op.drop_table("rental_availability_blocks")

    op.drop_index("ix_rental_vehicle_pricing_daily_rate", table_name="rental_vehicle_pricing")
    op.drop_index("ix_rental_vehicle_pricing_vehicle_id", table_name="rental_vehicle_pricing")
    op.drop_table("rental_vehicle_pricing")

    op.drop_index("ix_rental_vehicle_images_provider", table_name="rental_vehicle_images")
    op.drop_index("ix_rental_vehicle_images_vehicle_sort", table_name="rental_vehicle_images")
    op.drop_table("rental_vehicle_images")

    op.drop_index("ix_rental_vehicles_deleted_at", table_name="rental_vehicles")
    op.drop_index("ix_rental_vehicles_provider_status", table_name="rental_vehicles")
    op.drop_index("ix_rental_vehicles_discovery", table_name="rental_vehicles")
    op.drop_table("rental_vehicles")

    op.drop_index("ix_rental_provider_hist_provider", table_name="rental_provider_status_history")
    op.drop_index("ix_rental_provider_hist_app", table_name="rental_provider_status_history")
    op.drop_table("rental_provider_status_history")

    op.drop_index("ix_rental_activation_expires", table_name="rental_provider_activation_tokens")
    op.drop_index("ix_rental_activation_provider", table_name="rental_provider_activation_tokens")
    op.drop_index("ix_rental_activation_token_hash", table_name="rental_provider_activation_tokens")
    op.drop_table("rental_provider_activation_tokens")

    op.drop_index("ix_rental_provider_docs_status", table_name="rental_provider_documents")
    op.drop_index("ix_rental_provider_docs_provider", table_name="rental_provider_documents")
    op.drop_index("ix_rental_provider_docs_app", table_name="rental_provider_documents")
    op.drop_table("rental_provider_documents")

    op.drop_index("ix_rental_provider_service_cities_city", table_name="rental_provider_service_cities")
    op.drop_index("ix_rental_provider_service_cities_provider", table_name="rental_provider_service_cities")
    op.drop_table("rental_provider_service_cities")

    op.drop_index("ix_rental_providers_primary_city_id", table_name="rental_providers")
    op.drop_index("ix_rental_providers_status", table_name="rental_providers")
    op.drop_index("ix_rental_providers_slug", table_name="rental_providers")
    op.drop_index("ix_rental_providers_application_id", table_name="rental_providers")
    op.drop_index("ix_rental_providers_user_id", table_name="rental_providers")
    op.drop_table("rental_providers")

    op.drop_index("ix_rental_provider_applications_mobile", table_name="rental_provider_applications")
    op.drop_index("ix_rental_provider_applications_email", table_name="rental_provider_applications")
    op.drop_index("ix_rental_provider_applications_city", table_name="rental_provider_applications")
    op.drop_index("ix_rental_provider_applications_status", table_name="rental_provider_applications")
    op.drop_index("ix_rental_provider_applications_code", table_name="rental_provider_applications")
    op.drop_table("rental_provider_applications")
