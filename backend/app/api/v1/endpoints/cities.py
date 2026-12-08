"""City management, Compliance Gate, Settings, Pricing, and City Admin endpoints."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import (
    get_optional_current_user,
    require_admin,
    require_city_access,
    require_city_permission,
    require_permission,
    verify_city_read_access,
)
from app.models.audit import AdminActionType
from app.models.captain import Captain, CaptainStatus
from app.models.city import (
    City,
    CitySettings,
    ComplianceRecord,
    ComplianceRecordType,
    ServiceZone,
)
from app.models.fare import FareConfiguration
from app.models.financial import CommissionConfiguration
from app.models.ride import Ride, RideRequest, RideRequestStatus
from app.models.user import Role, User, UserProfile, UserRole, UserType
from app.schemas.city import (
    AutoMetroZoneRequest,
    CityAdminAssignmentResponse,
    CityAdminAssignRequest,
    CityAuthorizeRequest,
    CityCommissionPolicyUpdate,
    CityCreate,
    CityDetailResponse,
    CityFarePolicyUpdate,
    CityPerformanceResponse,
    CityQuickLaunchRequest,
    CityResponse,
    CitySettingsResponse,
    CitySettingsUpdate,
    CityUpdate,
    CommissionConfigResponse,
    ComplianceRecordCreate,
    ComplianceRecordResponse,
    ComplianceRecordUpdate,
)
from app.schemas.fare import FareConfigResponse
from app.services.audit_service import record_admin_action, record_audit_log
from app.services.city_catalog import (
    KNOWN_INDIAN_CITY_CENTERS,
    approve_all_compliance_and_authorize,
    ensure_city_fare_config,
    ensure_metro_zone_for_city,
    quick_launch_city,
    seed_default_launch_cities,
    slugify_city,
)
from app.services.city_service import (
    build_city_detail,
    create_city_with_defaults,
    evaluate_compliance_summary,
    list_admin_cities_for_user,
)
from app.services.maps_service import GeocodingService

router = APIRouter()


async def _get_city_or_404(city_id: UUID, db: AsyncSession) -> City:
    result = await db.execute(select(City).where(City.id == city_id, City.deleted_at.is_(None)))
    city = result.scalar_one_or_none()
    if not city:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City not found")
    return city


@router.get("", response_model=List[CityResponse])
async def list_active_cities(db: AsyncSession = Depends(get_db)):
    """Public endpoint: returns only active AND operationally authorized cities."""
    result = await db.execute(
        select(City)
        .where(
            City.is_active.is_(True),
            City.is_operationally_authorized.is_(True),
            City.deleted_at.is_(None),
        )
        .order_by(City.name.asc())
    )
    return result.scalars().all()


@router.get("/manage", response_model=List[CityDetailResponse])
async def list_managed_cities(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin endpoint: list all non-deleted cities scoped to admin's permissions."""
    return await list_admin_cities_for_user(current_user, db)


@router.post("", response_model=CityDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_city(
    payload: CityCreate,
    request: Request,
    current_user: User = Depends(require_permission("city.create", global_only=True)),
    db: AsyncSession = Depends(get_db),
):
    """Create a new city (global city.create permission). Starts inactive & unauthorized."""
    ip = request.client.host if request.client else None
    city = await create_city_with_defaults(payload, current_user, db, ip_address=ip)
    return await build_city_detail(city, db)


async def _resolve_city_coordinates(
    city_name: str,
    state_name: str,
    slug: str,
    lat: Optional[float],
    lng: Optional[float],
) -> tuple[float, float]:
    if lat is not None and lng is not None:
        return lat, lng

    known = KNOWN_INDIAN_CITY_CENTERS.get(slug) or KNOWN_INDIAN_CITY_CENTERS.get(
        slugify_city(city_name)
    )
    if known is not None:
        return known

    try:
        geo = await GeocodingService.geocode(f"{city_name}, {state_name}, India")
        return float(geo["latitude"]), float(geo["longitude"])
    except HTTPException as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not resolve coordinates for {city_name}, {state_name}. Please supply center latitude and longitude.",
        ) from exc


@router.post("/quick-launch", response_model=CityDetailResponse, status_code=status.HTTP_201_CREATED)
async def quick_launch_city_endpoint(
    payload: CityQuickLaunchRequest,
    request: Request,
    current_user: User = Depends(require_permission("city.create", global_only=True)),
    db: AsyncSession = Depends(get_db),
):
    """One-click launch: create/update city, verify baseline compliance, authorize, activate, and add metro coverage zone."""
    slug = slugify_city(payload.slug or payload.name)
    center_lat, center_lng = await _resolve_city_coordinates(
        payload.name.strip(),
        payload.state.strip(),
        slug,
        payload.center_latitude,
        payload.center_longitude,
    )
    city = await quick_launch_city(
        db,
        name=payload.name,
        state=payload.state,
        slug=slug,
        center_lat=center_lat,
        center_lng=center_lng,
        radius_km=payload.radius_km,
        operating_hours_start=payload.operating_hours_start,
        operating_hours_end=payload.operating_hours_end,
        admin_user=current_user,
        ip_address=request.client.host if request.client else None,
    )
    return await build_city_detail(city, db)


@router.post("/launch-presets", response_model=List[CityDetailResponse])
async def launch_default_hubs_endpoint(
    current_user: User = Depends(require_permission("city.create", global_only=True)),
    db: AsyncSession = Depends(get_db),
):
    """One-click launch all default non-Bengaluru Indian metro hubs (Delhi NCR, Mumbai, Hyderabad, Pune, Jaipur, Lucknow)."""
    cities = await seed_default_launch_cities(db, admin_user=current_user)
    return [await build_city_detail(c, db) for c in cities]


@router.get("/{city_id}", response_model=CityDetailResponse)
async def get_city(
    city_id: UUID,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get city details. Public if active & authorized; otherwise requires admin with city access."""
    city = await _get_city_or_404(city_id, db)
    if not (city.is_active and city.is_operationally_authorized):
        if current_user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
        utype = current_user.user_type.value if hasattr(current_user.user_type, "value") else str(current_user.user_type)
        if utype != UserType.admin.value:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
        await verify_city_read_access(current_user.id, city_id, db)
    return await build_city_detail(city, db)


@router.put("/{city_id}", response_model=CityDetailResponse)
async def update_city(
    city_id: UUID,
    payload: CityUpdate,
    request: Request,
    current_user: User = Depends(require_city_permission("city.update")),
    db: AsyncSession = Depends(get_db),
):
    """Update city fields (requires city.update + city access)."""
    city = await _get_city_or_404(city_id, db)
    updates = payload.model_dump(exclude_unset=True)

    if updates.get("is_active") is True and not city.is_operationally_authorized:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot activate city before operational authorization is granted",
        )

    old_snapshot = {
        "name": city.name,
        "state": city.state,
        "timezone": city.timezone,
        "is_active": city.is_active,
        "operating_hours_start": city.operating_hours_start,
        "operating_hours_end": city.operating_hours_end,
    }
    for field, val in updates.items():
        setattr(city, field, val)

    ip = request.client.host if request.client else None
    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_update,
        description=f"Updated city '{city.name}'",
        affected_entity_type="city",
        affected_entity_id=city.id,
        city_id=city.id,
        metadata={"updated_fields": list(updates.keys())},
        ip_address=ip,
    )
    await record_audit_log(
        db=db,
        user_id=current_user.id,
        action="city.update",
        resource_type="city",
        resource_id=str(city.id),
        old_value=old_snapshot,
        new_value=updates,
        ip_address=ip,
    )
    await db.flush()
    return await build_city_detail(city, db)


@router.post("/{city_id}/activate", response_model=CityDetailResponse)
async def activate_city(
    city_id: UUID,
    request: Request,
    current_user: User = Depends(require_city_permission("city.update")),
    db: AsyncSession = Depends(get_db),
):
    """Activate an operationally authorized city."""
    city = await _get_city_or_404(city_id, db)
    if not city.is_operationally_authorized:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot activate city before operational authorization is granted",
        )
    city.is_active = True
    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_update,
        description=f"Activated city '{city.name}'",
        affected_entity_type="city",
        affected_entity_id=city.id,
        city_id=city.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return await build_city_detail(city, db)


@router.post("/{city_id}/deactivate", response_model=CityDetailResponse)
async def deactivate_city(
    city_id: UUID,
    request: Request,
    current_user: User = Depends(require_city_permission("city.update")),
    db: AsyncSession = Depends(get_db),
):
    """Pause/deactivate a city."""
    city = await _get_city_or_404(city_id, db)
    city.is_active = False
    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_update,
        description=f"Deactivated city '{city.name}'",
        affected_entity_type="city",
        affected_entity_id=city.id,
        city_id=city.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return await build_city_detail(city, db)


@router.post("/{city_id}/authorize", response_model=CityDetailResponse)
async def authorize_city(
    city_id: UUID,
    request: Request,
    payload: Optional[CityAuthorizeRequest] = Body(default=None),
    current_user: User = Depends(require_city_permission("city.authorize")),
    db: AsyncSession = Depends(get_db),
):
    """
    Operational Authorization Gate:
    Verifies all required ComplianceRecord entries are compliant and non-expired.
    """
    city = await _get_city_or_404(city_id, db)
    records = (
        await db.execute(select(ComplianceRecord).where(ComplianceRecord.city_id == city.id))
    ).scalars().all()
    summary, blockers = evaluate_compliance_summary(list(records))
    if not summary.ready_for_authorization:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Compliance gate failed: {'; '.join(blockers)}",
        )

    city.is_operationally_authorized = True
    city.authorized_by = current_user.id
    city.authorized_at = datetime.now(timezone.utc)
    if payload and payload.activate:
        city.is_active = True

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_authorize,
        description=f"Authorized city '{city.name}' for operations (activate={bool(payload and payload.activate)})",
        affected_entity_type="city",
        affected_entity_id=city.id,
        city_id=city.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return await build_city_detail(city, db)


@router.post("/{city_id}/quick-approve-compliance", response_model=CityDetailResponse)
async def quick_approve_compliance_endpoint(
    city_id: UUID,
    request: Request,
    current_user: User = Depends(require_city_permission("city.authorize")),
    db: AsyncSession = Depends(get_db),
):
    """Approve all required compliance items and authorize + activate an existing city in one click."""
    city = await _get_city_or_404(city_id, db)
    await approve_all_compliance_and_authorize(
        city,
        current_user.id,
        db,
        activate=True,
        ip_address=request.client.host if request.client else None,
    )
    await ensure_city_fare_config(city, db, admin_user_id=current_user.id)
    await db.flush()
    return await build_city_detail(city, db)


@router.post("/{city_id}/auto-metro-zone", response_model=CityDetailResponse)
async def auto_create_metro_zone_endpoint(
    city_id: UUID,
    payload: Optional[AutoMetroZoneRequest] = Body(default=None),
    current_user: User = Depends(require_city_permission("city.update")),
    db: AsyncSession = Depends(get_db),
):
    """Auto-create a wide metro coverage zone around the city center so rides work across the entire city."""
    city = await _get_city_or_404(city_id, db)
    req = payload or AutoMetroZoneRequest()
    center_lat, center_lng = await _resolve_city_coordinates(
        city.name,
        city.state,
        city.slug,
        req.center_latitude,
        req.center_longitude,
    )
    await ensure_metro_zone_for_city(
        city,
        center_lat=center_lat,
        center_lng=center_lng,
        radius_km=req.radius_km,
        db=db,
        zone_name=req.zone_name,
    )
    await ensure_city_fare_config(city, db, admin_user_id=current_user.id)
    await db.flush()
    return await build_city_detail(city, db)


@router.post("/{city_id}/revoke-authorization", response_model=CityDetailResponse)
async def revoke_city_authorization(
    city_id: UUID,
    request: Request,
    current_user: User = Depends(require_city_permission("city.authorize")),
    db: AsyncSession = Depends(get_db),
):
    """Revoke operational authorization and deactivate the city."""
    city = await _get_city_or_404(city_id, db)
    city.is_operationally_authorized = False
    city.is_active = False

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_authorize,
        description=f"Revoked operational authorization for '{city.name}'",
        affected_entity_type="city",
        affected_entity_id=city.id,
        city_id=city.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return await build_city_detail(city, db)


@router.get("/{city_id}/settings", response_model=CitySettingsResponse)
async def get_city_settings(
    city_id: UUID,
    current_user: User = Depends(require_city_access()),
    db: AsyncSession = Depends(get_db),
):
    """Get CitySettings for a city."""
    await _get_city_or_404(city_id, db)
    settings_row = (
        await db.execute(select(CitySettings).where(CitySettings.city_id == city_id))
    ).scalar_one_or_none()
    if not settings_row:
        settings_row = CitySettings(city_id=city_id)
        db.add(settings_row)
        await db.flush()
    await db.refresh(settings_row)
    return settings_row


@router.put("/{city_id}/settings", response_model=CitySettingsResponse)
async def update_city_settings(
    city_id: UUID,
    payload: CitySettingsUpdate,
    request: Request,
    current_user: User = Depends(require_city_permission("city.update")),
    db: AsyncSession = Depends(get_db),
):
    """Update CitySettings for a city."""
    city = await _get_city_or_404(city_id, db)
    settings_row = (
        await db.execute(select(CitySettings).where(CitySettings.city_id == city_id))
    ).scalar_one_or_none()
    if not settings_row:
        settings_row = CitySettings(city_id=city_id)
        db.add(settings_row)

    updates = payload.model_dump(exclude_unset=True)
    new_min = updates.get("min_ride_distance_km", settings_row.min_ride_distance_km)
    new_max = updates.get("max_ride_distance_km", settings_row.max_ride_distance_km)
    if new_min is not None and new_max is not None and new_min > new_max:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_ride_distance_km cannot exceed max_ride_distance_km",
        )

    for field, val in updates.items():
        setattr(settings_row, field, val)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_update,
        description=f"Updated settings for '{city.name}'",
        affected_entity_type="city_settings",
        affected_entity_id=city.id,
        city_id=city.id,
        metadata=updates,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(settings_row)
    return settings_row


@router.get("/{city_id}/compliance", response_model=List[ComplianceRecordResponse])
async def list_city_compliance(
    city_id: UUID,
    current_user: User = Depends(require_city_access()),
    db: AsyncSession = Depends(get_db),
):
    """List all compliance records for a city."""
    await _get_city_or_404(city_id, db)
    records = (
        await db.execute(
            select(ComplianceRecord)
            .where(ComplianceRecord.city_id == city_id)
            .order_by(ComplianceRecord.created_at.asc())
        )
    ).scalars().all()
    return records


@router.post("/{city_id}/compliance", response_model=ComplianceRecordResponse, status_code=status.HTTP_201_CREATED)
async def create_compliance_record(
    city_id: UUID,
    payload: ComplianceRecordCreate,
    request: Request,
    current_user: User = Depends(require_city_permission("compliance.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Create a custom or additional compliance record for a city."""
    city = await _get_city_or_404(city_id, db)
    try:
        rec_type = ComplianceRecordType(payload.record_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid record_type: {payload.record_type}",
        )

    now_utc = datetime.now(timezone.utc)
    record = ComplianceRecord(
        city_id=city_id,
        record_type=rec_type,
        title=payload.title,
        description=payload.description,
        is_required=payload.is_required,
        is_compliant=payload.is_compliant,
        document_reference=payload.document_reference,
        document_url=payload.document_url,
        approved_at=payload.approved_at or (now_utc if payload.is_compliant else None),
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        verified_by=current_user.id if payload.is_compliant else None,
        verified_at=now_utc if payload.is_compliant else None,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(record)
    await db.flush()

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.compliance_update,
        description=f"Added compliance check '{record.title}' for '{city.name}'",
        affected_entity_type="compliance_record",
        affected_entity_id=record.id,
        city_id=city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(record)
    return record


@router.put("/{city_id}/compliance/{record_id}", response_model=ComplianceRecordResponse)
async def update_compliance_record(
    city_id: UUID,
    record_id: UUID,
    payload: ComplianceRecordUpdate,
    request: Request,
    current_user: User = Depends(require_city_permission("compliance.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Verify or update a compliance record for a city."""
    city = await _get_city_or_404(city_id, db)
    record = (
        await db.execute(
            select(ComplianceRecord).where(
                ComplianceRecord.id == record_id, ComplianceRecord.city_id == city_id
            )
        )
    ).scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compliance record not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(record, field, val)

    now_utc = datetime.now(timezone.utc)
    if "is_compliant" in updates:
        record.verified_by = current_user.id
        record.verified_at = now_utc
        if updates["is_compliant"] and record.approved_at is None:
            record.approved_at = now_utc

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.compliance_update,
        description=f"Updated compliance check '{record.title}' (is_compliant={record.is_compliant}) for '{city.name}'",
        affected_entity_type="compliance_record",
        affected_entity_id=record.id,
        city_id=city_id,
        metadata={"is_compliant": record.is_compliant},
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(record)
    return record


@router.get("/{city_id}/admins", response_model=List[CityAdminAssignmentResponse])
async def list_city_admins(
    city_id: UUID,
    current_user: User = Depends(require_city_access()),
    db: AsyncSession = Depends(get_db),
):
    """List admin role assignments scoped to a city."""
    await _get_city_or_404(city_id, db)
    rows = (
        await db.execute(
            select(UserRole, User, Role, UserProfile)
            .join(User, User.id == UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .outerjoin(UserProfile, UserProfile.user_id == User.id)
            .where(UserRole.city_id == city_id, User.deleted_at.is_(None))
            .order_by(UserRole.assigned_at.desc())
        )
    ).all()

    return [
        CityAdminAssignmentResponse(
            id=ur.id,
            user_id=u.id,
            email=u.email,
            full_name=prof.full_name if prof else None,
            role_id=r.id,
            role_name=r.name,
            city_id=ur.city_id,
            assigned_at=ur.assigned_at,
        )
        for ur, u, r, prof in rows
    ]


@router.post("/{city_id}/admins", response_model=CityAdminAssignmentResponse, status_code=status.HTTP_201_CREATED)
async def assign_city_admin(
    city_id: UUID,
    payload: CityAdminAssignRequest,
    request: Request,
    current_user: User = Depends(require_permission("admin.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Assign a city-scoped admin role to a user."""
    city = await _get_city_or_404(city_id, db)

    if not payload.user_id and not payload.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either user_id or email must be provided",
        )

    stmt = select(User).where(User.deleted_at.is_(None))
    if payload.user_id:
        stmt = stmt.where(User.id == payload.user_id)
    else:
        stmt = stmt.where(User.email == payload.email)

    target_user = (await db.execute(stmt)).scalar_one_or_none()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found")

    role = (
        await db.execute(select(Role).where(Role.name == payload.role_name))
    ).scalar_one_or_none()
    if not role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role '{payload.role_name}' not found",
        )

    existing = (
        await db.execute(
            select(UserRole).where(
                UserRole.user_id == target_user.id,
                UserRole.role_id == role.id,
                UserRole.city_id == city_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User already has this role for this city",
        )

    ur = UserRole(
        user_id=target_user.id,
        role_id=role.id,
        city_id=city_id,
        assigned_by=current_user.id,
    )
    db.add(ur)
    await db.flush()

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_admin_assign,
        description=f"Assigned '{role.name}' on '{city.name}' to user {target_user.email or target_user.id}",
        affected_entity_type="user_role",
        affected_entity_id=ur.id,
        city_id=city_id,
        metadata={"target_user_id": str(target_user.id), "role": role.name},
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()

    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == target_user.id))
    ).scalar_one_or_none()

    return CityAdminAssignmentResponse(
        id=ur.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=profile.full_name if profile else None,
        role_id=role.id,
        role_name=role.name,
        city_id=ur.city_id,
        assigned_at=ur.assigned_at,
    )


@router.delete("/{city_id}/admins/{user_id}")
async def revoke_city_admin(
    city_id: UUID,
    user_id: UUID,
    request: Request,
    current_user: User = Depends(require_permission("admin.manage")),
    db: AsyncSession = Depends(get_db),
):
    """Revoke city-scoped admin role assignments for `user_id` in `city_id`."""
    city = await _get_city_or_404(city_id, db)
    roles = (
        await db.execute(
            select(UserRole).where(UserRole.city_id == city_id, UserRole.user_id == user_id)
        )
    ).scalars().all()
    if not roles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="City admin assignment not found")

    for ur in roles:
        await db.delete(ur)

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.city_admin_assign,
        description=f"Revoked city admin access on '{city.name}' from user {user_id}",
        affected_entity_type="user",
        affected_entity_id=user_id,
        city_id=city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    return {"message": "City admin access revoked", "user_id": str(user_id), "city_id": str(city_id)}


@router.get("/{city_id}/performance", response_model=CityPerformanceResponse)
async def get_city_performance(
    city_id: UUID,
    current_user: User = Depends(require_city_access()),
    db: AsyncSession = Depends(get_db),
):
    """Get operational performance KPIs for a city."""
    city = await _get_city_or_404(city_id, db)

    total_captains = (
        await db.execute(select(func.count(Captain.id)).where(Captain.city_id == city_id))
    ).scalar() or 0
    online_captains = (
        await db.execute(
            select(func.count(Captain.id)).where(Captain.city_id == city_id, Captain.is_online.is_(True))
        )
    ).scalar() or 0
    approved_captains = (
        await db.execute(
            select(func.count(Captain.id)).where(
                Captain.city_id == city_id, Captain.status == CaptainStatus.approved
            )
        )
    ).scalar() or 0

    total_zones = (
        await db.execute(
            select(func.count(ServiceZone.id)).where(
                ServiceZone.city_id == city_id, ServiceZone.deleted_at.is_(None)
            )
        )
    ).scalar() or 0
    active_zones = (
        await db.execute(
            select(func.count(ServiceZone.id)).where(
                ServiceZone.city_id == city_id,
                ServiceZone.deleted_at.is_(None),
                ServiceZone.is_active.is_(True),
            )
        )
    ).scalar() or 0

    total_rides = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(RideRequest.city_id == city_id)
        )
    ).scalar() or 0
    active_rides = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                RideRequest.city_id == city_id,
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
    completed_rides = (
        await db.execute(
            select(func.count(Ride.id))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                RideRequest.city_id == city_id,
                RideRequest.status == RideRequestStatus.completed,
            )
        )
    ).scalar() or 0
    total_revenue_paise = (
        await db.execute(
            select(func.coalesce(func.sum(Ride.final_fare_paise), 0))
            .join(RideRequest, RideRequest.id == Ride.request_id)
            .where(
                RideRequest.city_id == city_id,
                RideRequest.status == RideRequestStatus.completed,
            )
        )
    ).scalar() or 0

    return CityPerformanceResponse(
        city_id=city.id,
        city_name=city.name,
        total_captains=int(total_captains),
        online_captains=int(online_captains),
        approved_captains=int(approved_captains),
        total_zones=int(total_zones),
        active_zones=int(active_zones),
        total_rides=int(total_rides),
        active_rides=int(active_rides),
        completed_rides=int(completed_rides),
        total_revenue_paise=int(total_revenue_paise),
    )


@router.get("/{city_id}/pricing")
async def get_city_pricing(
    city_id: UUID,
    vehicle_category_id: Optional[UUID] = None,
    vehicle_category_slug: Optional[str] = None,
    current_user: User = Depends(require_city_access()),
    db: AsyncSession = Depends(get_db),
):
    """Get active & historical fare and commission configurations for a city (scoped optionally by vehicle category)."""
    await _get_city_or_404(city_id, db)
    from app.services.vehicle_category_service import (
        get_all_vehicle_categories,
        resolve_vehicle_category,
    )

    cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
    cats_by_id = {c.id: c for c in cats}
    bike_cat = next((c for c in cats if c.slug == "bike"), None)

    target_cat = None
    if vehicle_category_id is not None or vehicle_category_slug:
        target_cat = await resolve_vehicle_category(
            db,
            category_id=vehicle_category_id,
            category_slug=vehicle_category_slug,
            fallback_slug=None,
            raise_if_missing=True,
        )

    fare_stmt = (
        select(FareConfiguration)
        .where(FareConfiguration.city_id == city_id, FareConfiguration.zone_id.is_(None))
        .order_by(FareConfiguration.created_at.desc())
    )
    if target_cat is not None:
        if bike_cat and target_cat.id == bike_cat.id:
            fare_stmt = fare_stmt.where(
                (FareConfiguration.vehicle_category_id == target_cat.id)
                | (FareConfiguration.vehicle_category_id.is_(None))
            )
        else:
            fare_stmt = fare_stmt.where(FareConfiguration.vehicle_category_id == target_cat.id)

    fare_rows = (await db.execute(fare_stmt)).scalars().all()
    comm_rows = (
        await db.execute(
            select(CommissionConfiguration)
            .where(CommissionConfiguration.city_id == city_id)
            .order_by(CommissionConfiguration.created_at.desc())
        )
    ).scalars().all()

    def _enrich(cfg: FareConfiguration) -> FareConfigResponse:
        resp = FareConfigResponse.model_validate(cfg)
        cat = cats_by_id.get(cfg.vehicle_category_id) if cfg.vehicle_category_id else bike_cat
        if cat:
            resp.vehicle_category_id = cfg.vehicle_category_id or cat.id
            resp.vehicle_category_slug = cat.slug
            resp.vehicle_category_name = cat.display_name
        else:
            resp.vehicle_category_slug = "bike"
            resp.vehicle_category_name = "Bike"
        return resp

    active_fare = next((f for f in fare_rows if f.is_active), None)
    active_comm = next((c for c in comm_rows if c.is_active), None)

    return {
        "city_id": str(city_id),
        "active_fare_config": _enrich(active_fare) if active_fare else None,
        "fare_history": [_enrich(f) for f in fare_rows],
        "active_commission_config": CommissionConfigResponse.model_validate(active_comm) if active_comm else None,
        "commission_history": [CommissionConfigResponse.model_validate(c) for c in comm_rows],
    }


@router.put("/{city_id}/fare-policy", response_model=FareConfigResponse)
async def update_city_fare_policy(
    city_id: UUID,
    payload: CityFarePolicyUpdate,
    request: Request,
    current_user: User = Depends(require_city_permission("fare.update")),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new versioned FareConfiguration for the city + vehicle category, closing any
    previous active city-level config for THAT SAME category without touching other categories.
    """
    city = await _get_city_or_404(city_id, db)
    now_utc = datetime.now(timezone.utc)
    from app.services.vehicle_category_service import resolve_vehicle_category

    target_cat = await resolve_vehicle_category(
        db,
        category_id=payload.vehicle_category_id,
        category_slug=payload.vehicle_category_slug,
        fallback_slug="bike",
        raise_if_missing=True,
    )
    target_cat_id = target_cat.id if target_cat else None

    active_stmt = select(FareConfiguration).where(
        FareConfiguration.city_id == city_id,
        FareConfiguration.zone_id.is_(None),
        FareConfiguration.is_active.is_(True),
    )
    if target_cat and target_cat.slug == "bike":
        active_stmt = active_stmt.where(
            (FareConfiguration.vehicle_category_id == target_cat_id)
            | (FareConfiguration.vehicle_category_id.is_(None))
        )
    elif target_cat_id is not None:
        active_stmt = active_stmt.where(FareConfiguration.vehicle_category_id == target_cat_id)

    active_configs = (await db.execute(active_stmt)).scalars().all()
    max_version = max([int(getattr(p, "config_version", 1) or 1) for p in active_configs], default=0)
    for prev in active_configs:
        prev.is_active = False
        prev.effective_until = now_utc

    new_config = FareConfiguration(
        city_id=city_id,
        zone_id=None,
        vehicle_category_id=target_cat_id,
        name=payload.name,
        base_fare_paise=payload.base_fare_paise,
        per_km_fare_paise=payload.per_km_fare_paise,
        per_minute_fare_paise=payload.per_minute_fare_paise,
        booking_fee_paise=payload.booking_fee_paise,
        minimum_fare_paise=payload.minimum_fare_paise,
        min_distance_km=payload.min_distance_km,
        waiting_charge_per_min_paise=payload.waiting_charge_per_min_paise,
        cancellation_charge_paise=payload.cancellation_charge_paise,
        free_waiting_minutes=payload.free_waiting_minutes,
        rounding_unit_paise=payload.rounding_unit_paise,
        surge_multiplier=payload.surge_multiplier,
        config_version=max_version + 1,
        is_active=True,
        effective_from=now_utc,
        created_by=current_user.id,
    )
    db.add(new_config)
    await db.flush()

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.fare_update,
        description=(
            f"Updated {target_cat.display_name if target_cat else 'Bike'} fare policy for "
            f"'{city.name}' (base={payload.base_fare_paise}p, per_km={payload.per_km_fare_paise}p)"
        ),
        affected_entity_type="fare_configuration",
        affected_entity_id=new_config.id,
        city_id=city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(new_config)
    resp = FareConfigResponse.model_validate(new_config)
    if target_cat:
        resp.vehicle_category_slug = target_cat.slug
        resp.vehicle_category_name = target_cat.display_name
    return resp


@router.put("/{city_id}/commission-policy", response_model=CommissionConfigResponse)
async def update_city_commission_policy(
    city_id: UUID,
    payload: CityCommissionPolicyUpdate,
    request: Request,
    current_user: User = Depends(require_city_permission("commission.update")),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new versioned CommissionConfiguration for the city, closing any
    previous active commission config without overwriting historical rows.
    """
    city = await _get_city_or_404(city_id, db)
    now_utc = datetime.now(timezone.utc)

    active_configs = (
        await db.execute(
            select(CommissionConfiguration).where(
                CommissionConfiguration.city_id == city_id,
                CommissionConfiguration.is_active.is_(True),
            )
        )
    ).scalars().all()
    for prev in active_configs:
        prev.is_active = False
        prev.effective_until = now_utc

    new_config = CommissionConfiguration(
        city_id=city_id,
        commission_rate_percent=payload.commission_rate_percent,
        minimum_commission_paise=payload.minimum_commission_paise,
        is_active=True,
        effective_from=now_utc,
        created_by=current_user.id,
    )
    db.add(new_config)
    await db.flush()

    await record_admin_action(
        db=db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.commission_update,
        description=f"Updated commission policy for '{city.name}' to {payload.commission_rate_percent}%",
        affected_entity_type="commission_configuration",
        affected_entity_id=new_config.id,
        city_id=city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.flush()
    await db.refresh(new_config)
    return new_config
