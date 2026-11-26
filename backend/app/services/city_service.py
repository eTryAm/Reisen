"""
City management service: city creation defaults, compliance gate evaluation,
city detail serialization, and admin city listing.
"""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import get_accessible_city_ids
from app.models.audit import AdminActionType
from app.models.captain import Captain
from app.models.city import (
    City,
    CitySettings,
    ComplianceRecord,
    ComplianceRecordType,
    ServiceZone,
)
from app.models.ride import Ride, RideRequest, RideRequestStatus
from app.models.user import User
from app.schemas.city import (
    CityCreate,
    CityDetailResponse,
    CitySettingsResponse,
    ComplianceSummary,
)
from app.services.audit_service import record_admin_action

DEFAULT_COMPLIANCE_CHECKS: list[tuple[ComplianceRecordType, str, str]] = [
    (
        ComplianceRecordType.aggregator_license,
        "Aggregator Licence",
        "State transport department aggregator licence for bike-taxi operations.",
    ),
    (
        ComplianceRecordType.motorcycle_permit,
        "Motorcycle Permit",
        "Commercial two-wheeler contract carriage / transport permit verification.",
    ),
    (
        ComplianceRecordType.vehicle_eligibility,
        "Vehicle Eligibility",
        "Two-wheeler emission, fitness, age limit, and white/yellow plate compliance.",
    ),
    (
        ComplianceRecordType.insurance_requirement,
        "Insurance Requirement",
        "Third-party and pillion passenger accidental insurance coverage policy.",
    ),
    (
        ComplianceRecordType.captain_eligibility,
        "Captain Eligibility",
        "Driving licence, police verification, and KYC onboarding standards.",
    ),
    (
        ComplianceRecordType.safety_requirement,
        "Safety Requirement",
        "BIS-certified helmets for captain and pillion, SOS button, and speed caps.",
    ),
    (
        ComplianceRecordType.operational_restriction,
        "Operational Restrictions",
        "Local traffic, airport, and restricted-corridor compliance rules.",
    ),
]


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def evaluate_compliance_summary(
    records: List[ComplianceRecord],
    now_utc: Optional[datetime] = None,
) -> tuple[ComplianceSummary, List[str]]:
    """
    Evaluate compliance records against the operational authorization gate.
    Returns (ComplianceSummary, list of blocking reasons).
    """
    ref_now = _as_utc(now_utc) or datetime.now(timezone.utc)
    required_records = [r for r in records if r.is_required]
    required_total = len(required_records)
    required_compliant = 0
    expired_count = 0
    categories: dict[str, bool] = {}
    blockers: List[str] = []

    for rec in records:
        rtype = rec.record_type.value if hasattr(rec.record_type, "value") else str(rec.record_type)
        valid_until = _as_utc(rec.valid_until)
        is_expired = valid_until is not None and valid_until <= ref_now
        if is_expired:
            expired_count += 1
        rec_ok = bool(rec.is_compliant) and not is_expired
        categories[rtype] = categories.get(rtype, True) and rec_ok

        if rec.is_required:
            if rec_ok:
                required_compliant += 1
            else:
                if not rec.is_compliant:
                    blockers.append(f"{rec.title} ({rtype}) is not marked compliant")
                elif is_expired:
                    blockers.append(f"{rec.title} ({rtype}) has expired")

    if required_total == 0:
        blockers.append("No required compliance records exist for this city")

    ready = required_total > 0 and required_compliant == required_total and expired_count == 0
    summary = ComplianceSummary(
        required_total=required_total,
        required_compliant=required_compliant,
        expired_count=expired_count,
        ready_for_authorization=ready,
        categories=categories,
    )
    return summary, blockers


async def create_city_with_defaults(
    payload: CityCreate,
    admin_user: User,
    db: AsyncSession,
    ip_address: Optional[str] = None,
) -> City:
    """
    Create a new City (always is_active=False, is_operationally_authorized=False),
    default CitySettings, and the 7 default required ComplianceRecord items.
    """
    existing = await db.execute(
        select(City).where(City.slug == payload.slug, City.deleted_at.is_(None))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="City slug already exists",
        )

    city = City(
        name=payload.name,
        state=payload.state,
        country=payload.country,
        slug=payload.slug,
        timezone=payload.timezone,
        is_active=False,
        is_operationally_authorized=False,
        operating_hours_start=payload.operating_hours_start,
        operating_hours_end=payload.operating_hours_end,
    )
    db.add(city)
    await db.flush()

    db.add(CitySettings(city_id=city.id))

    for rec_type, title, desc in DEFAULT_COMPLIANCE_CHECKS:
        db.add(
            ComplianceRecord(
                city_id=city.id,
                record_type=rec_type,
                title=title,
                description=desc,
                is_required=True,
                is_compliant=False,
                created_by=admin_user.id,
            )
        )

    await record_admin_action(
        db=db,
        admin_user_id=admin_user.id,
        action_type=AdminActionType.city_create,
        description=f"Created city '{city.name}' ({city.slug}) in inactive/unauthorized state",
        affected_entity_type="city",
        affected_entity_id=city.id,
        city_id=city.id,
        ip_address=ip_address,
    )
    await db.flush()
    return city


async def build_city_detail(city: City, db: AsyncSession) -> CityDetailResponse:
    """Build a complete CityDetailResponse including metrics, compliance, and settings."""
    zones_count = (
        await db.execute(
            select(func.count(ServiceZone.id)).where(
                ServiceZone.city_id == city.id, ServiceZone.deleted_at.is_(None)
            )
        )
    ).scalar() or 0

    captains_count = (
        await db.execute(
            select(func.count(Captain.id)).where(Captain.city_id == city.id)
        )
    ).scalar() or 0

    active_rides_count = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                RideRequest.city_id == city.id,
                RideRequest.status.in_(
                    [
                        RideRequestStatus.assigned,
                        RideRequestStatus.captain_arrived,
                        RideRequestStatus.in_progress,
                    ]
                ),
            )
        )
    ).scalar() or 0

    records = (
        await db.execute(
            select(ComplianceRecord)
            .where(ComplianceRecord.city_id == city.id)
            .order_by(ComplianceRecord.created_at.asc())
        )
    ).scalars().all()
    summary, _ = evaluate_compliance_summary(list(records))

    settings_row = (
        await db.execute(select(CitySettings).where(CitySettings.city_id == city.id))
    ).scalar_one_or_none()

    return CityDetailResponse(
        id=city.id,
        name=city.name,
        state=city.state,
        country=city.country,
        slug=city.slug,
        timezone=city.timezone,
        is_active=city.is_active,
        is_operationally_authorized=city.is_operationally_authorized,
        authorized_by=city.authorized_by,
        authorized_at=city.authorized_at,
        operating_hours_start=city.operating_hours_start,
        operating_hours_end=city.operating_hours_end,
        created_at=city.created_at,
        zones_count=int(zones_count),
        captains_count=int(captains_count),
        active_rides_count=int(active_rides_count),
        compliance_summary=summary,
        settings=CitySettingsResponse.model_validate(settings_row) if settings_row else None,
    )


async def list_admin_cities_for_user(
    current_user: User, db: AsyncSession
) -> List[CityDetailResponse]:
    """List all non-deleted cities accessible to `current_user`."""
    accessible = await get_accessible_city_ids(current_user.id, db)
    stmt = select(City).where(City.deleted_at.is_(None)).order_by(City.name.asc())
    if accessible is not None:
        if not accessible:
            return []
        stmt = stmt.where(City.id.in_(accessible))

    cities = (await db.execute(stmt)).scalars().all()
    return [await build_city_detail(c, db) for c in cities]
