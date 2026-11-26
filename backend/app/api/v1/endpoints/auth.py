"""
Authentication endpoints:
- Passenger & Captain mobile OTP request/verify
- Admin email + password + TOTP login
- Token refresh & logout
"""

from datetime import datetime, timezone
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
    verify_otp,
    verify_password,
    verify_totp,
)
from app.models.captain import Captain
from app.models.passenger import Passenger
from app.models.user import Role, User, UserProfile, UserRole, UserType
from app.schemas.auth import (
    AdminLogin,
    OTPRequest,
    OTPResponse,
    OTPVerify,
    RefreshTokenRequest,
    TokenResponse,
)
from app.services.otp_service import get_sms_provider

router = APIRouter()
settings = get_settings()


async def _issue_otp(mobile_number: str, scope: str, redis: aioredis.Redis) -> OTPResponse:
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
    otp_key = f"otp:{mobile_number}"
    attempts_key = f"otp_attempts:{mobile_number}"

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


async def _verify_otp_and_login(
    mobile_number: str,
    otp: str,
    expected_user_type: UserType,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> TokenResponse:
    """Verify OTP against Redis hash, upsert User & role profile, and issue tokens."""
    otp_key = f"otp:{mobile_number}"
    attempts_key = f"otp_attempts:{mobile_number}"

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

    result = await db.execute(
        select(User).where(User.mobile_number == mobile_number, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            mobile_number=mobile_number,
            user_type=expected_user_type,
            is_active=True,
            is_verified=True,
            last_login_at=datetime.now(timezone.utc),
        )
        db.add(user)
        await db.flush()

        db.add(UserProfile(user_id=user.id))
        if expected_user_type == UserType.passenger:
            db.add(Passenger(user_id=user.id))
        elif expected_user_type == UserType.captain:
            db.add(Captain(user_id=user.id))
    else:
        if user.user_type != expected_user_type:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Mobile number is registered as {user.user_type}",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated",
            )
        user.is_verified = True
        user.last_login_at = datetime.now(timezone.utc)

        if expected_user_type == UserType.passenger:
            p_res = await db.execute(select(Passenger).where(Passenger.user_id == user.id))
            if p_res.scalar_one_or_none() is None:
                db.add(Passenger(user_id=user.id))
        elif expected_user_type == UserType.captain:
            c_res = await db.execute(select(Captain).where(Captain.user_id == user.id))
            if c_res.scalar_one_or_none() is None:
                db.add(Captain(user_id=user.id))

    await db.flush()

    access_token = create_access_token(
        subject=str(user.id),
        extra_claims={"user_type": user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)},
    )
    refresh_token = create_refresh_token(subject=str(user.id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user_type=user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type),
        user_id=str(user.id),
    )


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
    """Authenticate admin user with email, password, TOTP MFA, and brute-force rate limit."""
    email_norm = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    fail_key = f"admin_login_fail:{email_norm}:{client_ip}"
    fails = int(await redis.get(fail_key) or 0)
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
        await redis.incr(fail_key)
        await redis.expire(fail_key, 900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )
    if not user.totp_secret or not verify_totp(user.totp_secret, payload.totp_code):
        await redis.incr(fail_key)
        await redis.expire(fail_key, 900)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid MFA code",
        )

    await redis.delete(fail_key)
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()

    access_token = create_access_token(
        subject=str(user.id),
        extra_claims={"user_type": UserType.admin.value},
    )
    refresh_token = create_refresh_token(subject=str(user.id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user_type=UserType.admin.value,
        user_id=str(user.id),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_access_token(
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Exchange a valid refresh token for a new access token."""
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

    if jti and await redis.get(f"revoked_token:{jti}"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has been revoked")

    result = await db.execute(
        select(User).where(User.id == UUID(user_id), User.deleted_at.is_(None), User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    user_type_str = user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)
    new_access = create_access_token(subject=str(user.id), extra_claims={"user_type": user_type_str})

    return TokenResponse(
        access_token=new_access,
        refresh_token=payload.refresh_token,
        user_type=user_type_str,
        user_id=str(user.id),
    )


@router.post("/logout")
async def logout(
    payload: RefreshTokenRequest,
    current_user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Invalidate a refresh token by storing its jti in the Redis blocklist."""
    try:
        claims = decode_token(payload.refresh_token)
        jti = claims.get("jti")
        exp = claims.get("exp")
        if jti and exp:
            ttl = max(1, int(exp - datetime.now(timezone.utc).timestamp()))
            await redis.set(f"revoked_token:{jti}", "1", ex=ttl)
    except JWTError:
        pass
    return {"message": "Logged out successfully"}


@router.get("/me")
async def get_authenticated_user(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return authenticated user details, roles, permissions, and accessible city IDs."""
    profile = (
        await db.execute(select(UserProfile).where(UserProfile.user_id == current_user.id))
    ).scalar_one_or_none()
    role_rows = (
        await db.execute(
            select(Role.name, UserRole.city_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == current_user.id)
        )
    ).all()
    perms = sorted(await get_user_permissions(current_user.id, db))
    accessible_cities = await get_accessible_city_ids(current_user.id, db)

    utype = (
        current_user.user_type.value
        if hasattr(current_user.user_type, "value")
        else str(current_user.user_type)
    )
    return {
        "id": str(current_user.id),
        "mobile_number": current_user.mobile_number,
        "email": current_user.email,
        "full_name": profile.full_name if profile else None,
        "user_type": utype,
        "is_active": current_user.is_active,
        "is_verified": current_user.is_verified,
        "roles": [
            {"name": rname, "city_id": str(cid) if cid else None}
            for rname, cid in role_rows
        ],
        "permissions": perms,
        "accessible_city_ids": [str(cid) for cid in accessible_cities]
        if accessible_cities is not None
        else None,
    }
