"""Captain profile, vehicle, documents, availability, GPS, offers, and ride execution endpoints."""

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import get_current_user, require_captain
from app.core.redis import get_redis
from app.models.captain import Captain, CaptainDocument, CaptainStatus, DocumentStatus, DocumentType, Vehicle
from app.models.city import City
from app.models.passenger import Passenger
from app.models.ride import LocationUpdate, Ride, RideRequest, RideRequestStatus
from app.models.user import User, UserProfile
from app.models.vehicle_category import (
    VehicleCategory,
    resolve_category_slug_from_vehicle_type,
    resolve_default_vehicle_type_for_slug,
)
from app.schemas.captain import (
    AvailabilityUpdate,
    CaptainActiveRideResponse,
    CaptainCancelRideRequest,
    CaptainDetailResponse,
    CaptainDocumentResponse,
    CaptainKycDeclarationRequest,
    CaptainLocationUpdateRequest,
    CaptainOfferResponse,
    CaptainProfileUpdate,
    CompleteRideRequest,
    StartRideOTPRequest,
    VehicleResponse,
    VehicleUpsertRequest,
)
from app.schemas.weekly_dispatch import (
    CaptainWeeklyDispatchOverviewResponse,
    WeeklyDispatchItemResponse,
)
from app.services.audit_service import record_audit_log
from app.services.captain_tracking_service import CaptainTrackingService
from app.services.vehicle_category_service import (
    resolve_vehicle_category,
    validate_category_bookable,
)
from app.services.weekly_dispatch_service import (
    get_captain_weekly_dispatch_overview,
    submit_captain_weekly_dispatch,
)
from app.websockets.manager import ws_manager
from app.services.ride_engine_service import (
    accept_ride_offer,
    build_captain_detail,
    cancel_ride_by_captain,
    complete_ride,
    decline_ride_offer,
    get_captain_active_ride,
    get_captain_earnings_summary,
    get_captain_rides_paginated,
    get_open_offers_for_captain,
    mark_captain_arrived,
    mark_captain_arriving,
    verify_and_start_ride,
)
from app.websockets.manager import ws_manager

router = APIRouter()
settings = get_settings()


async def _get_captain(user: User, db: AsyncSession) -> Captain:
    captain = (
        await db.execute(select(Captain).where(Captain.user_id == user.id))
    ).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain profile not found")
    return captain


@router.get("/me", response_model=CaptainDetailResponse)
async def get_my_profile(
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Get captain profile with city, user details, online block reason, documents, and vehicles."""
    captain = await _get_captain(current_user, db)
    return await build_captain_detail(captain, db)


@router.put("/me", response_model=CaptainDetailResponse)
async def update_my_profile(
    payload: CaptainProfileUpdate,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Update captain profile, validating mobile uniqueness and active operating city."""
    captain = await _get_captain(current_user, db)

    if payload.mobile_number is not None:
        taken_mobile = (
            await db.execute(
                select(User).where(
                    User.mobile_number == payload.mobile_number,
                    User.id != current_user.id,
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if taken_mobile is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This mobile number is already registered with another Reisen account.",
            )
        current_user.mobile_number = payload.mobile_number
        current_user.is_verified = True

    if payload.email is not None:
        email_clean = payload.email.strip().lower() or None
        if email_clean:
            taken_email = (
                await db.execute(
                    select(User).where(
                        func.lower(User.email) == email_clean,
                        User.id != current_user.id,
                        User.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if taken_email is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This email is already registered with another Reisen account.",
                )
        current_user.email = email_clean

    if payload.city_id is not None:
        city = (
            await db.execute(
                select(City).where(City.id == payload.city_id, City.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if not city:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected city not found")
        if not (city.is_active and city.is_operationally_authorized):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected city is not active and operationally authorized",
            )
        captain.city_id = payload.city_id

    if payload.full_name is not None:
        profile = (
            await db.execute(select(UserProfile).where(UserProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if profile is None:
            profile = UserProfile(user_id=current_user.id)
            db.add(profile)
        profile.full_name = payload.full_name.strip() or None

    detail = await build_captain_detail(captain, db)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    return detail


@router.post("/me/vehicle", response_model=VehicleResponse)
async def upsert_my_vehicle(
    payload: VehicleUpsertRequest,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Create or update a captain vehicle tied to an active vehicle category."""
    captain = await _get_captain(current_user, db)
    reg_clean = payload.registration_number.strip().upper()

    target_cat = await resolve_vehicle_category(
        db,
        category_id=payload.vehicle_category_id,
        category_slug=payload.vehicle_category_slug,
        vehicle_type=payload.vehicle_type,
        fallback_slug="bike",
        raise_if_missing=True,
    )
    assert target_cat is not None
    if target_cat.is_coming_soon or not target_cat.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{target_cat.display_name} onboarding is not open yet.",
        )

    resolved_vtype = (
        payload.vehicle_type.strip()
        if payload.vehicle_type and resolve_category_slug_from_vehicle_type(payload.vehicle_type) == target_cat.slug
        else resolve_default_vehicle_type_for_slug(target_cat.slug)
    )

    existing_reg = (
        await db.execute(select(Vehicle).where(Vehicle.registration_number == reg_clean))
    ).scalar_one_or_none()
    if existing_reg and existing_reg.captain_id != captain.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Vehicle registration number is already registered with another captain",
        )

    prior_vehicles = (
        await db.execute(select(Vehicle).where(Vehicle.captain_id == captain.id))
    ).scalars().all()

    cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
    has_approved_in_cat = any(
        getattr(v, "approval_status", "approved") == "approved"
        and (
            v.vehicle_category_id == target_cat.id
            or resolve_category_slug_from_vehicle_type(v.vehicle_type) == target_cat.slug
        )
        for v in prior_vehicles
    )

    if cap_status != CaptainStatus.approved.value:
        target_approval = "pending_verification"
        should_activate = True
    elif has_approved_in_cat:
        active_ride = await get_captain_active_ride(captain, db)
        if active_ride is not None and (not existing_reg or not existing_reg.is_active):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot switch active vehicle while a ride is in progress",
            )
        target_approval = "approved"
        should_activate = True
    else:
        target_approval = "pending_verification"
        should_activate = False

    if should_activate:
        for v in prior_vehicles:
            v.is_active = False

    if existing_reg:
        existing_reg.make = payload.make.strip()
        existing_reg.model = payload.model.strip()
        existing_reg.color = payload.color.strip()
        existing_reg.year = payload.year
        existing_reg.vehicle_type = resolved_vtype
        existing_reg.vehicle_category_id = target_cat.id
        existing_reg.approval_status = target_approval
        existing_reg.rejection_reason = None
        existing_reg.is_active = should_activate
        vehicle = existing_reg
    else:
        vehicle = Vehicle(
            captain_id=captain.id,
            registration_number=reg_clean,
            make=payload.make.strip(),
            model=payload.model.strip(),
            color=payload.color.strip(),
            year=payload.year,
            vehicle_type=resolved_vtype,
            vehicle_category_id=target_cat.id,
            approval_status=target_approval,
            is_active=should_activate,
        )
        db.add(vehicle)

    await db.flush()
    await db.refresh(vehicle)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    resp = VehicleResponse.model_validate(vehicle)
    resp.vehicle_category_slug = target_cat.slug
    resp.vehicle_category_name = target_cat.display_name
    return resp


@router.post("/me/vehicles/{vehicle_id}/activate", response_model=CaptainDetailResponse)
async def activate_my_vehicle(
    vehicle_id: UUID,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Switch active operating vehicle/category among the captain's approved vehicles."""
    captain = await _get_captain(current_user, db)
    active_ride = await get_captain_active_ride(captain, db)
    if active_ride is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot change active vehicle while a ride is active",
        )

    vehicles = (
        await db.execute(select(Vehicle).where(Vehicle.captain_id == captain.id))
    ).scalars().all()
    target = next((v for v in vehicles if v.id == vehicle_id), None)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vehicle not found")

    if getattr(target, "approval_status", "approved") != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This vehicle is awaiting admin verification before activation",
        )

    cat = await resolve_vehicle_category(
        db,
        category_id=target.vehicle_category_id,
        vehicle_type=target.vehicle_type,
        fallback_slug="bike",
        raise_if_missing=False,
    )
    if cat is not None:
        await validate_category_bookable(db, cat, city_id=captain.city_id)

    for v in vehicles:
        v.is_active = v.id == target.id

    await db.flush()
    detail = await build_captain_detail(captain, db)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    return detail


@router.get("/me/documents", response_model=List[CaptainDocumentResponse])
async def list_my_documents(
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """List uploaded KYC and vehicle documents for the authenticated captain."""
    captain = await _get_captain(current_user, db)
    docs = (
        await db.execute(
            select(CaptainDocument)
            .where(CaptainDocument.captain_id == captain.id)
            .order_by(CaptainDocument.created_at.desc())
        )
    ).scalars().all()
    return docs


ALLOWED_DOC_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
ALLOWED_DOC_MIMES = {
    "image/jpeg",
    "image/jpg",
    "image/pjpeg",
    "image/png",
    "image/x-png",
    "image/webp",
    "application/pdf",
}
MIME_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/x-png": "image/png",
}
EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/pjpeg": ".jpg",
    "image/png": ".png",
    "image/x-png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def _detect_magic_mime(content: bytes) -> Optional[str]:
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"RIFF") and len(content) >= 12 and content[8:12] == b"WEBP":
        return "image/webp"
    if b"%PDF-" in content[:1024]:
        return "application/pdf"
    return None


def _matches_allowed_magic_bytes(content: bytes) -> bool:
    return _detect_magic_mime(content) is not None


DEFAULT_NO_LICENSE_SANCTION = "SELF_DECLARED_SOLE_RESPONSIBILITY"
DEFAULT_NO_LICENSE_STATEMENT = (
    "I confirm that I am proceeding without providing a Driving Licence. I understand that operating "
    "a vehicle without a valid Driving Licence carries full legal and regulatory obligations under "
    "applicable motor vehicle laws, and I accept sole personal legal, civil, financial, and regulatory "
    "responsibility for any incident, violation, penalty, injury, or third-party claim arising from my "
    "operations, holding Reisen Mobility completely free of liability."
)

CAPTAIN_KYC_DECLARATION_TEXT = (
    "I hereby declare and affirm that the Aadhaar Card (Front and Back) uploaded by me is genuine, "
    "accurate, and legally belongs to me. I acknowledge that under the Motor Vehicles Act, 1988, "
    "operating any regulated motor vehicle requires valid authorization/licensing. Having explicitly "
    "declared whether I hold a Driving Licence or accepted the no-licence sole-responsibility declaration, "
    "I assume full and sole personal legal, regulatory, traffic challan, civil, "
    "and criminal responsibility for any accident, injury, third-party claim, violation, or dispute "
    "arising from my vehicle or ride operations, and I irrevocably indemnify and hold harmless "
    "Reisen Mobility, its operators, and officers against all claims, damages, or legal proceedings."
)


def _extract_client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return None


@router.post("/me/documents", response_model=CaptainDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    document_type: DocumentType = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Upload a validated KYC or vehicle document image/PDF persisted directly in PostgreSQL."""
    captain = await _get_captain(current_user, db)
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds max size of {settings.MAX_FILE_SIZE_MB}MB",
        )

    raw_name = os.path.basename(file.filename or "document")
    ext = Path(raw_name).suffix.lower()
    mime = (file.content_type or "").lower().split(";")[0].strip()
    mime = MIME_ALIASES.get(mime, mime)
    detected_magic_mime = _detect_magic_mime(content)

    if settings.is_production and detected_magic_mime is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match a valid JPG, PNG, WEBP, or PDF signature.",
        )
    if ext and ext not in ALLOWED_DOC_EXTENSIONS and detected_magic_mime is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Please upload JPG, PNG, WEBP, or PDF.",
        )
    if (
        mime
        and mime != "application/octet-stream"
        and mime not in ALLOWED_DOC_MIMES
        and detected_magic_mime is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file MIME type. Please upload JPG, PNG, WEBP, or PDF.",
        )

    resolved_mime = (
        detected_magic_mime
        or (mime if mime and mime != "application/octet-stream" else None)
        or {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
            ".pdf": "application/pdf",
        }.get(ext, "application/octet-stream")
    )

    safe_ext = ext or EXT_BY_MIME.get(resolved_mime, ".bin")
    safe_name = f"{uuid4().hex}{safe_ext}"
    dest_path_str = f"db://captains/{captain.id}/{safe_name}"
    try:
        upload_dir = (Path(settings.UPLOAD_DIR) / "captains" / str(captain.id)).resolve()
        upload_dir.mkdir(parents=True, exist_ok=True)
        dest_path = upload_dir / safe_name
        dest_path.write_bytes(content)
        dest_path_str = str(dest_path)
    except OSError:
        pass

    existing_doc = (
        await db.execute(
            select(CaptainDocument)
            .where(
                CaptainDocument.captain_id == captain.id,
                CaptainDocument.document_type == document_type,
            )
            .order_by(CaptainDocument.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if existing_doc is not None:
        doc = existing_doc
        doc.file_url = dest_path_str
        doc.file_name = raw_name[:255]
        doc.file_size_bytes = len(content)
        doc.mime_type = resolved_mime
        doc.file_data = content
        doc.status = DocumentStatus.submitted
        doc.rejection_reason = None
        doc.reviewed_by = None
        doc.reviewed_at = None
    else:
        doc = CaptainDocument(
            captain_id=captain.id,
            document_type=document_type,
            file_url=dest_path_str,
            file_name=raw_name[:255],
            file_size_bytes=len(content),
            mime_type=resolved_mime,
            file_data=content,
            status=DocumentStatus.submitted,
        )
        db.add(doc)

    if document_type == DocumentType.driving_license_front:
        captain.has_driving_license = True

    await db.flush()
    await db.refresh(doc)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    return doc


@router.get("/me/documents/{doc_id}/file")
async def download_my_document_file(
    doc_id: UUID,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Stream captain's own uploaded document file for self-verification."""
    captain = await _get_captain(current_user, db)
    doc = (
        await db.execute(
            select(CaptainDocument).where(
                CaptainDocument.id == doc_id,
                CaptainDocument.captain_id == captain.id,
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    raw_disp_name = Path(doc.file_name or "document").name.replace('"', "").replace("\n", "")
    safe_disp_name = raw_disp_name.encode("ascii", "ignore").decode("ascii").strip() or "document"
    media_type = doc.mime_type or "application/octet-stream"

    if doc.file_data is not None:
        return Response(
            content=bytes(doc.file_data),
            media_type=media_type,
            headers={
                "Content-Disposition": f'inline; filename="{safe_disp_name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    if doc.file_url and not doc.file_url.startswith("db://"):
        upload_root = Path(settings.UPLOAD_DIR).resolve()
        target_path = Path(doc.file_url).resolve()
        if target_path.is_relative_to(upload_root) and target_path.is_file():
            from fastapi.responses import FileResponse
            return FileResponse(path=target_path, media_type=media_type, filename=safe_disp_name)

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded document file is missing")


@router.put("/me/kyc-declaration", response_model=CaptainDetailResponse)
async def save_my_kyc_declaration(
    request: Request,
    payload: CaptainKycDeclarationRequest,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Save Captain Driving Licence toggle, optional no-licence declaration, and mandatory legal declaration."""
    if not payload.kyc_declaration_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must tick the legal indemnity and declaration checkbox to proceed.",
        )

    if not payload.has_driving_license:
        # Accept either the required checkbox (`no_license_declaration_accepted=True`) or a legacy
        # full written statement when `no_license_declaration_accepted` is omitted (`None`).
        has_legacy_written_statement = (
            payload.no_license_declaration_accepted is None
            and bool(payload.no_license_statement and len(payload.no_license_statement.strip()) >= 15)
        )
        if not payload.no_license_declaration_accepted and not has_legacy_written_statement:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="You must tick the required No Driving Licence sole-responsibility declaration checkbox to proceed.",
            )

    captain = await _get_captain(current_user, db)
    now_utc = datetime.now(timezone.utc)
    client_ip = _extract_client_ip(request)

    captain.has_driving_license = payload.has_driving_license
    if payload.has_driving_license:
        captain.no_license_sanction = None
        captain.no_license_statement = None
    else:
        captain.no_license_sanction = (
            payload.no_license_sanction.strip()[:255]
            if payload.no_license_sanction
            else DEFAULT_NO_LICENSE_SANCTION
        )
        captain.no_license_statement = (
            payload.no_license_statement.strip()[:1500]
            if payload.no_license_statement
            else DEFAULT_NO_LICENSE_STATEMENT
        )

    captain.kyc_declaration_accepted = True
    captain.kyc_declaration_text = CAPTAIN_KYC_DECLARATION_TEXT
    captain.kyc_declaration_accepted_at = now_utc
    captain.kyc_declaration_ip = client_ip

    await record_audit_log(
        db=db,
        user_id=current_user.id,
        action="captain.kyc_declaration",
        resource_type="captain",
        resource_id=str(captain.id),
        new_value={
            "has_driving_license": captain.has_driving_license,
            "no_license_sanction": captain.no_license_sanction,
            "no_license_statement": captain.no_license_statement,
            "kyc_declaration_accepted": True,
            "kyc_declaration_text": CAPTAIN_KYC_DECLARATION_TEXT,
            "accepted_at": now_utc.isoformat(),
        },
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
    )

    detail = await build_captain_detail(captain, db)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    return detail


async def _set_captain_availability(
    payload: AvailabilityUpdate, current_user: User, db: AsyncSession
) -> CaptainDetailResponse:
    captain = await _get_captain(current_user, db)

    if payload.is_online:
        cap_status = captain.status.value if hasattr(captain.status, "value") else str(captain.status)
        if cap_status != CaptainStatus.approved.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Cannot go online while account status is '{cap_status}'",
            )
        if not current_user.mobile_number:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please add your 10-digit mobile number in your profile before going online",
            )
        if captain.city_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please select an operating city in your profile before going online",
            )
        city = (
            await db.execute(
                select(City).where(City.id == captain.city_id, City.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if not city or not (city.is_active and city.is_operationally_authorized):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Your assigned city is not active or operationally authorized",
            )

        active_ride = await get_captain_active_ride(captain, db)
        captain.is_online = True
        captain.is_available = active_ride is None
    else:
        captain.is_online = False
        captain.is_available = False

    if payload.latitude is not None and payload.longitude is not None:
        captain.current_latitude = payload.latitude
        captain.current_longitude = payload.longitude
        captain.location_updated_at = datetime.now(timezone.utc)

    await db.flush()
    await db.refresh(captain)
    detail = await build_captain_detail(captain, db)
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_captain_update", "captain_id": str(captain.id)}
    )
    return detail


@router.put("/me/availability", response_model=CaptainDetailResponse)
async def toggle_availability_put(
    payload: AvailabilityUpdate,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Toggle captain online/offline status (PUT)."""
    return await _set_captain_availability(payload, current_user, db)


@router.patch("/me/availability", response_model=CaptainDetailResponse)
async def toggle_availability_patch(
    payload: AvailabilityUpdate,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Toggle captain online/offline status (PATCH)."""
    return await _set_captain_availability(payload, current_user, db)


@router.post("/me/location")
@router.post("/location")
async def update_my_location(
    payload: CaptainLocationUpdateRequest,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Store live GPS update (Redis current store + throttled LocationUpdate DB history) and broadcast to ride passenger."""
    captain = await _get_captain(current_user, db)
    return await CaptainTrackingService.record_captain_location(
        db=db,
        redis=redis,
        captain=captain,
        latitude=payload.latitude,
        longitude=payload.longitude,
        accuracy_meters=payload.accuracy_meters,
        speed_kmh=payload.speed_kmh,
        bearing=payload.bearing,
        ride_id=payload.ride_id,
    )


@router.get("/nearby")
async def list_nearby_available_captains(
    lat: float = Query(..., ge=-90, le=90),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: float = Query(5.0, gt=0.2, le=25.0),
    vehicle_category: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Return anonymized coordinates of online available captains near pickup, optionally filtered by vehicle category."""
    lon_val = lng if lng is not None else lon
    if lon_val is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="lng or lon query parameter is required",
        )
    captains = await CaptainTrackingService.get_nearby_available_captains(
        lat=lat,
        lng=lon_val,
        radius_km=radius_km,
        db=db,
        redis=redis,
        vehicle_category_slug=vehicle_category,
    )
    return {"captains": captains, "count": len(captains)}


@router.get("/me/offers", response_model=List[CaptainOfferResponse])
async def list_ride_offers(
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """List open non-expired searching ride offers in the captain's city."""
    captain = await _get_captain(current_user, db)
    return await get_open_offers_for_captain(captain, db)


@router.get("/me/rides/active", response_model=Optional[CaptainActiveRideResponse])
async def get_my_active_ride(
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Return captain's current active ride or null."""
    captain = await _get_captain(current_user, db)
    return await get_captain_active_ride(captain, db)


@router.post("/me/rides/{request_id}/accept", response_model=CaptainActiveRideResponse)
async def accept_offer(
    request_id: UUID,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Atomically accept a searching ride request via Redis SETNX lock."""
    captain = await _get_captain(current_user, db)
    return await accept_ride_offer(captain, request_id, db, redis, current_user.id)


@router.post("/me/rides/{request_id}/decline")
async def decline_offer(
    request_id: UUID,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Decline a searching ride request so it leaves this captain's offer queue."""
    captain = await _get_captain(current_user, db)
    return await decline_ride_offer(captain, request_id, db)


@router.post("/me/rides/{ride_or_request_id}/arriving", response_model=CaptainActiveRideResponse)
async def mark_arriving(
    ride_or_request_id: UUID,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Transition assigned ride to CAPTAIN_ARRIVING."""
    captain = await _get_captain(current_user, db)
    return await mark_captain_arriving(captain, ride_or_request_id, db, current_user.id, redis=redis)


@router.post("/me/rides/{ride_or_request_id}/arrived", response_model=CaptainActiveRideResponse)
async def mark_arrived(
    ride_or_request_id: UUID,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Mark captain arrived at pickup (CAPTAIN_ARRIVED)."""
    captain = await _get_captain(current_user, db)
    return await mark_captain_arrived(captain, ride_or_request_id, db, current_user.id, redis=redis)


@router.post("/me/rides/{ride_or_request_id}/start", response_model=CaptainActiveRideResponse)
@router.post("/me/rides/{ride_or_request_id}/verify-otp", response_model=CaptainActiveRideResponse)
async def start_ride_with_otp(
    ride_or_request_id: UUID,
    payload: StartRideOTPRequest,
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Verify passenger's 4-digit start-ride PIN and transition ride to IN_PROGRESS."""
    captain = await _get_captain(current_user, db)
    return await verify_and_start_ride(
        captain, ride_or_request_id, payload.otp, db, redis, current_user.id
    )


@router.post("/me/rides/{ride_or_request_id}/complete", response_model=CaptainActiveRideResponse)
async def complete_active_ride(
    ride_or_request_id: UUID,
    payload: Optional[CompleteRideRequest] = Body(default=None),
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Complete an IN_PROGRESS ride, settle fare/commission/ledger, and free captain."""
    captain = await _get_captain(current_user, db)
    actual_km = payload.actual_distance_km if payload else None
    return await complete_ride(captain, ride_or_request_id, actual_km, db, current_user.id)


@router.post("/me/rides/{ride_or_request_id}/cancel")
async def cancel_active_ride(
    ride_or_request_id: UUID,
    payload: Optional[CaptainCancelRideRequest] = Body(default=None),
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Cancel an assigned ride before IN_PROGRESS as the captain."""
    captain = await _get_captain(current_user, db)
    reason = payload.reason if payload else None
    return await cancel_ride_by_captain(captain, ride_or_request_id, reason, db, redis, current_user.id)


@router.get("/me/rides")
async def get_my_rides(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Get paginated captain ride history with fare and commission earnings."""
    captain = await _get_captain(current_user, db)
    return await get_captain_rides_paginated(captain, page, size, db)


@router.get("/me/earnings")
async def get_my_earnings(
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Return captain earnings breakdown (today, week, month, total, recent collections)."""
    captain = await _get_captain(current_user, db)
    return await get_captain_earnings_summary(captain, db)


@router.get("/me/weekly-dispatch", response_model=CaptainWeeklyDispatchOverviewResponse)
async def get_my_weekly_dispatch(
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Get current IST week commission summary, Admin QR/UPI details, and dispatch status."""
    captain = await _get_captain(current_user, db)
    return await get_captain_weekly_dispatch_overview(captain, db)


@router.post(
    "/me/weekly-dispatch/submit",
    response_model=WeeklyDispatchItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_my_weekly_dispatch(
    request: Request,
    paid_confirmed: bool = Form(...),
    utr_reference: str = Form(...),
    expected_amount_paise: Optional[int] = Form(default=None),
    captain_note: Optional[str] = Form(default=None),
    proof_file: Optional[UploadFile] = File(default=None),
    current_user: User = Depends(require_captain),
    db: AsyncSession = Depends(get_db),
):
    """Submit a manual weekly commission UPI/QR payment with UTR & confirmation for admin approval."""
    captain = await _get_captain(current_user, db)
    proof_bytes: Optional[bytes] = None
    if proof_file is not None and proof_file.filename:
        proof_bytes = await proof_file.read()

    item = await submit_captain_weekly_dispatch(
        captain.id,
        actor_user_id=current_user.id,
        paid_confirmed=paid_confirmed,
        utr_reference=utr_reference,
        expected_amount_paise=expected_amount_paise,
        captain_note=captain_note,
        proof_image_bytes=proof_bytes,
        db=db,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await ws_manager.broadcast_to_admins(
        {"type": "admin_financial_update", "captain_id": str(captain.id), "dispatch_id": item.id}
    )
    return item
