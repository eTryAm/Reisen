"""Integration tests for Captain Onboarding, Admin Verification, Ride Engine,
Financial Ledger Settlement, Rating, and WebSocket real-time sync."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.testclient import TestClient

from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import DEV_OTP, create_access_token, hash_password
from app.main import app as fastapi_app
from app.models.captain import Captain, CaptainStatus
from app.models.city import City, CitySettings, ServiceZone, ZoneType
from app.models.fare import FareBreakdown, FareConfiguration
from app.models.financial import CashCollection, CommissionConfiguration, FinancialLedger
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.geo_service import validate_and_build_polygon_ewkt
from app.services.rbac_seed import seed_roles_and_permissions


async def _seed_blr_environment(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    role_map = await seed_roles_and_permissions(db)

    admin = User(
        mobile_number="9200000001",
        email="capadmin@reisen.in",
        hashed_password=hash_password("Pass@123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    await db.flush()
    db.add(UserProfile(user_id=admin.id, full_name="Platform Admin"))
    db.add(UserRole(user_id=admin.id, role_id=role_map["Super Admin"].id, city_id=None))

    blr = City(
        name="Bengaluru",
        state="Karnataka",
        slug="bengaluru-engine",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    db.add(blr)
    await db.flush()
    db.add(CitySettings(city_id=blr.id))

    indiranagar = ServiceZone(
        city_id=blr.id,
        name="Indiranagar",
        slug="indiranagar",
        zone_type=ZoneType.standard,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[77.620, 12.960], [77.660, 12.960], [77.660, 12.995], [77.620, 12.995]]
        ),
    )
    koramangala = ServiceZone(
        city_id=blr.id,
        name="Koramangala",
        slug="koramangala",
        zone_type=ZoneType.standard,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[77.605, 12.920], [77.645, 12.920], [77.645, 12.950], [77.605, 12.950]]
        ),
    )
    db.add_all([indiranagar, koramangala])
    await db.flush()

    db.add(
        FareConfiguration(
            city_id=blr.id,
            name="Bengaluru Engine Fare",
            base_fare_paise=1500,
            per_km_fare_paise=800,
            minimum_fare_paise=2500,
            waiting_charge_per_min_paise=100,
            cancellation_charge_paise=1500,
            free_waiting_minutes=3,
            is_active=True,
            effective_from=now - timedelta(days=1),
        )
    )
    db.add(
        CommissionConfiguration(
            city_id=blr.id,
            commission_rate_percent=20.0,
            minimum_commission_paise=200,
            is_active=True,
            effective_from=now - timedelta(days=1),
        )
    )
    await db.commit()

    admin_token = create_access_token(subject=str(admin.id), extra_claims={"user_type": "admin"})
    return {"blr": blr, "admin_headers": {"Authorization": f"Bearer {admin_token}"}}


async def _otp_login(client, role: str, mobile: str) -> tuple[dict[str, str], str]:
    req = await client.post(f"/api/v1/auth/{role}/request-otp", json={"mobile_number": mobile})
    assert req.status_code == 200, req.text
    ver = await client.post(
        f"/api/v1/auth/{role}/verify-otp",
        json={"mobile_number": mobile, "otp": DEV_OTP},
    )
    assert ver.status_code == 200, ver.text
    data = ver.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["access_token"]


@pytest.mark.asyncio
async def test_captain_onboarding_admin_verification_and_availability_gate(
    client, test_db: AsyncSession
):
    env = await _seed_blr_environment(test_db)
    blr_id = str(env["blr"].id)
    admin_headers = env["admin_headers"]

    cap_headers, _ = await _otp_login(client, "captain", "8303583433")

    # 1. Newly registered captain is pending_verification & blocked from going online
    me = (await client.get("/api/v1/captains/me", headers=cap_headers)).json()
    assert me["status"] == "pending_verification"
    assert me["online_block_reason"] is not None

    avail_403 = await client.put(
        "/api/v1/captains/me/availability",
        json={"is_online": True},
        headers=cap_headers,
    )
    assert avail_403.status_code == 403

    # 2. Complete profile, vehicle, and KYC doc upload
    upd = await client.put(
        "/api/v1/captains/me",
        json={"full_name": "Rohan Verma", "email": "rohan@reisen.in", "city_id": blr_id},
        headers=cap_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Rohan Verma"
    assert upd.json()["city_name"] == "Bengaluru"

    veh = await client.post(
        "/api/v1/captains/me/vehicle",
        json={
            "registration_number": "ka-05-jk-1122",
            "make": "TVS",
            "model": "Jupiter",
            "color": "Blue",
            "year": 2024,
        },
        headers=cap_headers,
    )
    assert veh.status_code == 200
    assert veh.json()["registration_number"] == "KA-05-JK-1122"

    doc_res = await client.post(
        "/api/v1/captains/me/documents",
        data={"document_type": "driving_license_front"},
        files={"file": ("dl.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        headers=cap_headers,
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    docs_list = (await client.get("/api/v1/captains/me/documents", headers=cap_headers)).json()
    assert len(docs_list) == 1

    # 3. Admin views enriched captain listing, approves doc, and approves captain
    admin_list = (await client.get("/api/v1/admin/captains", headers=admin_headers)).json()
    target = next(c for c in admin_list if c["id"] == me["id"])
    assert target["full_name"] == "Rohan Verma"
    assert target["mobile_number"] == "8303583433"
    assert target["city_name"] == "Bengaluru"
    assert target["documents_status"] == "submitted"
    assert len(target["vehicles"]) == 1

    rev = await client.post(
        f"/api/v1/admin/captains/{me['id']}/documents/{doc_id}/review",
        json={"status": "approved"},
        headers=admin_headers,
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "approved"

    app_res = await client.post(
        f"/api/v1/admin/captains/{me['id']}/approve",
        headers=admin_headers,
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"
    assert app_res.json()["documents_status"] == "approved"

    # 4. Approved captain can now go online (PUT & PATCH) and send GPS location
    go_on = await client.patch(
        "/api/v1/captains/me/availability",
        json={"is_online": True, "latitude": 12.9784, "longitude": 77.6408},
        headers=cap_headers,
    )
    assert go_on.status_code == 200
    assert go_on.json()["is_online"] is True
    assert go_on.json()["is_available"] is True
    assert go_on.json()["online_block_reason"] is None

    loc_res = await client.post(
        "/api/v1/captains/me/location",
        json={"latitude": 12.9788, "longitude": 77.6410, "speed_kmh": 28.5},
        headers=cap_headers,
    )
    assert loc_res.status_code == 200


@pytest.mark.asyncio
async def test_end_to_end_ride_dispatch_otp_completion_ledger_and_rating(
    client, test_db: AsyncSession
):
    env = await _seed_blr_environment(test_db)
    blr = env["blr"]
    admin_headers = env["admin_headers"]

    # Setup Passenger & 2 approved online Captains
    p_headers, _ = await _otp_login(client, "passenger", "9800001001")
    await client.put(
        "/api/v1/passengers/me",
        json={"full_name": "Ananya Rao"},
        headers=p_headers,
    )

    c1_headers, _ = await _otp_login(client, "captain", "9800002001")
    c2_headers, _ = await _otp_login(client, "captain", "9800002002")

    for ch, name, reg in (
        (c1_headers, "Vikram Nair", "KA-03-MN-4829"),
        (c2_headers, "Suresh K", "KA-01-AB-9999"),
    ):
        me = (await client.get("/api/v1/captains/me", headers=ch)).json()
        await client.put(
            "/api/v1/captains/me",
            json={"full_name": name, "city_id": str(blr.id)},
            headers=ch,
        )
        await client.post(
            "/api/v1/captains/me/vehicle",
            json={"registration_number": reg, "make": "Honda", "model": "Activa 6G", "color": "Grey", "year": 2023},
            headers=ch,
        )
        await client.post(f"/api/v1/admin/captains/{me['id']}/approve", headers=admin_headers)
        await client.put(
            "/api/v1/captains/me/availability",
            json={"is_online": True, "latitude": 12.9784, "longitude": 77.6408},
            headers=ch,
        )

    # 1. Passenger books ride
    book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "pickup_address": "Indiranagar 100 Ft Road",
            "destination_latitude": 12.9352,
            "destination_longitude": 77.6245,
            "destination_address": "Koramangala 4th Block",
        },
        headers=p_headers,
    )
    assert book.status_code == 201, book.text
    req_id = book.json()["id"]
    assert book.json()["status"] == "SEARCHING_CAPTAIN"
    assert book.json()["start_otp"] is None

    # 2. Both captains see offer; Captain 2 declines; Captain 1 accepts
    offers1 = (await client.get("/api/v1/captains/me/offers", headers=c1_headers)).json()
    assert len(offers1) == 1
    assert offers1[0]["request_id"] == req_id
    assert offers1[0]["passenger_masked_name"] == "Ananya R."
    assert "passenger_mobile_number" not in offers1[0]  # Privacy before acceptance

    dec = await client.post(f"/api/v1/captains/me/rides/{req_id}/decline", headers=c2_headers)
    assert dec.status_code == 200
    assert (await client.get("/api/v1/captains/me/offers", headers=c2_headers)).json() == []

    acc = await client.post(f"/api/v1/captains/me/rides/{req_id}/accept", headers=c1_headers)
    assert acc.status_code == 200, acc.text
    acc_data = acc.json()
    ride_id = acc_data["ride_id"]
    assert acc_data["status"] == "CAPTAIN_ASSIGNED"
    assert acc_data["passenger_mobile_number"] == "9800001001"
    assert "start_otp" not in acc_data  # Never leaked to Captain!

    # Second captain trying to accept gets 409 Conflict
    acc_dup = await client.post(f"/api/v1/captains/me/rides/{req_id}/accept", headers=c2_headers)
    assert acc_dup.status_code == 409

    # 3. Passenger sees CAPTAIN_ASSIGNED, Captain + Vehicle info, and 4-digit start_otp
    p_active = (await client.get("/api/v1/rides/requests/active", headers=p_headers)).json()
    assert p_active["status"] == "CAPTAIN_ASSIGNED"
    assert p_active["ride_id"] == ride_id
    assert p_active["captain"]["full_name"] == "Vikram Nair"
    assert p_active["captain"]["vehicle_registration"] == "KA-03-MN-4829"
    pin = p_active["start_otp"]
    assert pin is not None and len(pin) == 4 and pin.isdigit()

    # 4. Captain arriving -> arrived -> wrong PIN -> right PIN (IN_PROGRESS)
    arriving = await client.post(f"/api/v1/captains/me/rides/{ride_id}/arriving", headers=c1_headers)
    assert arriving.status_code == 200
    assert arriving.json()["status"] == "CAPTAIN_ARRIVING"
    assert (await client.get("/api/v1/rides/requests/active", headers=p_headers)).json()["status"] == "CAPTAIN_ARRIVING"

    arrived = await client.post(f"/api/v1/captains/me/rides/{ride_id}/arrived", headers=c1_headers)
    assert arrived.status_code == 200
    assert arrived.json()["status"] == "CAPTAIN_ARRIVED"

    wrong_pin = "0000" if pin != "0000" else "9999"
    bad_start = await client.post(
        f"/api/v1/captains/me/rides/{ride_id}/start",
        json={"otp": wrong_pin},
        headers=c1_headers,
    )
    assert bad_start.status_code == 400

    good_start = await client.post(
        f"/api/v1/captains/me/rides/{ride_id}/start",
        json={"otp": pin},
        headers=c1_headers,
    )
    assert good_start.status_code == 200
    assert good_start.json()["status"] == "IN_PROGRESS"

    # Once IN_PROGRESS, Passenger no longer receives start_otp and cannot cancel
    p_in_prog = (await client.get("/api/v1/rides/requests/active", headers=p_headers)).json()
    assert p_in_prog["status"] == "IN_PROGRESS"
    assert p_in_prog["start_otp"] is None
    assert (await client.post(f"/api/v1/rides/{req_id}/cancel", headers=p_headers)).status_code == 400

    # 5. Complete ride -> FareBreakdown (1500 + 5*800 = 5500p), 20% comm (1100p), earning (4400p)
    comp = await client.post(
        f"/api/v1/captains/me/rides/{ride_id}/complete",
        json={"actual_distance_km": 5.0},
        headers=c1_headers,
    )
    assert comp.status_code == 200, comp.text
    comp_data = comp.json()
    assert comp_data["status"] == "COMPLETED"
    assert comp_data["final_fare_paise"] == 5500
    assert comp_data["commission_paise"] == 1100
    assert comp_data["captain_earning_paise"] == 4400

    # Captain is available again and earnings/rides updated
    c1_me = (await client.get("/api/v1/captains/me", headers=c1_headers)).json()
    assert c1_me["is_available"] is True
    assert c1_me["total_rides"] == 1
    assert c1_me["total_earnings_paise"] == 4400
    assert c1_me["outstanding_dues_paise"] == 1100

    earnings = (await client.get("/api/v1/captains/me/earnings", headers=c1_headers)).json()
    assert earnings["today_earned_paise"] == 4400
    assert earnings["today_rides_count"] == 1
    assert len(earnings["recent_collections"]) == 1

    c_rides = (await client.get("/api/v1/captains/me/rides?page=1&size=10", headers=c1_headers)).json()
    assert c_rides["total"] == 1
    assert c_rides["items"][0]["captain_earning_paise"] == 4400

    # Ledger & CashCollection persisted
    ledger_rows = (await test_db.execute(select(FinancialLedger))).scalars().all()
    assert len(ledger_rows) == 3
    assert (await test_db.execute(select(FareBreakdown))).scalar_one_or_none() is not None
    assert (await test_db.execute(select(CashCollection))).scalar_one_or_none() is not None

    # 6. Passenger rates Captain -> updates captain rating, duplicate blocked 409
    rate = await client.post(
        f"/api/v1/rides/{ride_id}/rate",
        json={"score": 5, "comment": "Safe and quick ride!"},
        headers=p_headers,
    )
    assert rate.status_code == 200
    assert rate.json()["captain_rating_average"] == 5.0

    dup_rate = await client.post(
        f"/api/v1/rides/{ride_id}/rate",
        json={"score": 4},
        headers=p_headers,
    )
    assert dup_rate.status_code == 409


@pytest.mark.asyncio
async def test_captain_and_passenger_cancel_restores_availability(
    client, test_db: AsyncSession
):
    env = await _seed_blr_environment(test_db)
    blr = env["blr"]
    admin_headers = env["admin_headers"]

    p_headers, _ = await _otp_login(client, "passenger", "9800003001")
    c_headers, _ = await _otp_login(client, "captain", "9800004001")
    c_me = (await client.get("/api/v1/captains/me", headers=c_headers)).json()
    await client.put("/api/v1/captains/me", json={"full_name": "Arjun", "city_id": str(blr.id)}, headers=c_headers)
    await client.post(f"/api/v1/admin/captains/{c_me['id']}/approve", headers=admin_headers)
    await client.put("/api/v1/captains/me/availability", json={"is_online": True}, headers=c_headers)

    # Ride 1: Captain accepts then cancels
    b1 = (
        await client.post(
            "/api/v1/rides/request",
            json={
                "pickup_latitude": 12.9784,
                "pickup_longitude": 77.6408,
                "destination_latitude": 12.9352,
                "destination_longitude": 77.6245,
            },
            headers=p_headers,
        )
    ).json()
    acc1 = (await client.post(f"/api/v1/captains/me/rides/{b1['id']}/accept", headers=c_headers)).json()
    can1 = await client.post(
        f"/api/v1/captains/me/rides/{acc1['ride_id']}/cancel",
        json={"reason": "Bike puncture"},
        headers=c_headers,
    )
    assert can1.status_code == 200
    assert can1.json()["status"] == "CANCELLED_BY_CAPTAIN"
    assert (await client.get("/api/v1/captains/me", headers=c_headers)).json()["is_available"] is True

    # Ride 2: Captain accepts then Passenger cancels
    b2 = (
        await client.post(
            "/api/v1/rides/request",
            json={
                "pickup_latitude": 12.9784,
                "pickup_longitude": 77.6408,
                "destination_latitude": 12.9352,
                "destination_longitude": 77.6245,
            },
            headers=p_headers,
        )
    ).json()
    await client.post(f"/api/v1/captains/me/rides/{b2['id']}/accept", headers=c_headers)
    can2 = await client.post(
        f"/api/v1/rides/{b2['id']}/cancel",
        json={"reason": "Booked by mistake"},
        headers=p_headers,
    )
    assert can2.status_code == 200
    assert can2.json()["status"] == "CANCELLED_BY_PASSENGER"
    assert (await client.get("/api/v1/captains/me", headers=c_headers)).json()["is_available"] is True


@pytest.mark.asyncio
async def test_websocket_auth_ping_and_location_forwarding(tmp_path, fake_redis):
    from sqlalchemy import event, text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.core.database import Base
    from tests.conftest import _register_sqlite_spatial_hooks

    ws_db_url = f"sqlite+aiosqlite:///{tmp_path / 'ws_test.db'}"
    ws_engine = create_async_engine(ws_db_url, echo=False)
    event.listen(ws_engine.sync_engine, "connect", _register_sqlite_spatial_hooks)

    async with ws_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        cols = (await conn.execute(text('PRAGMA table_info("service_zones")'))).fetchall()
        if not any(c[1] == "boundary" for c in cols):
            await conn.execute(text('ALTER TABLE "service_zones" ADD COLUMN "boundary" BLOB'))

    ws_session_factory = async_sessionmaker(ws_engine, expire_on_commit=False)

    async with ws_session_factory() as s:
        user = User(
            mobile_number="9800005001",
            user_type=UserType.captain,
            is_active=True,
            is_verified=True,
        )
        s.add(user)
        await s.flush()
        s.add(Captain(user_id=user.id, status=CaptainStatus.approved, is_online=True, is_available=True))
        await s.commit()
        user_id_str = str(user.id)

    await ws_engine.dispose()

    cap_token = create_access_token(subject=user_id_str, extra_claims={"user_type": "captain"})

    async def override_get_db():
        async with ws_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def override_get_redis():
        yield fake_redis

    fastapi_app.dependency_overrides[get_db] = override_get_db
    fastapi_app.dependency_overrides[get_redis] = override_get_redis
    try:
        with TestClient(fastapi_app) as tc:
            # Invalid token -> closes with 4001
            with tc.websocket_connect("/api/v1/ws?token=invalid.jwt.token") as ws_bad:
                msg = ws_bad.receive()
                assert msg["type"] == "websocket.close"
                assert msg["code"] == 4001

            # Valid token -> connected, ping -> pong, location accepted
            with tc.websocket_connect(f"/api/v1/ws?token={cap_token}") as ws_ok:
                connected_msg = ws_ok.receive_json()
                assert connected_msg["type"] == "connected"
                assert connected_msg["user_id"] == user_id_str

                ws_ok.send_json({"type": "ping"})
                assert ws_ok.receive_json() == {"type": "pong"}

                ws_ok.send_json({"type": "captain_location", "latitude": 12.9784, "longitude": 77.6408})
    finally:
        fastapi_app.dependency_overrides.clear()
        await ws_engine.dispose()


@pytest.mark.asyncio
async def test_realtime_websocket_ride_booking_accept_lifecycle_and_minimal_kyc(
    tmp_path, fake_redis
):
    """
    Verify true real-time WebSocket broadcasts across Passenger, Captains, and Admin:
    - 1-doc minimal KYC + 1-click admin approve pushes captain_status_updated & auto-approves doc
    - Ride request pushes new_ride_offer to online city captains
    - Ride accept pushes CAPTAIN_ASSIGNED (with PIN only to Passenger, never Captain) + offer_taken to peers
    - Arriving -> Arrived -> Start (PIN) -> Complete stream live ride_status_update frames
    - Cancelling a searching request pushes offer_taken to online captains
    """
    from sqlalchemy import event, text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.core.database import Base
    from tests.conftest import _register_sqlite_spatial_hooks

    rt_db_url = f"sqlite+aiosqlite:///{tmp_path / 'realtime_ws.db'}"
    rt_engine = create_async_engine(rt_db_url, echo=False)
    event.listen(rt_engine.sync_engine, "connect", _register_sqlite_spatial_hooks)

    async with rt_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        cols = (await conn.execute(text('PRAGMA table_info("service_zones")'))).fetchall()
        if not any(c[1] == "boundary" for c in cols):
            await conn.execute(text('ALTER TABLE "service_zones" ADD COLUMN "boundary" BLOB'))

    rt_session_factory = async_sessionmaker(rt_engine, expire_on_commit=False)

    async with rt_session_factory() as seed_sess:
        env = await _seed_blr_environment(seed_sess)
        blr_id = str(env["blr"].id)
        admin_headers = env["admin_headers"]

    async def override_get_db():
        async with rt_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def override_get_redis():
        yield fake_redis

    fastapi_app.dependency_overrides[get_db] = override_get_db
    fastapi_app.dependency_overrides[get_redis] = override_get_redis

    try:
        with TestClient(fastapi_app) as tc:
            # Auth Passenger + 2 Captains
            tc.post("/api/v1/auth/passenger/request-otp", json={"mobile_number": "9811100001"})
            p_tok = tc.post(
                "/api/v1/auth/passenger/verify-otp",
                json={"mobile_number": "9811100001", "otp": DEV_OTP},
            ).json()["access_token"]
            p_headers = {"Authorization": f"Bearer {p_tok}"}

            tc.post("/api/v1/auth/captain/request-otp", json={"mobile_number": "9811100002"})
            c1_tok = tc.post(
                "/api/v1/auth/captain/verify-otp",
                json={"mobile_number": "9811100002", "otp": DEV_OTP},
            ).json()["access_token"]
            c1_headers = {"Authorization": f"Bearer {c1_tok}"}

            tc.post("/api/v1/auth/captain/request-otp", json={"mobile_number": "9811100003"})
            c2_tok = tc.post(
                "/api/v1/auth/captain/verify-otp",
                json={"mobile_number": "9811100003", "otp": DEV_OTP},
            ).json()["access_token"]
            c2_headers = {"Authorization": f"Bearer {c2_tok}"}

            # Setup Captain 1 (minimal 1-doc KYC: Driving Licence only) + Captain 2 (0-doc fast track)
            c1_id = tc.get("/api/v1/captains/me", headers=c1_headers).json()["id"]
            c2_id = tc.get("/api/v1/captains/me", headers=c2_headers).json()["id"]

            tc.put(
                "/api/v1/captains/me",
                json={"full_name": "Karan Gill", "city_id": blr_id},
                headers=c1_headers,
            )
            tc.post(
                "/api/v1/captains/me/vehicle",
                json={"registration_number": "KA-01-WS-1111", "make": "Honda", "model": "Shine", "color": "Black", "year": 2024},
                headers=c1_headers,
            )
            upload_res = tc.post(
                "/api/v1/captains/me/documents",
                data={"document_type": "driving_license_front"},
                files={"file": ("dl.jpg", b"minimal-kyc-bytes", "image/jpeg")},
                headers=c1_headers,
            )
            assert upload_res.status_code == 201

            tc.put(
                "/api/v1/captains/me",
                json={"full_name": "Peer Captain", "city_id": blr_id},
                headers=c2_headers,
            )

            # Open Captain 1 WS BEFORE Admin approves -> verify real-time captain_status_updated
            with tc.websocket_connect(f"/api/v1/ws?token={c1_tok}") as ws_c1:
                assert ws_c1.receive_json()["type"] == "connected"

                app1 = tc.post(f"/api/v1/admin/captains/{c1_id}/approve", headers=admin_headers)
                assert app1.status_code == 200
                # Auto-approved minimal doc too!
                assert app1.json()["status"] == "approved"
                assert app1.json()["documents_status"] == "approved"

                status_ev = ws_c1.receive_json()
                assert status_ev["type"] == "captain_status_updated"
                assert status_ev["status"] == "approved"
                notif_ev = ws_c1.receive_json()
                assert notif_ev["type"] == "notification"

                # Approve C2 & bring both Captains online
                assert tc.post(f"/api/v1/admin/captains/{c2_id}/approve", headers=admin_headers).status_code == 200
                assert tc.put("/api/v1/captains/me/availability", json={"is_online": True}, headers=c1_headers).status_code == 200
                assert tc.put("/api/v1/captains/me/availability", json={"is_online": True}, headers=c2_headers).status_code == 200

                with (
                    tc.websocket_connect(f"/api/v1/ws?token={p_tok}") as ws_p,
                    tc.websocket_connect(f"/api/v1/ws?token={c2_tok}") as ws_c2,
                ):
                    assert ws_p.receive_json()["type"] == "connected"
                    assert ws_c2.receive_json()["type"] == "connected"

                    # 1. Passenger books Ride 1 -> Both Captains receive new_ride_offer immediately
                    req1 = tc.post(
                        "/api/v1/rides/request",
                        json={
                            "pickup_latitude": 12.9784,
                            "pickup_longitude": 77.6408,
                            "pickup_address": "Indiranagar 100 Ft Road",
                            "destination_latitude": 12.9352,
                            "destination_longitude": 77.6245,
                            "destination_address": "Koramangala 4th Block",
                        },
                        headers=p_headers,
                    )
                    assert req1.status_code == 201
                    req1_id = req1.json()["id"]

                    offer1_c1 = ws_c1.receive_json()
                    offer1_c2 = ws_c2.receive_json()
                    assert offer1_c1["type"] == "new_ride_offer"
                    assert offer1_c1["request_id"] == req1_id
                    assert offer1_c2["type"] == "new_ride_offer"
                    assert offer1_c2["request_id"] == req1_id

                    # 2. Captain 1 accepts -> Passenger gets CAPTAIN_ASSIGNED + start_otp; Captain 1 gets ride WITHOUT start_otp; Captain 2 gets offer_taken
                    acc = tc.post(f"/api/v1/captains/me/rides/{req1_id}/accept", headers=c1_headers)
                    assert acc.status_code == 200
                    ride_id = acc.json()["ride_id"]

                    p_ev = ws_p.receive_json()
                    assert p_ev["type"] == "ride_status_update"
                    assert p_ev["status"] == "CAPTAIN_ASSIGNED"
                    assert p_ev["ride"]["captain"]["full_name"] == "Karan Gill"
                    pin = p_ev["ride"]["start_otp"]
                    assert pin and len(pin) == 4 and pin.isdigit()

                    c1_ev = ws_c1.receive_json()
                    assert c1_ev["type"] == "ride_status_update"
                    assert c1_ev["status"] == "CAPTAIN_ASSIGNED"
                    assert "start_otp" not in (c1_ev.get("ride") or {})

                    c2_ev = ws_c2.receive_json()
                    assert c2_ev["type"] == "offer_taken"
                    assert c2_ev["request_id"] == req1_id

                    # 3. Arriving -> Arrived -> Start -> Complete stream live WS updates to Passenger
                    assert tc.post(f"/api/v1/captains/me/rides/{ride_id}/arriving", headers=c1_headers).status_code == 200
                    assert ws_p.receive_json()["status"] == "CAPTAIN_ARRIVING"
                    assert ws_c1.receive_json()["status"] == "CAPTAIN_ARRIVING"

                    assert tc.post(f"/api/v1/captains/me/rides/{ride_id}/arrived", headers=c1_headers).status_code == 200
                    assert ws_p.receive_json()["status"] == "CAPTAIN_ARRIVED"
                    assert ws_c1.receive_json()["status"] == "CAPTAIN_ARRIVED"

                    assert tc.post(
                        f"/api/v1/captains/me/rides/{ride_id}/start",
                        json={"otp": pin},
                        headers=c1_headers,
                    ).status_code == 200
                    assert ws_p.receive_json()["status"] == "IN_PROGRESS"
                    assert ws_c1.receive_json()["status"] == "IN_PROGRESS"

                    assert tc.post(
                        f"/api/v1/captains/me/rides/{ride_id}/complete",
                        json={"actual_distance_km": 4.5},
                        headers=c1_headers,
                    ).status_code == 200
                    comp_ev = ws_p.receive_json()
                    assert comp_ev["status"] == "COMPLETED"
                    assert comp_ev["ride"]["final_fare_paise"] > 0
                    assert ws_c1.receive_json()["status"] == "COMPLETED"

                    # 4. Passenger cancels a searching request -> online Captains receive offer_taken immediately
                    req2 = tc.post(
                        "/api/v1/rides/request",
                        json={
                            "pickup_latitude": 12.9784,
                            "pickup_longitude": 77.6408,
                            "destination_latitude": 12.9352,
                            "destination_longitude": 77.6245,
                        },
                        headers=p_headers,
                    )
                    assert req2.status_code == 201
                    req2_id = req2.json()["id"]
                    assert ws_c1.receive_json()["type"] == "new_ride_offer"
                    assert ws_c2.receive_json()["type"] == "new_ride_offer"

                    assert tc.post(f"/api/v1/rides/{req2_id}/cancel", headers=p_headers).status_code == 200
                    assert ws_p.receive_json()["status"] == "CANCELLED_BY_PASSENGER"
                    assert ws_c1.receive_json()["type"] == "offer_taken"
                    assert ws_c2.receive_json()["type"] == "offer_taken"
    finally:
        fastapi_app.dependency_overrides.clear()
        await rt_engine.dispose()
