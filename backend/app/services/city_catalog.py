"""Catalog of launch-ready Indian cities, metro-wide zone geometry builders, and quick-launch helpers."""

from datetime import datetime, timedelta, timezone
import math
import re
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AdminActionType
from app.models.city import (
    City,
    CitySettings,
    ComplianceRecord,
    ZoneType,
)
from app.models.fare import FareConfiguration
from app.models.user import User
from app.schemas.city import CityCreate
from app.services.audit_service import record_admin_action
from app.services.city_service import (
    DEFAULT_COMPLIANCE_CHECKS,
    build_city_detail,
    create_city_with_defaults,
)
from app.services.geo_service import validate_and_build_polygon_ewkt

# Non-Bengaluru launch hubs covering major Indian metro areas cleanly out of the box.
DEFAULT_LAUNCH_CITIES: list[dict[str, Any]] = [
    {
        "name": "Delhi NCR",
        "state": "Delhi",
        "slug": "delhi",
        "center_lat": 28.6139,
        "center_lng": 77.2090,
        "radius_km": 45.0,
    },
    {
        "name": "Mumbai",
        "state": "Maharashtra",
        "slug": "mumbai",
        "center_lat": 19.0760,
        "center_lng": 72.8777,
        "radius_km": 40.0,
    },
    {
        "name": "Hyderabad",
        "state": "Telangana",
        "slug": "hyderabad",
        "center_lat": 17.3850,
        "center_lng": 78.4867,
        "radius_km": 35.0,
    },
    {
        "name": "Pune",
        "state": "Maharashtra",
        "slug": "pune",
        "center_lat": 18.5204,
        "center_lng": 73.8567,
        "radius_km": 30.0,
    },
    {
        "name": "Jaipur",
        "state": "Rajasthan",
        "slug": "jaipur",
        "center_lat": 26.9124,
        "center_lng": 75.7873,
        "radius_km": 30.0,
    },
    {
        "name": "Lucknow",
        "state": "Uttar Pradesh",
        "slug": "lucknow",
        "center_lat": 26.8467,
        "center_lng": 80.9462,
        "radius_km": 30.0,
    },
]

# Additional coordinates fallback when geocoder is disabled or offline.
KNOWN_INDIAN_CITY_CENTERS: dict[str, tuple[float, float]] = {
    "delhi": (28.6139, 77.2090),
    "new-delhi": (28.6139, 77.2090),
    "delhi-ncr": (28.6139, 77.2090),
    "noida": (28.5355, 77.3910),
    "gurugram": (28.4595, 77.0266),
    "gurgaon": (28.4595, 77.0266),
    "mumbai": (19.0760, 72.8777),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "jaipur": (26.9124, 75.7873),
    "lucknow": (26.8467, 80.9462),
    "kanpur": (26.4499, 80.3319),
    "varanasi": (25.3176, 82.9739),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "ahmedabad": (23.0225, 72.5714),
    "surat": (21.1702, 72.8311),
    "indore": (22.7196, 75.8577),
    "bhopal": (23.2599, 77.4126),
    "patna": (25.5941, 85.1376),
    "chandigarh": (30.7333, 76.7794),
    "nagpur": (21.1458, 79.0882),
    "kochi": (9.9312, 76.2673),
}


def slugify_city(name: str) -> str:
    """Build a URL-safe lowercase slug from a city name."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return cleaned or "city"


def build_circle_ring(
    center_lat: float,
    center_lng: float,
    radius_km: float = 35.0,
    steps: int = 24,
) -> list[list[float]]:
    """Build a closed GeoJSON `[lng, lat]` polygon ring approximating a metro radius circle."""
    clamped_lat = max(-85.0, min(85.0, center_lat))
    lat_deg = radius_km / 111.32
    cos_lat = max(0.1, math.cos(math.radians(clamped_lat)))
    lng_deg = radius_km / (111.32 * cos_lat)

    ring: list[list[float]] = []
    for i in range(steps):
        angle = (2.0 * math.pi * i) / steps
        pt_lat = round(center_lat + lat_deg * math.sin(angle), 6)
        pt_lng = round(center_lng + lng_deg * math.cos(angle), 6)
        ring.append([pt_lng, pt_lat])
    ring.append(list(ring[0]))
    return ring


async def approve_all_compliance_and_authorize(
    city: City,
    admin_user_id: Optional[Any],
    db: AsyncSession,
    *,
    activate: bool = True,
    doc_ref_prefix: str = "QUICK-LAUNCH",
    ip_address: Optional[str] = None,
) -> list[ComplianceRecord]:
    """Ensure all required compliance checks exist, are marked compliant (+365d), and authorize the city."""
    now_utc = datetime.now(timezone.utc)
    valid_until = now_utc + timedelta(days=365)

    records = list(
        (
            await db.execute(
                select(ComplianceRecord).where(ComplianceRecord.city_id == city.id)
            )
        )
        .scalars()
        .all()
    )
    existing_types = {
        r.record_type.value if hasattr(r.record_type, "value") else str(r.record_type)
        for r in records
    }

    for rec_type, title, desc in DEFAULT_COMPLIANCE_CHECKS:
        if rec_type.value not in existing_types:
            rec = ComplianceRecord(
                city_id=city.id,
                record_type=rec_type,
                title=title,
                description=desc,
                is_required=True,
                is_compliant=False,
                created_by=admin_user_id,
            )
            db.add(rec)
            records.append(rec)

    for idx, rec in enumerate(records, start=1):
        rec.is_compliant = True
        rec.document_reference = rec.document_reference or f"{doc_ref_prefix}-{city.slug.upper()}-{idx}"
        rec.approved_at = rec.approved_at or now_utc
        rec.valid_from = rec.valid_from or now_utc
        rec.valid_until = valid_until
        if admin_user_id is not None:
            rec.verified_by = rec.verified_by or admin_user_id
            rec.verified_at = rec.verified_at or now_utc

    city.is_operationally_authorized = True
    city.authorized_at = city.authorized_at or now_utc
    if admin_user_id is not None:
        city.authorized_by = city.authorized_by or admin_user_id
    if activate:
        city.is_active = True

    if admin_user_id is not None:
        await record_admin_action(
            db=db,
            admin_user_id=admin_user_id,
            action_type=AdminActionType.city_authorize,
            description=f"Quick-approved compliance and authorized city '{city.name}'",
            affected_entity_type="city",
            affected_entity_id=city.id,
            city_id=city.id,
            ip_address=ip_address,
        )

    await db.flush()
    return records


async def ensure_metro_zone_for_city(
    city: City,
    *,
    center_lat: float,
    center_lng: float,
    radius_km: float,
    db: AsyncSession,
    zone_name: Optional[str] = None,
):
    """Create a city-wide active service zone if the city has no active pickup+dropoff zone yet."""
    from app.models.city import ServiceZone

    existing_zones = list(
        (
            await db.execute(
                select(ServiceZone).where(
                    ServiceZone.city_id == city.id,
                    ServiceZone.deleted_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if any(z.is_active and z.allows_pickup and z.allows_dropoff for z in existing_zones):
        return existing_zones[0]

    ring = build_circle_ring(center_lat, center_lng, radius_km=radius_km)
    ewkt = validate_and_build_polygon_ewkt(ring)
    target_slug = f"{city.slug}-metro"
    if any(z.slug == target_slug for z in existing_zones):
        target_slug = f"{city.slug}-metro-{len(existing_zones) + 1}"

    zone = ServiceZone(
        city_id=city.id,
        name=zone_name or f"{city.name} Metro Area",
        slug=target_slug,
        zone_type=ZoneType.standard,
        boundary=ewkt,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
    )
    db.add(zone)
    await db.flush()
    return zone


async def ensure_city_fare_config(city: City, db: AsyncSession, admin_user_id: Optional[Any] = None) -> None:
    """Create a sensible default bike-taxi fare config for the city if none exists yet."""
    existing = (
        await db.execute(
            select(FareConfiguration).where(
                FareConfiguration.city_id == city.id,
                FareConfiguration.zone_id.is_(None),
                FareConfiguration.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return

    db.add(
        FareConfiguration(
            city_id=city.id,
            zone_id=None,
            name=f"{city.name} Standard Bike Fare",
            base_fare_paise=1500,
            per_km_fare_paise=700,
            minimum_fare_paise=2000,
            waiting_charge_per_min_paise=100,
            free_waiting_minutes=3,
            cancellation_charge_paise=1500,
            is_active=True,
            effective_from=datetime.now(timezone.utc) - timedelta(minutes=1),
            created_by=admin_user_id,
        )
    )
    await db.flush()


async def quick_launch_city(
    db: AsyncSession,
    *,
    name: str,
    state: str,
    slug: Optional[str],
    center_lat: float,
    center_lng: float,
    radius_km: float = 35.0,
    operating_hours_start: Optional[str] = None,
    operating_hours_end: Optional[str] = None,
    admin_user: Optional[User] = None,
    ip_address: Optional[str] = None,
):
    """Idempotently create or activate a city with compliance, metro coverage zone, and default fare."""
    clean_slug = slugify_city(slug or name)
    city = (
        await db.execute(
            select(City).where(City.slug == clean_slug, City.deleted_at.is_(None))
        )
    ).scalar_one_or_none()

    if city is None:
        if admin_user is not None:
            city = await create_city_with_defaults(
                CityCreate(
                    name=name.strip(),
                    state=state.strip(),
                    slug=clean_slug,
                    timezone="Asia/Kolkata",
                    operating_hours_start=operating_hours_start,
                    operating_hours_end=operating_hours_end,
                ),
                admin_user,
                db,
                ip_address=ip_address,
            )
        else:
            city = City(
                name=name.strip(),
                state=state.strip(),
                country="India",
                slug=clean_slug,
                timezone="Asia/Kolkata",
                is_active=True,
                is_operationally_authorized=True,
                authorized_at=datetime.now(timezone.utc),
                operating_hours_start=operating_hours_start,
                operating_hours_end=operating_hours_end,
            )
            db.add(city)
            await db.flush()
            db.add(CitySettings(city_id=city.id, min_ride_distance_km=0.1, max_ride_distance_km=80.0))
            await db.flush()

    settings_row = (
        await db.execute(select(CitySettings).where(CitySettings.city_id == city.id))
    ).scalar_one_or_none()
    if settings_row is not None:
        settings_row.min_ride_distance_km = min(settings_row.min_ride_distance_km, 0.1)
        settings_row.max_ride_distance_km = max(settings_row.max_ride_distance_km, 80.0)

    await approve_all_compliance_and_authorize(
        city,
        admin_user.id if admin_user is not None else None,
        db,
        activate=True,
        ip_address=ip_address,
    )
    await ensure_metro_zone_for_city(
        city,
        center_lat=center_lat,
        center_lng=center_lng,
        radius_km=radius_km,
        db=db,
    )
    await ensure_city_fare_config(
        city, db, admin_user_id=admin_user.id if admin_user is not None else None
    )
    await db.flush()
    return city


async def seed_default_launch_cities(
    db: AsyncSession, *, admin_user: Optional[User] = None
) -> list[City]:
    """Ensure all non-Bengaluru default Indian launch hubs exist and are active with metro zones."""
    launched: list[City] = []
    for item in DEFAULT_LAUNCH_CITIES:
        city = await quick_launch_city(
            db,
            name=item["name"],
            state=item["state"],
            slug=item["slug"],
            center_lat=item["center_lat"],
            center_lng=item["center_lng"],
            radius_km=item["radius_km"],
            operating_hours_start=None,
            operating_hours_end=None,
            admin_user=admin_user,
        )
        launched.append(city)
    return launched


async def serialize_city_list_for_admin(cities: list[City], db: AsyncSession):
    """Build detailed city responses preserving order."""
    return [await build_city_detail(c, db) for c in cities]
