"""Singleton Rent a Car marketplace policy/settings service."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rental import RentalMarketplaceSettings


async def ensure_rental_marketplace_settings(db: AsyncSession) -> RentalMarketplaceSettings:
    row = (await db.execute(select(RentalMarketplaceSettings).limit(1))).scalar_one_or_none()
    if row is None:
        row = RentalMarketplaceSettings(
            is_marketplace_enabled=True,
            default_commission_percent=10.0,
            require_vehicle_moderation=False,
            max_images_per_vehicle=12,
            max_image_size_mb=8,
            allowed_categories=["hatchback", "sedan", "compact_suv", "suv", "mpv", "luxury", "ev"],
            default_cancellation_policy=(
                "Free cancellation up to 24 hours before pickup. Cancellations within 24 hours "
                "may be subject to provider policy terms shown at booking."
            ),
            activation_link_ttl_hours=72,
            min_rental_hours=1,
            max_rental_days=90,
        )
        db.add(row)
        await db.flush()
    return row
