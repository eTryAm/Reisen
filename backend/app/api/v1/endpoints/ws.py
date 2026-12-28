"""WebSocket endpoint `/api/v1/ws` for real-time ride, offer, and live GPS tracking sync."""

from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from jose import JWTError
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.redis import get_redis
from app.core.security import decode_token
from app.models.captain import Captain
from app.models.user import User, UserType
from app.services.captain_tracking_service import CaptainTrackingService
from app.websockets.manager import ws_manager

router = APIRouter()
settings = get_settings()


@asynccontextmanager
async def _open_ws_session(websocket: WebSocket) -> AsyncGenerator[AsyncSession, None]:
    override = websocket.app.dependency_overrides.get(get_db)
    if override is not None:
        agen = override()
        session = await agen.__anext__()
        try:
            yield session
        finally:
            try:
                await agen.aclose()
            except Exception:
                pass
    else:
        async with AsyncSessionLocal() as session:
            yield session


@asynccontextmanager
async def _open_ws_redis(websocket: WebSocket) -> AsyncGenerator[Optional[Any], None]:
    override = websocket.app.dependency_overrides.get(get_redis)
    if override is not None:
        agen = override()
        client = await agen.__anext__()
        try:
            yield client
        finally:
            try:
                await agen.aclose()
            except Exception:
                pass
    else:
        client = None
        try:
            client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
            yield client
        except Exception:
            yield None
        finally:
            if client is not None:
                try:
                    await client.aclose()
                except Exception:
                    pass


async def _authenticate_ws_token(websocket: WebSocket, token: Optional[str]) -> Optional[User]:
    if not token:
        return None
    try:
        payload = decode_token(token)
        if payload.get("type") != "access" or not payload.get("sub"):
            return None
        uid = UUID(str(payload["sub"]))
    except (JWTError, ValueError):
        return None

    async with _open_ws_session(websocket) as db:
        user = (
            await db.execute(
                select(User).where(
                    User.id == uid,
                    User.deleted_at.is_(None),
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        return user


async def _handle_captain_location_ws(websocket: WebSocket, user: User, message: dict) -> None:
    lat = message.get("latitude")
    lng = message.get("longitude")
    if lat is None or lng is None:
        return
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        await websocket.send_json({"type": "error", "code": 400, "detail": "Invalid coordinates"})
        return

    raw_ride_id = message.get("ride_id")
    parsed_ride_id: Optional[UUID] = None
    if raw_ride_id:
        try:
            parsed_ride_id = UUID(str(raw_ride_id))
        except ValueError:
            parsed_ride_id = None

    accuracy = message.get("accuracy_meters")
    speed = message.get("speed_kmh")
    bearing = message.get("bearing")

    async with _open_ws_session(websocket) as db, _open_ws_redis(websocket) as redis:
        captain = (
            await db.execute(select(Captain).where(Captain.user_id == user.id))
        ).scalar_one_or_none()
        if not captain:
            return
        try:
            await CaptainTrackingService.record_captain_location(
                db=db,
                redis=redis,
                captain=captain,
                latitude=lat_f,
                longitude=lng_f,
                accuracy_meters=float(accuracy) if accuracy is not None else None,
                speed_kmh=float(speed) if speed is not None else None,
                bearing=float(bearing) if bearing is not None else None,
                ride_id=parsed_ride_id,
            )
        except HTTPException as exc:
            await websocket.send_json(
                {"type": "error", "code": exc.status_code, "detail": exc.detail}
            )


async def _handle_ride_subscribe_ws(websocket: WebSocket, user: User, message: dict) -> None:
    raw_id = message.get("ride_id") or message.get("request_id")
    if not raw_id:
        await websocket.send_json({"type": "error", "code": 400, "detail": "ride_id is required"})
        return
    try:
        target_id = UUID(str(raw_id))
    except ValueError:
        await websocket.send_json({"type": "error", "code": 400, "detail": "Invalid ride_id"})
        return

    async with _open_ws_session(websocket) as db:
        try:
            ride = await CaptainTrackingService.authorize_ride_location_subscription(
                user, target_id, db
            )
        except HTTPException as exc:
            await websocket.send_json(
                {"type": "error", "code": exc.status_code, "detail": exc.detail}
            )
            return

    ws_manager.subscribe_ride(user.id, ride.id)
    await websocket.send_json({"type": "ride:location:subscribed", "ride_id": str(ride.id)})


async def _handle_ride_unsubscribe_ws(websocket: WebSocket, user: User, message: dict) -> None:
    raw_id = message.get("ride_id") or message.get("request_id")
    if raw_id:
        ws_manager.unsubscribe_ride(user.id, str(raw_id))
        await websocket.send_json({"type": "ride:location:unsubscribed", "ride_id": str(raw_id)})


def _normalize_ws_origin(websocket: WebSocket) -> Optional[str]:
    raw_origin = websocket.headers.get("origin")
    if raw_origin is None:
        return None
    normalized = raw_origin.strip().rstrip("/").lower()
    return normalized or None


def _is_allowed_ws_origin(websocket: WebSocket) -> bool:
    """
    Pre-auth WebSocket Origin gate to block third-party CSWSH before JWT/DB work.

    Policy:
    - Production (`ENVIRONMENT=production`) rejects missing `Origin` headers (and
      `validate_production_settings()` forbids `WS_ALLOW_MISSING_ORIGIN=true`).
    - Non-production (`development`/`testing`) explicitly permits missing `Origin`
      headers for local tooling and automated tests.
    - Non-empty `Origin` headers must match an explicit Customer, Captain, or Admin
      HTTPS/configured origin (wildcards ignored). Post-auth role isolation runs
      immediately after JWT verification.
    - Future legitimate non-browser/native clients must use a dedicated authenticated
      ticket/header handshake rather than a blanket missing-Origin bypass.
    """
    cfg = get_settings()
    normalized = _normalize_ws_origin(websocket)
    if normalized is None:
        if cfg.is_production:
            return False
        return True

    allowed = {
        o.strip().rstrip("/").lower()
        for o in (
            *cfg.push_allowed_customer_origins_list,
            *cfg.push_allowed_captain_origins_list,
            *cfg.admin_allowed_origins_list,
        )
        if o and o.strip() and "*" not in o
    }
    return normalized in allowed


def _is_origin_allowed_for_user(websocket: WebSocket, user: User) -> bool:
    """
    Post-auth role-aware WebSocket Origin check isolating Customer, Captain, and Admin portals.
    """
    cfg = get_settings()
    normalized = _normalize_ws_origin(websocket)
    if normalized is None:
        return not cfg.is_production

    utype = user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)
    if utype == UserType.passenger.value:
        allowed_raw = cfg.push_allowed_customer_origins_list
    elif utype == UserType.captain.value:
        allowed_raw = cfg.push_allowed_captain_origins_list
    elif utype == UserType.admin.value:
        allowed_raw = cfg.admin_allowed_origins_list
    else:
        return False

    allowed = {
        o.strip().rstrip("/").lower()
        for o in allowed_raw
        if o and o.strip() and "*" not in o
    }
    return normalized in allowed


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    """Authenticated WebSocket channel for real-time dispatch, ride updates, and GPS tracking."""
    if not _is_allowed_ws_origin(websocket):
        await websocket.accept()
        await websocket.close(code=4003)
        return

    user = await _authenticate_ws_token(websocket, token)
    if user is None:
        await websocket.accept()
        await websocket.close(code=4001)
        return

    if not _is_origin_allowed_for_user(websocket, user):
        await websocket.accept()
        await websocket.close(code=4003)
        return

    utype = user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)
    user_id_str = str(user.id)
    await ws_manager.connect(websocket, user_id_str, utype)
    await websocket.send_json(
        {
            "type": "connected",
            "user_id": user_id_str,
            "user_type": utype,
        }
    )

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue
            msg_type = data.get("type")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif msg_type in ("captain_location", "captain:location:update") and utype == UserType.captain.value:
                await _handle_captain_location_ws(websocket, user, data)
            elif msg_type == "ride:location:subscribe":
                await _handle_ride_subscribe_ws(websocket, user, data)
            elif msg_type == "ride:location:unsubscribe":
                await _handle_ride_unsubscribe_ws(websocket, user, data)
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, user_id_str)
    except Exception:
        ws_manager.disconnect(websocket, user_id_str)
