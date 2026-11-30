"""Financial-grade service for Admin UPI/QR commission config and Captain weekly dispatch verification."""

import base64
from datetime import datetime, timedelta, timezone
import io
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import verify_city_access
from app.models.audit import AdminActionType
from app.models.captain import Captain
from app.models.city import City
from app.models.financial import (
    CashCollection,
    DispatchSubmissionStatus,
    LedgerEntityType,
    LedgerTransactionType,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Settlement,
    SettlementStatus,
    WeeklyCommissionDispatch,
)
from app.models.site_settings import PlatformSettings
from app.models.user import User, UserProfile
from app.schemas.weekly_dispatch import (
    AdminWeeklyDispatchListResponse,
    CaptainWeeklyDispatchOverviewResponse,
    DispatchQRConfigResponse,
    WeeklyDispatchItemResponse,
    normalize_upi_id,
    normalize_utr_reference,
)
from app.services.audit_service import record_admin_action, record_audit_log
from app.services.notification_service import create_and_push_notification
from app.services.ride_engine_service import _append_ledger_entry
from app.services.site_settings_service import get_or_create_platform_settings

IST = timezone(timedelta(hours=5, minutes=30))
MAX_IMAGE_BYTES = 1_572_864  # 1.5 MB strict limit
MAX_IMAGE_DIMENSION = 1024
ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}


def get_current_ist_week_window(now_utc: Optional[datetime] = None) -> tuple[str, str, datetime, datetime]:
    """Return (week_key, week_label, period_start_utc, period_end_utc) for the current Mon-Sun IST week."""
    ref_utc = now_utc or datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)
    now_ist = ref_utc.astimezone(IST)
    monday_ist = (now_ist - timedelta(days=now_ist.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    sunday_ist = monday_ist + timedelta(days=6, hours=23, minutes=59, seconds=59, microseconds=999999)
    iso_year, iso_week, _ = monday_ist.isocalendar()
    week_key = f"{iso_year}-W{iso_week:02d}"
    week_label = f"{monday_ist.strftime('%d %b')} - {sunday_ist.strftime('%d %b %Y')}"
    return week_key, week_label, monday_ist.astimezone(timezone.utc), sunday_ist.astimezone(timezone.utc)


def sanitize_and_encode_image(content: bytes, *, max_bytes: int = MAX_IMAGE_BYTES) -> str:
    """
    Validate and re-encode an uploaded image using Pillow to strip EXIF/metadata
    and guarantee only clean PNG/JPEG/WEBP data URIs are persisted (blocks SVG/XSS).
    """
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Image exceeds the 1.5 MB size limit.",
        )

    try:
        probe = Image.open(io.BytesIO(content))
        probe.verify()
        img = Image.open(io.BytesIO(content))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported image format. Upload PNG, JPG, or WEBP only.",
            )
        img = ImageOps.exif_transpose(img)
        if max(img.size) > MAX_IMAGE_DIMENSION:
            img.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        if fmt == "PNG":
            if img.mode not in ("RGB", "RGBA", "L"):
                img = img.convert("RGBA")
            img.save(buf, format="PNG", optimize=True)
            mime = "image/png"
        elif fmt == "WEBP":
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            img.save(buf, format="WEBP", quality=88)
            mime = "image/webp"
        else:
            if img.mode != "RGB":
                img = img.convert("RGB")
            img.save(buf, format="JPEG", quality=88, optimize=True)
            mime = "image/jpeg"
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image file. Upload a valid PNG, JPG, or WEBP image.",
        ) from exc

    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _with_for_update_if_supported(stmt: Any, db: AsyncSession) -> Any:
    """Attach PostgreSQL row locking without breaking in-memory SQLite tests."""
    try:
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            return stmt.with_for_update()
    except Exception:
        pass
    return stmt


def _enum_str(val: Any) -> str:
    return val.value if hasattr(val, "value") else str(val)


def build_qr_config_response(row: PlatformSettings) -> DispatchQRConfigResponse:
    return DispatchQRConfigResponse(
        qr_configured=bool(row.commission_qr_image_data or row.commission_upi_id),
        qr_image_data=row.commission_qr_image_data,
        upi_id=row.commission_upi_id,
        payee_name=row.commission_payee_name,
        payment_note=row.commission_payment_note
        or "Scan the admin QR or pay via UPI, tick 'I have paid', and enter your UTR number.",
        updated_at=row.updated_at,
    )


def _serialize_dispatch(
    row: WeeklyCommissionDispatch,
    *,
    captain_name: Optional[str] = None,
    captain_mobile: Optional[str] = None,
    city_name: Optional[str] = None,
    include_proof_image: bool = True,
) -> WeeklyDispatchItemResponse:
    return WeeklyDispatchItemResponse(
        id=str(row.id),
        captain_id=str(row.captain_id),
        captain_name=captain_name,
        captain_mobile=captain_mobile,
        city_name=city_name,
        settlement_id=str(row.settlement_id) if row.settlement_id else None,
        week_key=row.week_key,
        week_label=row.week_label,
        period_start=row.period_start,
        period_end=row.period_end,
        amount_paise=int(row.amount_paise),
        paid_confirmed=bool(row.paid_confirmed),
        utr_reference=row.utr_reference,
        payment_method=row.payment_method,
        has_proof_image=bool(row.proof_image_data),
        proof_image_data=row.proof_image_data if include_proof_image else None,
        captain_note=row.captain_note,
        status=_enum_str(row.status),
        submitted_at=row.submitted_at,
        reviewed_at=row.reviewed_at,
        admin_note=row.admin_note,
        rejection_reason=row.rejection_reason,
    )


async def update_dispatch_qr_config(
    db: AsyncSession,
    *,
    admin_user: User,
    upi_id: Optional[str] = None,
    payee_name: Optional[str] = None,
    payment_note: Optional[str] = None,
    qr_image_bytes: Optional[bytes] = None,
    clear_qr_image: bool = False,
    ip_address: Optional[str] = None,
) -> DispatchQRConfigResponse:
    row = await get_or_create_platform_settings(db)

    if clear_qr_image:
        row.commission_qr_image_data = None
    elif qr_image_bytes is not None:
        row.commission_qr_image_data = sanitize_and_encode_image(qr_image_bytes)

    if upi_id is not None:
        try:
            row.commission_upi_id = normalize_upi_id(upi_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

    if payee_name is not None:
        cleaned_payee = payee_name.strip()
        row.commission_payee_name = cleaned_payee[:160] if cleaned_payee else None

    if payment_note is not None:
        cleaned_note = payment_note.strip()
        row.commission_payment_note = cleaned_note[:500] if cleaned_note else None

    row.updated_by = admin_user.id

    await record_admin_action(
        db=db,
        admin_user_id=admin_user.id,
        action_type=AdminActionType.settlement_manage,
        description="Updated commission payment QR / UPI dispatch settings",
        affected_entity_type="platform_settings",
        affected_entity_id=row.id,
        metadata={
            "has_qr_image": bool(row.commission_qr_image_data),
            "has_upi_id": bool(row.commission_upi_id),
        },
        ip_address=ip_address,
    )
    await db.flush()
    await db.refresh(row)
    return build_qr_config_response(row)


async def get_captain_weekly_dispatch_overview(
    captain: Captain,
    db: AsyncSession,
) -> CaptainWeeklyDispatchOverviewResponse:
    week_key, week_label, period_start, period_end = get_current_ist_week_window()
    settings_row = await get_or_create_platform_settings(db)

    this_week_comm = (
        await db.execute(
            select(func.coalesce(func.sum(CashCollection.commission_paise), 0)).where(
                CashCollection.captain_id == captain.id,
                CashCollection.collected_at >= period_start,
                CashCollection.collected_at <= period_end,
            )
        )
    ).scalar() or 0

    this_week_approved_stats = (
        await db.execute(
            select(
                func.count(WeeklyCommissionDispatch.id),
                func.coalesce(func.sum(WeeklyCommissionDispatch.amount_paise), 0),
            ).where(
                WeeklyCommissionDispatch.captain_id == captain.id,
                WeeklyCommissionDispatch.week_key == week_key,
                WeeklyCommissionDispatch.status == DispatchSubmissionStatus.approved,
            )
        )
    ).one()
    approved_count = int(this_week_approved_stats[0] or 0)
    approved_sum = int(this_week_approved_stats[1] or 0)

    rows = (
        await db.execute(
            select(WeeklyCommissionDispatch)
            .where(WeeklyCommissionDispatch.captain_id == captain.id)
            .order_by(WeeklyCommissionDispatch.submitted_at.desc())
            .limit(12)
        )
    ).scalars().all()

    serialized = [_serialize_dispatch(r, include_proof_image=False) for r in rows]
    pending = next((item for item in serialized if item.status == "submitted"), None)
    latest = serialized[0] if serialized else None

    dispatch_done = bool(approved_count > 0 and captain.outstanding_dues_paise == 0)

    return CaptainWeeklyDispatchOverviewResponse(
        week_key=week_key,
        week_label=week_label,
        period_start=period_start,
        period_end=period_end,
        outstanding_dues_paise=int(captain.outstanding_dues_paise),
        this_week_commission_paise=int(this_week_comm),
        this_week_approved_paise=approved_sum,
        dispatch_done_this_week=dispatch_done,
        qr_config=build_qr_config_response(settings_row),
        pending_submission=pending,
        latest_submission=latest,
        recent_dispatches=serialized,
    )


async def submit_captain_weekly_dispatch(
    captain_id: UUID,
    *,
    actor_user_id: UUID,
    paid_confirmed: bool,
    utr_reference: str,
    expected_amount_paise: Optional[int] = None,
    captain_note: Optional[str] = None,
    proof_image_bytes: Optional[bytes] = None,
    db: AsyncSession,
    ip_address: Optional[str] = None,
) -> WeeklyDispatchItemResponse:
    if not paid_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please tick the confirmation box confirming you have completed the payment.",
        )

    try:
        normalized_utr = normalize_utr_reference(utr_reference)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    settings_row = await get_or_create_platform_settings(db)
    if not settings_row.commission_qr_image_data and not settings_row.commission_upi_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin payment QR / UPI details are not configured yet.",
        )

    proof_data_uri: Optional[str] = None
    if proof_image_bytes:
        proof_data_uri = sanitize_and_encode_image(proof_image_bytes)

    cap_stmt = _with_for_update_if_supported(
        select(Captain).where(Captain.id == captain_id),
        db,
    )
    captain = (await db.execute(cap_stmt)).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")

    if captain.outstanding_dues_paise <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You have ₹0 outstanding commission dues right now.",
        )

    if expected_amount_paise is not None and expected_amount_paise != int(captain.outstanding_dues_paise):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Your commission balance updated to ₹{captain.outstanding_dues_paise / 100:.2f}. "
                "Please refresh and confirm the updated amount."
            ),
        )

    week_key, week_label, period_start, period_end = get_current_ist_week_window()

    existing_pending = (
        await db.execute(
            select(WeeklyCommissionDispatch.id).where(
                WeeklyCommissionDispatch.captain_id == captain.id,
                WeeklyCommissionDispatch.status == DispatchSubmissionStatus.submitted,
            )
        )
    ).scalar_one_or_none()
    if existing_pending is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a payment submission awaiting admin approval.",
        )

    dup_utr = (
        await db.execute(
            select(WeeklyCommissionDispatch.id).where(
                WeeklyCommissionDispatch.utr_reference == normalized_utr,
                WeeklyCommissionDispatch.status.in_(
                    [DispatchSubmissionStatus.submitted, DispatchSubmissionStatus.approved]
                ),
            )
        )
    ).scalar_one_or_none()
    if dup_utr is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This UTR / transaction reference has already been used.",
        )

    submission = WeeklyCommissionDispatch(
        captain_id=captain.id,
        week_key=week_key,
        week_label=week_label,
        period_start=period_start,
        period_end=period_end,
        amount_paise=int(captain.outstanding_dues_paise),
        paid_confirmed=True,
        utr_reference=normalized_utr,
        payment_method="upi_qr",
        proof_image_data=proof_data_uri,
        captain_note=(captain_note.strip()[:500] if captain_note and captain_note.strip() else None),
        status=DispatchSubmissionStatus.submitted,
    )
    db.add(submission)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate payment submission or UTR reference detected.",
        ) from exc

    await record_audit_log(
        db=db,
        user_id=actor_user_id,
        action="weekly_dispatch.submit",
        resource_type="weekly_commission_dispatch",
        resource_id=str(submission.id),
        new_value={
            "captain_id": str(captain.id),
            "week_key": week_key,
            "amount_paise": submission.amount_paise,
            "utr_reference": normalized_utr,
        },
        ip_address=ip_address,
    )
    await db.flush()
    await db.refresh(submission)
    return _serialize_dispatch(submission, include_proof_image=False)


async def list_admin_weekly_dispatches(
    db: AsyncSession,
    *,
    accessible_city_ids: Optional[set[UUID]],
    status_filter: Optional[DispatchSubmissionStatus] = None,
    page: int = 1,
    size: int = 20,
) -> AdminWeeklyDispatchListResponse:
    if accessible_city_ids is not None and not accessible_city_ids:
        return AdminWeeklyDispatchListResponse(items=[], total=0, page=page, size=size, pages=1)

    filters = []
    if status_filter is not None:
        filters.append(WeeklyCommissionDispatch.status == status_filter)
    if accessible_city_ids is not None:
        filters.append(Captain.city_id.in_(accessible_city_ids))

    total_stmt = (
        select(func.count(WeeklyCommissionDispatch.id))
        .join(Captain, Captain.id == WeeklyCommissionDispatch.captain_id)
        .where(*filters)
    )
    total = int((await db.execute(total_stmt)).scalar() or 0)

    rows_stmt = (
        select(WeeklyCommissionDispatch, UserProfile.full_name, User.mobile_number, City.name)
        .join(Captain, Captain.id == WeeklyCommissionDispatch.captain_id)
        .join(User, User.id == Captain.user_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .outerjoin(City, City.id == Captain.city_id)
        .where(*filters)
        .order_by(WeeklyCommissionDispatch.submitted_at.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    rows = (await db.execute(rows_stmt)).all()

    items = [
        _serialize_dispatch(
            d,
            captain_name=full_name or "Reisen Captain",
            captain_mobile=mobile,
            city_name=city_name,
            include_proof_image=True,
        )
        for d, full_name, mobile, city_name in rows
    ]
    pages = max(1, (total + size - 1) // size) if total > 0 else 1
    return AdminWeeklyDispatchListResponse(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=pages,
    )


async def approve_weekly_dispatch(
    dispatch_id: UUID,
    *,
    admin_user: User,
    admin_note: Optional[str],
    db: AsyncSession,
    ip_address: Optional[str] = None,
) -> tuple[WeeklyDispatchItemResponse, UUID, int]:
    """
    Atomically approve a submitted weekly QR commission dispatch:
    locks dispatch & captain rows, creates paid Settlement + Payment + FinancialLedger entry,
    decrements outstanding_dues_paise, writes Audit & AdminActivityLog, and returns (item, captain_user_id, dues_after).
    """
    disp_stmt = _with_for_update_if_supported(
        select(WeeklyCommissionDispatch).where(WeeklyCommissionDispatch.id == dispatch_id),
        db,
    )
    dispatch = (await db.execute(disp_stmt)).scalar_one_or_none()
    if not dispatch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispatch submission not found")

    cur_status = _enum_str(dispatch.status)
    if cur_status == DispatchSubmissionStatus.approved.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This weekly dispatch is already approved.")
    if cur_status == DispatchSubmissionStatus.rejected.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rejected dispatch cannot be approved.")

    cap_stmt = _with_for_update_if_supported(
        select(Captain).where(Captain.id == dispatch.captain_id),
        db,
    )
    captain = (await db.execute(cap_stmt)).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(admin_user.id, captain.city_id, "settlement.manage", db)

    now_utc = datetime.now(timezone.utc)
    note_clean = admin_note.strip()[:400] if admin_note and admin_note.strip() else None

    # Create immutable Settlement + Payment + Ledger entry matching existing financial model
    cc_stats = (
        await db.execute(
            select(
                func.count(CashCollection.id),
                func.coalesce(func.sum(CashCollection.total_fare_paise), 0),
                func.coalesce(func.sum(CashCollection.commission_paise), 0),
            ).where(
                CashCollection.captain_id == captain.id,
                CashCollection.collected_at >= dispatch.period_start,
                CashCollection.collected_at <= dispatch.period_end,
            )
        )
    ).one()

    settlement = Settlement(
        captain_id=captain.id,
        period_start=dispatch.period_start,
        period_end=dispatch.period_end,
        total_rides=int(cc_stats[0] or 0),
        total_fare_paise=int(cc_stats[1] or 0),
        total_commission_paise=int(cc_stats[2] or dispatch.amount_paise),
        total_adjustments_paise=0,
        net_payable_paise=int(dispatch.amount_paise),
        status=SettlementStatus.paid,
        settled_by=admin_user.id,
        settled_at=now_utc,
        notes=f"Weekly QR dispatch {dispatch.week_key} (UTR: {dispatch.utr_reference})",
    )
    db.add(settlement)
    await db.flush()

    payment = Payment(
        settlement_id=settlement.id,
        amount_paise=int(dispatch.amount_paise),
        payment_method=PaymentMethod.bank_transfer,
        reference_number=dispatch.utr_reference,
        status=PaymentStatus.completed,
        created_by=admin_user.id,
    )
    db.add(payment)

    ledger_entry = await _append_ledger_entry(
        db,
        entity_type=LedgerEntityType.captain,
        entity_id=captain.id,
        transaction_type=LedgerTransactionType.settlement,
        ride_id=None,
        amount_paise=int(dispatch.amount_paise),
        description=f"Weekly QR dispatch {dispatch.week_key} verified (UTR: {dispatch.utr_reference})",
    )
    ledger_entry.reference_id = dispatch.utr_reference
    ledger_entry.created_by = admin_user.id

    dues_before = int(captain.outstanding_dues_paise)
    captain.outstanding_dues_paise = max(0, dues_before - int(dispatch.amount_paise))

    dispatch.status = DispatchSubmissionStatus.approved
    dispatch.settlement_id = settlement.id
    dispatch.reviewed_by = admin_user.id
    dispatch.reviewed_at = now_utc
    dispatch.admin_note = note_clean

    await record_admin_action(
        db=db,
        admin_user_id=admin_user.id,
        action_type=AdminActionType.settlement_manage,
        description=f"Approved weekly QR dispatch {dispatch.id} ({dispatch.amount_paise}p, UTR {dispatch.utr_reference})",
        affected_entity_type="weekly_commission_dispatch",
        affected_entity_id=dispatch.id,
        city_id=captain.city_id,
        metadata={
            "settlement_id": str(settlement.id),
            "utr_reference": dispatch.utr_reference,
            "amount_paise": int(dispatch.amount_paise),
            "dues_before_paise": dues_before,
            "dues_after_paise": int(captain.outstanding_dues_paise),
        },
        ip_address=ip_address,
    )
    await record_audit_log(
        db=db,
        user_id=admin_user.id,
        action="weekly_dispatch.approve",
        resource_type="weekly_commission_dispatch",
        resource_id=str(dispatch.id),
        old_value={"status": "submitted", "captain_dues_paise": dues_before},
        new_value={
            "status": "approved",
            "captain_dues_paise": int(captain.outstanding_dues_paise),
            "settlement_id": str(settlement.id),
        },
        ip_address=ip_address,
    )

    await create_and_push_notification(
        db,
        user_id=captain.user_id,
        subject="This Week Dispatch Done",
        body=(
            f"Your weekly commission payment of ₹{dispatch.amount_paise / 100:.2f} "
            f"(UTR {dispatch.utr_reference}) has been approved for {dispatch.week_label}."
        ),
        metadata={"dispatch_id": str(dispatch.id), "week_key": dispatch.week_key},
        commit=False,
        push_ws=False,
    )

    await db.flush()
    await db.refresh(dispatch)
    return _serialize_dispatch(dispatch), captain.user_id, int(captain.outstanding_dues_paise)


async def reject_weekly_dispatch(
    dispatch_id: UUID,
    *,
    admin_user: User,
    rejection_reason: str,
    db: AsyncSession,
    ip_address: Optional[str] = None,
) -> tuple[WeeklyDispatchItemResponse, UUID]:
    disp_stmt = _with_for_update_if_supported(
        select(WeeklyCommissionDispatch).where(WeeklyCommissionDispatch.id == dispatch_id),
        db,
    )
    dispatch = (await db.execute(disp_stmt)).scalar_one_or_none()
    if not dispatch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispatch submission not found")

    if _enum_str(dispatch.status) != DispatchSubmissionStatus.submitted.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending submissions awaiting verification can be rejected.",
        )

    captain = (
        await db.execute(select(Captain).where(Captain.id == dispatch.captain_id))
    ).scalar_one_or_none()
    if not captain:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Captain not found")
    if captain.city_id is not None:
        await verify_city_access(admin_user.id, captain.city_id, "settlement.manage", db)

    now_utc = datetime.now(timezone.utc)
    dispatch.status = DispatchSubmissionStatus.rejected
    dispatch.rejection_reason = rejection_reason.strip()[:400]
    dispatch.reviewed_by = admin_user.id
    dispatch.reviewed_at = now_utc

    await record_admin_action(
        db=db,
        admin_user_id=admin_user.id,
        action_type=AdminActionType.settlement_manage,
        description=f"Rejected weekly QR dispatch {dispatch.id} (UTR {dispatch.utr_reference}): {dispatch.rejection_reason}",
        affected_entity_type="weekly_commission_dispatch",
        affected_entity_id=dispatch.id,
        city_id=captain.city_id,
        metadata={"utr_reference": dispatch.utr_reference, "reason": dispatch.rejection_reason},
        ip_address=ip_address,
    )
    await record_audit_log(
        db=db,
        user_id=admin_user.id,
        action="weekly_dispatch.reject",
        resource_type="weekly_commission_dispatch",
        resource_id=str(dispatch.id),
        old_value={"status": "submitted"},
        new_value={"status": "rejected", "reason": dispatch.rejection_reason},
        ip_address=ip_address,
    )

    await create_and_push_notification(
        db,
        user_id=captain.user_id,
        subject="Weekly Dispatch Verification Rejected",
        body=f"Your commission submission (UTR {dispatch.utr_reference}) could not be verified: {dispatch.rejection_reason}",
        metadata={"dispatch_id": str(dispatch.id), "week_key": dispatch.week_key},
        commit=False,
        push_ws=False,
    )

    await db.flush()
    await db.refresh(dispatch)
    return _serialize_dispatch(dispatch), captain.user_id
