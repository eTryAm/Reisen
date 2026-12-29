"""
Stage 2A tests: provider-agnostic push models, FCM HTTP v1 adapter (mocked),
SSRF/payload sanitization, durable outbox worker, subscription isolation APIs,
logout revocation, WebSocket Origin validation, and secret/log leakage guards.
"""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import time
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import delete, event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import structlog

from app.core.config import Settings, validate_production_settings
from app.core.database import Base
from app.core.security import create_access_token, create_refresh_token
from app.main import app as fastapi_app
from app.models.notification import Notification, NotificationTemplate
from app.models.push_notification import (
    DeliveryStatus,
    NotificationDelivery,
    PushSubscription,
)
from app.models.user import User, UserType
from app.services.push import (
    CAPTAIN_ANDROID_PACKAGE,
    CUSTOMER_ANDROID_PACKAGE,
    DeliveryOutcome,
    DeliveryResult,
    FcmHttpV1Adapter,
    PushMessage,
    PushOutboxWorker,
    enqueue_push_deliveries,
    hash_push_token,
    sanitize_push_payload,
    validate_web_push_endpoint,
)
from app.schemas.push_notification import PushSubscriptionCreate
from app.services.push.fcm_adapter import validate_fcm_service_account_json
from app.services.push.service import register_or_refresh_subscription

# Synthetic test-only tokens and secrets (never real credentials).
SYNTH_CAP_TOKEN = "fcm_synth_captain_token_abcdefghijklmnopqrstuvwxyz_0123456789"
SYNTH_CUST_TOKEN = "fcm_synth_customer_token_abcdefghijklmnopqrstuvwxyz_9876543210"
SYNTH_BEARER = "synth_oauth_bearer_token_never_log_this_value_12345"


def _make_settings(**overrides: Any) -> Settings:
    base = {
        "ENVIRONMENT": "testing",
        "SECRET_KEY": "x" * 48,
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "FCM_ENABLED": True,
        "WEB_PUSH_ENABLED": False,
        "PUSH_ENVIRONMENT": "development",
        "FCM_PROJECT_ID": "reisen-test-proj",
        "PUSH_ALLOWED_CUSTOMER_ORIGINS": "https://reisen.youthempowerment.in",
        "PUSH_ALLOWED_CAPTAIN_ORIGINS": "https://captain.reisen.youthempowerment.in",
        "CORS_ORIGINS": "https://reisen.youthempowerment.in,https://captain.reisen.youthempowerment.in",
    }
    base.update(overrides)
    return Settings(**base)


async def _create_user(db: AsyncSession, user_type: UserType, suffix: str) -> User:
    u = User(
        mobile_number=f"9{suffix[:9].ljust(9, '0')}",
        user_type=user_type,
        is_active=True,
        is_verified=True,
    )
    db.add(u)
    await db.flush()
    await db.refresh(u)
    return u


def _auth_header(user: User) -> dict[str, str]:
    tok = create_access_token(
        subject=str(user.id),
        extra_claims={"user_type": user.user_type.value},
    )
    return {"Authorization": f"Bearer {tok}"}


# ─── Unit Tests: SSRF Validator & Payload Sanitizer ───────────────────────────


@pytest.mark.parametrize(
    "valid_url",
    [
        "https://fcm.googleapis.com/fcm/send/abc123",
        "https://android.googleapis.com/gcm/send/xyz456",
        "https://updates.push.services.mozilla.com/wpush/v2/token123",
        "https://web.push.apple.com/token123",
        "https://wns2-bl2p.notify.windows.com/w/?token=abc",
        "https://fcm.googleapis.com:443/fcm/send/abc123",
    ],
)
def test_validate_web_push_endpoint_allows_trusted_push_services(valid_url: str):
    assert validate_web_push_endpoint(valid_url) == valid_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://fcm.googleapis.com:8443/fcm/send/abc",
        "https://user:pass@fcm.googleapis.com/fcm/send/abc",
        "https://127.0.0.1/push",
        "https://169.254.169.254/latest/meta-data/",
        "https://[::1]/push",
        "https://localhost/push",
        "https://evil.example.com/push",
        "https://fcm.googleapis.com.evil.com/push",
        "https://fcm.googleapis.com/",
        "https://fcm.googleapis.com/push\nheader",
    ],
)
def test_validate_web_push_endpoint_blocks_ssrf(bad_url: str):
    with pytest.raises(ValueError):
        validate_web_push_endpoint(bad_url)


def test_sanitize_push_payload_strips_secrets_and_pii():
    dirty = {
        "title": "Captain Arrived",
        "body": "Share your PIN in the app",
        "route": "/ride",
        "otp": "1234",
        "start_otp": "5678",
        "passenger_phone": "9876543210",
        "mobile_number": "9876543210",
        "access_token": "secret",
        "nested": {"pin": "9999", "request_id": "abc"},
    }
    clean = sanitize_push_payload(dirty)
    assert clean == {
        "title": "Captain Arrived",
        "body": "Share your PIN in the app",
        "route": "/ride",
        "nested": {"request_id": "abc"},
    }


def test_validate_production_settings_requires_fcm_creds_only_when_enabled():
    disabled = _make_settings(ENVIRONMENT="production", FCM_ENABLED=False, FCM_SERVICE_ACCOUNT_JSON="")
    # Should not complain about FCM creds when disabled (only maps/otp checks if unset)
    try:
        validate_production_settings(disabled)
    except RuntimeError as exc:
        assert "FCM_SERVICE_ACCOUNT_JSON" not in str(exc)

    enabled_missing = _make_settings(
        ENVIRONMENT="production",
        FCM_ENABLED=True,
        FCM_SERVICE_ACCOUNT_JSON="",
        GEOAPIFY_API_KEY="real_geo_key_value_1234567890",
        OPENROUTESERVICE_API_KEY="real_ors_key_value_1234567890",
        MAP_TILE_URL="https://maps.geoapify.com/v1/tile/{z}/{x}/{y}.png?apiKey=realkey",
    )
    with pytest.raises(RuntimeError, match="FCM_SERVICE_ACCOUNT_JSON"):
        validate_production_settings(enabled_missing)


# ─── Unit Tests: Mocked FCM HTTP v1 Adapter ───────────────────────────────────


@pytest.mark.asyncio
async def test_fcm_adapter_success_and_token_caching():
    token_calls = 0
    captured_requests: list[httpx.Request] = []

    async def fake_token_provider():
        nonlocal token_calls
        token_calls += 1
        return SYNTH_BEARER, time.time() + 3600

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(200, json={"name": "projects/reisen-test-proj/messages/msg-1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = FcmHttpV1Adapter(
            project_id="reisen-test-proj",
            token_provider=fake_token_provider,
            http_client=client,
        )
        msg = PushMessage(
            token=SYNTH_CAP_TOKEN,
            title="New Bike Ride",
            body="Locality A -> Locality B",
            data={"event_type": "new_ride_offer", "amount": "55"},
            priority="high",
            ttl_seconds=90,
            collapse_tag="ride-offer:123",
        )
        res1 = await adapter.send(msg)
        res2 = await adapter.send(msg)

    assert res1.outcome == DeliveryOutcome.provider_accepted
    assert res1.provider_message_id == "projects/reisen-test-proj/messages/msg-1"
    assert res1.http_status == 200
    assert res2.outcome == DeliveryOutcome.provider_accepted
    assert token_calls == 1  # Bearer cached across sends

    sent_body = json.loads(captured_requests[0].content.decode("utf-8"))
    assert "notification" not in sent_body["message"]  # Strictly data-only
    assert sent_body["message"]["android"]["priority"] == "HIGH"
    assert sent_body["message"]["android"]["ttl"] == "90s"
    assert sent_body["message"]["android"]["collapse_key"] == "ride-offer:123"
    assert sent_body["message"]["data"]["title"] == "New Bike Ride"
    assert sent_body["message"]["data"]["tag"] == "ride-offer:123"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code,json_body,expected_outcome,expected_revoke,expected_code",
    [
        (
            404,
            {"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}},
            DeliveryOutcome.permanent_invalid,
            True,
            "UNREGISTERED",
        ),
        (
            403,
            {"error": {"status": "PERMISSION_DENIED", "details": [{"errorCode": "SENDER_ID_MISMATCH"}]}},
            DeliveryOutcome.permanent_invalid,
            True,
            "SENDER_ID_MISMATCH",
        ),
        (
            400,
            {
                "error": {
                    "status": "INVALID_ARGUMENT",
                    "message": "The registration token is not a valid FCM registration token",
                    "details": [{"errorCode": "INVALID_ARGUMENT"}],
                }
            },
            DeliveryOutcome.permanent_invalid,
            True,
            "INVALID_ARGUMENT",
        ),
        (
            400,
            {
                "error": {
                    "status": "INVALID_ARGUMENT",
                    "message": "Invalid ttl format",
                    "details": [{"errorCode": "INVALID_ARGUMENT"}],
                }
            },
            DeliveryOutcome.config_error,
            False,
            "INVALID_ARGUMENT",
        ),
        (
            401,
            {"error": {"status": "UNAUTHENTICATED", "message": "Bad auth"}},
            DeliveryOutcome.config_error,
            False,
            "UNAUTHENTICATED",
        ),
        (
            429,
            {"error": {"status": "RESOURCE_EXHAUSTED", "details": [{"errorCode": "QUOTA_EXCEEDED"}]}},
            DeliveryOutcome.transient_retry,
            False,
            "QUOTA_EXCEEDED",
        ),
        (
            503,
            {"error": {"status": "UNAVAILABLE", "details": [{"errorCode": "UNAVAILABLE"}]}},
            DeliveryOutcome.transient_retry,
            False,
            "UNAVAILABLE",
        ),
    ],
)
async def test_fcm_adapter_error_classification(
    status_code, json_body, expected_outcome, expected_revoke, expected_code
):
    async def fake_token():
        return SYNTH_BEARER, time.time() + 3600

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=json_body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = FcmHttpV1Adapter(
            project_id="reisen-test-proj",
            token_provider=fake_token,
            http_client=client,
        )
        res = await adapter.send(PushMessage(token=SYNTH_CAP_TOKEN, title="t", body="b"))

    assert res.outcome == expected_outcome
    assert res.revoke_subscription is expected_revoke
    assert res.error_code == expected_code


@pytest.mark.asyncio
async def test_fcm_adapter_timeout_retries():
    async def fake_token():
        return SYNTH_BEARER, time.time() + 3600

    def handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = FcmHttpV1Adapter(
            project_id="reisen-test-proj",
            token_provider=fake_token,
            http_client=client,
        )
        res = await adapter.send(PushMessage(token=SYNTH_CAP_TOKEN, title="t", body="b"))

    assert res.outcome == DeliveryOutcome.transient_retry
    assert res.error_code == "timeout"
    assert res.revoke_subscription is False


# ─── Integration Tests: Outbox Worker, Idempotency, Retry, Expiry, Leases ─────


@pytest_asyncio.fixture
async def worker_session_factory(tmp_path):
    db_file = tmp_path / "push_worker_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[
                User.__table__,
                NotificationTemplate.__table__,
                Notification.__table__,
                PushSubscription.__table__,
                NotificationDelivery.__table__,
            ],
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


class _FakeProvider:
    def __init__(self, handler):
        self._handler = handler
        self.calls: list[PushMessage] = []

    async def send(self, message: PushMessage) -> DeliveryResult:
        self.calls.append(message)
        return await self._handler(message)


@pytest.mark.asyncio
async def test_outbox_worker_idempotency_success_expiry_retry_revoke_and_env(
    worker_session_factory,
):
    cfg = _make_settings(PUSH_ENVIRONMENT="preview", FCM_ENABLED=True)
    now = datetime.now(timezone.utc)

    async with worker_session_factory() as db:
        cap = await _create_user(db, UserType.captain, "111111111")
        sub = await register_or_refresh_subscription(
            db,
            user=cap,
            payload=PushSubscriptionCreate(
                provider="fcm",
                platform="android_twa_fcm",
                android_package=CAPTAIN_ANDROID_PACKAGE,
                endpoint_or_token=SYNTH_CAP_TOKEN,
            ),
            settings=cfg,
        )

        # Idempotent duplicate enqueue -> only 1 row
        c1 = await enqueue_push_deliveries(
            db,
            user_ids=[cap.id],
            app_scope="captain",
            event_type="new_ride_offer",
            idempotency_key="offer:dup-1",
            collapse_tag="ride-offer:dup-1",
            payload={"title": "Offer", "body": "Area", "otp": "9999"},
            expires_at=now + timedelta(minutes=2),
            settings=cfg,
        )
        c2 = await enqueue_push_deliveries(
            db,
            user_ids=[cap.id],
            app_scope="captain",
            event_type="new_ride_offer",
            idempotency_key="offer:dup-1",
            collapse_tag="ride-offer:dup-1",
            payload={"title": "Offer", "body": "Area"},
            expires_at=now + timedelta(minutes=2),
            settings=cfg,
        )
        # Already-expired delivery -> skipped without calling provider
        await enqueue_push_deliveries(
            db,
            user_ids=[cap.id],
            app_scope="captain",
            event_type="new_ride_offer",
            idempotency_key="offer:expired-1",
            collapse_tag="ride-offer:expired-1",
            payload={"title": "Old", "body": "Expired"},
            expires_at=now - timedelta(seconds=5),
            settings=cfg,
        )
        # Feature flag off -> returns 0 cleanly
        disabled_cfg = _make_settings(PUSH_ENVIRONMENT="preview", FCM_ENABLED=False)
        c_off = await enqueue_push_deliveries(
            db,
            user_ids=[cap.id],
            app_scope="captain",
            event_type="test",
            idempotency_key="offer:disabled-1",
            collapse_tag="test",
            payload={"title": "No", "body": "No"},
            expires_at=now + timedelta(minutes=2),
            settings=disabled_cfg,
        )
        # Stale processing lease -> must recover
        stale = NotificationDelivery(
            subscription_id=sub.id,
            user_id=cap.id,
            app_scope="captain",
            environment="preview",
            event_type="lifecycle",
            idempotency_key="lease:1",
            collapse_tag="lease:1",
            priority="normal",
            payload_json={"title": "Lease", "body": "Recovered"},
            status=DeliveryStatus.processing.value,
            attempt_count=0,
            max_attempts=3,
            next_attempt_at=now - timedelta(seconds=10),
            expires_at=now + timedelta(minutes=5),
            locked_at=now - timedelta(seconds=120),
            locked_by="dead-worker",
        )
        # Different environment row -> must NOT be claimed by preview worker
        prod_row = NotificationDelivery(
            subscription_id=sub.id,
            user_id=cap.id,
            app_scope="captain",
            environment="production",
            event_type="lifecycle",
            idempotency_key="prod:isolated-1",
            collapse_tag="prod:1",
            priority="high",
            payload_json={"title": "Prod", "body": "Should stay pending"},
            status=DeliveryStatus.pending.value,
            attempt_count=0,
            max_attempts=3,
            next_attempt_at=now - timedelta(seconds=1),
            expires_at=now + timedelta(minutes=5),
        )
        db.add_all([stale, prod_row])
        await db.commit()

    assert c1 == 1
    assert c2 == 0
    assert c_off == 0

    async def ok_handler(msg: PushMessage) -> DeliveryResult:
        assert "otp" not in msg.data
        assert msg.data.get("app_scope") == "captain"
        return DeliveryResult(
            outcome=DeliveryOutcome.provider_accepted,
            provider_message_id="projects/p/messages/ok-1",
            http_status=200,
        )

    fake_fcm = _FakeProvider(ok_handler)
    worker = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={"fcm": fake_fcm},
        worker_id="worker-1",
        environment="preview",
        batch_size=20,
        max_concurrency=2,
        lease_seconds=60,
    )

    with structlog.testing.capture_logs() as logs:
        stats = await worker.process_once()

    assert stats["recovered"] == 1
    assert stats["provider_accepted"] == 2  # offer:dup-1 + lease:1
    assert stats["expired_before_claim"] == 1  # offer:expired-1 expired prior to claiming
    assert len(fake_fcm.calls) == 2

    # Ensure raw token and bearer never appeared in logs
    serialized_logs = json.dumps(logs)
    assert SYNTH_CAP_TOKEN not in serialized_logs
    assert SYNTH_BEARER not in serialized_logs

    async with worker_session_factory() as db:
        prod_check = (
            await db.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.idempotency_key == "prod:isolated-1"
                )
            )
        ).scalar_one()
        assert prod_check.status == DeliveryStatus.pending.value


@pytest.mark.asyncio
async def test_outbox_worker_transient_retry_and_permanent_revoke(worker_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="development", FCM_ENABLED=True)
    now = datetime.now(timezone.utc)

    async with worker_session_factory() as db:
        cap = await _create_user(db, UserType.captain, "222222222")
        sub = await register_or_refresh_subscription(
            db,
            user=cap,
            payload=PushSubscriptionCreate(
                provider="fcm",
                platform="android_twa_fcm",
                android_package=CAPTAIN_ANDROID_PACKAGE,
                endpoint_or_token=SYNTH_CAP_TOKEN,
            ),
            settings=cfg,
        )
        await enqueue_push_deliveries(
            db,
            user_ids=[cap.id],
            app_scope="captain",
            event_type="new_ride_offer",
            idempotency_key="offer:retry-1",
            collapse_tag="ride-offer:retry-1",
            payload={"title": "Offer", "body": "Area"},
            expires_at=now + timedelta(minutes=2),
            max_attempts=3,
            settings=cfg,
        )
        await db.commit()
        sub_id = sub.id

    step = {"mode": "transient"}

    async def dynamic_handler(_msg: PushMessage) -> DeliveryResult:
        if step["mode"] == "transient":
            return DeliveryResult(
                outcome=DeliveryOutcome.transient_retry,
                http_status=503,
                error_code="UNAVAILABLE",
            )
        return DeliveryResult(
            outcome=DeliveryOutcome.permanent_invalid,
            http_status=404,
            error_code="UNREGISTERED",
            revoke_subscription=True,
        )

    worker = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={"fcm": _FakeProvider(dynamic_handler)},
        worker_id="w-retry",
        environment="development",
    )

    stats1 = await worker.process_once()
    assert stats1["retrying"] == 1

    # Advance past retry backoff to trigger permanent failure -> revoke subscription
    async with worker_session_factory() as db:
        d = (
            await db.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.idempotency_key == "offer:retry-1"
                )
            )
        ).scalar_one()
        assert d.attempt_count == 1
        d.next_attempt_at = now - timedelta(seconds=1)
        await db.commit()

    step["mode"] = "gone"
    stats2 = await worker.process_once()
    assert stats2["failed"] == 1

    async with worker_session_factory() as db:
        s = (await db.execute(select(PushSubscription).where(PushSubscription.id == sub_id))).scalar_one()
        assert s.is_active is False
        assert s.revocation_reason == "UNREGISTERED"


@pytest.mark.asyncio
async def test_outbox_worker_bounded_concurrency(worker_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="development", FCM_ENABLED=True)
    now = datetime.now(timezone.utc)

    async with worker_session_factory() as db:
        cap = await _create_user(db, UserType.captain, "333333333")
        await register_or_refresh_subscription(
            db,
            user=cap,
            payload=PushSubscriptionCreate(
                provider="fcm",
                platform="android_twa_fcm",
                android_package=CAPTAIN_ANDROID_PACKAGE,
                endpoint_or_token=SYNTH_CAP_TOKEN,
            ),
            settings=cfg,
        )
        for i in range(5):
            await enqueue_push_deliveries(
                db,
                user_ids=[cap.id],
                app_scope="captain",
                event_type="lifecycle",
                idempotency_key=f"conc:{i}",
                collapse_tag=f"conc:{i}",
                payload={"title": "Hi", "body": str(i)},
                expires_at=now + timedelta(minutes=2),
                settings=cfg,
            )
        await db.commit()

    in_flight = 0
    max_seen = 0

    async def slow_handler(_msg: PushMessage) -> DeliveryResult:
        nonlocal in_flight, max_seen
        in_flight += 1
        max_seen = max(max_seen, in_flight)
        await asyncio.sleep(0.03)
        in_flight -= 1
        return DeliveryResult(outcome=DeliveryOutcome.provider_accepted, http_status=200)

    worker = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={"fcm": _FakeProvider(slow_handler)},
        worker_id="w-conc",
        environment="development",
        max_concurrency=2,
    )
    stats = await worker.process_once()
    assert stats["provider_accepted"] == 5
    assert max_seen <= 2


# ─── API Tests: Auth, Isolation, Account Switching, Logout, Redaction ─────────


@pytest.mark.asyncio
async def test_push_subscription_apis_isolation_account_switch_and_logout(client, test_db):
    p1 = await _create_user(test_db, UserType.passenger, "444444441")
    p2 = await _create_user(test_db, UserType.passenger, "444444442")
    cap = await _create_user(test_db, UserType.captain, "555555551")
    admin = await _create_user(test_db, UserType.admin, "666666661")
    await test_db.commit()

    # Precompute IDs and auth headers so rollbacks on 4xx responses or expire_all()
    # never trigger lazy attribute loads on AsyncSession.
    p1_id = p1.id
    p2_id = p2.id
    h_p1 = _auth_header(p1)
    h_p2 = _auth_header(p2)
    h_cap = _auth_header(cap)
    h_admin = _auth_header(admin)

    cfg = _make_settings(ENVIRONMENT="testing", PUSH_ENVIRONMENT="development", FCM_ENABLED=True, WEB_PUSH_ENABLED=False)

    with patch("app.api.v1.endpoints.push_notifications.get_settings", return_value=cfg):
        # Public config exposes flags only
        r_cfg = await client.get("/api/v1/notifications/push/config")
        assert r_cfg.status_code == 200
        assert r_cfg.json() == {
            "fcm_enabled": True,
            "web_push_enabled": False,
            "vapid_public_key": None,
            "environment": "development",
        }

        # Unauthenticated rejected (HTTPBearer returns 403 missing header, 401 bad token)
        r_unauth = await client.get("/api/v1/notifications/push/subscriptions/me")
        assert r_unauth.status_code == 403
        r_bad_tok = await client.get(
            "/api/v1/notifications/push/subscriptions/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert r_bad_tok.status_code == 401

        # Passenger cannot register Captain package
        r_cross = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers=h_p1,
            json={
                "provider": "fcm",
                "platform": "android_twa_fcm",
                "android_package": CAPTAIN_ANDROID_PACKAGE,
                "endpoint_or_token": SYNTH_CUST_TOKEN,
            },
        )
        assert r_cross.status_code == 403

        # Captain cannot register Customer package
        r_cross2 = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers=h_cap,
            json={
                "provider": "fcm",
                "platform": "android_twa_fcm",
                "android_package": CUSTOMER_ANDROID_PACKAGE,
                "endpoint_or_token": SYNTH_CAP_TOKEN,
            },
        )
        assert r_cross2.status_code == 403

        # Admin rejected for ride push scope
        r_admin = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers=h_admin,
            json={
                "provider": "fcm",
                "platform": "android_twa_fcm",
                "android_package": CUSTOMER_ANDROID_PACKAGE,
                "endpoint_or_token": SYNTH_CUST_TOKEN,
            },
        )
        assert r_admin.status_code == 403

        # Disallowed Origin rejected
        r_bad_origin = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers={**h_p1, "Origin": "https://evil.example.com"},
            json={
                "provider": "fcm",
                "platform": "android_twa_fcm",
                "android_package": CUSTOMER_ANDROID_PACKAGE,
                "endpoint_or_token": SYNTH_CUST_TOKEN,
            },
        )
        assert r_bad_origin.status_code == 403

        # Deferred Web Push returns 503
        r_wp = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers=h_p1,
            json={
                "provider": "web_push",
                "platform": "web",
                "endpoint_or_token": "https://fcm.googleapis.com/fcm/send/abc123456789012345",
                "p256dh": "synthetic_p256dh_key",
                "auth_secret": "synthetic_auth_key",
            },
        )
        assert r_wp.status_code == 503

        # Valid Customer registration
        r_ok = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers={**h_p1, "Origin": "https://reisen.youthempowerment.in"},
            json={
                "provider": "fcm",
                "platform": "android_twa_fcm",
                "android_package": CUSTOMER_ANDROID_PACKAGE,
                "endpoint_or_token": SYNTH_CUST_TOKEN,
                "app_version": "1.0.0",
            },
        )
        assert r_ok.status_code == 200
        sub_id = r_ok.json()["id"]
        assert SYNTH_CUST_TOKEN not in r_ok.text

        # Listing redacts raw token
        r_list = await client.get(
            "/api/v1/notifications/push/subscriptions/me",
            headers=h_p1,
        )
        assert r_list.status_code == 200
        assert len(r_list.json()) == 1
        assert SYNTH_CUST_TOKEN not in r_list.text
        assert r_list.json()[0]["token_fingerprint"] == hash_push_token(SYNTH_CUST_TOKEN)[:12]

        # p2 cannot delete p1's subscription
        r_steal_del = await client.delete(
            f"/api/v1/notifications/push/subscriptions?subscription_id={sub_id}",
            headers=h_p2,
        )
        assert r_steal_del.status_code == 204
        check_p1 = (
            await test_db.execute(select(PushSubscription).where(PushSubscription.id == UUID(sub_id)))
        ).scalar_one()
        assert check_p1.is_active is True

        # Enqueue a pending delivery for p1, then switch same device token to p2
        await enqueue_push_deliveries(
            test_db,
            user_ids=[p1_id],
            app_scope="customer",
            event_type="test",
            idempotency_key="switch:pending",
            collapse_tag="switch:1",
            payload={"title": "Hi p1", "body": "Before switch"},
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            settings=cfg,
        )
        await test_db.commit()

        r_switch = await client.post(
            "/api/v1/notifications/push/subscriptions",
            headers=h_p2,
            json={
                "provider": "fcm",
                "platform": "android_twa_fcm",
                "android_package": CUSTOMER_ANDROID_PACKAGE,
                "endpoint_or_token": SYNTH_CUST_TOKEN,
            },
        )
        assert r_switch.status_code == 200
        assert r_switch.json()["id"] == sub_id

        test_db.expire_all()
        switched_sub = (
            await test_db.execute(select(PushSubscription).where(PushSubscription.id == UUID(sub_id)))
        ).scalar_one()
        assert switched_sub.user_id == p2_id
        pending_deliv = (
            await test_db.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.idempotency_key == "switch:pending"
                )
            )
        ).scalar_one()
        assert pending_deliv.status == DeliveryStatus.cancelled.value

        # Test push endpoint allowed in development
        r_test = await client.post(
            "/api/v1/notifications/push/subscriptions/test",
            headers=h_p2,
            json={"title": "Hello", "body": "Test"},
        )
        assert r_test.status_code == 200
        assert r_test.json()["enqueued_count"] == 1

        # Logout with push_token deactivates p2's subscription
        rt = create_refresh_token(subject=str(p2_id))
        r_logout = await client.post(
            "/api/v1/auth/logout",
            headers=h_p2,
            json={"refresh_token": rt, "push_token": SYNTH_CUST_TOKEN},
        )
        assert r_logout.status_code == 200
        test_db.expire_all()
        after_logout = (
            await test_db.execute(select(PushSubscription).where(PushSubscription.id == UUID(sub_id)))
        ).scalar_one()
        assert after_logout.is_active is False
        assert after_logout.revocation_reason == "logout"
        assert after_logout.endpoint_or_token is None

    # Test push endpoint disabled in production
    prod_cfg = _make_settings(ENVIRONMENT="production", PUSH_ENVIRONMENT="production")
    with patch("app.api.v1.endpoints.push_notifications.get_settings", return_value=prod_cfg):
        r_prod_test = await client.post(
            "/api/v1/notifications/push/subscriptions/test",
            headers=h_p2,
            json={"title": "Hello", "body": "Test"},
        )
        assert r_prod_test.status_code == 403


# ─── Retention, Fencing, Crash Bounds, Transient Failures & Isolation ────────


@pytest.mark.asyncio
async def test_fk_retention_user_and_subscription_deletion_and_prune_guard(worker_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="development", FCM_ENABLED=True)
    now = datetime.now(timezone.utc)
    old_time = now - timedelta(days=120)

    async with worker_session_factory() as db:
        p = await _create_user(db, UserType.passenger, "777777001")
        sub = await register_or_refresh_subscription(
            db,
            user=p,
            payload=PushSubscriptionCreate(
                provider="fcm",
                platform="android_twa_fcm",
                android_package=CUSTOMER_ANDROID_PACKAGE,
                endpoint_or_token=SYNTH_CUST_TOKEN,
            ),
            settings=cfg,
        )
        await enqueue_push_deliveries(
            db,
            user_ids=[p.id],
            app_scope="customer",
            event_type="ride_accepted",
            idempotency_key="ret:hist-1",
            collapse_tag="ride:ret-1",
            payload={"title": "Accepted", "body": "Historical"},
            expires_at=now + timedelta(minutes=5),
            settings=cfg,
        )
        await db.commit()
        p_id, sub_id = p.id, sub.id
        expected_fp = hash_push_token(SYNTH_CUST_TOKEN)[:12]

    # Revoke subscription; active (pending) delivery must protect it from pruning
    async with worker_session_factory() as db:
        sub_row = (await db.execute(select(PushSubscription).where(PushSubscription.id == sub_id))).scalar_one()
        sub_row.is_active = False
        sub_row.endpoint_or_token = None
        sub_row.revoked_at = old_time
        await db.commit()

    worker = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={},
        worker_id="w-prune",
        environment="development",
    )
    async with worker_session_factory() as db:
        pruned_blocked = await worker.prune_old_records(db, now_utc=now)
        await db.commit()
        assert pruned_blocked["deleted_subscriptions"] == 0

    # Mark delivery terminal (younger than 30d) so subscription CAN be pruned while preserving delivery
    async with worker_session_factory() as db:
        d = (await db.execute(select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "ret:hist-1"))).scalar_one()
        d.status = DeliveryStatus.provider_accepted.value
        await db.commit()

    async with worker_session_factory() as db:
        pruned = await worker.prune_old_records(db, delivery_retention_days=30, revoked_subscription_days=90, now_utc=now)
        await db.commit()
        assert pruned["deleted_subscriptions"] == 1
        assert pruned["deleted_deliveries"] == 0

    # Delivery survives subscription deletion with NULL subscription_id and intact audit snapshots
    async with worker_session_factory() as db:
        d = (await db.execute(select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "ret:hist-1"))).scalar_one()
        assert d.subscription_id is None
        assert d.user_id == p_id
        assert d.provider == "fcm"
        assert d.token_fingerprint == expected_fp

    # Hard-deleting the user sets delivery.user_id = NULL without deleting the historical delivery
    async with worker_session_factory() as db:
        await db.execute(delete(User).where(User.id == p_id))
        await db.commit()

    async with worker_session_factory() as db:
        d = (await db.execute(select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "ret:hist-1"))).scalar_one()
        assert d.user_id is None
        assert d.subscription_id is None
        assert d.status == DeliveryStatus.provider_accepted.value


@pytest.mark.asyncio
async def test_worker_lease_fencing_and_crash_attempt_bounds(worker_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="development", FCM_ENABLED=True)
    now = datetime.now(timezone.utc)

    async with worker_session_factory() as db:
        cap = await _create_user(db, UserType.captain, "777777002")
        sub = await register_or_refresh_subscription(
            db,
            user=cap,
            payload=PushSubscriptionCreate(
                provider="fcm",
                platform="android_twa_fcm",
                android_package=CAPTAIN_ANDROID_PACKAGE,
                endpoint_or_token=SYNTH_CAP_TOKEN,
            ),
            settings=cfg,
        )
        await enqueue_push_deliveries(
            db,
            user_ids=[cap.id],
            app_scope="captain",
            event_type="new_ride_offer",
            idempotency_key="fence:1",
            collapse_tag="fence:1",
            payload={"title": "Offer", "body": "Test"},
            expires_at=now + timedelta(minutes=5),
            max_attempts=2,
            settings=cfg,
        )
        await db.commit()
        sub_id = sub.id

    w_a = PushOutboxWorker(
        session_factory=worker_session_factory, providers={}, worker_id="w-a", environment="development", lease_seconds=30
    )
    w_b = PushOutboxWorker(
        session_factory=worker_session_factory, providers={}, worker_id="w-b", environment="development", lease_seconds=30
    )

    # Worker A claims attempt 1; concurrent claim by Worker B sees nothing
    claim_time = datetime.now(timezone.utc) + timedelta(seconds=1)
    async with worker_session_factory() as db:
        claimed_a = await w_a.claim_batch(db, now_utc=claim_time)
        claimed_b_concurrent = await w_b.claim_batch(db, now_utc=claim_time)
        await db.commit()
    assert len(claimed_a) == 1
    assert claimed_a[0]["attempt_count"] == 1
    assert claimed_b_concurrent == []

    # Simulate lease timeout and Worker B recovering + reclaiming attempt 2
    after_lease = claim_time + timedelta(seconds=60)
    async with worker_session_factory() as db:
        rec = await w_b.recover_stale_leases(db, now_utc=after_lease)
        claimed_b = await w_b.claim_batch(db, now_utc=after_lease)
        await db.commit()
    assert rec == 1
    assert len(claimed_b) == 1
    assert claimed_b[0]["attempt_count"] == 2
    assert claimed_b[0]["lease_token"] != claimed_a[0]["lease_token"]

    # Stale Worker A tries to finalize with old lease_token -> ignored, no sub side effects
    applied_stale = await w_a._finalize_delivery(
        claimed_a[0],
        status_value=DeliveryStatus.failed.value,
        now_utc=after_lease,
        error_code="UNREGISTERED",
        revoke_sub=True,
    )
    assert applied_stale is False
    async with worker_session_factory() as db:
        row = (await db.execute(select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "fence:1"))).scalar_one()
        s = (await db.execute(select(PushSubscription).where(PushSubscription.id == sub_id))).scalar_one()
        assert row.status == DeliveryStatus.processing.value
        assert row.locked_by == "w-b"
        assert s.is_active is True

    # Simulate Worker B also crashing past lease -> exhausted (attempt 2 == max_attempts 2)
    after_lease_2 = after_lease + timedelta(seconds=60)
    async with worker_session_factory() as db:
        rec2 = await w_b.recover_stale_leases(db, now_utc=after_lease_2)
        await db.commit()
    assert rec2 == 1
    async with worker_session_factory() as db:
        row = (await db.execute(select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "fence:1"))).scalar_one()
        assert row.status == DeliveryStatus.failed.value
        assert row.last_error_code == "lease_retry_exhausted"
        assert row.lease_token is None


@pytest.mark.asyncio
async def test_transient_failures_never_revoke_and_batch_isolates_exceptions(worker_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="development", FCM_ENABLED=True)
    now = datetime.now(timezone.utc)

    async with worker_session_factory() as db:
        cap = await _create_user(db, UserType.captain, "777777003")
        sub = await register_or_refresh_subscription(
            db,
            user=cap,
            payload=PushSubscriptionCreate(
                provider="fcm",
                platform="android_twa_fcm",
                android_package=CAPTAIN_ANDROID_PACKAGE,
                endpoint_or_token=SYNTH_CAP_TOKEN,
            ),
            settings=cfg,
        )
        for i in range(12):
            await enqueue_push_deliveries(
                db,
                user_ids=[cap.id],
                app_scope="captain",
                event_type="lifecycle",
                idempotency_key=f"tr:{i}",
                collapse_tag=f"tr:{i}",
                payload={"title": "T", "body": str(i)},
                expires_at=now + timedelta(minutes=5),
                max_attempts=1,
                settings=cfg,
            )
        await db.commit()
        sub_id = sub.id

    async def transient_handler(_msg: PushMessage) -> DeliveryResult:
        return DeliveryResult(outcome=DeliveryOutcome.transient_retry, http_status=503, error_code="UNAVAILABLE")

    worker = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={"fcm": _FakeProvider(transient_handler)},
        worker_id="w-tr",
        environment="development",
        batch_size=20,
    )
    stats = await worker.process_once()
    assert stats["claimed"] == 12
    async with worker_session_factory() as db:
        s = (await db.execute(select(PushSubscription).where(PushSubscription.id == sub_id))).scalar_one()
        assert s.is_active is True  # NEVER revoked by transient failures
        assert s.failure_count == 12
        assert s.last_failure_at is not None

    # Exception isolation + permanent revoke cancels remaining queued deliveries
    async with worker_session_factory() as db:
        for key in ("iso:boom", "iso:ok"):
            await enqueue_push_deliveries(
                db,
                user_ids=[cap.id],
                app_scope="captain",
                event_type="lifecycle",
                idempotency_key=key,
                collapse_tag=key,
                payload={"title": "Iso", "body": key},
                expires_at=now + timedelta(minutes=5),
                settings=cfg,
            )
        await db.commit()

    async def flaky_handler(msg: PushMessage) -> DeliveryResult:
        if msg.collapse_tag == "iso:boom":
            raise RuntimeError("boom")
        return DeliveryResult(outcome=DeliveryOutcome.provider_accepted, http_status=200)

    w_iso = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={"fcm": _FakeProvider(flaky_handler)},
        worker_id="w-iso",
        environment="development",
    )
    iso_stats = await w_iso.process_once()
    assert iso_stats["provider_accepted"] == 1
    assert iso_stats["failed"] == 1

    # Permanent invalidation cancels other queued deliveries for that subscription
    async with worker_session_factory() as db:
        for key in ("perm:1", "perm:2"):
            await enqueue_push_deliveries(
                db,
                user_ids=[cap.id],
                app_scope="captain",
                event_type="lifecycle",
                idempotency_key=key,
                collapse_tag=key,
                payload={"title": "P", "body": key},
                expires_at=now + timedelta(minutes=5),
                settings=cfg,
            )
        await db.commit()

    async def unregistered_handler(_msg: PushMessage) -> DeliveryResult:
        return DeliveryResult(
            outcome=DeliveryOutcome.permanent_invalid,
            http_status=404,
            error_code="UNREGISTERED",
            revoke_subscription=True,
        )

    w_perm = PushOutboxWorker(
        session_factory=worker_session_factory,
        providers={"fcm": _FakeProvider(unregistered_handler)},
        worker_id="w-perm",
        environment="development",
        batch_size=1,
    )
    await w_perm.process_once()
    async with worker_session_factory() as db:
        s = (await db.execute(select(PushSubscription).where(PushSubscription.id == sub_id))).scalar_one()
        assert s.is_active is False
        assert s.endpoint_or_token is None
        rows = (
            await db.execute(
                select(NotificationDelivery).where(NotificationDelivery.idempotency_key.in_(["perm:1", "perm:2"]))
            )
        ).scalars().all()
        statuses = sorted(r.status for r in rows)
        assert statuses == [DeliveryStatus.cancelled.value, DeliveryStatus.failed.value]


@pytest.mark.asyncio
async def test_fcm_adapter_401_refresh_retry_shared_client_and_edge_cases():
    calls = 0

    async def rotating_token():
        nonlocal calls
        calls += 1
        return f"tok-{calls}", time.time() + 3600

    seen_auth: list[str] = []

    def handler_recover(req: httpx.Request) -> httpx.Response:
        seen_auth.append(req.headers["Authorization"])
        if len(seen_auth) == 1:
            return httpx.Response(401, json={"error": {"status": "UNAUTHENTICATED"}})
        return httpx.Response(200, text="not-json-body")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_recover)) as client:
        adapter = FcmHttpV1Adapter(
            project_id="reisen-test-proj",
            token_provider=rotating_token,
            http_client=client,
        )
        res = await adapter.send(PushMessage(token=SYNTH_CAP_TOKEN, title="t", body="b"))
    assert res.outcome == DeliveryOutcome.provider_accepted
    assert res.provider_message_id is None
    assert calls == 2
    assert seen_auth == ["Bearer tok-1", "Bearer tok-2"]

    # Persistent 401 stops after 1 retry (2 total HTTP requests) and clears cache
    calls_p = 0
    seen_p = 0

    async def always_bad_token():
        nonlocal calls_p
        calls_p += 1
        return f"bad-{calls_p}", time.time() + 3600

    def handler_401(_req: httpx.Request) -> httpx.Response:
        nonlocal seen_p
        seen_p += 1
        return httpx.Response(401, json={"error": {"status": "UNAUTHENTICATED"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_401)) as client:
        adapter_401 = FcmHttpV1Adapter(
            project_id="reisen-test-proj",
            token_provider=always_bad_token,
            http_client=client,
        )
        res_401 = await adapter_401.send(PushMessage(token=SYNTH_CAP_TOKEN, title="t", body="b"))
    assert res_401.outcome == DeliveryOutcome.config_error
    assert res_401.http_status == 401
    assert seen_p == 2
    assert adapter_401._cached_token is None

    # Shared owned AsyncClient lifecycle
    owned = FcmHttpV1Adapter(project_id="reisen-test-proj", token_provider=rotating_token)
    c1 = await owned._get_http_client()
    c2 = await owned._get_http_client()
    assert c1 is c2
    await owned.aclose()
    assert c1.is_closed

    # Malformed credentials validation
    for bad_raw in ("", "not-json", "[]", json.dumps({"type": "authorized_user"})):
        with pytest.raises(ValueError):
            validate_fcm_service_account_json(bad_raw, "reisen-test-proj")
    valid_sa = json.dumps(
        {
            "type": "service_account",
            "project_id": "reisen-test-proj",
            "client_email": "svc@reisen-test-proj.iam.gserviceaccount.com",
            "private_key": "synthetic-key-placeholder",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )
    assert validate_fcm_service_account_json(valid_sa) == "reisen-test-proj"

    # Extra HTTP statuses & network errors
    for status_code, body_text, expected in [
        (403, '{"error":{"status":"PERMISSION_DENIED"}}', DeliveryOutcome.config_error),
        (500, "non-json-500", DeliveryOutcome.transient_retry),
        (502, "bad gateway", DeliveryOutcome.transient_retry),
        (504, "gateway timeout", DeliveryOutcome.transient_retry),
        (302, "", DeliveryOutcome.config_error),
    ]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _r, sc=status_code, bt=body_text: httpx.Response(sc, text=bt))
        ) as client:
            a = FcmHttpV1Adapter(project_id="reisen-test-proj", token_provider=rotating_token, http_client=client)
            r = await a.send(PushMessage(token=SYNTH_CAP_TOKEN, title="t", body="b"))
            assert r.outcome == expected
            assert r.revoke_subscription is False

    for exc, code in [
        (httpx.ConnectTimeout("ct"), "connect_timeout"),
        (httpx.ConnectError("ce"), "network_error"),
    ]:
        def raise_exc(_r, e=exc):
            raise e
        async with httpx.AsyncClient(transport=httpx.MockTransport(raise_exc)) as client:
            a = FcmHttpV1Adapter(project_id="reisen-test-proj", token_provider=rotating_token, http_client=client)
            r = await a.send(PushMessage(token=SYNTH_CAP_TOKEN, title="t", body="b"))
            assert r.outcome == DeliveryOutcome.transient_retry
            assert r.error_code == code


def test_unsafe_production_config_fails_closed():
    base = dict(
        ENVIRONMENT="production",
        PUSH_ENVIRONMENT="production",
        SMS_PROVIDER="disabled",
        GEOAPIFY_API_KEY="real_geo_key_value_1234567890",
        OPENROUTESERVICE_API_KEY="real_ors_key_value_1234567890",
        MAP_TILE_URL="https://maps.geoapify.com/v1/tile/{z}/{x}/{y}.png?apiKey=realkey",
    )
    # Valid production config passes
    validate_production_settings(_make_settings(**base, FCM_ENABLED=False))

    # Development config allows PUSH_ENVIRONMENT=development
    validate_production_settings(
        _make_settings(ENVIRONMENT="development", PUSH_ENVIRONMENT="development", FCM_ENABLED=False)
    )

    # Production requires PUSH_ENVIRONMENT=production (fails when default 'development' or 'preview')
    for bad_push_env in ("development", "preview"):
        cfg = _make_settings(**{**base, "PUSH_ENVIRONMENT": bad_push_env, "FCM_ENABLED": False})
        with pytest.raises(RuntimeError, match="PUSH_ENVIRONMENT"):
            validate_production_settings(cfg)

    for field_name, bad_val in [
        ("PUSH_ALLOWED_CUSTOMER_ORIGINS", ""),
        ("PUSH_ALLOWED_CUSTOMER_ORIGINS", "https://*.reisen.youthempowerment.in"),
        ("PUSH_ALLOWED_CAPTAIN_ORIGINS", "http://captain.reisen.youthempowerment.in"),
        ("ADMIN_ALLOWED_ORIGINS", "https://localhost:3000"),
        ("CORS_ORIGINS", "https://127.0.0.1"),
        ("WS_ALLOW_MISSING_ORIGIN", True),
        ("FCM_SERVICE_ACCOUNT_JSON", "not-valid-json"),
    ]:
        extra = {"FCM_ENABLED": True} if field_name == "FCM_SERVICE_ACCOUNT_JSON" else {}
        cfg = _make_settings(**base, **extra, **{field_name: bad_val})
        with pytest.raises(RuntimeError):
            validate_production_settings(cfg)


@pytest.mark.asyncio
async def test_ws_default_captain_origins_transitional_compatibility(test_db):
    from app.core.database import get_db

    p = await _create_user(test_db, UserType.passenger, "888888101")
    cap = await _create_user(test_db, UserType.captain, "888888102")
    adm = await _create_user(test_db, UserType.admin, "888888103")
    await test_db.commit()

    p_tok = create_access_token(subject=str(p.id), extra_claims={"user_type": "passenger"})
    c_tok = create_access_token(subject=str(cap.id), extra_claims={"user_type": "captain"})
    a_tok = create_access_token(subject=str(adm.id), extra_claims={"user_type": "admin"})

    async def override_get_db():
        yield test_db

    # Omit PUSH_ALLOWED_* overrides to exercise actual Settings defaults
    default_prod_cfg = Settings(
        ENVIRONMENT="production",
        PUSH_ENVIRONMENT="production",
        SECRET_KEY="x" * 48,
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        FCM_ENABLED=False,
        WEB_PUSH_ENABLED=False,
    )
    fastapi_app.dependency_overrides[get_db] = override_get_db
    try:
        ws_client = TestClient(fastapi_app)
        with patch("app.api.v1.endpoints.ws.get_settings", return_value=default_prod_cfg):
            # Captain succeeds on BOTH dedicated subdomain and main domain during transition
            for origin in (
                "https://captain.reisen.youthempowerment.in",
                "https://reisen.youthempowerment.in",
            ):
                with ws_client.websocket_connect(
                    f"/api/v1/ws?token={c_tok}", headers={"Origin": origin}
                ) as ws:
                    assert ws.receive_json()["type"] == "connected"

            # Passenger and Admin remain blocked on Captain subdomain (4003)
            for tok in (p_tok, a_tok):
                with ws_client.websocket_connect(
                    f"/api/v1/ws?token={tok}",
                    headers={"Origin": "https://captain.reisen.youthempowerment.in"},
                ) as ws:
                    with pytest.raises(WebSocketDisconnect) as exc_info:
                        ws.receive_json()
                    assert exc_info.value.code == 4003
    finally:
        fastapi_app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_worker_cancels_queued_delivery_when_user_inactive_or_deleted(tmp_path):
    db_file = tmp_path / "worker_inactive_user.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[
                User.__table__,
                NotificationTemplate.__table__,
                Notification.__table__,
                PushSubscription.__table__,
                NotificationDelivery.__table__,
            ],
        )

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    cfg = _make_settings(FCM_ENABLED=True, PUSH_ENVIRONMENT="production")
    now = datetime.now(timezone.utc)
    sent_count = 0

    class _CountingProvider:
        async def send(self, message: PushMessage) -> DeliveryResult:
            nonlocal sent_count
            sent_count += 1
            return DeliveryResult(
                outcome=DeliveryOutcome.provider_accepted,
                provider_message_id="msg-1",
                http_status=200,
            )

    try:
        async with factory() as db:
            u_inact = await _create_user(db, UserType.passenger, "888888201")
            u_del = await _create_user(db, UserType.passenger, "888888202")
            await register_or_refresh_subscription(
                db,
                user=u_inact,
                payload=PushSubscriptionCreate(
                    provider="fcm",
                    platform="android_twa_fcm",
                    android_package=CUSTOMER_ANDROID_PACKAGE,
                    endpoint_or_token=SYNTH_CUST_TOKEN + "_inact",
                ),
                settings=cfg,
            )
            await register_or_refresh_subscription(
                db,
                user=u_del,
                payload=PushSubscriptionCreate(
                    provider="fcm",
                    platform="android_twa_fcm",
                    android_package=CUSTOMER_ANDROID_PACKAGE,
                    endpoint_or_token=SYNTH_CUST_TOKEN + "_del",
                ),
                settings=cfg,
            )
            await enqueue_push_deliveries(
                db,
                user_ids=[u_inact.id, u_del.id],
                app_scope="customer",
                event_type="ride_accepted",
                idempotency_key="m1:worker:inactive",
                collapse_tag="ride:m1w",
                payload={"title": "Accepted", "body": "Captain assigned"},
                expires_at=now + timedelta(minutes=2),
                settings=cfg,
            )
            # Simulate account deactivation / soft-delete while subscription row is still active
            u_inact.is_active = False
            u_del.deleted_at = now
            await db.commit()

        worker = PushOutboxWorker(
            session_factory=factory,
            providers={"fcm": _CountingProvider()},
            worker_id="w-inactive",
            environment="production",
        )
        stats = await worker.process_once()
        assert sent_count == 0
        assert stats["cancelled"] == 2

        async with factory() as db:
            rows = (await db.execute(select(NotificationDelivery))).scalars().all()
            assert len(rows) == 2
            assert all(r.status == DeliveryStatus.cancelled.value for r in rows)
            assert all(r.last_error_code == "user_inactive" for r in rows)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_ws_role_aware_origin_isolation(test_db):
    from app.core.database import get_db

    p = await _create_user(test_db, UserType.passenger, "888888001")
    cap = await _create_user(test_db, UserType.captain, "888888002")
    adm = await _create_user(test_db, UserType.admin, "888888003")
    await test_db.commit()

    p_tok = create_access_token(subject=str(p.id), extra_claims={"user_type": "passenger"})
    c_tok = create_access_token(subject=str(cap.id), extra_claims={"user_type": "captain"})
    a_tok = create_access_token(subject=str(adm.id), extra_claims={"user_type": "admin"})

    async def override_get_db():
        yield test_db

    fastapi_app.dependency_overrides[get_db] = override_get_db
    try:
        prod_cfg = _make_settings(
            ENVIRONMENT="production",
            PUSH_ALLOWED_CUSTOMER_ORIGINS="https://reisen.youthempowerment.in",
            PUSH_ALLOWED_CAPTAIN_ORIGINS="https://captain.reisen.youthempowerment.in",
            ADMIN_ALLOWED_ORIGINS="https://admin.reisen.youthempowerment.in",
        )
        ws_client = TestClient(fastapi_app)
        with patch("app.api.v1.endpoints.ws.get_settings", return_value=prod_cfg):
            # Correct role + origin pairs connect
            with ws_client.websocket_connect(
                f"/api/v1/ws?token={p_tok}",
                headers={"Origin": "https://reisen.youthempowerment.in"},
            ) as ws:
                assert ws.receive_json()["type"] == "connected"

            with ws_client.websocket_connect(
                f"/api/v1/ws?token={c_tok}",
                headers={"Origin": "https://captain.reisen.youthempowerment.in"},
            ) as ws:
                assert ws.receive_json()["type"] == "connected"

            with ws_client.websocket_connect(
                f"/api/v1/ws?token={a_tok}",
                headers={"Origin": "https://admin.reisen.youthempowerment.in"},
            ) as ws:
                assert ws.receive_json()["type"] == "connected"

            # Cross-role origins rejected with 4003
            for tok, bad_origin in [
                (p_tok, "https://captain.reisen.youthempowerment.in"),
                (c_tok, "https://reisen.youthempowerment.in"),
                (a_tok, "https://captain.reisen.youthempowerment.in"),
                (a_tok, "https://reisen.youthempowerment.in"),
            ]:
                with ws_client.websocket_connect(
                    f"/api/v1/ws?token={tok}",
                    headers={"Origin": bad_origin},
                ) as ws:
                    with pytest.raises(WebSocketDisconnect) as exc_info:
                        ws.receive_json()
                    assert exc_info.value.code == 4003
    finally:
        fastapi_app.dependency_overrides.clear()


# ─── WebSocket Origin Validation Tests ────────────────────────────────────────


def test_ws_origin_validation_production_and_testing():
    prod_cfg = _make_settings(
        ENVIRONMENT="production",
        WS_ALLOW_MISSING_ORIGIN=False,
        CORS_ORIGINS="https://reisen.youthempowerment.in,https://captain.reisen.youthempowerment.in",
    )
    tok = create_access_token(subject=str(uuid4()), extra_claims={"user_type": "captain"})
    client = TestClient(fastapi_app)

    # Production: missing Origin -> 4003
    with patch("app.api.v1.endpoints.ws.get_settings", return_value=prod_cfg):
        with client.websocket_connect(f"/api/v1/ws?token={tok}") as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4003

        # Production: untrusted Origin -> 4003
        with client.websocket_connect(
            f"/api/v1/ws?token={tok}",
            headers={"Origin": "https://evil.example.com"},
        ) as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4003

        # Production: trusted Origin proceeds past origin check (to auth DB check -> 4001)
        with client.websocket_connect(
            f"/api/v1/ws?token=invalid-token",
            headers={"Origin": "https://captain.reisen.youthempowerment.in"},
        ) as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4001

    # Testing: untrusted Origin still rejected -> 4003; missing Origin allowed (reaches auth -> 4001)
    test_cfg = _make_settings(ENVIRONMENT="testing")
    with patch("app.api.v1.endpoints.ws.get_settings", return_value=test_cfg):
        with client.websocket_connect(
            "/api/v1/ws?token=invalid-token",
            headers={"Origin": "https://evil.example.com"},
        ) as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4003

        with client.websocket_connect("/api/v1/ws?token=invalid-token") as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4001
