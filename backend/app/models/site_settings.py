"""Platform branding, dynamic contact details, and analytics settings model."""

import uuid
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base_model import TimestampMixin, UUIDMixin


class PlatformSettings(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "platform_settings"

    # Brand & landing editable materials
    brand_name: Mapped[str] = mapped_column(String(80), nullable=False, default="reisen")
    company_name: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Reisen Mobility Pvt. Ltd."
    )
    support_phone: Mapped[str] = mapped_column(
        String(40), nullable=False, default="+91 80 4568 9000"
    )
    support_email: Mapped[str] = mapped_column(
        String(255), nullable=False, default="support@reisen.in"
    )
    whatsapp_support_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    hero_badge_text: Mapped[str] = mapped_column(
        String(120), nullable=False, default="India's Bike-Only Ride Platform"
    )
    hero_title: Mapped[str] = mapped_column(
        String(180), nullable=False, default="Your City. Your Ride."
    )
    hero_subtitle: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=(
            "Skip gridlock and cut your daily commute in half. Affordable, "
            "helmet-safe bike rides across Indian cities — ready in minutes at "
            "your doorstep."
        ),
    )
    footer_tagline: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Fast, reliable, and safe bike-only ride hailing built for Indian cities.",
    )
    footer_note: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Bike-Only Urban Mobility • India"
    )

    # GoatCounter Analytics & Password Gate
    analytics_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    goatcounter_site_code: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    goatcounter_api_token: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    analytics_password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Admin UPI / QR configuration for Captain weekly commission dispatch
    commission_qr_image_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    commission_upi_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    commission_payee_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    commission_payment_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
