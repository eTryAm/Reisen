"""
Rent a Car Service Provider Tenant Portal Endpoints (`/api/v1/provider`).

Every query and mutation strictly verifies `require_car_provider` AND scopes access
to `provider.id` owned by `current_user.id`. Zero cross-tenant or global admin access.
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

from app.core.database import get_db
from app.core.rbac import require_car_provider
from app.core.redis import get_redis
from app.models.city import City
from app.models.rental import (
    ACTIVE_BOOKING_STATUSES,
    CONFIRMED_RESERVATION_STATUSES,
    ProviderDocumentType,
    RentalAvailabilityBlock,
    RentalBooking,
    RentalBookingStatus,
    RentalImageCategory,
    RentalPaymentStatus,
    RentalProvider,
    RentalProviderDocument,
    RentalProviderServiceCity,
    RentalVehicle,
    RentalVehicleImage,
    RentalVehiclePricing,
    RentalVehicleStatus,
)
from app.models.user import User
from app.schemas.rental import (
    ProviderDocumentOut,
    ProviderProfileOut,
    ProviderProfileUpdateRequest,
    RentalAvailabilityBlockCreate,
    RentalAvailabilityBlockOut,
    RentalBookingActionRequest,
    RentalBookingOut,
    RentalBookingPaymentUpdateRequest,
    RentalDisputeCreateRequest,
    RentalDisputeOut,
    RentalImageReorderRequest,
    RentalImageUpdateRequest,
    RentalPaymentRecordOut,
    RentalVehicleCreateRequest,
    RentalVehicleImageOut,
    RentalVehicleOut,
    RentalVehicleStatusUpdateRequest,
    RentalVehicleUpdateRequest,
)
from app.services.media_storage_service import (
    delete_object,
    read_object_bytes,
    store_provider_document,
    store_rental_image,
)
from app.services.rental_booking_service import (
    create_rental_dispute,
    hydrate_bookings,
    record_booking_payment,
    transition_rental_booking,
)
from app.services.rental_provider_service import (
    get_provider_for_user,
    update_provider_business_profile,
)
from app.services.rental_settings_service import ensure_rental_marketplace_settings
from app.services.rental_vehicle_service import (
    create_availability_block,
    create_provider_vehicle,
    delete_vehicle_or_archive,
    hydrate_vehicles_list,
    serialize_vehicle_image,
    update_provider_vehicle,
)

router = APIRouter()


async def _serialize_provider_profile(db: AsyncSession, provider: RentalProvider) -> dict:
    city_name = (
        await db.execute(select(City.name).where(City.id == provider.primary_city_id))
    ).scalar_one_or_none()
    sc_rows = (
        await db.execute(
            select(RentalProviderServiceCity, City.name, City.state)
            .join(City, City.id == RentalProviderServiceCity.city_id)
            .where(RentalProviderServiceCity.provider_id == provider.id)
        )
    ).all()
    docs = (
        await db.execute(
            select(RentalProviderDocument)
            .where(RentalProviderDocument.provider_id == provider.id)
            .order_by(RentalProviderDocument.created_at.desc())
        )
    ).scalars().all()
    return {
        "id": provider.id,
        "user_id": provider.user_id,
        "primary_city_id": provider.primary_city_id,
        "primary_city_name": city_name,
        "business_name": provider.business_name,
        "slug": provider.slug,
        "business_type": provider.business_type,
        "owner_name": provider.owner_name,
        "contact_phone": provider.contact_phone,
        "contact_email": provider.contact_email,
        "business_address": provider.business_address,
        "description": provider.description,
        "logo_url": f"/api/v1/rentals/providers/{provider.id}/logo" if provider.logo_storage_key else None,
        "operating_hours": provider.operating_hours,
        "service_areas": provider.service_areas or [],
        "service_cities": [
            {
                "city_id": str(sc.city_id),
                "city_name": cname,
                "state": cstate,
                "is_active": sc.is_active,
                "service_areas": sc.service_areas or [],
            }
            for sc, cname, cstate in sc_rows
        ],
        "pickup_drop_policy": provider.pickup_drop_policy,
        "cancellation_policy": provider.cancellation_policy,
        "gst_number": provider.gst_number,
        "pan_number": provider.pan_number,
        "status": provider.status,
        "is_verified": provider.is_verified,
        "requires_reverification": provider.requires_reverification,
        "suspension_reason": provider.suspension_reason,
        "commission_rate_override_percent": (
            float(provider.commission_rate_override_percent)
            if provider.commission_rate_override_percent is not None
            else None
        ),
        "approved_at": provider.approved_at,
        "documents": docs,
    }


async def _get_owned_vehicle(
    db: AsyncSession,
    provider: RentalProvider,
    vehicle_id: UUID,
) -> tuple[RentalVehicle, RentalVehiclePricing]:
    vehicle = (
        await db.execute(
            select(RentalVehicle).where(
                RentalVehicle.id == vehicle_id,
                RentalVehicle.provider_id == provider.id,
                RentalVehicle.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if vehicle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    pricing = (
        await db.execute(
            select(RentalVehiclePricing).where(RentalVehiclePricing.vehicle_id == vehicle.id)
        )
    ).scalar_one()
    return vehicle, pricing


# ─── Dashboard Overview ───────────────────────────────────────────────────────


@router.get("/dashboard")
async def get_provider_dashboard(
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    now_utc = datetime.now(timezone.utc)

    vehicles = (
        await db.execute(
            select(RentalVehicle.status).where(
                RentalVehicle.provider_id == provider.id,
                RentalVehicle.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    total_v = len(vehicles)
    published_v = sum(1 for s in vehicles if s == RentalVehicleStatus.published.value)
    draft_v = sum(1 for s in vehicles if s == RentalVehicleStatus.draft.value)
    paused_v = sum(1 for s in vehicles if s == RentalVehicleStatus.paused.value)

    bookings = (
        await db.execute(
            select(RentalBooking)
            .where(RentalBooking.provider_id == provider.id)
            .order_by(RentalBooking.created_at.desc())
        )
    ).scalars().all()

    pending_b = sum(
        1
        for b in bookings
        if b.status in (
            RentalBookingStatus.booking_requested.value,
            RentalBookingStatus.pending_provider_confirmation.value,
        )
    )
    confirmed_b = sum(
        1
        for b in bookings
        if b.status in (
            RentalBookingStatus.confirmed.value,
            RentalBookingStatus.payment_pending.value,
            RentalBookingStatus.payment_confirmed.value,
            RentalBookingStatus.ready_for_pickup.value,
        )
    )
    active_b = sum(1 for b in bookings if b.status == RentalBookingStatus.rental_active.value)
    completed_b = sum(1 for b in bookings if b.status == RentalBookingStatus.completed.value)
    cancelled_b = sum(
        1
        for b in bookings
        if b.status in (RentalBookingStatus.cancelled.value, RentalBookingStatus.rejected.value)
    )
    upcoming_b = sum(
        1
        for b in bookings
        if b.status in CONFIRMED_RESERVATION_STATUSES
        and (b.start_at.replace(tzinfo=timezone.utc) if b.start_at.tzinfo is None else b.start_at) >= now_utc
    )
    driver_conflict_count = sum(1 for b in bookings if b.provider_driver_disabled_conflict)

    gross_rev_paise = sum(
        int(b.total_rental_paise)
        for b in bookings
        if b.payment_status == RentalPaymentStatus.paid.value
        and b.status not in (RentalBookingStatus.cancelled.value, RentalBookingStatus.rejected.value)
    )
    net_rev_paise = sum(
        int(b.provider_net_paise)
        for b in bookings
        if b.payment_status == RentalPaymentStatus.paid.value
        and b.status not in (RentalBookingStatus.cancelled.value, RentalBookingStatus.rejected.value)
    )

    recent_hydrated = await hydrate_bookings(db, list(bookings[:6]))

    return {
        "provider": await _serialize_provider_profile(db, provider),
        "metrics": {
            "total_vehicles": total_v,
            "published_vehicles": published_v,
            "draft_vehicles": draft_v,
            "paused_vehicles": paused_v,
            "pending_bookings": pending_b,
            "confirmed_bookings": confirmed_b,
            "active_rentals": active_b,
            "completed_bookings": completed_b,
            "cancelled_bookings": cancelled_b,
            "upcoming_bookings": upcoming_b,
            "driver_conflict_count": driver_conflict_count,
            "gross_rental_revenue_paise": gross_rev_paise,
            "provider_net_revenue_paise": net_rev_paise,
        },
        "recent_bookings": recent_hydrated,
    }


# ─── Provider Profile & Verification Documents ────────────────────────────────


@router.get("/profile", response_model=ProviderProfileOut)
async def get_my_provider_profile(
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=False)
    return await _serialize_provider_profile(db, provider)


@router.put("/profile", response_model=ProviderProfileOut)
async def update_my_provider_profile(
    payload: ProviderProfileUpdateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    await update_provider_business_profile(
        db, provider=provider, payload=payload, user=current_user
    )
    await db.commit()
    await db.refresh(provider)
    return await _serialize_provider_profile(db, provider)


@router.post("/profile/logo", response_model=ProviderProfileOut)
async def upload_provider_logo(
    file: UploadFile = File(...),
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    content = await file.read()
    asset = await store_rental_image(
        content=content,
        declared_mime=file.content_type,
        prefix=f"providers/{provider.id}/logo",
        max_size_mb=5,
    )
    if provider.logo_storage_key:
        await delete_object(provider.logo_storage_backend or "local", provider.logo_storage_key, "media")
    provider.logo_storage_backend = asset.storage_backend
    provider.logo_storage_key = asset.storage_key
    await db.commit()
    await db.refresh(provider)
    return await _serialize_provider_profile(db, provider)


@router.get("/documents", response_model=list[ProviderDocumentOut])
async def list_my_provider_documents(
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=False)
    docs = (
        await db.execute(
            select(RentalProviderDocument)
            .where(RentalProviderDocument.provider_id == provider.id)
            .order_by(RentalProviderDocument.created_at.desc())
        )
    ).scalars().all()
    return docs


@router.post("/documents", response_model=ProviderDocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_my_provider_document(
    document_type: ProviderDocumentType = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    content = await file.read()
    asset = await store_provider_document(
        content=content,
        declared_mime=file.content_type,
        filename=file.filename or "document",
        prefix=f"providers/{provider.id}/docs",
    )
    doc = RentalProviderDocument(
        application_id=provider.application_id,
        provider_id=provider.id,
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


@router.get("/documents/{doc_id}/file")
async def download_my_provider_document(
    doc_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=False)
    doc = (
        await db.execute(
            select(RentalProviderDocument).where(
                RentalProviderDocument.id == doc_id,
                RentalProviderDocument.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    data = await read_object_bytes(doc.storage_backend, doc.storage_key, "docs")
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file unavailable")
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# ─── Vehicle Fleet & Gallery Management ───────────────────────────────────────


@router.get("/vehicles", response_model=list[RentalVehicleOut])
async def list_my_vehicles(
    status_filter: Optional[str] = Query(None),
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    stmt = select(RentalVehicle).where(
        RentalVehicle.provider_id == provider.id,
        RentalVehicle.deleted_at.is_(None),
    )
    if status_filter:
        stmt = stmt.where(RentalVehicle.status == status_filter)
    rows = (await db.execute(stmt.order_by(RentalVehicle.created_at.desc()))).scalars().all()
    return await hydrate_vehicles_list(db, list(rows), include_private_fields=True)


@router.post("/vehicles", response_model=RentalVehicleOut, status_code=status.HTTP_201_CREATED)
async def add_provider_vehicle(
    payload: RentalVehicleCreateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await create_provider_vehicle(db, provider=provider, payload=payload)
    await db.commit()
    await db.refresh(vehicle)
    return (await hydrate_vehicles_list(db, [vehicle], include_private_fields=True))[0]


@router.get("/vehicles/{vehicle_id}", response_model=RentalVehicleOut)
async def get_my_vehicle_detail(
    vehicle_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    return (await hydrate_vehicles_list(db, [vehicle], include_private_fields=True))[0]


@router.put("/vehicles/{vehicle_id}", response_model=RentalVehicleOut)
async def update_my_vehicle(
    vehicle_id: UUID,
    payload: RentalVehicleUpdateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, pricing = await _get_owned_vehicle(db, provider, vehicle_id)
    await update_provider_vehicle(
        db,
        provider=provider,
        vehicle=vehicle,
        pricing=pricing,
        payload=payload,
        actor_user=current_user,
    )
    await db.commit()
    await db.refresh(vehicle)
    return (await hydrate_vehicles_list(db, [vehicle], include_private_fields=True))[0]


@router.patch("/vehicles/{vehicle_id}/status", response_model=RentalVehicleOut)
async def toggle_my_vehicle_status(
    vehicle_id: UUID,
    payload: RentalVehicleStatusUpdateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    if vehicle.status == RentalVehicleStatus.suspended.value:
        raise HTTPException(
            status_code=403,
            detail="This vehicle was suspended by Reisen administration and cannot be published.",
        )
    if payload.status is not None:
        vehicle.status = payload.status
    if payload.is_available_toggle is not None:
        vehicle.is_available_toggle = payload.is_available_toggle
    await db.commit()
    await db.refresh(vehicle)
    return (await hydrate_vehicles_list(db, [vehicle], include_private_fields=True))[0]


@router.delete("/vehicles/{vehicle_id}")
async def remove_my_vehicle(
    vehicle_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    outcome = await delete_vehicle_or_archive(db, provider=provider, vehicle=vehicle)
    await db.commit()
    return {"outcome": outcome, "vehicle_id": str(vehicle_id)}


@router.post(
    "/vehicles/{vehicle_id}/images",
    response_model=RentalVehicleImageOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_vehicle_gallery_image(
    vehicle_id: UUID,
    image_category: RentalImageCategory = Form(RentalImageCategory.exterior),
    is_cover: bool = Form(False),
    file: UploadFile = File(...),
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    mkt = await ensure_rental_marketplace_settings(db)

    existing_imgs = (
        await db.execute(
            select(RentalVehicleImage).where(RentalVehicleImage.vehicle_id == vehicle.id)
        )
    ).scalars().all()
    if len(existing_imgs) >= int(mkt.max_images_per_vehicle or 12):
        raise HTTPException(
            status_code=400,
            detail=f"Maximum {mkt.max_images_per_vehicle} images allowed per vehicle.",
        )

    content = await file.read()
    asset = await store_rental_image(
        content=content,
        declared_mime=file.content_type,
        prefix=f"vehicles/{vehicle.id}",
        max_size_mb=int(mkt.max_image_size_mb or 8),
    )

    make_cover = bool(is_cover or image_category == RentalImageCategory.cover or len(existing_imgs) == 0)
    if make_cover:
        for im in existing_imgs:
            im.is_cover = False

    next_sort = max((im.sort_order for im in existing_imgs), default=-1) + 1
    img_row = RentalVehicleImage(
        vehicle_id=vehicle.id,
        provider_id=provider.id,
        image_category=image_category.value,
        storage_backend=asset.storage_backend,
        storage_key=asset.storage_key,
        thumb_storage_key=asset.thumb_storage_key,
        file_name=(file.filename or "car.webp")[:255],
        mime_type=asset.mime_type,
        file_size_bytes=asset.file_size_bytes,
        width=asset.width,
        height=asset.height,
        sort_order=0 if make_cover and len(existing_imgs) == 0 else next_sort,
        is_cover=make_cover,
    )
    db.add(img_row)
    await db.commit()
    await db.refresh(img_row)
    return serialize_vehicle_image(img_row)


@router.put("/vehicles/{vehicle_id}/images/reorder", response_model=list[RentalVehicleImageOut])
async def reorder_vehicle_images(
    vehicle_id: UUID,
    payload: RentalImageReorderRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    imgs = (
        await db.execute(
            select(RentalVehicleImage).where(RentalVehicleImage.vehicle_id == vehicle.id)
        )
    ).scalars().all()
    img_map = {im.id: im for im in imgs}

    order_idx = 0
    seen: set[UUID] = set()
    for img_id in payload.image_ids:
        if img_id in img_map and img_id not in seen:
            img_map[img_id].sort_order = order_idx
            seen.add(img_id)
            order_idx += 1
    for im in imgs:
        if im.id not in seen:
            im.sort_order = order_idx
            order_idx += 1

    await db.commit()
    sorted_imgs = (
        await db.execute(
            select(RentalVehicleImage)
            .where(RentalVehicleImage.vehicle_id == vehicle.id)
            .order_by(RentalVehicleImage.sort_order.asc())
        )
    ).scalars().all()
    return [serialize_vehicle_image(im) for im in sorted_imgs]


@router.patch("/vehicles/{vehicle_id}/images/{image_id}", response_model=RentalVehicleImageOut)
async def update_vehicle_image_meta(
    vehicle_id: UUID,
    image_id: UUID,
    payload: RentalImageUpdateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    imgs = (
        await db.execute(
            select(RentalVehicleImage).where(RentalVehicleImage.vehicle_id == vehicle.id)
        )
    ).scalars().all()
    target = next((im for im in imgs if im.id == image_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Image not found")

    if payload.image_category is not None:
        target.image_category = payload.image_category
    if payload.is_cover is True:
        for im in imgs:
            im.is_cover = im.id == target.id

    await db.commit()
    await db.refresh(target)
    return serialize_vehicle_image(target)


@router.post("/vehicles/{vehicle_id}/images/{image_id}/replace", response_model=RentalVehicleImageOut)
async def replace_vehicle_image(
    vehicle_id: UUID,
    image_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    target = (
        await db.execute(
            select(RentalVehicleImage).where(
                RentalVehicleImage.id == image_id,
                RentalVehicleImage.vehicle_id == vehicle.id,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Image not found")

    mkt = await ensure_rental_marketplace_settings(db)
    content = await file.read()
    asset = await store_rental_image(
        content=content,
        declared_mime=file.content_type,
        prefix=f"vehicles/{vehicle.id}",
        max_size_mb=int(mkt.max_image_size_mb or 8),
    )

    old_backend = target.storage_backend
    old_key = target.storage_key
    old_thumb = target.thumb_storage_key

    target.storage_backend = asset.storage_backend
    target.storage_key = asset.storage_key
    target.thumb_storage_key = asset.thumb_storage_key
    target.file_name = (file.filename or target.file_name)[:255]
    target.mime_type = asset.mime_type
    target.file_size_bytes = asset.file_size_bytes
    target.width = asset.width
    target.height = asset.height
    await db.commit()
    await db.refresh(target)

    await delete_object(old_backend, old_key, "media")
    await delete_object(old_backend, old_thumb, "media")
    return serialize_vehicle_image(target)


@router.delete("/vehicles/{vehicle_id}/images/{image_id}")
async def delete_vehicle_image(
    vehicle_id: UUID,
    image_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    imgs = (
        await db.execute(
            select(RentalVehicleImage)
            .where(RentalVehicleImage.vehicle_id == vehicle.id)
            .order_by(RentalVehicleImage.sort_order.asc())
        )
    ).scalars().all()
    target = next((im for im in imgs if im.id == image_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Image not found")

    was_cover = target.is_cover
    backend = target.storage_backend
    key = target.storage_key
    thumb = target.thumb_storage_key

    await db.delete(target)
    await db.flush()

    if was_cover:
        remaining = [im for im in imgs if im.id != image_id]
        if remaining:
            remaining[0].is_cover = True

    await db.commit()
    await delete_object(backend, key, "media")
    await delete_object(backend, thumb, "media")
    return {"deleted": True, "image_id": str(image_id)}


# ─── Availability Calendar & Manual/Maintenance Blocks ────────────────────────


@router.get("/vehicles/{vehicle_id}/calendar")
async def get_vehicle_calendar(
    vehicle_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)

    blocks = (
        await db.execute(
            select(RentalAvailabilityBlock)
            .where(RentalAvailabilityBlock.vehicle_id == vehicle.id)
            .order_by(RentalAvailabilityBlock.start_at.asc())
        )
    ).scalars().all()
    bookings = (
        await db.execute(
            select(RentalBooking)
            .where(
                RentalBooking.vehicle_id == vehicle.id,
                RentalBooking.status.in_(ACTIVE_BOOKING_STATUSES),
            )
            .order_by(RentalBooking.start_at.asc())
        )
    ).scalars().all()

    return {
        "vehicle_id": str(vehicle.id),
        "is_available_toggle": vehicle.is_available_toggle,
        "blocks": [
            {
                "id": str(bl.id),
                "vehicle_id": str(bl.vehicle_id),
                "start_at": bl.start_at.isoformat(),
                "end_at": bl.end_at.isoformat(),
                "block_type": bl.block_type,
                "reason": bl.reason,
                "created_at": bl.created_at.isoformat(),
            }
            for bl in blocks
        ],
        "bookings": [
            {
                "id": str(b.id),
                "booking_code": b.booking_code,
                "customer_name": b.customer_name,
                "rental_mode": b.rental_mode,
                "status": b.status,
                "start_at": b.start_at.isoformat(),
                "end_at": b.end_at.isoformat(),
            }
            for b in bookings
        ],
    }


@router.post(
    "/vehicles/{vehicle_id}/blocks",
    response_model=RentalAvailabilityBlockOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_vehicle_availability_block(
    vehicle_id: UUID,
    payload: RentalAvailabilityBlockCreate,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    block = await create_availability_block(
        db, provider=provider, vehicle=vehicle, payload=payload, actor_user=current_user
    )
    await db.commit()
    await db.refresh(block)
    return block


@router.delete("/vehicles/{vehicle_id}/blocks/{block_id}")
async def remove_vehicle_availability_block(
    vehicle_id: UUID,
    block_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    vehicle, _ = await _get_owned_vehicle(db, provider, vehicle_id)
    block = (
        await db.execute(
            select(RentalAvailabilityBlock).where(
                RentalAvailabilityBlock.id == block_id,
                RentalAvailabilityBlock.vehicle_id == vehicle.id,
                RentalAvailabilityBlock.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if block is None:
        raise HTTPException(status_code=404, detail="Availability block not found")
    await db.delete(block)
    await db.commit()
    return {"deleted": True, "block_id": str(block_id)}


# ─── Provider Booking Management & Payments ───────────────────────────────────


@router.get("/bookings", response_model=list[RentalBookingOut])
async def list_provider_bookings(
    status_filter: Optional[str] = Query(None),
    vehicle_id: Optional[UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    stmt = select(RentalBooking).where(RentalBooking.provider_id == provider.id)
    if status_filter:
        stmt = stmt.where(RentalBooking.status == status_filter)
    if vehicle_id is not None:
        stmt = stmt.where(RentalBooking.vehicle_id == vehicle_id)
    rows = (
        await db.execute(
            stmt.order_by(RentalBooking.created_at.desc()).offset(skip).limit(limit)
        )
    ).scalars().all()
    return await hydrate_bookings(db, list(rows))


@router.get("/bookings/{booking_id}", response_model=RentalBookingOut)
async def get_provider_booking_detail(
    booking_id: UUID,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    return (await hydrate_bookings(db, [booking]))[0]


@router.post("/bookings/{booking_id}/confirm", response_model=RentalBookingOut)
async def confirm_provider_booking(
    booking_id: UUID,
    payload: Optional[RentalBookingActionRequest] = None,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    await transition_rental_booking(
        db,
        booking=booking,
        target_status=RentalBookingStatus.confirmed.value,
        actor_user=current_user,
        actor_role="provider",
        reason=(payload.reason if payload else None) or "Confirmed by provider",
        redis=redis,
    )
    await db.commit()
    await db.refresh(booking)
    return (await hydrate_bookings(db, [booking]))[0]


@router.post("/bookings/{booking_id}/reject", response_model=RentalBookingOut)
async def reject_provider_booking(
    booking_id: UUID,
    payload: RentalBookingActionRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    await transition_rental_booking(
        db,
        booking=booking,
        target_status=RentalBookingStatus.rejected.value,
        actor_user=current_user,
        actor_role="provider",
        reason=payload.reason,
    )
    await db.commit()
    await db.refresh(booking)
    return (await hydrate_bookings(db, [booking]))[0]


@router.post("/bookings/{booking_id}/status", response_model=RentalBookingOut)
async def update_provider_booking_operational_status(
    booking_id: UUID,
    target_status: Literal[
        "payment_pending",
        "payment_confirmed",
        "ready_for_pickup",
        "rental_active",
        "completed",
        "cancelled",
    ] = Query(...),
    payload: Optional[RentalBookingActionRequest] = None,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    await transition_rental_booking(
        db,
        booking=booking,
        target_status=target_status,
        actor_user=current_user,
        actor_role="provider",
        reason=payload.reason if payload else None,
    )
    await db.commit()
    await db.refresh(booking)
    return (await hydrate_bookings(db, [booking]))[0]


@router.post("/bookings/{booking_id}/payments", response_model=RentalPaymentRecordOut)
async def record_provider_booking_payment(
    booking_id: UUID,
    payload: RentalBookingPaymentUpdateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    rec = await record_booking_payment(
        db, booking=booking, payload=payload, actor_user=current_user
    )
    await db.commit()
    await db.refresh(rec)
    return rec


@router.post(
    "/bookings/{booking_id}/dispute",
    response_model=RentalDisputeOut,
    status_code=status.HTTP_201_CREATED,
)
async def raise_provider_rental_dispute(
    booking_id: UUID,
    payload: RentalDisputeCreateRequest,
    current_user: User = Depends(require_car_provider),
    db: AsyncSession = Depends(get_db),
):
    provider = await get_provider_for_user(db, current_user, require_approved=True)
    booking = (
        await db.execute(
            select(RentalBooking).where(
                RentalBooking.id == booking_id,
                RentalBooking.provider_id == provider.id,
            )
        )
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    dispute = await create_rental_dispute(
        db,
        booking=booking,
        actor_user=current_user,
        actor_role="provider",
        payload=payload,
    )
    await db.commit()
    await db.refresh(dispute)
    return dispute
