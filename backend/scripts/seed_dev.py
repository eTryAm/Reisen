"""
Development database seed script.

Seeds:
- RBAC roles & permissions
- Dev Super Admin (admin@reisen.in) & City Admin for Bengaluru (blr.admin@reisen.in)
- 3 sample cities:
  1. Bengaluru (compliant, authorized, active, with Indiranagar, Koramangala, Kempegowda Airport zones)
  2. Hyderabad (compliant, authorized, active, with HITEC City zone)
  3. Jaipur (incomplete compliance, unauthorized, inactive)

Usage:
    cd backend
    python -m scripts.seed_dev
"""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

# Ensure backend root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.captain import (
    Captain,
    CaptainDocument,
    CaptainStatus,
    DocumentStatus,
    DocumentType,
    Vehicle,
)
from app.models.city import (
    City,
    CitySettings,
    ComplianceRecord,
    ServiceZone,
    ZoneType,
)
from app.models.fare import FareConfiguration
from app.models.financial import CommissionConfiguration
from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.models.promotion import DiscountType, Promotion
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.city_service import DEFAULT_COMPLIANCE_CHECKS
from app.services.geo_service import validate_and_build_polygon_ewkt
from app.services.rbac_seed import seed_roles_and_permissions


async def _ensure_admin_user(
    db: AsyncSession,
    email: str,
    mobile: str,
    full_name: str,
    password: str,
) -> User:
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(
            mobile_number=mobile,
            email=email,
            hashed_password=hash_password(password),
            totp_secret="JBSWY3DPEHPK3PXP",  # Dev TOTP secret
            user_type=UserType.admin,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        await db.flush()
        db.add(UserProfile(user_id=user.id, full_name=full_name))
        await db.flush()
    return user


async def _ensure_city(
    db: AsyncSession,
    *,
    name: str,
    state: str,
    slug: str,
    authorized: bool,
    active: bool,
    admin_id,
    compliant_count: int,
    op_start: str | None = None,
    op_end: str | None = None,
) -> City:
    city = (await db.execute(select(City).where(City.slug == slug))).scalar_one_or_none()
    now_utc = datetime.now(timezone.utc)
    if city is None:
        city = City(
            name=name,
            state=state,
            country="India",
            slug=slug,
            timezone="Asia/Kolkata",
            is_active=active,
            is_operationally_authorized=authorized,
            authorized_by=admin_id if authorized else None,
            authorized_at=now_utc if authorized else None,
            operating_hours_start=op_start,
            operating_hours_end=op_end,
        )
        db.add(city)
        await db.flush()

        db.add(CitySettings(city_id=city.id, supported_languages=["en", "hi"]))
        for idx, (rec_type, title, desc) in enumerate(DEFAULT_COMPLIANCE_CHECKS):
            is_ok = idx < compliant_count
            db.add(
                ComplianceRecord(
                    city_id=city.id,
                    record_type=rec_type,
                    title=title,
                    description=desc,
                    is_required=True,
                    is_compliant=is_ok,
                    document_reference=f"KA-DOC-{idx + 1:03d}" if is_ok else None,
                    approved_at=now_utc if is_ok else None,
                    valid_from=now_utc - timedelta(days=30) if is_ok else None,
                    valid_until=now_utc + timedelta(days=365) if is_ok else None,
                    verified_by=admin_id if is_ok else None,
                    verified_at=now_utc if is_ok else None,
                    created_by=admin_id,
                )
            )

        db.add(
            FareConfiguration(
                city_id=city.id,
                name=f"{name} Standard Bike Fare",
                base_fare_paise=1500,
                per_km_fare_paise=700,
                minimum_fare_paise=2000,
                waiting_charge_per_min_paise=100,
                cancellation_charge_paise=1500,
                free_waiting_minutes=3,
                is_active=True,
                effective_from=now_utc,
                created_by=admin_id,
            )
        )
        db.add(
            CommissionConfiguration(
                city_id=city.id,
                commission_rate_percent=15.0,
                minimum_commission_paise=200,
                is_active=True,
                effective_from=now_utc,
                created_by=admin_id,
            )
        )
        await db.flush()
    elif op_start is None and op_end is None and (city.operating_hours_start is not None or city.operating_hours_end is not None):
        # Ensure active dev cities run 24/7 so local testing works at any hour
        city.operating_hours_start = None
        city.operating_hours_end = None
        await db.flush()
    return city


async def _ensure_zone(
    db: AsyncSession,
    *,
    city_id,
    name: str,
    slug: str,
    zone_type: ZoneType,
    coordinates: list[list[float]],
    description: str,
) -> ServiceZone:
    zone = (
        await db.execute(
            select(ServiceZone).where(ServiceZone.city_id == city_id, ServiceZone.slug == slug)
        )
    ).scalar_one_or_none()
    if zone is None:
        zone = ServiceZone(
            city_id=city_id,
            name=name,
            slug=slug,
            description=description,
            boundary=validate_and_build_polygon_ewkt(coordinates),
            is_active=True,
            allows_pickup=True,
            allows_dropoff=True,
            zone_type=zone_type,
        )
        db.add(zone)
        await db.flush()
    elif zone.operating_hours_start is not None or zone.operating_hours_end is not None:
        zone.operating_hours_start = None
        zone.operating_hours_end = None
        await db.flush()
    return zone


async def run_seed() -> None:
    settings = get_settings()
    if not settings.is_development:
        raise RuntimeError("seed_dev.py can only run when ENVIRONMENT=development")

    async with AsyncSessionLocal() as db:
        role_map = await seed_roles_and_permissions(db)
        super_admin = await _ensure_admin_user(
            db, "admin@reisen.in", "9000000001", "Reisen Super Admin", "Admin@Reisen123"
        )
        blr_admin = await _ensure_admin_user(
            db, "blr.admin@reisen.in", "9000000002", "Bengaluru City Admin", "CityAdmin@123"
        )

        # Assign Super Admin globally (city_id=None)
        sa_role = role_map["Super Admin"]
        existing_sa = (
            await db.execute(
                select(UserRole).where(
                    UserRole.user_id == super_admin.id,
                    UserRole.role_id == sa_role.id,
                    UserRole.city_id.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_sa is None:
            db.add(UserRole(user_id=super_admin.id, role_id=sa_role.id, city_id=None))

        # Seed 3 sample cities
        blr = await _ensure_city(
            db,
            name="Bengaluru",
            state="Karnataka",
            slug="bengaluru",
            authorized=True,
            active=True,
            admin_id=super_admin.id,
            compliant_count=7,
        )
        hyd = await _ensure_city(
            db,
            name="Hyderabad",
            state="Telangana",
            slug="hyderabad",
            authorized=True,
            active=True,
            admin_id=super_admin.id,
            compliant_count=7,
        )
        await _ensure_city(
            db,
            name="Jaipur",
            state="Rajasthan",
            slug="jaipur",
            authorized=False,
            active=False,
            admin_id=super_admin.id,
            compliant_count=2,
        )

        # Scope blr.admin@reisen.in strictly to Bengaluru
        ca_role = role_map["City Admin"]
        existing_ca = (
            await db.execute(
                select(UserRole).where(
                    UserRole.user_id == blr_admin.id,
                    UserRole.role_id == ca_role.id,
                    UserRole.city_id == blr.id,
                )
            )
        ).scalar_one_or_none()
        if existing_ca is None:
            db.add(
                UserRole(
                    user_id=blr_admin.id,
                    role_id=ca_role.id,
                    city_id=blr.id,
                    assigned_by=super_admin.id,
                )
            )

        # Bengaluru Zones
        await _ensure_zone(
            db,
            city_id=blr.id,
            name="Indiranagar",
            slug="indiranagar",
            zone_type=ZoneType.standard,
            coordinates=[
                [77.625, 12.965],
                [77.655, 12.965],
                [77.655, 12.990],
                [77.625, 12.990],
            ],
            description="East Bengaluru commercial and residential hub",
        )
        await _ensure_zone(
            db,
            city_id=blr.id,
            name="Koramangala",
            slug="koramangala",
            zone_type=ZoneType.standard,
            coordinates=[
                [77.605, 12.920],
                [77.640, 12.920],
                [77.640, 12.948],
                [77.605, 12.948],
            ],
            description="South-East Bengaluru startup corridor",
        )
        await _ensure_zone(
            db,
            city_id=blr.id,
            name="Kempegowda Airport",
            slug="kempegowda-airport",
            zone_type=ZoneType.airport,
            coordinates=[
                [77.685, 13.180],
                [77.730, 13.180],
                [77.730, 13.220],
                [77.685, 13.220],
            ],
            description="KIA designated two-wheeler pickup/dropoff zone",
        )

        # Hyderabad Zone
        await _ensure_zone(
            db,
            city_id=hyd.id,
            name="HITEC City",
            slug="hitec-city",
            zone_type=ZoneType.standard,
            coordinates=[
                [78.360, 17.430],
                [78.395, 17.430],
                [78.395, 17.460],
                [78.360, 17.460],
            ],
            description="Madhapur / HITEC City IT corridor",
        )

        # Default dev promo code matching UI hint ("REISEN20")
        existing_promo = (
            await db.execute(select(Promotion).where(Promotion.code == "REISEN20"))
        ).scalar_one_or_none()
        if existing_promo is None:
            now_utc = datetime.now(timezone.utc)
            db.add(
                Promotion(
                    code="REISEN20",
                    description="Flat ₹20 off on bike rides (minimum ₹25)",
                    discount_type=DiscountType.fixed,
                    discount_value_paise=2000,
                    minimum_fare_paise=2500,
                    start_at=now_utc - timedelta(days=1),
                    end_at=now_utc + timedelta(days=365),
                    city_id=None,
                    is_active=True,
                )
            )

        # Seed approved Bengaluru Captain (Vikram Nair, 9000000010)
        now_utc = datetime.now(timezone.utc)
        cap_user = (
            await db.execute(select(User).where(User.mobile_number == "9000000010"))
        ).scalar_one_or_none()
        if cap_user is None:
            cap_user = User(
                mobile_number="9000000010",
                email="vikram.nair@reisen.in",
                user_type=UserType.captain,
                is_active=True,
                is_verified=True,
            )
            db.add(cap_user)
            await db.flush()
            db.add(UserProfile(user_id=cap_user.id, full_name="Vikram Nair"))
            await db.flush()

        captain = (
            await db.execute(select(Captain).where(Captain.user_id == cap_user.id))
        ).scalar_one_or_none()
        if captain is None:
            captain = Captain(
                user_id=cap_user.id,
                city_id=blr.id,
                status=CaptainStatus.approved,
                is_online=False,
                is_available=False,
                current_latitude=12.9784,
                current_longitude=77.6408,
                location_updated_at=now_utc,
                rating_average=4.9,
                rating_count=12,
            )
            db.add(captain)
            await db.flush()

            db.add(
                Vehicle(
                    captain_id=captain.id,
                    registration_number="KA-03-MN-4829",
                    make="Honda",
                    model="Activa 6G",
                    color="Matte Axis Grey",
                    year=2023,
                    vehicle_type="motorcycle",
                    is_active=True,
                )
            )
            for doc_type, fname in (
                (DocumentType.profile_photo, "vikram_photo.jpg"),
                (DocumentType.aadhaar_front, "vikram_aadhaar.jpg"),
                (DocumentType.driving_license_front, "vikram_dl.jpg"),
                (DocumentType.vehicle_rc, "ka03mn4829_rc.jpg"),
            ):
                db.add(
                    CaptainDocument(
                        captain_id=captain.id,
                        document_type=doc_type,
                        file_url=f"uploads/seed/{fname}",
                        file_name=fname,
                        file_size_bytes=102400,
                        mime_type="image/jpeg",
                        status=DocumentStatus.approved,
                        reviewed_by=super_admin.id,
                        reviewed_at=now_utc,
                    )
                )

        # Platform default commission (city_id=None)
        plat_comm = (
            await db.execute(
                select(CommissionConfiguration).where(
                    CommissionConfiguration.city_id.is_(None),
                    CommissionConfiguration.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if plat_comm is None:
            db.add(
                CommissionConfiguration(
                    city_id=None,
                    commission_rate_percent=15.0,
                    minimum_commission_paise=200,
                    is_active=True,
                    effective_from=now_utc - timedelta(days=1),
                    created_by=super_admin.id,
                )
            )

        # Sample percentage promo code ("BIKE15")
        promo_b15 = (
            await db.execute(select(Promotion).where(Promotion.code == "BIKE15"))
        ).scalar_one_or_none()
        if promo_b15 is None:
            db.add(
                Promotion(
                    code="BIKE15",
                    description="15% off up to ₹50 on bike rides (minimum ₹40)",
                    discount_type=DiscountType.percentage,
                    discount_percent=15.0,
                    minimum_fare_paise=4000,
                    maximum_discount_paise=5000,
                    start_at=now_utc - timedelta(days=1),
                    end_at=now_utc + timedelta(days=365),
                    city_id=None,
                    is_active=True,
                )
            )

        # Welcome notification for seeded Captain Vikram Nair
        existing_notif = (
            await db.execute(select(Notification).where(Notification.user_id == cap_user.id))
        ).scalar_one_or_none()
        if existing_notif is None:
            db.add(
                Notification(
                    user_id=cap_user.id,
                    channel=NotificationChannel.in_app,
                    subject="Welcome to Reisen Bengaluru!",
                    body="Your Captain account is approved. Toggle Go Online anytime to receive bike ride offers.",
                    status=NotificationStatus.sent,
                    sent_at=now_utc,
                )
            )

        await db.commit()
        print("Development seed complete: roles, admins, Bengaluru, Hyderabad, Jaipur, REISEN20, BIKE15, Captain Vikram Nair.")


if __name__ == "__main__":
    asyncio.run(run_seed())
