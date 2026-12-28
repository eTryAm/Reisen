"""Passenger endpoints: profile, account deletion, saved locations, recent searches, contacts, SOS, rides."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import require_passenger
from app.models.passenger import (
    EmergencyContact,
    Passenger,
    PassengerRecentSearch,
    PassengerSOSAlert,
    PassengerSavedLocation,
    SavedLocationType,
)
from app.models.ride import RideRequest, RideRequestStatus, RideStatusHistory
from app.models.user import User, UserProfile
from app.schemas.passenger import (
    EmergencyContactCreate,
    EmergencyContactResponse,
    EmergencyHelpline,
    PassengerDetailResponse,
    PassengerProfileUpdate,
    RecentSearchCreate,
    RecentSearchResponse,
    SOSAlertResponse,
    SOSCreateRequest,
    SavedLocationCreate,
    SavedLocationResponse,
)
from app.services.push import (
    cancel_pending_ride_offer_pushes,
    deactivate_user_subscriptions,
)
from app.schemas.ride import PaginatedRideHistoryResponse
from app.services.audit_service import record_audit_log
from app.services.ride_query_service import get_passenger_ride_history
from app.services.site_settings_service import get_effective_site_config

router = APIRouter()
settings = get_settings()


async def _get_passenger(user: User, db: AsyncSession) -> Passenger:
    result = await db.execute(select(Passenger).where(Passenger.user_id == user.id))
    passenger = result.scalar_one_or_none()
    if not passenger:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Passenger profile not found")
    return passenger


async def _build_passenger_detail(
    user: User, passenger: Passenger, db: AsyncSession
) -> PassengerDetailResponse:
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    return PassengerDetailResponse(
        id=passenger.id,
        user_id=passenger.user_id,
        mobile_number=user.mobile_number,
        email=user.email,
        full_name=profile.full_name if profile else None,
        gender=profile.gender if profile else None,
        date_of_birth=profile.date_of_birth if profile else None,
        profile_photo_url=profile.profile_photo_url if profile else None,
        total_rides=passenger.total_rides,
        rating_average=passenger.rating_average,
        rating_count=passenger.rating_count,
        is_blocked=passenger.is_blocked,
        created_at=passenger.created_at,
    )


@router.get("/me", response_model=PassengerDetailResponse)
async def get_my_profile(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Get current passenger profile joined with User and UserProfile."""
    passenger = await _get_passenger(current_user, db)
    return await _build_passenger_detail(current_user, passenger, db)


@router.put("/me", response_model=PassengerDetailResponse)
async def update_my_profile(
    payload: PassengerProfileUpdate,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Update current passenger profile details."""
    passenger = await _get_passenger(current_user, db)
    if payload.email is not None:
        current_user.email = payload.email.strip() or None

    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == current_user.id))
    ).scalar_one_or_none()
    if profile is None:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)

    if payload.full_name is not None:
        profile.full_name = payload.full_name
    if payload.gender is not None:
        profile.gender = payload.gender
    if payload.date_of_birth is not None:
        profile.date_of_birth = payload.date_of_birth

    await db.flush()
    await db.refresh(passenger)
    return await _build_passenger_detail(current_user, passenger, db)


@router.delete("/me/account")
async def delete_my_account(
    request: Request,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete passenger account, cancel active unaccepted requests, and record AuditLog."""
    passenger = await _get_passenger(current_user, db)
    now_utc = datetime.now(timezone.utc)

    active_reqs = (
        await db.execute(
            select(RideRequest).where(
                RideRequest.passenger_id == passenger.id,
                RideRequest.status.in_([RideRequestStatus.pending, RideRequestStatus.searching]),
            )
        )
    ).scalars().all()
    for req in active_reqs:
        prev = req.status.value if hasattr(req.status, "value") else str(req.status)
        req.status = RideRequestStatus.cancelled
        db.add(
            RideStatusHistory(
                ride_request_id=req.id,
                previous_status=prev,
                new_status=RideRequestStatus.cancelled.value,
                changed_by_user_id=current_user.id,
                metadata_={"reason": "Account deleted by passenger"},
            )
        )
        await cancel_pending_ride_offer_pushes(db, request_id=req.id)

    current_user.deleted_at = now_utc
    current_user.is_active = False
    await deactivate_user_subscriptions(
        db,
        user_id=current_user.id,
        reason="account_deleted",
    )

    await record_audit_log(
        db=db,
        user_id=current_user.id,
        action="passenger.account_delete",
        resource_type="user",
        resource_id=str(current_user.id),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    await db.flush()
    return {"message": "Account deactivated and deleted"}


# ─── Saved Locations ──────────────────────────────────────────────────────────

@router.get("/me/saved-locations", response_model=List[SavedLocationResponse])
async def list_saved_locations(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """List passenger saved locations (Home, Work, and custom)."""
    passenger = await _get_passenger(current_user, db)
    rows = (
        await db.execute(
            select(PassengerSavedLocation)
            .where(PassengerSavedLocation.passenger_id == passenger.id)
            .order_by(PassengerSavedLocation.updated_at.desc())
        )
    ).scalars().all()
    return rows


@router.post("/me/saved-locations", response_model=SavedLocationResponse, status_code=status.HTTP_201_CREATED)
async def save_location(
    payload: SavedLocationCreate,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """
    Create or upsert a saved location.
    Home and Work types upsert so each passenger has at most one Home and one Work.
    """
    passenger = await _get_passenger(current_user, db)

    if payload.location_type in (SavedLocationType.home, SavedLocationType.work):
        existing = (
            await db.execute(
                select(PassengerSavedLocation).where(
                    PassengerSavedLocation.passenger_id == passenger.id,
                    PassengerSavedLocation.location_type == payload.location_type,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.label = payload.label
            existing.address = payload.address
            existing.latitude = payload.latitude
            existing.longitude = payload.longitude
            existing.place_id = payload.place_id
            await db.flush()
            await db.refresh(existing)
            return existing

    loc = PassengerSavedLocation(
        passenger_id=passenger.id,
        label=payload.label,
        location_type=payload.location_type,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        place_id=payload.place_id,
    )
    db.add(loc)
    await db.flush()
    await db.refresh(loc)
    return loc


@router.delete("/me/saved-locations/{location_id}")
async def delete_saved_location(
    location_id: UUID,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Delete a saved location owned by the current passenger."""
    passenger = await _get_passenger(current_user, db)
    loc = (
        await db.execute(
            select(PassengerSavedLocation).where(
                PassengerSavedLocation.id == location_id,
                PassengerSavedLocation.passenger_id == passenger.id,
            )
        )
    ).scalar_one_or_none()
    if not loc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved location not found")
    await db.delete(loc)
    await db.flush()
    return {"message": "Saved location deleted", "id": str(location_id)}


# ─── Recent Searches ──────────────────────────────────────────────────────────

@router.get("/me/recent-searches", response_model=List[RecentSearchResponse])
async def list_recent_searches(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Return newest 10 recent searches for the current passenger."""
    passenger = await _get_passenger(current_user, db)
    rows = (
        await db.execute(
            select(PassengerRecentSearch)
            .where(PassengerRecentSearch.passenger_id == passenger.id)
            .order_by(PassengerRecentSearch.searched_at.desc())
            .limit(10)
        )
    ).scalars().all()
    return rows


@router.post("/me/recent-searches", response_model=RecentSearchResponse, status_code=status.HTTP_201_CREATED)
async def record_recent_search(
    payload: RecentSearchCreate,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Record or deduplicate a recent destination search."""
    passenger = await _get_passenger(current_user, db)
    existing = (
        await db.execute(
            select(PassengerRecentSearch).where(
                PassengerRecentSearch.passenger_id == passenger.id,
                PassengerRecentSearch.formatted_address == payload.formatted_address,
            )
        )
    ).scalar_one_or_none()

    now_utc = datetime.now(timezone.utc)
    if existing:
        existing.query_text = payload.query_text
        existing.latitude = payload.latitude
        existing.longitude = payload.longitude
        existing.place_id = payload.place_id
        existing.searched_at = now_utc
        await db.flush()
        await db.refresh(existing)
        return existing

    item = PassengerRecentSearch(
        passenger_id=passenger.id,
        query_text=payload.query_text,
        formatted_address=payload.formatted_address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        place_id=payload.place_id,
        searched_at=now_utc,
    )
    db.add(item)
    await db.flush()
    await db.refresh(item)
    return item


@router.delete("/me/recent-searches")
async def clear_recent_searches(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Clear all recent searches for the current passenger."""
    passenger = await _get_passenger(current_user, db)
    await db.execute(
        delete(PassengerRecentSearch).where(PassengerRecentSearch.passenger_id == passenger.id)
    )
    await db.flush()
    return {"message": "Recent searches cleared"}


# ─── Emergency Contacts & SOS ─────────────────────────────────────────────────

@router.post("/me/emergency-contacts", response_model=EmergencyContactResponse, status_code=status.HTTP_201_CREATED)
async def add_emergency_contact(
    payload: EmergencyContactCreate,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Add an emergency contact for the current passenger."""
    passenger = await _get_passenger(current_user, db)
    contact = EmergencyContact(
        passenger_id=passenger.id,
        name=payload.name,
        mobile_number=payload.mobile_number,
        contact_relationship=payload.relationship,
    )
    db.add(contact)
    await db.flush()
    await db.refresh(contact)
    return contact


@router.get("/me/emergency-contacts", response_model=List[EmergencyContactResponse])
async def list_emergency_contacts(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """List all emergency contacts for the current passenger."""
    passenger = await _get_passenger(current_user, db)
    result = await db.execute(
        select(EmergencyContact)
        .where(EmergencyContact.passenger_id == passenger.id)
        .order_by(EmergencyContact.created_at.desc())
    )
    return result.scalars().all()


@router.delete("/me/emergency-contacts/{contact_id}")
async def delete_emergency_contact(
    contact_id: UUID,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Delete an emergency contact owned by the current passenger."""
    passenger = await _get_passenger(current_user, db)
    contact = (
        await db.execute(
            select(EmergencyContact).where(
                EmergencyContact.id == contact_id,
                EmergencyContact.passenger_id == passenger.id,
            )
        )
    ).scalar_one_or_none()
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Emergency contact not found")
    await db.delete(contact)
    await db.flush()
    return {"message": "Emergency contact deleted", "id": str(contact_id)}


@router.post("/me/sos", response_model=SOSAlertResponse, status_code=status.HTTP_201_CREATED)
async def trigger_sos(
    payload: SOSCreateRequest,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """
    Record a passenger SOS incident in the database and honestly disclose
    whether external emergency dispatch is configured.
    """
    passenger = await _get_passenger(current_user, db)
    contacts_count = (
        await db.execute(
            select(func.count(EmergencyContact.id)).where(
                EmergencyContact.passenger_id == passenger.id
            )
        )
    ).scalar() or 0

    alert = PassengerSOSAlert(
        passenger_id=passenger.id,
        ride_request_id=payload.ride_request_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        notes=payload.notes,
        status="recorded_no_external_dispatch",
        notified_contacts_count=int(contacts_count),
    )
    db.add(alert)
    await db.flush()
    await db.refresh(alert)

    return SOSAlertResponse(
        id=alert.id,
        status=alert.status,
        alert_delivered=False,
        message=(
            "SOS incident logged. No external SMS/emergency dispatch gateway is configured "
            "in this environment — please call 112 immediately in a real emergency."
        ),
        emergency_helplines=[
            EmergencyHelpline(name="National Emergency (India)", number="112"),
            EmergencyHelpline(name="Police", number="100"),
            EmergencyHelpline(
                name="Reisen Safety Support",
                number=(await get_effective_site_config(db)).support_phone,
            ),
        ],
        recorded_contacts_count=int(contacts_count),
        created_at=alert.created_at,
    )


# ─── Ride History ─────────────────────────────────────────────────────────────

@router.get("/me/rides", response_model=PaginatedRideHistoryResponse)
async def get_my_rides(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None),
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    """Get paginated passenger ride history matching `/rides/history`."""
    passenger = await _get_passenger(current_user, db)
    return await get_passenger_ride_history(
        db=db,
        passenger_id=passenger.id,
        page=page,
        size=size,
        status_filter=status_filter,
    )
