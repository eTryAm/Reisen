"""
Authentication endpoints:
- Provider discovery (/providers)
- Passenger & Captain password signup/login, Continue with Google, and optional mobile OTP
- Admin email + password login
- Onboarding profile completion (1-time mobile link & optional password setup)
- Sliding token refresh, logout, and /me
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import JWTError
import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rbac import get_accessible_city_ids, get_current_user, get_user_permissions
from app.core.redis import get_redis
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_otp,
    hash_otp,
    hash_password,
    verify_otp,
    verify_password,
)
from app.models.captain import Captain
from app.models.passenger import Passenger
from app.models.rental import ProviderAccountStatus, RentalProvider
from app.models.user import Role, User, UserProfile, UserRole, UserType
from app.schemas.auth import (
    AdminLogin,
    AuthProvidersResponse,
    CompleteOnboardingRequest,
    GoogleAuthRequest,
    OTPRequest,
    OTPResponse,
    OTPVerify,
    PasswordLoginRequest,
    PasswordRegisterRequest,
    RefreshTokenRequest,
    SetPasswordRequest,
    TokenResponse,
    clean_indian_mobile,
)
from app.services.google_auth_service import verify_google_access_token, verify_google_id_token
from app.services.otp_service import get_sms_provider

router = APIRouter()
settings = get_settings()


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return "unknown"


async def _safe_redis_get_int(redis: aioredis.Redis, key: str) -> int:
    try:
        raw = await redis.get(key)
        return int(raw or 0)
    except Exception:
        return 0


async def _safe_redis_incr_with_ttl(redis: aioredis.Redis, key: str, ttl_seconds: int) -> None:
    try:
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, ttl_seconds)
        await pipe.execute()
    except Exception:
        pass


async def _safe_redis_delete(redis: aioredis.Redis, *keys: str) -> None:
    try:
        if keys:
            await redis.delete(*keys)
    except Exception:
        pass


def _user_type_value(user: User) -> str:
    return user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)


def _assert_portal_and_active(user: User, expected_user_type: UserType) -> None:
    actual = _user_type_value(user)
    if actual != expected_user_type.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account is registered as a {actual}. Please sign in via the {actual} portal.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )


async def _ensure_profile_and_role_entities(
    user: User,
    role: UserType,
    db: AsyncSession,
    full_name: Optional[str] = None,
    profile_photo_url: Optional[str] = None,
) -> UserProfile:
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    if profile is None:
        profile = UserProfile(
            user_id=user.id,
            full_name=full_name,
            profile_photo_url=profile_photo_url,
        )
        db.add(profile)
    else:
        if full_name and not profile.full_name:
            profile.full_name = full_name
        if profile_photo_url and not profile.profile_photo_url:
            profile.profile_photo_url = profile_photo_url

    if role == UserType.passenger:
        p_res = await db.execute(select(Passenger).where(Passenger.user_id == user.id))
        if p_res.scalar_one_or_none() is None:
            db.add(Passenger(user_id=user.id))
    elif role == UserType.captain:
        c_res = await db.execute(select(Captain).where(Captain.user_id == user.id))
        if c_res.scalar_one_or_none() is None:
            db.add(Captain(user_id=user.id))

    return profile


async def _issue_token_response(
    user: User,
    db: AsyncSession,
    profile: Optional[UserProfile] = None,
) -> TokenResponse:
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()

    if profile is None:
        profile = (
            await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one_or_none()

    utype = _user_type_value(user)
    access_token = create_access_token(
        subject=str(user.id),
        extra_claims={"user_type": utype},
    )
    refresh_token = create_refresh_token(subject=str(user.id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user_type=utype,
        user_id=str(user.id),
        needs_mobile_number=not bool(user.mobile_number),
        has_password=bool(user.hashed_password),
        full_name=profile.full_name if profile else None,
        profile_photo_url=profile.profile_photo_url if profile else None,
    )


async def _build_me_payload(user: User, db: AsyncSession) -> dict:
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == user.id))
    ).scalar_one_or_none()
    role_rows = (
        await db.execute(
            select(Role.name, UserRole.city_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
        )
    ).all()
    perms = sorted(await get_user_permissions(user.id, db))
    accessible_cities = await get_accessible_city_ids(user.id, db)

    return {
        "id": str(user.id),
        "mobile_number": user.mobile_number,
        "email": user.email,
        "full_name": profile.full_name if profile else None,
        "profile_photo_url": profile.profile_photo_url if profile else None,
        "user_type": _user_type_value(user),
        "auth_provider": user.auth_provider,
        "has_password": bool(user.hashed_password),
        "has_google": bool(user.google_sub),
        "needs_mobile_number": not bool(user.mobile_number),
        "is_active": user.is_active,
        "is_verified": user.is_verified,
        "roles": [
            {"name": rname, "city_id": str(cid) if cid else None}
            for rname, cid in role_rows
        ],
        "permissions": perms,
        "accessible_city_ids": [str(cid) for cid in accessible_cities]
        if accessible_cities is not None
        else None,
    }


async def _issue_otp(
    mobile_number: str,
    scope: str,
    redis: aioredis.Redis,
    key_prefix: str = "otp",
) -> OTPResponse:
    """Rate-limit, generate, hash, store OTP in Redis, and dispatch via NotificationOTPService."""
    provider = get_sms_provider()
    if provider.provider_name == "disabled":
        await provider.send_otp(mobile_number, "")

    rate_key = f"otp_rate:{scope}:{mobile_number}"
    current_count = await redis.get(rate_key)
    if current_count is not None and int(current_count) >= settings.OTP_RATE_LIMIT_PER_HOUR:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="OTP rate limit exceeded. Please try again later.",
        )

    otp = generate_otp()
    otp_hash = hash_otp(otp)
    otp_key = f"{key_prefix}:{mobile_number}"
    attempts_key = f"{key_prefix}_attempts:{mobile_number}"

    expire_seconds = settings.OTP_EXPIRE_MINUTES * 60
    await redis.set(otp_key, otp_hash, ex=expire_seconds)
    await redis.set(attempts_key, 0, ex=expire_seconds)

    pipe = redis.pipeline()
    pipe.incr(rate_key)
    pipe.expire(rate_key, 3600)
    await pipe.execute()

    await provider.send_otp(mobile_number, otp)

    expose_dev_otp = settings.is_development and settings.effective_otp_provider == "development"
    return OTPResponse(
        message="OTP sent successfully",
        dev_otp=otp if expose_dev_otp else None,
    )


async def _validate_and_consume_otp(
    mobile_number: str,
    otp: str,
    redis: aioredis.Redis,
    key_prefix: str = "otp",
) -> None:
    """Verify OTP against stored Redis hash and delete on success."""
    otp_key = f"{key_prefix}:{mobile_number}"
    attempts_key = f"{key_prefix}_attempts:{mobile_number}"

    stored_hash = await redis.get(otp_key)
    if not stored_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP expired or not requested",
        )

    attempts = int(await redis.get(attempts_key) or 0)
    if attempts >= settings.OTP_MAX_ATTEMPTS:
        await redis.delete(otp_key, attempts_key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded",
        )

    if not verify_otp(otp, stored_hash):
        await redis.incr(attempts_key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP",
        )

    await redis.delete(otp_key, attempts_key)


async def _verify_otp_and_login(
    mobile_number: str,
    otp: str,
    expected_user_type: UserType,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> TokenResponse:
    """Verify OTP against Redis hash, upsert User & role profile, and issue tokens."""
    await _validate_and_consume_otp(mobile_number, otp, redis)

    user = (
        await db.execute(
            select(User).where(User.mobile_number == mobile_number, User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()

    if user is None:
        user = User(
            mobile_number=mobile_number,
            auth_provider="mobile_otp",
            user_type=expected_user_type,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        await db.flush()
    else:
        _assert_portal_and_active(user, expected_user_type)
        user.is_verified = True

    profile = await _ensure_profile_and_role_entities(user, expected_user_type, db)
    return await _issue_token_response(user, db, profile=profile)


async def _register_with_password(
    payload: PasswordRegisterRequest,
    expected_user_type: UserType,
    request: Request,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> TokenResponse:
    if expected_user_type == UserType.captain and not payload.mobile_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A 10-digit mobile number is required to register as a Captain.",
        )

    client_ip = _extract_client_ip(request)
    rate_key = f"register_rate:{client_ip}"
    reg_count = await _safe_redis_get_int(redis, rate_key)
    if reg_count >= 25:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many signup attempts. Please wait and try again.",
        )

    if payload.mobile_number:
        existing_mobile = (
            await db.execute(
                select(User).where(
                    User.mobile_number == payload.mobile_number,
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_mobile is not None:
            actual = _user_type_value(existing_mobile)
            if actual != expected_user_type.value:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"This mobile number is registered as a {actual}. Please use the {actual} portal.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this mobile number already exists. Please sign in instead.",
            )

    if payload.email:
        existing_email = (
            await db.execute(
                select(User).where(
                    func.lower(User.email) == payload.email,
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_email is not None:
            actual = _user_type_value(existing_email)
            if actual != expected_user_type.value:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"This email is registered as a {actual}. Please use the {actual} portal.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists. Please sign in instead.",
            )

    await _safe_redis_incr_with_ttl(redis, rate_key, 3600)

    user = User(
        mobile_number=payload.mobile_number,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        auth_provider="password",
        user_type=expected_user_type,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()

    profile = await _ensure_profile_and_role_entities(
        user,
        expected_user_type,
        db,
        full_name=payload.full_name,
    )
    return await _issue_token_response(user, db, profile=profile)


async def _login_with_password(
    payload: PasswordLoginRequest,
    expected_user_type: UserType,
    request: Request,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> TokenResponse:
    raw_ident = payload.identifier.strip()
    if "@" in raw_ident:
        lookup_kind = "email"
        ident_value = raw_ident.lower()
    else:
        lookup_kind = "mobile"
        try:
            ident_value = clean_indian_mobile(raw_ident)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Enter a valid 10-digit Indian mobile number or email address.",
            ) from exc

    client_ip = _extract_client_ip(request)
    fail_key = f"login_fail:{expected_user_type.value}:{ident_value}:{client_ip}"
    fails = await _safe_redis_get_int(redis, fail_key)
    if fails >= 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait 15 minutes and try again.",
        )

    stmt = select(User).where(User.deleted_at.is_(None))
    if lookup_kind == "email":
        stmt = stmt.where(func.lower(User.email) == ident_value)
    else:
        stmt = stmt.where(User.mobile_number == ident_value)

    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        await _safe_redis_incr_with_ttl(redis, fail_key, 900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid mobile/email or password.",
        )

    _assert_portal_and_active(user, expected_user_type)

    if not user.hashed_password:
        if user.google_sub:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This account uses Continue with Google. Sign in with Google above or set a password in your Profile.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No password is set on this account yet. Sign in with Mobile OTP once and set a password in your Profile.",
        )

    if not verify_password(payload.password, user.hashed_password):
        await _safe_redis_incr_with_ttl(redis, fail_key, 900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid mobile/email or password.",
        )

    await _safe_redis_delete(redis, fail_key)
    if expected_user_type == UserType.car_provider:
        rp = (
            await db.execute(
                select(RentalProvider).where(
                    RentalProvider.user_id == user.id,
                    RentalProvider.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if rp is None or rp.status == ProviderAccountStatus.pending_activation.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Partner account is pending activation. Open your single-use activation link first.",
            )
        if rp.status == ProviderAccountStatus.suspended.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=rp.suspension_reason or "Partner account is suspended.",
            )
    profile = await _ensure_profile_and_role_entities(user, expected_user_type, db)
    return await _issue_token_response(user, db, profile=profile)


async def _login_or_signup_with_google(
    payload: GoogleAuthRequest,
    expected_user_type: UserType,
    db: AsyncSession,
) -> TokenResponse:
    if payload.id_token:
        identity = await verify_google_id_token(payload.id_token)
    else:
        identity = await verify_google_access_token(payload.access_token or "")

    user = (
        await db.execute(
            select(User).where(User.google_sub == identity.sub, User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()

    if user is None:
        user = (
            await db.execute(
                select(User).where(
                    func.lower(User.email) == identity.email,
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    if user is None:
        user = User(
            mobile_number=None,
            email=identity.email,
            google_sub=identity.sub,
            auth_provider="google",
            user_type=expected_user_type,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        await db.flush()
    else:
        _assert_portal_and_active(user, expected_user_type)
        if not user.google_sub:
            user.google_sub = identity.sub
        user.is_verified = True

    profile = await _ensure_profile_and_role_entities(
        user,
        expected_user_type,
        db,
        full_name=identity.full_name,
        profile_photo_url=identity.picture_url,
    )
    return await _issue_token_response(user, db, profile=profile)


@router.get("/providers", response_model=AuthProvidersResponse)
async def get_auth_providers():
    """Return enabled authentication methods and public Google Client ID for UI discovery."""
    client_ids = settings.google_client_ids
    otp_provider = settings.effective_otp_provider
    return AuthProvidersResponse(
        google_enabled=bool(client_ids),
        google_client_id=client_ids[0] if client_ids else None,
        otp_enabled=otp_provider != "disabled",
        password_enabled=True,
    )


@router.post("/passenger/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def passenger_register(
    payload: PasswordRegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Create a passenger account once with name, mobile/email, and password."""
    return await _register_with_password(payload, UserType.passenger, request, db, redis)


@router.post("/passenger/login", response_model=TokenResponse)
async def passenger_login(
    payload: PasswordLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Authenticate a passenger with mobile/email + password (no OTP required)."""
    return await _login_with_password(payload, UserType.passenger, request, db, redis)


@router.post("/passenger/google", response_model=TokenResponse)
async def passenger_google_auth(
    payload: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Sign in or create a passenger account using a verified Google ID token."""
    return await _login_or_signup_with_google(payload, UserType.passenger, db)


@router.post("/captain/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def captain_register(
    payload: PasswordRegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Create a captain account once with name, mobile/email, and password."""
    return await _register_with_password(payload, UserType.captain, request, db, redis)


@router.post("/captain/login", response_model=TokenResponse)
async def captain_login(
    payload: PasswordLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Authenticate a captain with mobile/email + password (no OTP required)."""
    return await _login_with_password(payload, UserType.captain, request, db, redis)


@router.post("/captain/google", response_model=TokenResponse)
async def captain_google_auth(
    payload: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Sign in or create a captain account using a verified Google ID token."""
    return await _login_or_signup_with_google(payload, UserType.captain, db)


@router.post("/provider/login", response_model=TokenResponse)
async def provider_login(
    payload: PasswordLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Authenticate an activated Car Rental Partner using registered email/mobile + password."""
    return await _login_with_password(payload, UserType.car_provider, request, db, redis)


@router.post("/passenger/request-otp", response_model=OTPResponse)
async def passenger_request_otp(
    payload: OTPRequest,
    redis: aioredis.Redis = Depends(get_redis),
):
    """Send login/signup OTP to a passenger mobile number."""
    return await _issue_otp(payload.mobile_number, "passenger", redis)


@router.post("/passenger/verify-otp", response_model=TokenResponse)
async def passenger_verify_otp(
    payload: OTPVerify,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Verify passenger OTP and return JWT tokens."""
    return await _verify_otp_and_login(
        payload.mobile_number, payload.otp, UserType.passenger, db, redis
    )


@router.post("/captain/request-otp", response_model=OTPResponse)
async def captain_request_otp(
    payload: OTPRequest,
    redis: aioredis.Redis = Depends(get_redis),
):
    """Send login/signup OTP to a captain mobile number."""
    return await _issue_otp(payload.mobile_number, "captain", redis)


@router.post("/captain/verify-otp", response_model=TokenResponse)
async def captain_verify_otp(
    payload: OTPVerify,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Verify captain OTP and return JWT tokens."""
    return await _verify_otp_and_login(
        payload.mobile_number, payload.otp, UserType.captain, db, redis
    )


@router.post("/admin/login", response_model=TokenResponse)
async def admin_login(
    payload: AdminLogin,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Authenticate admin user with email, password, and brute-force rate limit."""
    email_norm = payload.email.strip().lower()
    client_ip = _extract_client_ip(request)
    fail_key = f"admin_login_fail:{email_norm}:{client_ip}"
    fails = await _safe_redis_get_int(redis, fail_key)
    if fails >= 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed admin login attempts. Please wait 15 minutes and try again.",
        )

    result = await db.execute(
        select(User).where(
            func.lower(User.email) == email_norm,
            User.user_type == UserType.admin,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user or not user.hashed_password or not verify_password(payload.password, user.hashed_password):
        await _safe_redis_incr_with_ttl(redis, fail_key, 900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    await _safe_redis_delete(redis, fail_key)
    return await _issue_token_response(user, db)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Exchange a valid refresh token for a fresh access token and extended sliding refresh token."""
    try:
        claims = decode_token(payload.refresh_token)
        if claims.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        user_id = claims.get("sub")
        jti = claims.get("jti")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    try:
        if jti and await redis.get(f"revoked_token:{jti}"):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked")
    except HTTPException:
        raise
    except Exception:
        pass

    result = await db.execute(
        select(User).where(User.id == UUID(user_id), User.deleted_at.is_(None), User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return await _issue_token_response(user, db)


@router.post("/logout")
async def logout(
    payload: RefreshTokenRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Invalidate a refresh token and optionally deactivate the device push subscription."""
    try:
        claims = decode_token(payload.refresh_token)
        jti = claims.get("jti")
        exp = claims.get("exp")
        if jti and exp:
            ttl = max(1, int(exp - datetime.now(timezone.utc).timestamp()))
            await redis.set(f"revoked_token:{jti}", "1", ex=ttl)
    except JWTError:
        pass
    if payload.push_token and payload.push_token.strip():
        from app.services.push.service import revoke_subscription

        await revoke_subscription(
            db,
            user_id=current_user.id,
            endpoint_or_token=payload.push_token.strip(),
            reason="logout",
        )
        await db.commit()
    return {"message": "Logged out successfully"}


@router.get("/me")
async def get_authenticated_user(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return authenticated user details, roles, permissions, and accessible city IDs."""
    return await _build_me_payload(current_user, db)


async def _assert_mobile_available_for_user(
    mobile_number: str,
    current_user: User,
    db: AsyncSession,
) -> None:
    taken = (
        await db.execute(
            select(User).where(
                User.mobile_number == mobile_number,
                User.id != current_user.id,
                User.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if taken is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This mobile number is already linked to another Reisen account.",
        )


@router.post("/me/request-mobile-otp", response_model=OTPResponse)
async def request_mobile_verification_otp(
    payload: OTPRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Send a 1-time OTP to verify and attach a mobile number to the signed-in user."""
    await _assert_mobile_available_for_user(payload.mobile_number, current_user, db)
    return await _issue_otp(
        payload.mobile_number,
        f"verify_mobile:{current_user.id}",
        redis,
        key_prefix=f"otp_link:{current_user.id}",
    )


@router.post("/me/verify-mobile-otp")
async def verify_mobile_verification_otp(
    payload: OTPVerify,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Verify the 1-time OTP and permanently save the verified mobile number on the account."""
    await _assert_mobile_available_for_user(payload.mobile_number, current_user, db)
    await _validate_and_consume_otp(
        payload.mobile_number,
        payload.otp,
        redis,
        key_prefix=f"otp_link:{current_user.id}",
    )
    current_user.mobile_number = payload.mobile_number
    current_user.is_verified = True
    await db.flush()
    return await _build_me_payload(current_user, db)


@router.post("/me/complete-onboarding")
async def complete_user_onboarding(
    payload: CompleteOnboardingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save 1-time mobile number (and optional name/password) after Google or minimal signup."""
    await _assert_mobile_available_for_user(payload.mobile_number, current_user, db)

    current_user.mobile_number = payload.mobile_number
    current_user.is_verified = True

    if payload.password and not current_user.hashed_password:
        current_user.hashed_password = hash_password(payload.password)

    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == current_user.id))
    ).scalar_one_or_none()
    if profile is None:
        profile = UserProfile(user_id=current_user.id)
        db.add(profile)
    if payload.full_name and payload.full_name.strip():
        profile.full_name = payload.full_name.strip()

    await db.flush()
    return await _build_me_payload(current_user, db)


@router.post("/me/password")
async def set_or_change_password(
    payload: SetPasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Allow an authenticated user (OTP/Google or password) to set or change their password."""
    if current_user.hashed_password:
        if not payload.current_password or not verify_password(
            payload.current_password, current_user.hashed_password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )

    current_user.hashed_password = hash_password(payload.new_password)
    await db.flush()
    return {"message": "Password saved. You can sign in directly with your password anytime."}
