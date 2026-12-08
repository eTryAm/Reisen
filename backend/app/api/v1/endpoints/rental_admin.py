"""
Reisen Super Admin Rent a Car Marketplace Governance Endpoints (`/api/v1/admin/rentals`).

Strictly enforces admin RBAC permissions (`rental.*`). Providers NEVER access these endpoints.
All mutations are audited cleanly into `audit_logs` and `admin_activity_logs`.
"""

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.audit import AdminActionType
from app.models.city import City
from app.models.notification import NotificationChannel
from app.models.rental import (
    ModerationStatus,
    ProviderAccountStatus,
    ProviderApplicationStatus,
    RentalBooking,
    RentalBookingStatus,
    RentalDispute,
    RentalDisputeStatus,
    RentalPaymentStatus,
    RentalProvider,
    RentalProviderApplication,
    RentalProviderDocument,
    RentalProviderStatusHistory,
    RentalVehicle,
    RentalVehicleImage,
    RentalVehicleStatus,
)
from app.models.user import User
from app.schemas.rental import (
    AdminApplicationReviewRequest,
    AdminImageModerationRequest,
    AdminProviderSuspendRequest,
    AdminVehicleModerationRequest,
    ProviderApplicationDetailOut,
    ProviderDocumentOut,
    ProviderProfileOut,
    RentalBookingActionRequest,
    RentalBookingOut,
    RentalDisputeOut,
    RentalDisputeResolveRequest,
    RentalMarketplaceSettingsOut,
    RentalMarketplaceSettingsUpdate,
    RentalVehicleOut,
)
from app.services.audit_service import record_admin_action, record_audit_log
from app.services.media_storage_service import read_object_bytes
from app.services.notification_service import create_and_push_notification
from app.services.rental_booking_service import hydrate_bookings, transition_rental_booking
from app.services.rental_provider_service import (
    admin_review_application,
    issue_provider_activation_invite,
)
from app.services.rental_settings_service import ensure_rental_marketplace_settings
from app.services.rental_vehicle_service import hydrate_vehicles_list

router = APIRouter()


async def _serialize_application_detail(db: AsyncSession, app_row: RentalProviderApplication) -> dict:
    city_name = (
        await db.execute(select(City.name).where(City.id == app_row.primary_city_id))
    ).scalar_one_or_none()
    docs = (
        await db.execute(
            select(RentalProviderDocument)
            .where(RentalProviderDocument.application_id == app_row.id)
            .order_by(RentalProviderDocument.created_at.desc())
        )
    ).scalars().all()
    hist = (
        await db.execute(
            select(RentalProviderStatusHistory)
            .where(RentalProviderStatusHistory.application_id == app_row.id)
            .order_by(RentalProviderStatusHistory.created_at.desc())
        )
    ).scalars().all()
    prov = (
        await db.execute(
            select(RentalProvider.id, RentalProvider.status).where(
                RentalProvider.application_id == app_row.id
            )
        )
    ).first()
    return {
        "id": app_row.id,
        "application_code": app_row.application_code,
        "primary_city_id": app_row.primary_city_id,
        "primary_city_name": city_name,
        "business_name": app_row.business_name,
        "business_type": app_row.business_type,
        "owner_name": app_row.owner_name,
        "mobile_number": app_row.mobile_number,
        "email": app_row.email,
        "business_address": app_row.business_address,
        "service_areas": app_row.service_areas or [],
        "operating_city_ids": [str(x) for x in (app_row.operating_city_ids or [])],
        "years_in_operation": app_row.years_in_operation,
        "fleet_size_estimate": app_row.fleet_size_estimate,
        "gst_number": app_row.gst_number,
        "pan_number": app_row.pan_number,
        "operational_notes": app_row.operational_notes,
        "status": app_row.status,
        "review_notes": app_row.review_notes,
        "rejection_reason": app_row.rejection_reason,
        "info_request_message": app_row.info_request_message,
        "reviewed_at": app_row.reviewed_at,
        "created_at": app_row.created_at,
        "updated_at": app_row.updated_at,
        "provider_id": prov[0] if prov else None,
        "provider_status": prov[1] if prov else None,
        "documents": docs,
        "status_history": hist,
    }


async def _serialize_provider_admin(db: AsyncSession, provider: RentalProvider) -> dict:
    city_name = (
        await db.execute(select(City.name).where(City.id == provider.primary_city_id))
    ).scalar_one_or_none()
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
        "service_cities": [],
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


@router.get("/analytics")
async def get_rental_marketplace_analytics(
    current_user: User = Depends(require_permission("rental.booking.view")),
    db: AsyncSession = Depends(get_db),
):
    apps = (await db.execute(select(RentalProviderApplication.status))).scalars().all()
    provs = (
        await db.execute(
            select(RentalProvider.status, RentalProvider.requires_reverification).where(
                RentalProvider.deleted_at.is_(None)
            )
        )
    ).all()
    vehicles = (
        await db.execute(
            select(RentalVehicle.status, RentalVehicle.moderation_status).where(
                RentalVehicle.deleted_at.is_(None)
            )
        )
    ).all()
    bookings = (
        await db.execute(
            select(
                RentalBooking.status,
                RentalBooking.payment_status,
                RentalBooking.total_rental_paise,
                RentalBooking.platform_commission_paise,
            )
        )
    ).all()
    open_disputes = (
        await db.execute(
            select(func.count(RentalDispute.id)).where(
                RentalDispute.status.in_(
                    [RentalDisputeStatus.open.value, RentalDisputeStatus.under_review.value]
                )
            )
        )
    ).scalar() or 0

    gross_volume = sum(
        int(b[2])
        for b in bookings
        if b[0] not in (RentalBookingStatus.cancelled.value, RentalBookingStatus.rejected.value)
        and b[1] == RentalPaymentStatus.paid.value
    )
    commission_total = sum(
        int(b[3])
        for b in bookings
        if b[0] not in (RentalBookingStatus.cancelled.value, RentalBookingStatus.rejected.value)
        and b[1] == RentalPaymentStatus.paid.value
    )

    return {
        "applications": {
            "total": len(apps),
            "pending": sum(1 for s in apps if s == ProviderApplicationStatus.pending.value),
            "under_review": sum(1 for s in apps if s == ProviderApplicationStatus.under_review.value),
            "additional_info_required": sum(
                1 for s in apps if s == ProviderApplicationStatus.additional_info_required.value
            ),
            "approved": sum(1 for s in apps if s == ProviderApplicationStatus.approved.value),
            "rejected": sum(1 for s in apps if s == ProviderApplicationStatus.rejected.value),
        },
        "providers": {
            "total": len(provs),
            "approved": sum(1 for st, _ in provs if st == ProviderAccountStatus.approved.value),
            "pending_activation": sum(
                1 for st, _ in provs if st == ProviderAccountStatus.pending_activation.value
            ),
            "suspended": sum(1 for st, _ in provs if st == ProviderAccountStatus.suspended.value),
            "requires_reverification": sum(1 for _, rv in provs if rv),
        },
        "vehicles": {
            "total": len(vehicles),
            "published": sum(1 for st, _ in vehicles if st == RentalVehicleStatus.published.value),
            "pending_moderation": sum(
                1 for _, mod in vehicles if mod == ModerationStatus.pending.value
            ),
            "suspended": sum(1 for st, _ in vehicles if st == RentalVehicleStatus.suspended.value),
        },
        "bookings": {
            "total": len(bookings),
            "pending": sum(
                1
                for b in bookings
                if b[0] in (
                    RentalBookingStatus.booking_requested.value,
                    RentalBookingStatus.pending_provider_confirmation.value,
                )
            ),
            "confirmed_or_active": sum(
                1
                for b in bookings
                if b[0] in (
                    RentalBookingStatus.confirmed.value,
                    RentalBookingStatus.payment_pending.value,
                    RentalBookingStatus.payment_confirmed.value,
                    RentalBookingStatus.ready_for_pickup.value,
                    RentalBookingStatus.rental_active.value,
                )
            ),
            "completed": sum(1 for b in bookings if b[0] == RentalBookingStatus.completed.value),
            "cancelled_or_rejected": sum(
                1
                for b in bookings
                if b[0] in (RentalBookingStatus.cancelled.value, RentalBookingStatus.rejected.value)
            ),
        },
        "financial": {
            "gross_rental_volume_paise": gross_volume,
            "platform_commission_paise": commission_total,
        },
        "open_disputes": int(open_disputes),
    }


# ─── Provider Applications & Account Governance ───────────────────────────────


@router.get("/applications", response_model=list[ProviderApplicationDetailOut])
async def list_provider_applications_admin(
    status_filter: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RentalProviderApplication)
    if status_filter:
        stmt = stmt.where(RentalProviderApplication.status == status_filter)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                RentalProviderApplication.business_name.ilike(pat),
                RentalProviderApplication.owner_name.ilike(pat),
                RentalProviderApplication.email.ilike(pat),
                RentalProviderApplication.mobile_number.ilike(pat),
                RentalProviderApplication.application_code.ilike(pat),
            )
        )
    rows = (await db.execute(stmt.order_by(RentalProviderApplication.created_at.desc()))).scalars().all()
    return [await _serialize_application_detail(db, row) for row in rows]


@router.get("/applications/{application_id}", response_model=ProviderApplicationDetailOut)
async def get_provider_application_admin(
    application_id: UUID,
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(RentalProviderApplication).where(RentalProviderApplication.id == application_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Provider application not found")
    return await _serialize_application_detail(db, row)


@router.post("/applications/{application_id}/review")
async def review_provider_application_admin(
    application_id: UUID,
    payload: AdminApplicationReviewRequest,
    request: Request,
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    app_row, provider, invite = await admin_review_application(
        db,
        application_id=application_id,
        action=payload.action,
        admin_user=current_user,
        notes=payload.notes,
        reason=payload.reason,
    )
    await record_audit_log(
        db,
        user_id=current_user.id,
        action=f"rental_provider_application_{payload.action}",
        resource_type="rental_provider_application",
        resource_id=str(app_row.id),
        new_value={"status": app_row.status, "provider_id": str(provider.id) if provider else None},
        ip_address=request.client.host if request.client else None,
    )
    await record_admin_action(
        db,
        admin_user_id=current_user.id,
        action_type=AdminActionType.other,
        description=f"Provider application {app_row.application_code}: {payload.action}",
        affected_entity_type="rental_provider_application",
        affected_entity_id=app_row.id,
        city_id=app_row.primary_city_id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(app_row)
    return {
        "application": await _serialize_application_detail(db, app_row),
        "provider_id": str(provider.id) if provider else None,
        "invitation": invite,
    }


@router.post("/applications/{application_id}/invite")
async def reissue_provider_activation_invite(
    application_id: UUID,
    request: Request,
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    app_row = (
        await db.execute(
            select(RentalProviderApplication).where(RentalProviderApplication.id == application_id)
        )
    ).scalar_one_or_none()
    if app_row is None or app_row.status != ProviderApplicationStatus.approved.value:
        raise HTTPException(status_code=400, detail="Application must be approved before issuing activation invites.")
    provider = (
        await db.execute(select(RentalProvider).where(RentalProvider.application_id == app_row.id))
    ).scalar_one_or_none()
    if provider is None:
        raise HTTPException(status_code=404, detail="Provisioned provider not found")
    user = (await db.execute(select(User).where(User.id == provider.user_id))).scalar_one()
    invite = await issue_provider_activation_invite(
        db,
        application=app_row,
        provider=provider,
        user=user,
        admin_user=current_user,
    )
    await record_audit_log(
        db,
        user_id=current_user.id,
        action="rental_provider_invite_reissued",
        resource_type="rental_provider",
        resource_id=str(provider.id),
        new_value={"expires_at": invite["expires_at"]},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return {"provider_id": str(provider.id), "invitation": invite}


@router.get("/documents/{doc_id}/file")
async def stream_provider_document_admin(
    doc_id: UUID,
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    doc = (
        await db.execute(select(RentalProviderDocument).where(RentalProviderDocument.id == doc_id))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    data = await read_object_bytes(doc.storage_backend, doc.storage_key, "docs")
    if data is None:
        raise HTTPException(status_code=404, detail="Document file unavailable")
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{doc.file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/documents/{doc_id}/review", response_model=ProviderDocumentOut)
async def review_provider_document_admin(
    doc_id: UUID,
    decision: Literal["approved", "rejected"] = Query(...),
    reason: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    doc = (
        await db.execute(select(RentalProviderDocument).where(RentalProviderDocument.id == doc_id))
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.status = decision
    doc.rejection_reason = reason.strip() if decision == "rejected" and reason else None
    doc.reviewed_by = current_user.id
    doc.reviewed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(doc)
    return doc


@router.get("/providers", response_model=list[ProviderProfileOut])
async def list_providers_admin(
    status_filter: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("rental.provider.manage")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RentalProvider).where(RentalProvider.deleted_at.is_(None))
    if status_filter:
        stmt = stmt.where(RentalProvider.status == status_filter)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                RentalProvider.business_name.ilike(pat),
                RentalProvider.owner_name.ilike(pat),
                RentalProvider.contact_email.ilike(pat),
                RentalProvider.contact_phone.ilike(pat),
            )
        )
    rows = (await db.execute(stmt.order_by(RentalProvider.created_at.desc()))).scalars().all()
    return [await _serialize_provider_admin(db, row) for row in rows]


@router.post("/providers/{provider_id}/suspend", response_model=ProviderProfileOut)
async def suspend_or_reactivate_provider_admin(
    provider_id: UUID,
    payload: AdminProviderSuspendRequest,
    request: Request,
    current_user: User = Depends(require_permission("rental.provider.manage")),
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
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    user = (await db.execute(select(User).where(User.id == provider.user_id))).scalar_one()

    prev = provider.status
    if payload.action == "suspend":
        reason = (payload.reason or "Suspended by Reisen administration").strip()
        provider.status = ProviderAccountStatus.suspended.value
        provider.suspension_reason = reason
        user.is_active = False
    else:
        provider.status = (
            ProviderAccountStatus.approved.value
            if user.hashed_password
            else ProviderAccountStatus.pending_activation.value
        )
        provider.suspension_reason = None
        user.is_active = True

    db.add(
        RentalProviderStatusHistory(
            application_id=provider.application_id,
            provider_id=provider.id,
            previous_status=prev,
            new_status=provider.status,
            changed_by=current_user.id,
            reason=payload.reason or f"Admin {payload.action}",
        )
    )
    await record_audit_log(
        db,
        user_id=current_user.id,
        action=f"rental_provider_{payload.action}",
        resource_type="rental_provider",
        resource_id=str(provider.id),
        old_value={"status": prev},
        new_value={"status": provider.status, "reason": payload.reason},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(provider)
    return await _serialize_provider_admin(db, provider)


@router.post("/providers/{provider_id}/reverify", response_model=ProviderProfileOut)
async def clear_provider_reverification_admin(
    provider_id: UUID,
    current_user: User = Depends(require_permission("rental.provider.manage")),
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
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    provider.requires_reverification = False
    provider.is_verified = True
    await db.commit()
    await db.refresh(provider)
    return await _serialize_provider_admin(db, provider)


@router.patch("/providers/{provider_id}/commission", response_model=ProviderProfileOut)
async def set_provider_commission_override_admin(
    provider_id: UUID,
    commission_rate_percent: Optional[float] = Query(None, ge=0.0, le=50.0),
    current_user: User = Depends(require_permission("rental.finance.manage")),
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
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    provider.commission_rate_override_percent = commission_rate_percent
    await db.commit()
    await db.refresh(provider)
    return await _serialize_provider_admin(db, provider)


# ─── Listing & Photo Moderation ───────────────────────────────────────────────


@router.get("/vehicles", response_model=list[RentalVehicleOut])
async def list_all_vehicles_admin(
    provider_id: Optional[UUID] = Query(None),
    city_id: Optional[UUID] = Query(None),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None),
    moderation_filter: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("rental.listing.manage")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RentalVehicle).where(RentalVehicle.deleted_at.is_(None))
    if provider_id is not None:
        stmt = stmt.where(RentalVehicle.provider_id == provider_id)
    if city_id is not None:
        stmt = stmt.where(RentalVehicle.city_id == city_id)
    if category:
        stmt = stmt.where(RentalVehicle.vehicle_category == category)
    if status_filter:
        stmt = stmt.where(RentalVehicle.status == status_filter)
    if moderation_filter:
        stmt = stmt.where(RentalVehicle.moderation_status == moderation_filter)
    rows = (await db.execute(stmt.order_by(RentalVehicle.created_at.desc()))).scalars().all()
    return await hydrate_vehicles_list(db, list(rows), include_private_fields=True)


@router.post("/vehicles/{vehicle_id}/moderate", response_model=RentalVehicleOut)
async def moderate_vehicle_admin(
    vehicle_id: UUID,
    payload: AdminVehicleModerationRequest,
    request: Request,
    current_user: User = Depends(require_permission("rental.listing.manage")),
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
        raise HTTPException(status_code=404, detail="Vehicle not found")

    if payload.action == "approve":
        vehicle.moderation_status = ModerationStatus.approved.value
    elif payload.action == "reject":
        vehicle.moderation_status = ModerationStatus.rejected.value
    elif payload.action == "flag":
        vehicle.moderation_status = ModerationStatus.flagged.value
    elif payload.action == "suspend":
        vehicle.status = RentalVehicleStatus.suspended.value
        vehicle.is_available_toggle = False
    elif payload.action == "unsuspend":
        vehicle.status = RentalVehicleStatus.published.value
        vehicle.moderation_status = ModerationStatus.approved.value

    if payload.note is not None:
        vehicle.moderation_note = payload.note.strip() or None

    provider = (
        await db.execute(select(RentalProvider).where(RentalProvider.id == vehicle.provider_id))
    ).scalar_one()
    await create_and_push_notification(
        db,
        user_id=provider.user_id,
        subject=f"Listing Update: {vehicle.title}",
        body=payload.note or f"Listing moderation action applied: {payload.action}.",
        channel=NotificationChannel.in_app,
        metadata={"vehicle_id": str(vehicle.id), "action": payload.action},
        commit=False,
    )
    await record_audit_log(
        db,
        user_id=current_user.id,
        action=f"rental_vehicle_{payload.action}",
        resource_type="rental_vehicle",
        resource_id=str(vehicle.id),
        new_value={"status": vehicle.status, "moderation_status": vehicle.moderation_status, "note": payload.note},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(vehicle)
    return (await hydrate_vehicles_list(db, [vehicle], include_private_fields=True))[0]


@router.post("/vehicles/{vehicle_id}/images/{image_id}/moderate")
async def moderate_vehicle_image_admin(
    vehicle_id: UUID,
    image_id: UUID,
    payload: AdminImageModerationRequest,
    current_user: User = Depends(require_permission("rental.listing.manage")),
    db: AsyncSession = Depends(get_db),
):
    img = (
        await db.execute(
            select(RentalVehicleImage).where(
                RentalVehicleImage.id == image_id,
                RentalVehicleImage.vehicle_id == vehicle_id,
            )
        )
    ).scalar_one_or_none()
    if img is None:
        raise HTTPException(status_code=404, detail="Image not found")
    img.is_hidden_by_admin = payload.is_hidden
    img.moderation_note = payload.note
    await db.commit()
    await db.refresh(img)
    return {"id": str(img.id), "is_hidden_by_admin": img.is_hidden_by_admin}


# ─── Marketplace Bookings, Disputes & Settings ───────────────────────────────


@router.get("/bookings", response_model=list[RentalBookingOut])
async def list_all_rental_bookings_admin(
    status_filter: Optional[str] = Query(None),
    provider_id: Optional[UUID] = Query(None),
    city_id: Optional[UUID] = Query(None),
    q: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("rental.booking.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RentalBooking)
    if status_filter:
        stmt = stmt.where(RentalBooking.status == status_filter)
    if provider_id is not None:
        stmt = stmt.where(RentalBooking.provider_id == provider_id)
    if city_id is not None:
        stmt = stmt.where(RentalBooking.city_id == city_id)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                RentalBooking.booking_code.ilike(pat),
                RentalBooking.customer_name.ilike(pat),
                RentalBooking.customer_phone.ilike(pat),
            )
        )
    rows = (await db.execute(stmt.order_by(RentalBooking.created_at.desc()).limit(100))).scalars().all()
    return await hydrate_bookings(db, list(rows))


@router.post("/bookings/{booking_id}/status", response_model=RentalBookingOut)
async def override_booking_status_admin(
    booking_id: UUID,
    target_status: Literal["confirmed", "cancelled", "completed", "disputed"] = Query(...),
    payload: Optional[RentalBookingActionRequest] = None,
    request: Request = None,
    current_user: User = Depends(require_permission("rental.booking.manage")),
    db: AsyncSession = Depends(get_db),
):
    booking = (
        await db.execute(select(RentalBooking).where(RentalBooking.id == booking_id))
    ).scalar_one_or_none()
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    await transition_rental_booking(
        db,
        booking=booking,
        target_status=target_status,
        actor_user=current_user,
        actor_role="admin",
        reason=(payload.reason if payload else None) or f"Admin status override to {target_status}",
    )
    await record_audit_log(
        db,
        user_id=current_user.id,
        action=f"rental_booking_{target_status}",
        resource_type="rental_booking",
        resource_id=str(booking.id),
        new_value={"status": booking.status, "reason": payload.reason if payload else None},
        ip_address=request.client.host if request and request.client else None,
    )
    await db.commit()
    await db.refresh(booking)
    return (await hydrate_bookings(db, [booking]))[0]


@router.get("/disputes", response_model=list[RentalDisputeOut])
async def list_rental_disputes_admin(
    status_filter: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("rental.dispute.manage")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(RentalDispute)
    if status_filter:
        stmt = stmt.where(RentalDispute.status == status_filter)
    rows = (await db.execute(stmt.order_by(RentalDispute.created_at.desc()))).scalars().all()
    return rows


@router.post("/disputes/{dispute_id}/resolve", response_model=RentalDisputeOut)
async def resolve_rental_dispute_admin(
    dispute_id: UUID,
    payload: RentalDisputeResolveRequest,
    current_user: User = Depends(require_permission("rental.dispute.manage")),
    db: AsyncSession = Depends(get_db),
):
    dispute = (
        await db.execute(select(RentalDispute).where(RentalDispute.id == dispute_id))
    ).scalar_one_or_none()
    if dispute is None:
        raise HTTPException(status_code=404, detail="Dispute not found")
    dispute.status = payload.status
    dispute.resolution_notes = payload.resolution_notes.strip()
    if payload.status in (RentalDisputeStatus.resolved.value, RentalDisputeStatus.closed.value):
        dispute.resolved_by_user_id = current_user.id
        dispute.resolved_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(dispute)
    return dispute


@router.get("/settings", response_model=RentalMarketplaceSettingsOut)
async def get_rental_settings_admin(
    current_user: User = Depends(require_permission("rental.settings.manage")),
    db: AsyncSession = Depends(get_db),
):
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


@router.put("/settings", response_model=RentalMarketplaceSettingsOut)
async def update_rental_settings_admin(
    payload: RentalMarketplaceSettingsUpdate,
    request: Request,
    current_user: User = Depends(require_permission("rental.settings.manage")),
    db: AsyncSession = Depends(get_db),
):
    mkt = await ensure_rental_marketplace_settings(db)
    for field in (
        "is_marketplace_enabled",
        "default_commission_percent",
        "require_vehicle_moderation",
        "max_images_per_vehicle",
        "max_image_size_mb",
        "allowed_categories",
        "default_cancellation_policy",
        "activation_link_ttl_hours",
        "min_rental_hours",
        "max_rental_days",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(mkt, field, val)
    mkt.updated_by = current_user.id

    await record_audit_log(
        db,
        user_id=current_user.id,
        action="rental_marketplace_settings_update",
        resource_type="rental_marketplace_settings",
        resource_id=str(mkt.id),
        new_value=payload.model_dump(exclude_none=True),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(mkt)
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
