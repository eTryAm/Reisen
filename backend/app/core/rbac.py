"""
Role-Based Access Control (RBAC) dependency injection with city-level isolation.

How it works:
1. Every protected endpoint uses `Depends(get_current_user)` to verify the JWT.
2. Global permission checks use `Depends(require_permission("city.create"))`.
3. City-scoped checks use `Depends(require_city_permission("city.update"))` or
   explicitly call `await verify_city_access(user.id, city_id, "zone.manage", db)`.
4. If a user holds a role granting the permission with `city_id IS NULL`, they
   have global access across all cities. Otherwise, access is restricted strictly
   to the `city_id` values on their matching `UserRole` rows.
"""

from dataclasses import dataclass
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token
from app.models.user import Permission, Role, RolePermission, User, UserRole

bearer_scheme = HTTPBearer()
optional_bearer_scheme = HTTPBearer(auto_error=False)


async def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Return authenticated User if valid Bearer token is present, else None."""
    if credentials is None:
        return None
    try:
        payload = decode_token(credentials.credentials)
        user_id: str = payload.get("sub")
        token_type: str = payload.get("type")
        if user_id is None or token_type != "access":
            return None
        parsed_uid = UUID(user_id)
    except (JWTError, ValueError):
        return None

    result = await db.execute(
        select(User).where(User.id == parsed_uid, User.deleted_at.is_(None), User.is_active.is_(True))
    )
    return result.scalar_one_or_none()


@dataclass(frozen=True)
class RoleScope:
    has_global: bool
    city_ids: set[UUID]


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Extract and validate the JWT from the Authorization header.
    Returns the authenticated User object.
    """
    token = credentials.credentials

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_token(token)
        user_id: str = payload.get("sub")
        token_type: str = payload.get("type")

        if user_id is None or token_type != "access":
            raise credentials_exception
        parsed_uid = UUID(user_id)
    except (JWTError, ValueError):
        raise credentials_exception

    result = await db.execute(
        select(User).where(User.id == parsed_uid, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()

    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    return user


async def get_user_permissions(user_id: UUID, db: AsyncSession) -> set[str]:
    """Fetch all permission codes for a user across all their roles."""
    result = await db.execute(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user_id)
    )
    return {row[0] for row in result.fetchall()}


async def get_user_role_scopes(
    user_id: UUID, permission_code: str, db: AsyncSession
) -> RoleScope:
    """
    Determine whether the user has global access or city-scoped access
    for a specific permission code.
    """
    result = await db.execute(
        select(UserRole.city_id)
        .join(RolePermission, RolePermission.role_id == UserRole.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(
            UserRole.user_id == user_id,
            Permission.code == permission_code,
        )
    )
    rows = result.fetchall()
    has_global = any(row[0] is None for row in rows)
    city_ids = {row[0] for row in rows if row[0] is not None}
    return RoleScope(has_global=has_global, city_ids=city_ids)


async def get_accessible_city_ids(
    user_id: UUID,
    db: AsyncSession,
    permission_code: Optional[str] = None,
) -> Optional[set[UUID]]:
    """
    Return None if the user has global (unrestricted) access across all cities,
    or a set of UUIDs for the specific cities the user is scoped to.
    """
    stmt = select(UserRole.city_id).where(UserRole.user_id == user_id)
    if permission_code is not None:
        stmt = (
            stmt.join(RolePermission, RolePermission.role_id == UserRole.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(Permission.code == permission_code)
        )
    rows = (await db.execute(stmt)).fetchall()
    if any(row[0] is None for row in rows):
        return None
    return {row[0] for row in rows if row[0] is not None}


async def verify_city_access(
    user_id: UUID,
    city_id: UUID,
    permission_code: str,
    db: AsyncSession,
) -> None:
    """
    Verify that a user holds `permission_code` globally OR scoped to `city_id`.
    Raises HTTP 403 otherwise.
    """
    scope = await get_user_role_scopes(user_id, permission_code, db)
    if scope.has_global:
        return
    if not scope.city_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: {permission_code}",
        )
    if city_id not in scope.city_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for this city",
        )


async def verify_city_read_access(
    user_id: UUID,
    city_id: UUID,
    db: AsyncSession,
) -> None:
    """Verify an admin user has global scope or a role assigned to `city_id`."""
    accessible = await get_accessible_city_ids(user_id, db)
    if accessible is not None and city_id not in accessible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for this city",
        )


def require_permission(permission_code: str, global_only: bool = False):
    """
    FastAPI dependency factory that enforces a specific permission.
    If global_only=True, only roles with city_id IS NULL satisfy it.
    """
    async def _check(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        user_type_val = (
            current_user.user_type.value
            if hasattr(current_user.user_type, "value")
            else str(current_user.user_type)
        )
        if user_type_val != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin account required",
            )
        if global_only:
            scope = await get_user_role_scopes(current_user.id, permission_code, db)
            if not scope.has_global:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Global permission required: {permission_code}",
                )
            return current_user

        permissions = await get_user_permissions(current_user.id, db)
        if permission_code not in permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission_code}",
            )
        return current_user

    return _check


def require_city_permission(permission_code: str, city_id_param: str = "city_id"):
    """
    FastAPI dependency factory enforcing `permission_code` on a target `city_id`
    taken from path or query parameters.
    """
    async def _check(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        raw_city_id = request.path_params.get(city_id_param) or request.query_params.get(city_id_param)
        if raw_city_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing required parameter: {city_id_param}",
            )
        try:
            city_uuid = UUID(str(raw_city_id))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid UUID for {city_id_param}",
            )
        await verify_city_access(current_user.id, city_uuid, permission_code, db)
        return current_user

    return _check


def require_city_access(city_id_param: str = "city_id"):
    """FastAPI dependency factory verifying read/admin access to `city_id`."""
    async def _check(
        request: Request,
        current_user: User = Depends(require_admin),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        raw_city_id = request.path_params.get(city_id_param) or request.query_params.get(city_id_param)
        if raw_city_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing required parameter: {city_id_param}",
            )
        try:
            city_uuid = UUID(str(raw_city_id))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid UUID for {city_id_param}",
            )
        await verify_city_read_access(current_user.id, city_uuid, db)
        return current_user

    return _check


def require_user_type(*user_types: str):
    """Restrict endpoint to specific user types (passenger, captain, admin)."""
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        user_type_val = (
            current_user.user_type.value
            if hasattr(current_user.user_type, "value")
            else str(current_user.user_type)
        )
        if user_type_val not in user_types:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for your account type",
            )
        return current_user
    return _check


# Convenience shortcuts
require_admin = require_user_type("admin")
require_captain = require_user_type("captain")
require_passenger = require_user_type("passenger")
require_car_provider = require_user_type("car_provider")
