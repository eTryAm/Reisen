"""
Provider registration, verification, secure token provisioning, activation, and tenant profile service.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from typing import Any, Optional
from uuid import UUID
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.city import City
from app.models.notification import NotificationChannel
from app.models.rental import (
    ProviderAccountStatus,
    ProviderApplicationStatus,
    RentalProvider,
    RentalProviderActivationToken,
    RentalProviderApplication,
    RentalProviderDocument,
    RentalProviderServiceCity,
    RentalProviderStatusHistory,
)
from app.models.user import User, UserProfile, UserType
from app.schemas.rental import (
    ProviderApplicationCreate,
    ProviderApplicationResubmit,
    ProviderProfileUpdateRequest,
)
from app.services.email_service import send_email_notification
from app.services.notification_service import create_and_push_notification
from app.services.rental_settings_service import ensure_rental_marketplace_settings

settings = get_settings()


def _sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _slugify_business(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not base:
        base = "provider"
    return f"{base[:75]}-{secrets.token_hex(3)}"


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        masked_local = local[:1] + "*"
    else:
        masked_local = local[:2] + "*" * min(5, len(local) - 2)
    return f"{masked_local}@{domain}"


def _mask_mobile(mobile: str) -> str:
    if len(mobile) < 4:
        return "****"
    return f"{mobile[:2]}******{mobile[-2:]}"


async def get_provider_for_user(
    db: AsyncSession,
    user: User,
    *,
    require_approved: bool = True,
) -> RentalProvider:
    provider = (
        await db.execute(
            select(RentalProvider).where(
                RentalProvider.user_id == user.id,
                RentalProvider.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Car rental provider profile not found for this account",
        )
    if require_approved and provider.status != ProviderAccountStatus.approved.value:
        if provider.status == ProviderAccountStatus.pending_activation.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Provider account must complete activation before operating.",
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=provider.suspension_reason or "Provider account is suspended.",
        )
    return provider


async def apply_as_provider(
    db: AsyncSession,
    payload: ProviderApplicationCreate,
) -> tuple[RentalProviderApplication, str]:
    city = (
        await db.execute(
            select(City).where(City.id == payload.primary_city_id, City.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if city is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected primary city not found")

    existing_user = (
        await db.execute(
            select(User).where(
                User.deleted_at.is_(None),
                or_(
                    func.lower(User.email) == payload.email,
                    User.mobile_number == payload.mobile_number,
                ),
            )
        )
    ).scalar_one_or_none()
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This email or mobile number is already registered on Reisen. "
                "Please provide dedicated business contact details for your provider application."
            ),
        )

    active_app = (
        await db.execute(
            select(RentalProviderApplication).where(
                RentalProviderApplication.status.in_(
                    [
                        ProviderApplicationStatus.pending.value,
                        ProviderApplicationStatus.under_review.value,
                        ProviderApplicationStatus.additional_info_required.value,
                        ProviderApplicationStatus.approved.value,
                    ]
                ),
                or_(
                    func.lower(RentalProviderApplication.email) == payload.email,
                    RentalProviderApplication.mobile_number == payload.mobile_number,
                ),
            )
        )
    ).scalar_one_or_none()
    if active_app is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An active provider application ({active_app.application_code}) already exists for this email or mobile number.",
        )

    raw_upload_token = secrets.token_urlsafe(24)
    app_code = f"RNT-PRV-{uuid.uuid4().hex[:8].upper()}"

    operating_city_strs: list[str] = []
    seen_city_ids = {str(payload.primary_city_id)}
    operating_city_strs.append(str(payload.primary_city_id))
    for cid in payload.operating_city_ids:
        s = str(cid)
        if s not in seen_city_ids:
            seen_city_ids.add(s)
            operating_city_strs.append(s)

    application = RentalProviderApplication(
        application_code=app_code,
        primary_city_id=payload.primary_city_id,
        business_name=payload.business_name.strip(),
        business_type=payload.business_type,
        owner_name=payload.owner_name.strip(),
        mobile_number=payload.mobile_number,
        email=payload.email,
        business_address=payload.business_address.strip(),
        service_areas=[s.strip() for s in payload.service_areas if s.strip()],
        operating_city_ids=operating_city_strs,
        years_in_operation=payload.years_in_operation,
        fleet_size_estimate=payload.fleet_size_estimate,
        gst_number=payload.gst_number.strip().upper() if payload.gst_number else None,
        pan_number=payload.pan_number.strip().upper() if payload.pan_number else None,
        operational_notes=payload.operational_notes.strip() if payload.operational_notes else None,
        upload_token_hash=_sha256_hex(raw_upload_token),
        status=ProviderApplicationStatus.pending.value,
    )
    db.add(application)
    await db.flush()

    db.add(
        RentalProviderStatusHistory(
            application_id=application.id,
            previous_status=None,
            new_status=ProviderApplicationStatus.pending.value,
            reason="Initial partner application submitted",
        )
    )
    await db.flush()
    return application, raw_upload_token


def verify_application_upload_token(
    application: RentalProviderApplication,
    provided_token: str,
) -> None:
    if not application.upload_token_hash or not provided_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid upload token")
    expected = application.upload_token_hash
    actual = _sha256_hex(provided_token.strip())
    if not hmac.compare_digest(expected, actual):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid upload token")
    if application.status not in (
        ProviderApplicationStatus.pending.value,
        ProviderApplicationStatus.under_review.value,
        ProviderApplicationStatus.additional_info_required.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Documents can no longer be modified for this application status.",
        )


async def resubmit_application_details(
    db: AsyncSession,
    payload: ProviderApplicationResubmit,
) -> RentalProviderApplication:
    application = (
        await db.execute(
            select(RentalProviderApplication).where(
                RentalProviderApplication.application_code == payload.application_code.strip().upper()
            )
        )
    ).scalar_one_or_none()
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    verify_application_upload_token(application, payload.upload_token)

    prev = application.status
    if payload.operational_notes is not None:
        application.operational_notes = payload.operational_notes.strip() or None
    if payload.business_address is not None:
        application.business_address = payload.business_address.strip()
    if payload.service_areas is not None:
        application.service_areas = [s.strip() for s in payload.service_areas if s.strip()]
    if payload.gst_number is not None:
        application.gst_number = payload.gst_number.strip().upper() or None
    if payload.pan_number is not None:
        application.pan_number = payload.pan_number.strip().upper() or None

    if prev == ProviderApplicationStatus.additional_info_required.value:
        application.status = ProviderApplicationStatus.pending.value
        application.info_request_message = None
        db.add(
            RentalProviderStatusHistory(
                application_id=application.id,
                previous_status=prev,
                new_status=ProviderApplicationStatus.pending.value,
                reason="Applicant submitted updated information / documents",
            )
        )
    await db.flush()
    return application


async def issue_provider_activation_invite(
    db: AsyncSession,
    *,
    application: RentalProviderApplication,
    provider: RentalProvider,
    user: User,
    admin_user: User,
) -> dict[str, Any]:
    now_utc = datetime.now(timezone.utc)
    mkt_settings = await ensure_rental_marketplace_settings(db)
    ttl_hours = max(1, int(mkt_settings.activation_link_ttl_hours or 72))

    # Expire prior unused tokens for this provider cleanly
    prior_tokens = (
        await db.execute(
            select(RentalProviderActivationToken).where(
                RentalProviderActivationToken.provider_id == provider.id,
                RentalProviderActivationToken.used_at.is_(None),
            )
        )
    ).scalars().all()
    for t in prior_tokens:
        t.used_at = now_utc

    raw_token = secrets.token_urlsafe(32)
    expires_at = now_utc + timedelta(hours=ttl_hours)

    token_row = RentalProviderActivationToken(
        application_id=application.id,
        provider_id=provider.id,
        user_id=user.id,
        token_hash=_sha256_hex(raw_token),
        expires_at=expires_at,
        created_by=admin_user.id,
    )
    db.add(token_row)
    await db.flush()

    frontend_base = (settings.FRONTEND_PUBLIC_URL or "https://reisen.youthempowerment.in").rstrip("/")
    activation_url = f"{frontend_base}/provider/activate?token={raw_token}"

    email_body = (
        f"Hello {provider.owner_name},\n\n"
        f"Your Car Rental Service Provider application ({application.application_code}) for "
        f"{provider.business_name} has been approved on Reisen.\n\n"
        f"Complete your single-use account activation and set your password within {ttl_hours} hours:\n"
        f"{activation_url}\n\n"
        f"Important: Never share this link. You will verify your registered email/mobile and create your own password."
    )
    email_result = await send_email_notification(
        provider.contact_email,
        "Activate your Reisen Rent a Car Partner Account",
        email_body,
    )

    await create_and_push_notification(
        db,
        user_id=user.id,
        subject="Your Reisen Partner Account is Approved",
        body=f"Application {application.application_code} approved. Activate your account to manage listings.",
        channel=NotificationChannel.in_app,
        metadata={"provider_id": str(provider.id), "application_id": str(application.id)},
        commit=False,
        push_ws=False,
    )

    return {
        "expires_at": expires_at.isoformat(),
        "ttl_hours": ttl_hours,
        "email_delivered": email_result.delivered,
        "email_detail": email_result.detail,
        # Returned once in the authenticated Admin response (never logged or emailed with permanent password)
        "activation_link": activation_url,
        "activation_token": raw_token if not settings.is_production else None,
    }


async def admin_review_application(
    db: AsyncSession,
    *,
    application_id: UUID,
    action: str,
    admin_user: User,
    notes: Optional[str] = None,
    reason: Optional[str] = None,
) -> tuple[RentalProviderApplication, Optional[RentalProvider], Optional[dict[str, Any]]]:
    app_row = (
        await db.execute(
            select(RentalProviderApplication).where(RentalProviderApplication.id == application_id)
        )
    ).scalar_one_or_none()
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider application not found")

    prev_status = app_row.status
    now_utc = datetime.now(timezone.utc)
    provider: Optional[RentalProvider] = (
        await db.execute(
            select(RentalProvider).where(RentalProvider.application_id == app_row.id)
        )
    ).scalar_one_or_none()
    invite_info: Optional[dict[str, Any]] = None

    if action == "under_review":
        if prev_status not in (
            ProviderApplicationStatus.pending.value,
            ProviderApplicationStatus.additional_info_required.value,
            ProviderApplicationStatus.under_review.value,
        ):
            raise HTTPException(status_code=400, detail=f"Cannot mark under review from '{prev_status}'")
        app_row.status = ProviderApplicationStatus.under_review.value
        if notes:
            app_row.review_notes = notes
        app_row.reviewed_by = admin_user.id
        app_row.reviewed_at = now_utc

    elif action == "request_info":
        msg = (reason or notes or "").strip()
        if not msg:
            raise HTTPException(status_code=400, detail="Provide the requested information details")
        if prev_status in (ProviderApplicationStatus.approved.value, ProviderApplicationStatus.rejected.value):
            raise HTTPException(status_code=400, detail=f"Cannot request additional info from '{prev_status}'")
        app_row.status = ProviderApplicationStatus.additional_info_required.value
        app_row.info_request_message = msg
        app_row.review_notes = notes
        app_row.reviewed_by = admin_user.id
        app_row.reviewed_at = now_utc
        await send_email_notification(
            app_row.email,
            f"Action Required: Reisen Partner Application {app_row.application_code}",
            f"Hello {app_row.owner_name},\n\nReisen Admin requested additional details for {app_row.business_name}:\n{msg}\n",
        )

    elif action == "reject":
        rej = (reason or notes or "").strip()
        if not rej:
            raise HTTPException(status_code=400, detail="Rejection reason is required")
        if prev_status == ProviderApplicationStatus.approved.value:
            raise HTTPException(status_code=400, detail="Approved applications should be suspended rather than rejected")
        app_row.status = ProviderApplicationStatus.rejected.value
        app_row.rejection_reason = rej
        app_row.review_notes = notes
        app_row.reviewed_by = admin_user.id
        app_row.reviewed_at = now_utc
        await send_email_notification(
            app_row.email,
            f"Update on Reisen Partner Application {app_row.application_code}",
            f"Hello {app_row.owner_name},\n\nYour application could not be approved at this time.\nReason: {rej}\n",
        )

    elif action == "suspend":
        susp = (reason or notes or "Suspended by platform admin").strip()
        app_row.status = ProviderApplicationStatus.suspended.value
        app_row.review_notes = notes
        app_row.reviewed_by = admin_user.id
        app_row.reviewed_at = now_utc
        if provider is not None:
            provider.status = ProviderAccountStatus.suspended.value
            provider.suspension_reason = susp
            prov_user = (await db.execute(select(User).where(User.id == provider.user_id))).scalar_one_or_none()
            if prov_user is not None:
                prov_user.is_active = False

    elif action == "approve":
        if prev_status == ProviderApplicationStatus.rejected.value:
            raise HTTPException(status_code=400, detail="Rejected application cannot be approved directly")
        app_row.status = ProviderApplicationStatus.approved.value
        app_row.rejection_reason = None
        app_row.info_request_message = None
        app_row.review_notes = notes
        app_row.reviewed_by = admin_user.id
        app_row.reviewed_at = now_utc

        if provider is None:
            conflict = (
                await db.execute(
                    select(User).where(
                        User.deleted_at.is_(None),
                        or_(
                            func.lower(User.email) == app_row.email,
                            User.mobile_number == app_row.mobile_number,
                        ),
                    )
                )
            ).scalar_one_or_none()
            if conflict is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Another user already owns this email or mobile number.",
                )

            prov_user = User(
                mobile_number=app_row.mobile_number,
                email=app_row.email,
                hashed_password=None,
                auth_provider="provider_invite",
                user_type=UserType.car_provider,
                is_active=True,
                is_verified=False,
            )
            db.add(prov_user)
            await db.flush()

            db.add(UserProfile(user_id=prov_user.id, full_name=app_row.owner_name))

            provider = RentalProvider(
                user_id=prov_user.id,
                application_id=app_row.id,
                primary_city_id=app_row.primary_city_id,
                business_name=app_row.business_name,
                slug=_slugify_business(app_row.business_name),
                business_type=app_row.business_type,
                owner_name=app_row.owner_name,
                contact_phone=app_row.mobile_number,
                contact_email=app_row.email,
                business_address=app_row.business_address,
                service_areas=app_row.service_areas or [],
                gst_number=app_row.gst_number,
                pan_number=app_row.pan_number,
                status=ProviderAccountStatus.pending_activation.value,
                is_verified=True,
                requires_reverification=False,
                approved_by=admin_user.id,
                approved_at=now_utc,
            )
            db.add(provider)
            await db.flush()

            city_ids = [app_row.primary_city_id]
            for raw_cid in app_row.operating_city_ids or []:
                try:
                    parsed = UUID(str(raw_cid))
                    if parsed not in city_ids:
                        city_ids.append(parsed)
                except ValueError:
                    pass
            for cid in city_ids:
                db.add(
                    RentalProviderServiceCity(
                        provider_id=provider.id,
                        city_id=cid,
                        service_areas=app_row.service_areas if cid == app_row.primary_city_id else [],
                        is_active=True,
                    )
                )

            docs = (
                await db.execute(
                    select(RentalProviderDocument).where(
                        RentalProviderDocument.application_id == app_row.id
                    )
                )
            ).scalars().all()
            for doc in docs:
                doc.provider_id = provider.id
                if doc.status == "submitted":
                    doc.status = "approved"
                    doc.reviewed_by = admin_user.id
                    doc.reviewed_at = now_utc

            invite_info = await issue_provider_activation_invite(
                db,
                application=app_row,
                provider=provider,
                user=prov_user,
                admin_user=admin_user,
            )
        else:
            prov_user = (await db.execute(select(User).where(User.id == provider.user_id))).scalar_one()
            invite_info = await issue_provider_activation_invite(
                db,
                application=app_row,
                provider=provider,
                user=prov_user,
                admin_user=admin_user,
            )

    db.add(
        RentalProviderStatusHistory(
            application_id=app_row.id,
            provider_id=provider.id if provider else None,
            previous_status=prev_status,
            new_status=app_row.status,
            changed_by=admin_user.id,
            reason=reason or notes or f"Admin action: {action}",
        )
    )
    await db.flush()
    return app_row, provider, invite_info


async def verify_activation_token_row(
    db: AsyncSession,
    raw_token: str,
) -> tuple[RentalProviderActivationToken, RentalProvider, User]:
    token_hash = _sha256_hex((raw_token or "").strip())
    token_row = (
        await db.execute(
            select(RentalProviderActivationToken).where(
                RentalProviderActivationToken.token_hash == token_hash
            )
        )
    ).scalar_one_or_none()
    if token_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid activation link")
    if token_row.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This activation link has already been used.",
        )
    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This activation link has expired. Ask a Reisen admin to issue a fresh invite.",
        )

    provider = (
        await db.execute(
            select(RentalProvider).where(RentalProvider.id == token_row.provider_id)
        )
    ).scalar_one_or_none()
    user = (
        await db.execute(select(User).where(User.id == token_row.user_id))
    ).scalar_one_or_none()
    if provider is None or user is None or provider.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider account unavailable")
    if provider.status == ProviderAccountStatus.suspended.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Provider account is suspended")
    return token_row, provider, user


async def complete_provider_activation(
    db: AsyncSession,
    *,
    raw_token: str,
    password: str,
    confirm_email: str,
    confirm_mobile: str,
) -> tuple[RentalProvider, User]:
    token_row, provider, user = await verify_activation_token_row(db, raw_token)
    if confirm_email.strip().lower() != provider.contact_email.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address does not match your approved provider application.",
        )
    if confirm_mobile.strip() != provider.contact_phone.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mobile number does not match your approved provider application.",
        )

    now_utc = datetime.now(timezone.utc)
    prev_status = provider.status
    user.hashed_password = hash_password(password)
    user.is_active = True
    user.is_verified = True
    user.auth_provider = "password"
    provider.status = ProviderAccountStatus.approved.value
    provider.is_verified = True
    token_row.used_at = now_utc

    db.add(
        RentalProviderStatusHistory(
            application_id=token_row.application_id,
            provider_id=provider.id,
            previous_status=prev_status,
            new_status=ProviderAccountStatus.approved.value,
            changed_by=user.id,
            reason="Provider completed single-use activation and password setup",
        )
    )
    await db.flush()
    return provider, user


async def update_provider_business_profile(
    db: AsyncSession,
    *,
    provider: RentalProvider,
    payload: ProviderProfileUpdateRequest,
    user: User,
) -> RentalProvider:
    reverify_triggered = False

    if payload.business_name is not None and payload.business_name.strip() != provider.business_name:
        provider.business_name = payload.business_name.strip()
        reverify_triggered = True
    if payload.owner_name is not None and payload.owner_name.strip() != provider.owner_name:
        provider.owner_name = payload.owner_name.strip()
        reverify_triggered = True
    if payload.gst_number is not None:
        cleaned_gst = payload.gst_number.strip().upper() or None
        if cleaned_gst != provider.gst_number:
            provider.gst_number = cleaned_gst
            reverify_triggered = True
    if payload.pan_number is not None:
        cleaned_pan = payload.pan_number.strip().upper() or None
        if cleaned_pan != provider.pan_number:
            provider.pan_number = cleaned_pan
            reverify_triggered = True

    if payload.contact_phone is not None:
        provider.contact_phone = payload.contact_phone
    if payload.business_address is not None:
        provider.business_address = payload.business_address.strip()
    if payload.description is not None:
        provider.description = payload.description.strip() or None
    if payload.operating_hours is not None:
        provider.operating_hours = payload.operating_hours
    if payload.service_areas is not None:
        provider.service_areas = [s.strip() for s in payload.service_areas if s.strip()]
    if payload.pickup_drop_policy is not None:
        provider.pickup_drop_policy = payload.pickup_drop_policy.strip() or None
    if payload.cancellation_policy is not None:
        provider.cancellation_policy = payload.cancellation_policy.strip() or None

    if payload.service_city_ids is not None:
        existing_cities = (
            await db.execute(
                select(RentalProviderServiceCity).where(
                    RentalProviderServiceCity.provider_id == provider.id
                )
            )
        ).scalars().all()
        desired_ids = {provider.primary_city_id, *payload.service_city_ids}
        existing_map = {row.city_id: row for row in existing_cities}
        for cid, row in existing_map.items():
            row.is_active = cid in desired_ids
        for cid in desired_ids:
            if cid not in existing_map:
                city_exists = (
                    await db.execute(select(City.id).where(City.id == cid, City.deleted_at.is_(None)))
                ).scalar_one_or_none()
                if city_exists is not None:
                    db.add(RentalProviderServiceCity(provider_id=provider.id, city_id=cid, is_active=True))

    if reverify_triggered:
        provider.requires_reverification = True
        db.add(
            RentalProviderStatusHistory(
                application_id=provider.application_id,
                provider_id=provider.id,
                previous_status=provider.status,
                new_status=provider.status,
                changed_by=user.id,
                reason="Verified business identity fields modified — flagged for admin re-verification",
            )
        )

    await db.flush()
    return provider
