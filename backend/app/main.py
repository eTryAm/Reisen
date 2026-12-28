"""
Reisen Backend — FastAPI Application Entry Point

Configures:
- Security headers middleware & CORS middleware
- API routers for each module (REST + WebSockets)
- Redis Pub/Sub WebSocket listener lifecycle
- Global error handling & readiness probes (/health, /health/ready)
"""

import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import redis.asyncio as aioredis
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from app.api.v1.router import api_router
from app.core.config import get_settings, validate_production_settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.redis import get_redis, redis_pool
from app.models.city import City
from app.models.passenger import Passenger
from app.services.city_catalog import seed_default_launch_cities
from app.services.maps_service import get_maps_health_summary, get_maps_provider
from app.services.otp_service import NotificationOTPService
from app.services.ride_engine_service import get_online_captain_user_ids_in_city
from app.services.ride_query_service import expire_and_collect_stale_requests
from app.websockets.manager import ws_manager

logger = structlog.get_logger()
settings = get_settings()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-XSS-Protection", "1; mode=block")
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


async def _run_ride_expiry_sweep() -> None:
    """Expire stale searching requests under a distributed Redis lock and notify affected clients."""
    lock_client: aioredis.Redis | None = None
    lock_acquired = False
    sweep_interval = max(5, settings.RIDE_EXPIRY_SWEEP_SECONDS)
    try:
        lock_client = aioredis.Redis(connection_pool=redis_pool)
        lock_acquired = bool(
            await lock_client.set(
                "reisen:lock:ride_expiry_sweep",
                ws_manager.instance_id,
                nx=True,
                ex=max(4, sweep_interval - 1),
            )
        )
    except Exception:
        # Single-worker fallback if Redis is temporarily unreachable
        lock_acquired = True
    finally:
        if lock_client is not None:
            try:
                await lock_client.aclose()
            except Exception:
                pass

    if not lock_acquired:
        return

    async with AsyncSessionLocal() as db:
        expired = await expire_and_collect_stale_requests(db)
        if not expired:
            return

        passenger_ids = {item["passenger_id"] for item in expired}
        p_rows = (
            await db.execute(
                select(Passenger.id, Passenger.user_id).where(Passenger.id.in_(passenger_ids))
            )
        ).all()
        passenger_user_map = {pid: uid for pid, uid in p_rows}

        city_captains_cache: dict = {}
        for item in expired:
            cid = item.get("city_id")
            if cid and cid not in city_captains_cache:
                city_captains_cache[cid] = await get_online_captain_user_ids_in_city(db, cid)

        from app.services.push import cancel_pending_ride_offer_pushes

        for item in expired:
            await cancel_pending_ride_offer_pushes(db, request_id=item["request_id"])

        await db.commit()

        for item in expired:
            req_id_str = str(item["request_id"])
            p_uid = passenger_user_map.get(item["passenger_id"])
            if p_uid:
                await ws_manager.send_to_user(
                    p_uid,
                    {
                        "type": "ride_status_update",
                        "request_id": req_id_str,
                        "ride_id": None,
                        "status": "EXPIRED",
                    },
                )
            cid = item.get("city_id")
            if cid and city_captains_cache.get(cid):
                await ws_manager.broadcast_to_users(
                    city_captains_cache[cid],
                    {"type": "offer_taken", "request_id": req_id_str, "reason": "expired"},
                )
            await ws_manager.broadcast_to_admins(
                {
                    "type": "admin_ride_update",
                    "request_id": req_id_str,
                    "ride_id": None,
                    "status": "EXPIRED",
                }
            )


async def _ride_expiry_watchdog_loop() -> None:
    interval = max(5, settings.RIDE_EXPIRY_SWEEP_SECONDS)
    while True:
        try:
            await asyncio.sleep(interval)
            await _run_ride_expiry_sweep()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Ride expiry sweep iteration failed", error=str(exc))


async def _ensure_schema_migrated_on_boot() -> None:
    """Run Alembic upgrade to head if the DB is behind the latest auth schema."""
    try:
        async with AsyncSessionLocal() as db:
            col_check = await db.execute(
                text(
                    "SELECT ("
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'users' AND column_name = 'google_sub')"
                    " AND "
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'platform_settings' AND column_name = 'commission_upi_id')"
                    " AND "
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'captain_documents' AND column_name = 'file_data')"
                    " AND "
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'captains' AND column_name = 'kyc_declaration_accepted')"
                    " AND "
                    "to_regclass('public.weekly_commission_dispatches') IS NOT NULL"
                    " AND "
                    "to_regclass('public.vehicle_categories') IS NOT NULL"
                    " AND "
                    "to_regclass('public.vehicle_category_availability') IS NOT NULL"
                    " AND "
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'fare_configurations' AND column_name = 'vehicle_category_id')"
                    " AND "
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'ride_requests' AND column_name = 'vehicle_category_id')"
                    " AND "
                    "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'vehicles' AND column_name = 'vehicle_category_id')"
                    " AND "
                    "to_regclass('public.rental_providers') IS NOT NULL"
                    " AND "
                    "to_regclass('public.rental_vehicles') IS NOT NULL"
                    " AND "
                    "to_regclass('public.rental_bookings') IS NOT NULL"
                    ")"
                )
            )
            if col_check.scalar_one_or_none():
                return
    except Exception:
        return

    lock_client: aioredis.Redis | None = None
    lock_acquired = False
    try:
        lock_client = aioredis.Redis(connection_pool=redis_pool)
        lock_acquired = bool(
            await lock_client.set("reisen:lock:alembic_upgrade", ws_manager.instance_id, nx=True, ex=90)
        )
    except Exception:
        lock_acquired = True
    finally:
        if lock_client is not None:
            try:
                await lock_client.aclose()
            except Exception:
                pass

    if not lock_acquired:
        return

    try:
        from alembic import command
        from alembic.config import Config

        backend_dir = Path(__file__).resolve().parents[2]
        alembic_ini = backend_dir / "alembic.ini"
        if not alembic_ini.exists():
            return
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        await asyncio.to_thread(command.upgrade, cfg, "head")
        logger.info("Applied pending Alembic migrations on startup")
    except Exception as exc:
        logger.warning("Startup Alembic upgrade check skipped", error=str(exc))


async def _ensure_default_launch_cities_if_empty() -> None:
    """Seed non-Bengaluru India hubs once on boot if the environment has zero cities."""
    if os.getenv("BOOTSTRAP_DEFAULT_CITIES", "true").strip().lower() == "false":
        return

    lock_client: aioredis.Redis | None = None
    lock_acquired = False
    try:
        lock_client = aioredis.Redis(connection_pool=redis_pool)
        lock_acquired = bool(
            await lock_client.set(
                "reisen:lock:seed_default_cities",
                ws_manager.instance_id,
                nx=True,
                ex=60,
            )
        )
    except Exception:
        lock_acquired = True
    finally:
        if lock_client is not None:
            try:
                await lock_client.aclose()
            except Exception:
                pass

    if not lock_acquired:
        return

    try:
        async with AsyncSessionLocal() as db:
            city_count = (
                await db.execute(select(func.count(City.id)).where(City.deleted_at.is_(None)))
            ).scalar_one()
            if city_count == 0:
                seeded = await seed_default_launch_cities(db)
                await db.commit()
                logger.info("Seeded default India launch cities on startup", count=len(seeded))
    except Exception as exc:
        logger.warning("Startup default city check skipped", error=str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown logic."""
    validate_production_settings(settings)
    logger.info("Reisen backend starting", environment=settings.ENVIRONMENT)
    await ws_manager.start_redis_listener()
    watchdog_task: asyncio.Task | None = None
    push_worker_task: asyncio.Task | None = None
    fcm_adapter = None
    web_push_adapter = None
    if settings.ENVIRONMENT != "testing":
        await _ensure_schema_migrated_on_boot()
        await _ensure_default_launch_cities_if_empty()
        try:
            from app.services.rbac_seed import seed_roles_and_permissions
            from app.services.rental_settings_service import ensure_rental_marketplace_settings
            from app.services.vehicle_category_service import ensure_default_vehicle_categories

            async with AsyncSessionLocal() as db:
                await seed_roles_and_permissions(db)
                await ensure_default_vehicle_categories(db, seed_default_fares=True)
                await ensure_rental_marketplace_settings(db)
                await db.commit()
        except Exception as exc:
            logger.warning("Default marketplace & vehicle category bootstrap skipped: %s", exc)
        watchdog_task = asyncio.create_task(_ride_expiry_watchdog_loop())
        if settings.FCM_ENABLED or settings.WEB_PUSH_ENABLED:
            from app.services.push import FcmHttpV1Adapter, PushOutboxWorker, WebPushAdapter

            providers = {}
            if settings.FCM_ENABLED:
                fcm_adapter = FcmHttpV1Adapter(
                    project_id=settings.FCM_PROJECT_ID,
                    service_account_json=settings.FCM_SERVICE_ACCOUNT_JSON,
                    timeout_seconds=settings.PUSH_HTTP_TIMEOUT_SECONDS,
                    connect_timeout_seconds=settings.PUSH_HTTP_CONNECT_TIMEOUT_SECONDS,
                )
                providers["fcm"] = fcm_adapter
            if settings.WEB_PUSH_ENABLED:
                web_push_adapter = WebPushAdapter(
                    vapid_public_key=settings.VAPID_PUBLIC_KEY,
                    vapid_private_key=settings.VAPID_PRIVATE_KEY,
                    vapid_subject=settings.VAPID_SUBJECT,
                    vapid_key_id=settings.VAPID_KEY_ID,
                    timeout_seconds=settings.PUSH_HTTP_TIMEOUT_SECONDS,
                    connect_timeout_seconds=settings.PUSH_HTTP_CONNECT_TIMEOUT_SECONDS,
                )
                providers["web_push"] = web_push_adapter
            push_worker = PushOutboxWorker(
                session_factory=AsyncSessionLocal,
                providers=providers,
                worker_id=ws_manager.instance_id,
                environment=settings.PUSH_ENVIRONMENT,
                batch_size=settings.PUSH_OUTBOX_BATCH_SIZE,
                max_concurrency=settings.PUSH_OUTBOX_MAX_CONCURRENCY,
                lease_seconds=settings.PUSH_OUTBOX_LEASE_SECONDS,
                poll_seconds=settings.PUSH_OUTBOX_POLL_SECONDS,
            )
            push_worker_task = asyncio.create_task(push_worker.run_forever())
            logger.info(
                "Push outbox worker started",
                environment=settings.PUSH_ENVIRONMENT,
                providers=sorted(providers.keys()),
            )
    try:
        yield
    finally:
        if push_worker_task is not None:
            push_worker_task.cancel()
            try:
                await push_worker_task
            except asyncio.CancelledError:
                pass
        if fcm_adapter is not None:
            try:
                await fcm_adapter.aclose()
            except Exception:
                pass
        if web_push_adapter is not None:
            try:
                await web_push_adapter.aclose()
            except Exception:
                pass
        if watchdog_task is not None:
            watchdog_task.cancel()
            try:
                await watchdog_task
            except asyncio.CancelledError:
                pass
        await ws_manager.stop_redis_listener()
        logger.info("Reisen backend shutting down")


app = FastAPI(
    title="Reisen API",
    description=(
        "Backend API for the Reisen bike ride-hailing platform.\n\n"
        "Provides endpoints for Passengers, Captains, and Administrators."
    ),
    version="1.0.0",
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url="/api/redoc" if not settings.is_production else None,
    openapi_url="/api/openapi.json" if not settings.is_production else None,
    lifespan=lifespan,
)

# ─── Middleware ────────────────────────────────────────────────────────────────

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ──────────────────────────────────────────────────────────────────

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


# ─── Global error handlers ────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal error occurred. Please try again later."},
    )


@app.get("/health", tags=["Health"])
async def health_check():
    """Simple liveness check endpoint for load balancers."""
    return {"status": "ok", "environment": settings.ENVIRONMENT}


@app.get("/health/ready", tags=["Health"])
async def readiness_check(
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Readiness probe checking async DB, Redis, SMS provider, and Maps provider."""
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    redis_status = "ok"
    try:
        await redis.ping()
    except Exception:
        redis_status = "error"

    otp_summary = NotificationOTPService.status_summary()
    sms_ready = bool(otp_summary["ready"]) if settings.is_production else True

    try:
        maps_summary = await get_maps_health_summary(redis)
        maps_provider = maps_summary["provider"]
        maps_ready = bool(
            maps_summary["ready"]
            and (not settings.is_production or maps_summary["tile_configured"])
        )
    except Exception:
        maps_provider = "unconfigured"
        maps_ready = False

    overall = (
        "ok"
        if (db_status == "ok" and redis_status == "ok" and sms_ready and maps_ready)
        else "degraded"
    )
    payload = {
        "status": overall,
        "database": db_status,
        "redis": redis_status,
        "otp_provider": otp_summary["otp_provider"],
        "otp_enabled": otp_summary["otp_enabled"],
        "dlt_configured": otp_summary["dlt_configured"],
        "sms_provider": otp_summary["otp_provider"],
        "sms_ready": sms_ready,
        "maps_provider": maps_provider,
    }
    code = status.HTTP_200_OK if overall == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload)
