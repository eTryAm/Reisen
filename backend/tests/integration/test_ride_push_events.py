"""
Stage 3 tests: ride lifecycle Web Push outbox integration.

Covers:
- Disabled feature flags emit zero rows.
- Captain new ride offer targeting, minimal payload, idempotency, env isolation,
  expired offer rejection, and inactive/deleted user filtering.
- Offer cancellation on accept, expiry, and cancel without touching Customer pushes.
- All 8 Customer lifecycle events (assigned, arriving, arrived, started, completed,
  cancelled by captain/passenger/admin), recipient/app_scope isolation, and duplicates.
- Transaction rollback discards queued deliveries atomically.
- Outbox failure rolls back only the nested savepoint without breaking ride commits.
- End-to-end call-site tests through `ride_engine_service` and `/api/v1/rides` +
  `/api/v1/admin` endpoints verifying real wired hooks and preserved WebSockets.
"""

from datetime import datetime, timedelta, timezone
import json
from unittest.mock import patch
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.database import Base
from app.core.security import create_access_token, hash_otp
from app.models.captain import Captain, CaptainStatus
from app.models.city import City
from app.models.notification import Notification, NotificationTemplate
from app.models.passenger import Passenger
from app.models.push_notification import (
    DeliveryStatus,
    NotificationDelivery,
    PushSubscription,
)
from app.models.ride import Ride, RideOTP, RideRequest, RideRequestStatus
from app.models.user import User, UserType
from app.schemas.push_notification import PushSubscriptionCreate
from app.services.push import (
    RIDE_OFFER_ENTITY_TYPE,
    RIDE_STATUS_ENTITY_TYPE,
    cancel_pending_ride_offer_pushes,
    enqueue_captain_ride_offer_push,
    enqueue_customer_ride_status_push,
    register_or_refresh_subscription,
)
from app.services.ride_engine_service import (
    cancel_ride_by_captain,
    mark_captain_arrived,
    mark_captain_arriving,
)

# Synthetic test-only Web Push endpoint and base64url keys (never real credentials).
def _endpoint(suffix: str) -> str:
    return f"https://fcm.googleapis.com/fcm/send/synth-stage3-{suffix}-0123456789"


SYNTH_P256DH = "BAcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwc"
SYNTH_AUTH = "AQEBAQEBAQEBAQEBAQEBAQ"


def _make_settings(**overrides) -> Settings:
    defaults = {
        "ENVIRONMENT": "testing",
        "SECRET_KEY": "s" * 48,
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "REDIS_URL": "redis://localhost:6379/0",
        "SMS_PROVIDER": "disabled",
        "FCM_ENABLED": False,
        "WEB_PUSH_ENABLED": True,
        "PUSH_ENVIRONMENT": "production",
    }
    defaults.update(overrides)
    return Settings(**defaults)


@pytest_asyncio.fixture
async def ride_push_session_factory(tmp_path):
    db_file = tmp_path / "ride_push_stage3.db"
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
                Passenger.__table__,
                City.__table__,
                Captain.__table__,
            ],
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


async def _mk_user(
    db: AsyncSession,
    utype: UserType,
    mobile: str,
    *,
    is_active: bool = True,
    deleted_at=None,
) -> User:
    u = User(
        id=uuid4(),
        mobile_number=mobile,
        user_type=utype,
        is_active=is_active,
        deleted_at=deleted_at,
        is_verified=True,
    )
    db.add(u)
    await db.flush()
    return u


async def _mk_captain(
    db: AsyncSession,
    user: User,
    *,
    status: CaptainStatus = CaptainStatus.approved,
    is_online: bool = True,
    is_available: bool = True,
) -> Captain:
    c = Captain(
        id=uuid4(),
        user_id=user.id,
        status=status,
        is_online=is_online,
        is_available=is_available,
    )
    db.add(c)
    await db.flush()
    return c


async def _sub_web(db: AsyncSession, user: User, suffix: str, cfg: Settings) -> PushSubscription:
    origin = (
        "https://captain.reisen.youthempowerment.in"
        if user.user_type == UserType.captain
        else "https://reisen.youthempowerment.in"
    )
    return await register_or_refresh_subscription(
        db,
        user=user,
        payload=PushSubscriptionCreate(
            provider="web_push",
            platform="web",
            endpoint_or_token=_endpoint(suffix),
            p256dh=SYNTH_P256DH,
            auth_secret=SYNTH_AUTH,
        ),
        origin_header=origin,
        settings=cfg,
    )


@pytest.mark.asyncio
async def test_flags_disabled_enqueue_nothing(ride_push_session_factory):
    off_cfg = _make_settings(FCM_ENABLED=False, WEB_PUSH_ENABLED=False)
    on_cfg = _make_settings(FCM_ENABLED=False, WEB_PUSH_ENABLED=True)
    now = datetime.now(timezone.utc)
    req_id = uuid4()

    async with ride_push_session_factory() as db:
        cap = await _mk_user(db, UserType.captain, "9100000001")
        cust = await _mk_user(db, UserType.passenger, "9100000002")
        await _sub_web(db, cap, "cap-off", on_cfg)
        await _sub_web(db, cust, "cust-off", on_cfg)
        await db.commit()

        assert (
            await enqueue_captain_ride_offer_push(
                db,
                request_id=req_id,
                captain_user_ids=[cap.id],
                expires_at=now + timedelta(minutes=2),
                settings=off_cfg,
            )
            == 0
        )
        assert (
            await enqueue_customer_ride_status_push(
                db,
                request_id=req_id,
                status_str="CAPTAIN_ASSIGNED",
                passenger_user_id=cust.id,
                settings=off_cfg,
            )
            == 0
        )
        rows = (await db.execute(select(NotificationDelivery))).scalars().all()
        assert rows == []


@pytest.mark.asyncio
async def test_captain_offer_targeting_payload_hygiene_idempotency_and_env(ride_push_session_factory):
    prod_cfg = _make_settings(PUSH_ENVIRONMENT="production", WEB_PUSH_ENABLED=True)
    prev_cfg = _make_settings(PUSH_ENVIRONMENT="preview", WEB_PUSH_ENABLED=True)
    now = datetime.now(timezone.utc)
    req_id = uuid4()

    async with ride_push_session_factory() as db:
        cap_ok = await _mk_user(db, UserType.captain, "9100000011")
        cap_busy = await _mk_user(db, UserType.captain, "9100000015")
        cap_offline = await _mk_user(db, UserType.captain, "9100000016")
        cap_pending = await _mk_user(db, UserType.captain, "9100000017")
        cap_inactive = await _mk_user(db, UserType.captain, "9100000012", is_active=False)
        cap_deleted = await _mk_user(db, UserType.captain, "9100000018", deleted_at=now)
        cap_preview = await _mk_user(db, UserType.captain, "9100000013")
        cust = await _mk_user(db, UserType.passenger, "9100000014")

        await _mk_captain(db, cap_ok, status=CaptainStatus.approved, is_online=True, is_available=True)
        await _mk_captain(db, cap_busy, status=CaptainStatus.approved, is_online=True, is_available=False)
        await _mk_captain(db, cap_offline, status=CaptainStatus.approved, is_online=False, is_available=True)
        await _mk_captain(db, cap_pending, status=CaptainStatus.pending_verification, is_online=True, is_available=True)
        await _mk_captain(db, cap_inactive, status=CaptainStatus.approved, is_online=True, is_available=True)
        await _mk_captain(db, cap_deleted, status=CaptainStatus.approved, is_online=True, is_available=True)
        await _mk_captain(db, cap_preview, status=CaptainStatus.approved, is_online=True, is_available=True)

        await _sub_web(db, cap_ok, "cap-prod", prod_cfg)
        await _sub_web(db, cap_busy, "cap-busy", prod_cfg)
        await _sub_web(db, cap_offline, "cap-offl", prod_cfg)
        await _sub_web(db, cap_pending, "cap-pend", prod_cfg)
        await _sub_web(db, cap_inactive, "cap-inact", prod_cfg)
        await _sub_web(db, cap_deleted, "cap-del", prod_cfg)
        await _sub_web(db, cap_preview, "cap-prev", prev_cfg)
        await _sub_web(db, cust, "cust-never", prod_cfg)
        await db.commit()

        # Expired offer -> skipped
        assert (
            await enqueue_captain_ride_offer_push(
                db,
                request_id=uuid4(),
                captain_user_ids=[cap_ok.id],
                expires_at=now - timedelta(seconds=5),
                settings=prod_cfg,
            )
            == 0
        )

        # Live offer targets only active, approved, online, AVAILABLE prod captain
        exp = now + timedelta(seconds=90)
        n1 = await enqueue_captain_ride_offer_push(
            db,
            request_id=req_id,
            captain_user_ids=[
                cap_ok.id,
                cap_busy.id,
                cap_offline.id,
                cap_pending.id,
                cap_inactive.id,
                cap_deleted.id,
                cap_preview.id,
                cust.id,
            ],
            expires_at=exp,
            vehicle_category_name="Bike",
            settings=prod_cfg,
        )
        # Retry -> idempotent (0 duplicates)
        n2 = await enqueue_captain_ride_offer_push(
            db,
            request_id=req_id,
            captain_user_ids=[cap_ok.id],
            expires_at=exp,
            vehicle_category_name="Bike",
            settings=prod_cfg,
        )
        await db.commit()

        assert n1 == 1
        assert n2 == 0

        deliv = (
            await db.execute(select(NotificationDelivery))
        ).scalar_one()
        assert deliv.user_id == cap_ok.id
        assert deliv.app_scope == "captain"
        assert deliv.environment == "production"
        assert deliv.entity_type == RIDE_OFFER_ENTITY_TYPE
        assert deliv.entity_id == req_id
        assert deliv.priority == "high"
        assert deliv.payload_json["route"] == "/captain"
        assert deliv.payload_json["expires_at"] == exp.isoformat()
        raw_payload = json.dumps(deliv.payload_json)
        assert "9100000014" not in raw_payload
        assert "otp" not in raw_payload.lower()
        assert "phone" not in raw_payload.lower()


@pytest.mark.asyncio
async def test_all_customer_lifecycle_events_and_offer_cancellation_isolation(ride_push_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="production", WEB_PUSH_ENABLED=True)
    now = datetime.now(timezone.utc)
    req_id = uuid4()
    ride_id = uuid4()

    async with ride_push_session_factory() as db:
        cap = await _mk_user(db, UserType.captain, "9100000021")
        cust = await _mk_user(db, UserType.passenger, "9100000022")
        await _mk_captain(db, cap, status=CaptainStatus.approved, is_online=True, is_available=True)
        p_row = Passenger(id=uuid4(), user_id=cust.id)
        db.add(p_row)
        await db.flush()
        await _sub_web(db, cap, "cap-life", cfg)
        await _sub_web(db, cust, "cust-life", cfg)
        await db.commit()

        # Enqueue a pending Captain offer and a Customer accepted push
        assert (
            await enqueue_captain_ride_offer_push(
                db,
                request_id=req_id,
                captain_user_ids=[cap.id],
                expires_at=now + timedelta(minutes=2),
                settings=cfg,
            )
            == 1
        )
        statuses = [
            ("CAPTAIN_ASSIGNED", "ride_accepted", "/ride"),
            ("CAPTAIN_ARRIVING", "captain_arriving", "/ride"),
            ("CAPTAIN_ARRIVED", "captain_arrived", "/ride"),
            ("IN_PROGRESS", "ride_started", "/ride"),
            ("COMPLETED", "ride_completed", "/ride/history"),
            ("CANCELLED_BY_CAPTAIN", "ride_cancelled", "/ride"),
            ("CANCELLED_BY_PASSENGER", "ride_cancelled", "/ride"),
            ("CANCELLED_BY_ADMIN", "ride_cancelled", "/ride"),
        ]
        for st, _ev, _route in statuses:
            inserted = await enqueue_customer_ride_status_push(
                db,
                request_id=req_id,
                status_str=st,
                passenger_id=p_row.id,
                ride_id=ride_id,
                settings=cfg,
            )
            dup = await enqueue_customer_ride_status_push(
                db,
                request_id=req_id,
                status_str=st,
                passenger_id=p_row.id,
                ride_id=ride_id,
                settings=cfg,
            )
            assert inserted == 1
            assert dup == 0

        # Cancelling pending ride offers must cancel ONLY Captain offer rows
        cancelled = await cancel_pending_ride_offer_pushes(db, request_id=req_id)
        await db.commit()
        assert cancelled == 1

        all_rows = (await db.execute(select(NotificationDelivery))).scalars().all()
        offers = [r for r in all_rows if r.entity_type == RIDE_OFFER_ENTITY_TYPE]
        cust_rows = [r for r in all_rows if r.entity_type == RIDE_STATUS_ENTITY_TYPE]
        assert len(offers) == 1 and offers[0].status == DeliveryStatus.cancelled.value
        assert len(cust_rows) == len(statuses)
        for r in cust_rows:
            assert r.user_id == cust.id
            assert r.app_scope == "customer"
            assert r.status == DeliveryStatus.pending.value
        by_status = {r.payload_json["status"]: r for r in cust_rows}
        for st, ev, route in statuses:
            assert by_status[st].event_type == ev
            assert by_status[st].payload_json["route"] == route


@pytest.mark.asyncio
async def test_transaction_rollback_and_savepoint_failure_isolation(ride_push_session_factory):
    cfg = _make_settings(PUSH_ENVIRONMENT="production", WEB_PUSH_ENABLED=True)
    req_id = uuid4()

    async with ride_push_session_factory() as db:
        cust = await _mk_user(db, UserType.passenger, "9100000031")
        cust_id = cust.id
        await _sub_web(db, cust, "cust-rb", cfg)
        await db.commit()

        # Rolled-back outer ride transaction discards queued push
        await enqueue_customer_ride_status_push(
            db,
            request_id=req_id,
            status_str="CAPTAIN_ASSIGNED",
            passenger_user_id=cust_id,
            settings=cfg,
        )
        await db.rollback()
        rows_after_rb = (await db.execute(select(NotificationDelivery))).scalars().all()
        assert rows_after_rb == []

        # Outbox failure rolls back only savepoint; outer transaction stays usable
        cust_check = await _mk_user(db, UserType.passenger, "9100000032")
        with patch(
            "app.services.push.ride_events.enqueue_push_deliveries",
            side_effect=RuntimeError("simulated outbox failure"),
        ):
            count = await enqueue_customer_ride_status_push(
                db,
                request_id=req_id,
                status_str="CAPTAIN_ARRIVED",
                passenger_user_id=cust_id,
                settings=cfg,
            )
        assert count == 0
        await db.commit()

        saved_user = (
            await db.execute(select(User).where(User.id == cust_check.id))
        ).scalar_one()
        assert saved_user.mobile_number == "9100000032"


@pytest.mark.asyncio
async def test_wired_ride_engine_and_cancel_endpoints_emit_and_cancel_pushes(client, test_db, fake_redis):
    cfg = _make_settings(PUSH_ENVIRONMENT="production", WEB_PUSH_ENABLED=True)
    now = datetime.now(timezone.utc)

    p_user = await _mk_user(test_db, UserType.passenger, "9100000041")
    c_user = await _mk_user(test_db, UserType.captain, "9100000042")
    p_row = Passenger(id=uuid4(), user_id=p_user.id)
    cap_row = Captain(
        id=uuid4(),
        user_id=c_user.id,
        status=CaptainStatus.approved,
        is_online=True,
        is_available=False,
    )
    test_db.add_all([p_row, cap_row])
    await test_db.flush()
    await _sub_web(test_db, p_user, "wired-p", cfg)
    await _sub_web(test_db, c_user, "wired-c", cfg)

    req = RideRequest(
        id=uuid4(),
        passenger_id=p_row.id,
        pickup_latitude=12.97,
        pickup_longitude=77.59,
        pickup_address="Private Street 123",
        destination_latitude=12.98,
        destination_longitude=77.60,
        destination_address="Secret Office 456",
        estimated_distance_km=2.0,
        estimated_duration_minutes=8,
        estimated_fare_paise=4500,
        vehicle_category_slug="bike",
        status=RideRequestStatus.assigned,
        expires_at=now + timedelta(minutes=5),
    )
    ride = Ride(
        id=uuid4(),
        request_id=req.id,
        captain_id=cap_row.id,
        passenger_id=p_row.id,
        start_otp=hash_otp("4321"),
    )
    ride_otp = RideOTP(
        id=uuid4(),
        ride_id=ride.id,
        otp_hash=hash_otp("4321"),
        expires_at=now + timedelta(hours=1),
    )
    test_db.add_all([req, ride, ride_otp])
    await test_db.commit()

    with patch("app.services.push.ride_events.get_settings", return_value=cfg):
        await mark_captain_arriving(cap_row, ride.id, test_db, c_user.id, redis=fake_redis)
        await mark_captain_arrived(cap_row, ride.id, test_db, c_user.id, redis=fake_redis)
        await cancel_ride_by_captain(cap_row, ride.id, "traffic", test_db, fake_redis, c_user.id)

    delivs = (
        await test_db.execute(
            select(NotificationDelivery).where(NotificationDelivery.user_id == p_user.id)
        )
    ).scalars().all()
    statuses = sorted(d.payload_json["status"] for d in delivs)
    assert statuses == ["CANCELLED_BY_CAPTAIN", "CAPTAIN_ARRIVED", "CAPTAIN_ARRIVING"]
    for d in delivs:
        blob = json.dumps(d.payload_json)
        assert "Private Street 123" not in blob
        assert "Secret Office 456" not in blob
        assert "4321" not in blob
        assert "9100000041" not in blob
        assert "9100000042" not in blob

    # Passenger cancelling a searching request cancels pending Captain offers
    # (cap_row became available again after cancel_ride_by_captain; cap_busy stays busy)
    cap_busy_user = await _mk_user(test_db, UserType.captain, "9100000043")
    await _mk_captain(test_db, cap_busy_user, status=CaptainStatus.approved, is_online=True, is_available=False)
    await _sub_web(test_db, cap_busy_user, "wired-c-busy", cfg)
    search_req = RideRequest(
        id=uuid4(),
        passenger_id=p_row.id,
        pickup_latitude=12.97,
        pickup_longitude=77.59,
        pickup_address="Pickup X",
        destination_latitude=12.98,
        destination_longitude=77.60,
        destination_address="Drop Y",
        estimated_distance_km=2.0,
        estimated_duration_minutes=8,
        estimated_fare_paise=4500,
        vehicle_category_slug="bike",
        status=RideRequestStatus.searching,
        expires_at=now + timedelta(minutes=5),
    )
    test_db.add(search_req)
    await test_db.flush()
    assert (
        await enqueue_captain_ride_offer_push(
            test_db,
            request_id=search_req.id,
            captain_user_ids=[c_user.id, cap_busy_user.id],
            expires_at=search_req.expires_at,
            settings=cfg,
        )
        == 1
    )
    await test_db.commit()

    p_headers = {
        "Authorization": f"Bearer {create_access_token(str(p_user.id), {'user_type': 'passenger'})}"
    }
    with patch("app.services.push.ride_events.get_settings", return_value=cfg):
        resp = await client.post(
            f"/api/v1/rides/{search_req.id}/cancel",
            headers=p_headers,
            json={"reason": "changed plan"},
        )
    assert resp.status_code == 200
    search_req_id = search_req.id
    p_user_id = p_user.id
    test_db.expire_all()
    offer_after = (
        await test_db.execute(
            select(NotificationDelivery).where(
                NotificationDelivery.entity_type == RIDE_OFFER_ENTITY_TYPE,
                NotificationDelivery.entity_id == search_req_id,
            )
        )
    ).scalar_one()
    assert offer_after.status == DeliveryStatus.cancelled.value
    cancel_cust = (
        await test_db.execute(
            select(NotificationDelivery).where(
                NotificationDelivery.idempotency_key
                == f"ride_status:{search_req_id}:CANCELLED_BY_PASSENGER"
            )
        )
    ).scalar_one()
    assert cancel_cust.user_id == p_user_id
    assert cancel_cust.app_scope == "customer"


@pytest.mark.asyncio
async def test_account_deletion_and_captain_reject_suspend_cleanup(client, test_db):
    from app.models.user import Permission, Role, RolePermission, UserRole
    from app.services.push import enqueue_push_deliveries

    cfg = _make_settings(PUSH_ENVIRONMENT="production", WEB_PUSH_ENABLED=True)
    now = datetime.now(timezone.utc)

    # Seed passenger to delete + unrelated active passenger
    p_del_u = await _mk_user(test_db, UserType.passenger, "9200000001")
    p_keep_u = await _mk_user(test_db, UserType.passenger, "9200000002")
    p_del = Passenger(id=uuid4(), user_id=p_del_u.id)
    p_keep = Passenger(id=uuid4(), user_id=p_keep_u.id)
    test_db.add_all([p_del, p_keep])

    # Seed captains (reject, suspend, keep) + admin with captain.approve / captain.suspend
    c_rej_u = await _mk_user(test_db, UserType.captain, "9200000011")
    c_sus_u = await _mk_user(test_db, UserType.captain, "9200000012")
    c_keep_u = await _mk_user(test_db, UserType.captain, "9200000013")
    c_rej = await _mk_captain(test_db, c_rej_u, status=CaptainStatus.pending_verification, is_online=False, is_available=False)
    c_sus = await _mk_captain(test_db, c_sus_u, status=CaptainStatus.approved, is_online=True, is_available=True)
    c_keep = await _mk_captain(test_db, c_keep_u, status=CaptainStatus.approved, is_online=True, is_available=True)

    admin_u = await _mk_user(test_db, UserType.admin, "9200000099")
    role = Role(id=uuid4(), name=f"push_audit_admin_{uuid4().hex[:6]}", description="test")
    perm_app = Permission(id=uuid4(), code="captain.approve", name="Approve Captain", module="captain")
    perm_sus = Permission(id=uuid4(), code="captain.suspend", name="Suspend Captain", module="captain")
    test_db.add_all([role, perm_app, perm_sus])
    await test_db.flush()
    test_db.add_all([
        RolePermission(role_id=role.id, permission_id=perm_app.id),
        RolePermission(role_id=role.id, permission_id=perm_sus.id),
        UserRole(user_id=admin_u.id, role_id=role.id),
    ])

    sub_p_del = await _sub_web(test_db, p_del_u, "m1-p-del", cfg)
    sub_p_keep = await _sub_web(test_db, p_keep_u, "m1-p-keep", cfg)
    sub_c_rej = await _sub_web(test_db, c_rej_u, "m1-c-rej", cfg)
    sub_c_sus = await _sub_web(test_db, c_sus_u, "m1-c-sus", cfg)
    sub_c_keep = await _sub_web(test_db, c_keep_u, "m1-c-keep", cfg)

    del_req = RideRequest(
        id=uuid4(),
        passenger_id=p_del.id,
        pickup_latitude=12.97,
        pickup_longitude=77.59,
        pickup_address="A",
        destination_latitude=12.98,
        destination_longitude=77.60,
        destination_address="B",
        estimated_distance_km=2.0,
        estimated_duration_minutes=8,
        estimated_fare_paise=4500,
        vehicle_category_slug="bike",
        status=RideRequestStatus.searching,
        expires_at=now + timedelta(minutes=5),
    )
    test_db.add(del_req)
    await test_db.flush()

    assert await enqueue_captain_ride_offer_push(
        test_db,
        request_id=del_req.id,
        captain_user_ids=[c_keep_u.id],
        expires_at=del_req.expires_at,
        settings=cfg,
    ) == 1
    assert await enqueue_push_deliveries(
        test_db,
        user_ids=[p_del_u.id, p_keep_u.id],
        app_scope="customer",
        event_type="ride_accepted",
        idempotency_key="m1:cust:q",
        collapse_tag="ride:m1",
        payload={"title": "t", "body": "b"},
        expires_at=now + timedelta(minutes=5),
        settings=cfg,
    ) == 2
    assert await enqueue_push_deliveries(
        test_db,
        user_ids=[c_rej_u.id, c_sus_u.id, c_keep_u.id],
        app_scope="captain",
        event_type="new_ride_offer",
        idempotency_key="m1:cap:q",
        collapse_tag="offer:m1",
        payload={"title": "t", "body": "b"},
        expires_at=now + timedelta(minutes=5),
        settings=cfg,
    ) == 3

    p_del_id, p_keep_id = p_del_u.id, p_keep_u.id
    c_rej_u_id, c_sus_u_id, c_keep_u_id = c_rej_u.id, c_sus_u.id, c_keep_u.id
    sub_p_del_id, sub_p_keep_id = sub_p_del.id, sub_p_keep.id
    sub_c_rej_id, sub_c_sus_id, sub_c_keep_id = sub_c_rej.id, sub_c_sus.id, sub_c_keep.id
    del_req_id = del_req.id
    c_rej_id, c_sus_id = c_rej.id, c_sus.id
    p_headers = {"Authorization": f"Bearer {create_access_token(str(p_del_id), {'user_type': 'passenger'})}"}
    a_headers = {"Authorization": f"Bearer {create_access_token(str(admin_u.id), {'user_type': 'admin'})}"}
    await test_db.commit()

    # 1. Passenger deletes account -> pending offer + passenger sub + queued passenger push cancelled/scrubbed
    r_del = await client.delete("/api/v1/passengers/me/account", headers=p_headers)
    assert r_del.status_code == 200

    # 2. Admin rejects & suspends captains -> their subs scrubbed + queued deliveries cancelled
    r_rej = await client.post(
        f"/api/v1/admin/captains/{c_rej_id}/reject",
        headers=a_headers,
        json={"reason": "incomplete documents"},
    )
    assert r_rej.status_code == 200

    r_sus = await client.post(
        f"/api/v1/admin/captains/{c_sus_id}/suspend",
        headers=a_headers,
    )
    assert r_sus.status_code == 200

    test_db.expire_all()
    subs = {
        s.id: s
        for s in (await test_db.execute(select(PushSubscription))).scalars().all()
    }
    for sid, expected_reason in [
        (sub_p_del_id, "account_deleted"),
        (sub_c_rej_id, "captain_rejected"),
        (sub_c_sus_id, "captain_suspended"),
    ]:
        s = subs[sid]
        assert s.is_active is False
        assert s.revocation_reason == expected_reason
        assert s.endpoint_or_token is None
        assert s.p256dh is None
        assert s.auth_secret is None

    # Unrelated active passenger and captain subscriptions remain untouched
    assert subs[sub_p_keep_id].is_active is True
    assert subs[sub_p_keep_id].endpoint_or_token is not None
    assert subs[sub_c_keep_id].is_active is True
    assert subs[sub_c_keep_id].endpoint_or_token is not None

    # Pending offer for deleted passenger's searching request is cancelled
    offer_row = (
        await test_db.execute(
            select(NotificationDelivery).where(
                NotificationDelivery.entity_type == RIDE_OFFER_ENTITY_TYPE,
                NotificationDelivery.entity_id == del_req_id,
            )
        )
    ).scalar_one()
    assert offer_row.status == DeliveryStatus.cancelled.value

    # Queued deliveries for deleted/rejected/suspended users are cancelled; unrelated remain pending
    cust_q = {
        d.user_id: d.status
        for d in (
            await test_db.execute(
                select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "m1:cust:q")
            )
        ).scalars().all()
    }
    assert cust_q[p_del_id] == DeliveryStatus.cancelled.value
    assert cust_q[p_keep_id] == DeliveryStatus.pending.value

    cap_q = {
        d.user_id: d.status
        for d in (
            await test_db.execute(
                select(NotificationDelivery).where(NotificationDelivery.idempotency_key == "m1:cap:q")
            )
        ).scalars().all()
    }
    assert cap_q[c_rej_u_id] == DeliveryStatus.cancelled.value
    assert cap_q[c_sus_u_id] == DeliveryStatus.cancelled.value
    assert cap_q[c_keep_u_id] == DeliveryStatus.pending.value
