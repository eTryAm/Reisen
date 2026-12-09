"""
Rent a Car Public Discovery, Partner Application/Activation, Media Serving,
and Customer Rental Booking Endpoints (`/api/v1/rentals`).
"""

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.auth import _issue_token_response
from app.core.database import get_db
from app.core.rbac import require_passenger
from app.core.redis import get_redis
from app.models.city import City
from app.services.city_catalog import KNOWN_INDIAN_CITY_CENTERS, slugify_city
from app.models.rental import (
    CONFIRMED_RESERVATION_STATUSES,
    ModerationStatus,
    ProviderAccountStatus,
    ProviderDocumentType,
    RentalAvailabilityBlock,
    RentalBooking,
    RentalBookingStatus,
    RentalDispute,
    RentalProvider,
    RentalProviderApplication,
    RentalProviderDocument,
    RentalVehicle,
    RentalVehicleImage,
    RentalVehiclePricing,
    RentalVehicleStatus,
)
from app.models.user import User
from app.schemas.auth import TokenResponse, clean_indian_mobile
from app.schemas.rental import (
    PaginatedRentalVehiclesResponse,
    ProviderActivateCompleteRequest,
    ProviderActivationVerifyResponse,
    ProviderApplicationCreate,
    ProviderApplicationCreateResponse,
    ProviderApplicationPublicStatusOut,
    ProviderApplicationResubmit,
    ProviderDocumentOut,
    RentalBookingActionRequest,
    RentalBookingCreateRequest,
    RentalBookingOut,
    RentalDisputeCreateRequest,
    RentalDisputeOut,
    RentalMarketplaceSettingsOut,
    RentalQuoteBreakdownOut,
    RentalQuoteRequest,
    RentalVehicleOut,
)
from app.services.media_storage_service import (
    read_object_bytes,
    store_provider_document,
)
from app.services.rental_booking_service import (
    create_rental_booking,
    create_rental_dispute,
    hydrate_bookings,
    transition_rental_booking,
)
from app.services.rental_pricing_service import calculate_rental_quote
from app.services.rental_provider_service import (
    _mask_email,
    _mask_mobile,
    apply_as_provider,
    complete_provider_activation,
    resubmit_application_details,
    verify_activation_token_row,
    verify_application_upload_token,
)
from app.services.rental_settings_service import ensure_rental_marketplace_settings
from app.services.rental_vehicle_service import (
    check_vehicle_window_availability,
    hydrate_vehicles_list,
    search_public_vehicles,
)

router = APIRouter()


@router.get("/settings", response_model=RentalMarketplaceSettingsOut)
async def get_public_rental_settings(db: AsyncSession = Depends(get_db)):
    mkt = await ensure_rental_marketplace_settings(db)
    return {
        "is_marketplace_enabled": mkt.is_marketplace_enabled,
        "default_commission_percent": float(mkt.default_commission_percent),
        "require_vehicle_moderation": mkt.require_vehicle_moderation,
        "max_images_per_vehicle": mkt.max_images_per_vehicle,
        "max_image_size_mb": mkt.max_image_size_mb,
        "allowed_categories": mkt.allowed_categories or [],
        "default_cancellation_policy": mkt.default_cancellation_policy,
        "activation_link_ttl_hours": mkt.activation_link_ttl_hours,
        "min_rental_hours": mkt.min_rental_hours,
        "max_rental_days": mkt.max_rental_days,
        "updated_at": mkt.updated_at,
    }


@router.get("/cities")
async def list_rental_cities(db: AsyncSession = Depends(get_db)):
    """Return operational cities alongside real published vehicle counts per city."""
    cities = (
        await db.execute(
            select(City)
            .where(
                City.deleted_at.is_(None),
                City.is_active.is_(True),
                City.is_operationally_authorized.is_(True),
            )
            .order_by(City.name.asc())
        )
    ).scalars().all()

    counts_rows = (
        await db.execute(
            select(RentalVehicle.city_id, func.count(RentalVehicle.id))
            .join(RentalProvider, RentalProvider.id == RentalVehicle.provider_id)
            .where(
                RentalVehicle.deleted_at.is_(None),
                RentalVehicle.status == RentalVehicleStatus.published.value,
                RentalVehicle.moderation_status == ModerationStatus.approved.value,
                RentalProvider.deleted_at.is_(None),
                RentalProvider.status == ProviderAccountStatus.approved.value,
            )
            .group_by(RentalVehicle.city_id)
        )
    ).all()
    counts = {cid: int(cnt) for cid, cnt in counts_rows}

    result = []
    for c in cities:
        lat, lng = (
            KNOWN_INDIAN_CITY_CENTERS.get(c.slug)
            or KNOWN_INDIAN_CITY_CENTERS.get(slugify_city(c.name))
            or (None, None)
        )
        result.append(
            {
                "id": str(c.id),
                "name": c.name,
                "state": c.state,
                "slug": c.slug,
                "center_latitude": lat,
                "center_longitude": lng,
                "published_vehicles_count": counts.get(c.id, 0),
            }
        )
    return result


@router.get("/providers")
async def list_verified_providers_public(
    city_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """List active verified car rental providers (for search filter dropdowns)."""
    stmt = (
        select(RentalProvider)
        .where(
            RentalProvider.deleted_at.is_(None),
            RentalProvider.status == ProviderAccountStatus.approved.value,
        )
        .order_by(RentalProvider.business_name.asc())
    )
    if city_id is not None:
        stmt = stmt.where(RentalProvider.primary_city_id == city_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(p.id),
            "business_name": p.business_name,
            "slug": p.slug,
            "business_type": p.business_type,
            "is_verified": p.is_verified,
        }
        for p in rows
    ]


@router.get("/cars", response_model=PaginatedRentalVehiclesResponse)
async def discover_rental_cars(
    city_id: Optional[UUID] = Query(None),
    start_at: Optional[datetime] = Query(None),
    end_at: Optional[datetime] = Query(None),
    category: Optional[str] = Query(None),
    min_budget_paise: Optional[int] = Query(None, ge=0),
    max_budget_paise: Optional[int] = Query(None, ge=0),
    min_seats: Optional[int] = Query(None, ge=1),
    transmission: Optional[str] = Query(None),
    fuel_type: Optional[str] = Query(None),
    has_ac: Optional[bool] = Query(None),
    rental_mode: Optional[Literal["self_drive", "with_driver"]] = Query(None),
    driver_available: Optional[bool] = Query(None),
    provider_id: Optional[UUID] = Query(None),
    available_only: bool = Query(True),
    q: Optional[str] = Query(None),
    sort_by: Literal["recommended", "price_asc", "price_desc", "seats_desc"] = Query("recommended"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    return await search_public_vehicles(
        db,
        city_id=city_id,
        start_at=start_at,
        end_at=end_at,
        category=category,
        min_budget_paise=min_budget_paise,
        max_budget_paise=max_budget_paise,
        min_seats=min_seats,
        transmission=transmission,
        fuel_type=fuel_type,
        has_ac=has_ac,
        rental_mode=rental_mode,
        driver_available=driver_available,
        provider_id=provider_id,
        available_only=available_only,
        query_text=q,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get("/cars/{vehicle_id}", response_model=RentalVehicleOut)
async def get_public_car_detail(
    vehicle_id: UUID,
    start_at: Optional[datetime] = Query(None),
    end_at: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    vehicle = (
        await db.execute(
            select(RentalVehicle).where(
                RentalVehicle.id == vehicle_id,
                RentalVehicle.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if vehicle is None or vehicle.status != RentalVehicleStatus.published.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car listing not found")
    if vehicle.moderation_status != ModerationStatus.approved.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car listing is unavailable")

    provider = (
        await db.execute(
            select(RentalProvider).where(
                RentalProvider.id == vehicle.provider_id,
                RentalProvider.deleted_at.is_(None),
                RentalProvider.status == ProviderAccountStatus.approved.value,
            )
        )
    ).scalar_one_or_none()
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car listing provider is unavailable")

    hydrated = await hydrate_vehicles_list(
        db, [vehicle], include_private_fields=False, start_at=start_at, end_at=end_at
    )
    return hydrated[0]


@router.post("/cars/{vehicle_id}/quote", response_model=RentalQuoteBreakdownOut)
async def quote_rental_car(
    vehicle_id: UUID,
    payload: RentalQuoteRequest,
    db: AsyncSession = Depends(get_db),
):
    vehicle = (
        await db.execute(
            select(RentalVehicle).where(
                RentalVehicle.id == vehicle_id,
                RentalVehicle.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car listing not found")

    provider = (
        await db.execute(
            select(RentalProvider).where(
                RentalProvider.id == vehicle.provider_id,
                RentalProvider.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    pricing = (
        await db.execute(
            select(RentalVehiclePricing).where(RentalVehiclePricing.vehicle_id == vehicle.id)
        )
    ).scalar_one_or_none()
    if provider is None or pricing is None:
        raise HTTPException(status_code=404, detail="Pricing unavailable for this car")

    mkt = await ensure_rental_marketplace_settings(db)
    quote = calculate_rental_quote(
        vehicle=vehicle,
        pricing=pricing,
        provider=provider,
        mkt_settings=mkt,
        start_at=payload.start_at,
        end_at=payload.end_at,
        with_driver=payload.with_driver,
    )
    avail, avail_reason = await check_vehicle_window_availability(
        db,
        vehicle=vehicle,
        provider=provider,
        start_at=payload.start_at,
        end_at=payload.end_at,
    )
    quote["is_available"] = avail
    quote["availability_reason"] = avail_reason
    return quote


@router.get("/cars/{vehicle_id}/booked-windows")
async def list_public_booked_windows(
    vehicle_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Expose only future unavailable date windows (zero customer PII)."""
    now_utc = datetime.now(timezone.utc)
    bookings = (
        await db.execute(
            select(RentalBooking.start_at, RentalBooking.end_at).where(
                RentalBooking.vehicle_id == vehicle_id,
                RentalBooking.status.in_(CONFIRMED_RESERVATION_STATUSES),
                RentalBooking.end_at >= now_utc,
            )
        )
    ).all()
    blocks = (
        await db.execute(
            select(RentalAvailabilityBlock.start_at, RentalAvailabilityBlock.end_at).where(
                RentalAvailabilityBlock.vehicle_id == vehicle_id,
                RentalAvailabilityBlock.end_at >= now_utc,
            )
        )
    ).all()
    return [
        {"start_at": s.isoformat(), "end_at": e.isoformat(), "type": "reserved"}
        for s, e in bookings
    ] + [
        {"start_at": s.isoformat(), "end_at": e.isoformat(), "type": "blocked"}
        for s, e in blocks
    ]


@router.get("/media/{image_id}")
async def serve_rental_vehicle_image(
    image_id: UUID,
    variant: Literal["display", "thumb"] = Query("display"),
    db: AsyncSession = Depends(get_db),
):
    img = (
        await db.execute(select(RentalVehicleImage).where(RentalVehicleImage.id == image_id))
    ).scalar_one_or_none()
    if img is None or img.is_hidden_by_admin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    key = img.thumb_storage_key if variant == "thumb" and img.thumb_storage_key else img.storage_key
    data = await read_object_bytes(img.storage_backend, key, "media")
    if data is None and variant == "thumb":
        data = await read_object_bytes(img.storage_backend, img.storage_key, "media")
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image file unavailable")

    return Response(
        content=data,
        media_type=img.mime_type or "image/webp",
        headers={
            "Cache-Control": "public, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/providers/{provider_id}/logo")
async def serve_provider_logo(
    provider_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    provider = (
        await db.execute(
            select(RentalProvider).where(
                RentalProvider.id == provider_id,
                RentalProvider.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if provider is None or not provider.logo_storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Logo not found")
    data = await read_object_bytes(
        provider.logo_storage_backend or "local",
        provider.logo_storage_key,
        "media",
    )
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Logo file unavailable")
    return Response(
        content=data,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


# ─── Public Provider Registration & Activation ───────────────────────────────


@router.post(
    "/providers/apply",
    response_model=ProviderApplicationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_provider_application(
    payload: ProviderApplicationCreate,
    db: AsyncSession = Depends(get_db),
):
    app_row, upload_token = await apply_as_provider(db, payload)
    await db.commit()
    await db.refresh(app_row)
    return {
        "id": app_row.id,
        "application_code": app_row.application_code,
        "status": app_row.status,
        "upload_token": upload_token,
        "message": (
            "Your application has been submitted and is pending verification by Reisen Admin. "
            "Upload your business/identity verification documents below."
        ),
        "created_at": app_row.created_at,
    }


@router.post(
    "/providers/applications/{application_id}/documents",
    response_model=ProviderDocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_application_document(
    application_id: UUID,
    document_type: ProviderDocumentType = Form(...),
    upload_token: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    app_row = (
        await db.execute(
            select(RentalProviderApplication).where(RentalProviderApplication.id == application_id)
        )
    ).scalar_one_or_none()
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    verify_application_upload_token(app_row, upload_token)

    content = await file.read()
    asset = await store_provider_document(
        content=content,
        declared_mime=file.content_type,
        filename=file.filename or "document",
        prefix=f"applications/{app_row.id}",
    )

    doc = RentalProviderDocument(
        application_id=app_row.id,
        provider_id=None,
        document_type=document_type.value,
        file_name=(file.filename or "document")[:255],
        mime_type=asset.mime_type,
        file_size_bytes=asset.file_size_bytes,
        storage_backend=asset.storage_backend,
        storage_key=asset.storage_key,
        sha256_hash=asset.sha256_hash,
        status="submitted",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


@router.post("/providers/applications/resubmit", response_model=ProviderApplicationPublicStatusOut)
async def resubmit_provider_application(
    payload: ProviderApplicationResubmit,
    db: AsyncSession = Depends(get_db),
):
    app_row = await resubmit_application_details(db, payload)
    doc_cnt = (
        await db.execute(
            select(func.count(RentalProviderDocument.id)).where(
                RentalProviderDocument.application_id == app_row.id
            )
        )
    ).scalar() or 0
    await db.commit()
    await db.refresh(app_row)
    return {
        "application_code": app_row.application_code,
        "business_name": app_row.business_name,
        "status": app_row.status,
        "info_request_message": app_row.info_request_message,
        "rejection_reason": app_row.rejection_reason,
        "documents_count": int(doc_cnt),
        "updated_at": app_row.updated_at,
    }


@router.get("/providers/applications/status", response_model=ProviderApplicationPublicStatusOut)
async def check_application_status_public(
    application_code: str = Query(..., min_length=4),
    contact: str = Query(..., min_length=5, description="Registered email or 10-digit mobile"),
    db: AsyncSession = Depends(get_db),
):
    app_row = (
        await db.execute(
            select(RentalProviderApplication).where(
                RentalProviderApplication.application_code == application_code.strip().upper()
            )
        )
    ).scalar_one_or_none()
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    cleaned = contact.strip()
    matches = False
    if "@" in cleaned:
        matches = cleaned.lower() == app_row.email.lower()
    else:
        try:
            matches = clean_indian_mobile(cleaned) == app_row.mobile_number
        except ValueError:
            matches = False
    if not matches:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Contact details do not match this application")

    doc_cnt = (
        await db.execute(
            select(func.count(RentalProviderDocument.id)).where(
                RentalProviderDocument.application_id == app_row.id
            )
        )
    ).scalar() or 0
    return {
        "application_code": app_row.application_code,
        "business_name": app_row.business_name,
        "status": app_row.status,
        "info_request_message": app_row.info_request_message,
        "rejection_reason": app_row.rejection_reason,
        "documents_count": int(doc_cnt),
        "updated_at": app_row.updated_at,
    }


@router.get("/providers/activate/verify", response_model=ProviderActivationVerifyResponse)
async def verify_provider_activation_link(
    token: str = Query(..., min_length=16),
    db: AsyncSession = Depends(get_db),
):
    token_row, provider, _ = await verify_activation_token_row(db, token)
    return {
        "valid": True,
        "business_name": provider.business_name,
        "owner_name": provider.owner_name,
        "masked_email": _mask_email(provider.contact_email),
        "masked_mobile": _mask_mobile(provider.contact_phone),
        "expires_at": token_row.expires_at,
    }


@router.post("/providers/activate", response_model=TokenResponse)
async def activate_provider(
    payload: ProviderActivateCompleteRequest,
    db: AsyncSession = Depends(get_db),
):
    if not payload.accept_terms:
        raise HTTPException(status_code=400, detail="Please accept the Reisen Partner Terms to activate.")
    _, user = await complete_provider_activation(
        db,
        raw_token=payload.token,
        password=payload.password,
        confirm_email=payload.confirm_email,
        confirm_mobile=payload.confirm_mobile,
    )
    tokens = await _issue_token_response(user, db)
    await db.commit()
    return tokens


# ─── Authenticated Customer Rental Booking Endpoints ──────────────────────────


@router.post("/bookings", response_model=RentalBookingOut, status_code=status.HTTP_201_CREATED)
async def submit_customer_rental_booking(
    payload: RentalBookingCreateRequest,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    booking = await create_rental_booking(
        db,
        customer_user=current_user,
        payload=payload,
        redis=redis,
    )
    await db.commit()
    await db.refresh(booking)
    hydrated = await hydrate_bookings(db, [booking])
    return hydrated[0]


@router.get("/bookings/me", response_model=list[RentalBookingOut])
async def list_my_rental_bookings(
    status_filter: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RentalBooking).where(RentalBooking.customer_user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(RentalBooking.status == status_filter)
    rows = (
        await db.execute(
            stmt.order_by(RentalBooking.created_at.desc()).offset(skip).limit(limit)
        )
    ).scalars().all()
    return await hydrate_bookings(db, list(rows))


@router.get("/bookings/me/disputes", response_model=list[RentalDisputeOut])
async def list_my_rental_disputes(
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(RentalDispute)
            .where(RentalDispute.raised_by_user_id == current_user.id)
            .order_by(RentalDispute.created_at.desc())
        )
    ).scalars().all()
    return rows


@router.get("/bookings/me/{booking_id}", response_model=RentalBookingOut)
async def get_my_rental_booking_detail(
    booking_id: UUID,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.customer_user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    return (await hydrate_bookings(db, [booking]))[0]


@router.post("/bookings/me/{booking_id}/cancel", response_model=RentalBookingOut)
async def cancel_my_rental_booking(
    booking_id: UUID,
    payload: RentalBookingActionRequest,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.customer_user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if booking.status == RentalBookingStatus.rental_active.value:
        raise HTTPException(
            status_code=400,
            detail="Active rentals cannot be cancelled self-service. Please contact the provider or raise a dispute.",
        )

    await transition_rental_booking(
        db,
        booking=booking,
        target_status=RentalBookingStatus.cancelled.value,
        actor_user=current_user,
        actor_role="customer",
        reason=payload.reason or "Cancelled by customer",
    )
    await db.commit()
    await db.refresh(booking)
    return (await hydrate_bookings(db, [booking]))[0]


@router.post(
    "/bookings/me/{booking_id}/disputes",
    response_model=RentalDisputeOut,
    status_code=status.HTTP_201_CREATED,
)
async def raise_customer_rental_dispute(
    booking_id: UUID,
    payload: RentalDisputeCreateRequest,
    current_user: User = Depends(require_passenger),
    db: AsyncSession = Depends(get_db),
):
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.customer_user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    dispute = await create_rental_dispute(
        db,
        booking=booking,
        actor_user=current_user,
        actor_role="customer",
        payload=payload,
    )
    await db.commit()
    await db.refresh(dispute)
    return dispute
