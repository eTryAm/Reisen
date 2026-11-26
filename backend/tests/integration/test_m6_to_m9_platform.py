"""Integration tests for Milestones 6-9: Admin Live Cancel, Financial Accounting & Settlements,
Promotions, Passenger Block/Unblock, Support Threads, Notifications, Reporting/CSV,
Pluggable SMS OTP Providers, Security Headers, and Readiness Probe."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import DEV_OTP, create_access_token, hash_password
from app.models.captain import Captain
from app.models.city import City, CitySettings, ServiceZone, ZoneType
from app.models.fare import FareConfiguration
from app.models.financial import Payment
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.geo_service import validate_and_build_polygon_ewkt
from app.services.rbac_seed import seed_roles_and_permissions


async def _setup_platform(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    role_map = await seed_roles_and_permissions(db)

    admin = User(
        mobile_number="9300000001",
        email="m6admin@reisen.in",
        hashed_password=hash_password("Pass@123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    await db.flush()
    db.add(UserProfile(user_id=admin.id, full_name="Super Ops Admin"))
    db.add(UserRole(user_id=admin.id, role_id=role_map["Super Admin"].id, city_id=None))

    blr = City(
        name="Bengaluru",
        state="Karnataka",
        slug="bengaluru-m6",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    db.add(blr)
    await db.flush()
    db.add(CitySettings(city_id=blr.id))

    z1 = ServiceZone(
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
    z2 = ServiceZone(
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
    db.add_all([z1, z2])
    await db.flush()

    db.add(
        FareConfiguration(
            city_id=blr.id,
            name="BLR Fare",
            base_fare_paise=1500,
            per_km_fare_paise=800,
            minimum_fare_paise=2500,
            is_active=True,
            effective_from=now - timedelta(days=1),
        )
    )
    await db.commit()

    admin_token = create_access_token(subject=str(admin.id), extra_claims={"user_type": "admin"})
    return {
        "blr_id": str(blr.id),
        "admin_headers": {"Authorization": f"Bearer {admin_token}"},
    }


async def _otp_login(client, role: str, mobile: str) -> dict[str, str]:
    await client.post(f"/api/v1/auth/{role}/request-otp", json={"mobile_number": mobile})
    ver = await client.post(
        f"/api/v1/auth/{role}/verify-otp",
        json={"mobile_number": mobile, "otp": DEV_OTP},
    )
    assert ver.status_code == 200, ver.text
    return {"Authorization": f"Bearer {ver.json()['access_token']}"}


@pytest.mark.asyncio
async def test_m6_admin_emergency_cancel_and_m7_financial_settlements(
    client, test_db: AsyncSession
):
    env = await _setup_platform(test_db)
    blr_id = env["blr_id"]
    admin_headers = env["admin_headers"]

    p_headers = await _otp_login(client, "passenger", "9300001001")
    await client.put("/api/v1/passengers/me", json={"full_name": "Kiran Mehta"}, headers=p_headers)

    c_headers = await _otp_login(client, "captain", "9300002001")
    cap_id = (await client.get("/api/v1/captains/me", headers=c_headers)).json()["id"]
    await client.put("/api/v1/captains/me", json={"full_name": "Vikram", "city_id": blr_id}, headers=c_headers)
    await client.post(f"/api/v1/admin/captains/{cap_id}/approve", headers=admin_headers)
    await client.put("/api/v1/captains/me/availability", json={"is_online": True}, headers=c_headers)

    # 1. M6: Admin emergency cancel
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
    await client.post(f"/api/v1/captains/me/rides/{b1['id']}/accept", headers=c_headers)
    live_res = await client.get("/api/v1/admin/rides/live", headers=admin_headers)
    assert live_res.status_code == 200
    live_items = live_res.json()["items"]
    assert len(live_items) == 1
    assert live_items[0]["passenger_name"] == "Kiran Mehta"
    assert live_items[0]["captain_name"] == "Vikram"

    adm_can = await client.post(
        f"/api/v1/admin/rides/{b1['id']}/cancel",
        json={"reason": "Safety escalation"},
        headers=admin_headers,
    )
    assert adm_can.status_code == 200
    assert adm_can.json()["status"] == "CANCELLED_BY_ADMIN"
    assert (await client.get("/api/v1/captains/me", headers=c_headers)).json()["is_available"] is True

    # 2. M7: Commission config + Complete a ride + Financial endpoints + Settlements
    comm_res = await client.post(
        "/api/v1/financial/commissions",
        json={
            "city_id": blr_id,
            "commission_rate_percent": 20.0,
            "minimum_commission_paise": 200,
            "effective_from": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        },
        headers=admin_headers,
    )
    assert comm_res.status_code == 201
    comm_id = comm_res.json()["id"]
    assert len((await client.get("/api/v1/financial/commissions", headers=admin_headers)).json()) >= 1

    comm_upd = await client.put(
        f"/api/v1/financial/commissions/{comm_id}",
        json={"commission_rate_percent": 20.0, "is_active": True},
        headers=admin_headers,
    )
    assert comm_upd.status_code == 200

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
    acc2 = (await client.post(f"/api/v1/captains/me/rides/{b2['id']}/accept", headers=c_headers)).json()
    pin = (await client.get("/api/v1/rides/requests/active", headers=p_headers)).json()["start_otp"]
    await client.post(f"/api/v1/captains/me/rides/{acc2['ride_id']}/start", json={"otp": pin}, headers=c_headers)
    comp = await client.post(
        f"/api/v1/captains/me/rides/{acc2['ride_id']}/complete",
        json={"actual_distance_km": 5.0},
        headers=c_headers,
    )
    assert comp.status_code == 200
    assert comp.json()["final_fare_paise"] == 5500
    assert comp.json()["commission_paise"] == 1100

    summary = (await client.get("/api/v1/financial/summary", headers=admin_headers)).json()
    assert summary["total_gross_fare_paise"] == 5500
    assert summary["total_commission_paise"] == 1100
    assert summary["outstanding_captain_dues_paise"] == 1100
    assert summary["collections_count"] == 1

    ledger_p = (await client.get("/api/v1/financial/ledger/entries?page=1&size=10", headers=admin_headers)).json()
    assert ledger_p["total"] == 3

    cash_p = (await client.get("/api/v1/financial/cash-collections?page=1&size=10", headers=admin_headers)).json()
    assert cash_p["total"] == 1
    assert cash_p["items"][0]["captain_name"] == "Vikram"

    dues = (await client.get("/api/v1/financial/captain-dues", headers=admin_headers)).json()
    assert dues[0]["outstanding_dues_paise"] == 1100

    # Generate settlement & mark paid
    gen = await client.post(
        "/api/v1/financial/settlements/generate",
        json={"captain_id": cap_id, "adjustments_paise": 0, "notes": "Weekly payout reconciliation"},
        headers=admin_headers,
    )
    assert gen.status_code == 201
    stl_id = gen.json()["id"]
    assert gen.json()["net_payable_paise"] == 1100

    stl_list = (await client.get("/api/v1/financial/settlements?page=1&size=10", headers=admin_headers)).json()
    assert stl_list["total"] == 1
    assert stl_list["items"][0]["status"] == "pending"

    paid = await client.post(
        f"/api/v1/financial/settlements/{stl_id}/mark-paid",
        json={"payment_method": "bank_transfer", "reference_number": "UTR123456"},
        headers=admin_headers,
    )
    assert paid.status_code == 200
    assert paid.json()["status"] == "paid"
    assert paid.json()["captain_outstanding_dues_paise"] == 0

    assert (await client.get("/api/v1/captains/me", headers=c_headers)).json()["outstanding_dues_paise"] == 0
    assert len((await test_db.execute(select(Payment))).scalars().all()) == 1
    # Captain received notifications (approval + settlement)
    cap_notifs = (await client.get("/api/v1/notifications", headers=c_headers)).json()
    assert len(cap_notifs) >= 2


@pytest.mark.asyncio
async def test_m8_promotions_passengers_support_notifications_and_reports(
    client, test_db: AsyncSession
):
    env = await _setup_platform(test_db)
    blr_id = env["blr_id"]
    admin_headers = env["admin_headers"]

    p1_headers = await _otp_login(client, "passenger", "9300003001")
    p2_headers = await _otp_login(client, "passenger", "9300003002")
    await client.put("/api/v1/passengers/me", json={"full_name": "Neha Singh"}, headers=p1_headers)

    # 1. Promotions CRUD + 409 duplicate
    now = datetime.now(timezone.utc)
    pr_res = await client.post(
        "/api/v1/admin/promotions",
        json={
            "code": "ride50",
            "description": "50% off",
            "discount_type": "percentage",
            "discount_percent": 50.0,
            "minimum_fare_paise": 2000,
            "maximum_discount_paise": 3000,
            "start_at": (now - timedelta(days=1)).isoformat(),
            "end_at": (now + timedelta(days=10)).isoformat(),
            "city_id": blr_id,
        },
        headers=admin_headers,
    )
    assert pr_res.status_code == 201
    assert pr_res.json()["code"] == "RIDE50"
    promo_id = pr_res.json()["id"]

    dup_pr = await client.post(
        "/api/v1/admin/promotions",
        json={
            "code": "RIDE50",
            "discount_type": "fixed",
            "discount_value_paise": 1000,
            "minimum_fare_paise": 0,
            "start_at": (now - timedelta(days=1)).isoformat(),
            "end_at": (now + timedelta(days=10)).isoformat(),
        },
        headers=admin_headers,
    )
    assert dup_pr.status_code == 409
    assert (await client.put(f"/api/v1/admin/promotions/{promo_id}", json={"is_active": False}, headers=admin_headers)).status_code == 200
    assert len((await client.get("/api/v1/admin/promotions", headers=admin_headers)).json()) == 1

    # 2. Passenger listing + block/unblock
    p_list = (await client.get("/api/v1/admin/passengers?search=Neha", headers=admin_headers)).json()
    assert len(p_list) == 1
    p1_id = p_list[0]["id"]

    blk = await client.post(
        f"/api/v1/admin/passengers/{p1_id}/block",
        json={"reason": "Suspicious activity"},
        headers=admin_headers,
    )
    assert blk.status_code == 200
    assert blk.json()["is_blocked"] is True

    blocked_book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "destination_latitude": 12.9352,
            "destination_longitude": 77.6245,
        },
        headers=p1_headers,
    )
    assert blocked_book.status_code == 403
    assert (await client.post(f"/api/v1/admin/passengers/{p1_id}/unblock", headers=admin_headers)).json()["is_blocked"] is False

    # 3. Support tickets ownership, internal note filtering, and notifications
    tkt = (
        await client.post(
            "/api/v1/support/tickets",
            json={"category": "payment_dispute", "subject": "Overcharged", "message": "Please check fare"},
            headers=p1_headers,
        )
    ).json()
    tkt_id = tkt["id"]

    # Other passenger gets 403
    assert (await client.get(f"/api/v1/support/tickets/{tkt_id}", headers=p2_headers)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/support/tickets/{tkt_id}/messages",
            json={"message": "Intruder"},
            headers=p2_headers,
        )
    ).status_code == 403

    # Admin adds internal note + public reply + resolves
    await client.post(
        f"/api/v1/support/tickets/{tkt_id}/messages",
        json={"message": "Internal fraud check OK", "is_internal_note": True},
        headers=admin_headers,
    )
    await client.post(
        f"/api/v1/support/tickets/{tkt_id}/messages",
        json={"message": "We have reviewed your receipt.", "is_internal_note": False},
        headers=admin_headers,
    )
    await client.put(
        f"/api/v1/support/tickets/{tkt_id}",
        json={"status": "resolved"},
        headers=admin_headers,
    )

    p1_thread = (await client.get(f"/api/v1/support/tickets/{tkt_id}", headers=p1_headers)).json()
    assert len(p1_thread["messages"]) == 2  # internal note hidden!
    assert all(not m["is_internal_note"] for m in p1_thread["messages"])

    adm_thread = (await client.get(f"/api/v1/support/tickets/{tkt_id}", headers=admin_headers)).json()
    assert len(adm_thread["messages"]) == 3  # admin sees internal note!

    # 4. Notifications unread count, broadcast, read-all
    bcast = await client.post(
        "/api/v1/notifications/broadcast",
        json={"target": "all_passengers", "subject": "Monsoon Advisory", "body": "Ride safe!"},
        headers=admin_headers,
    )
    assert bcast.status_code == 201
    assert bcast.json()["recipients_count"] == 2

    unread = (await client.get("/api/v1/notifications/unread-count", headers=p1_headers)).json()
    assert unread["unread_count"] >= 3
    await client.put("/api/v1/notifications/read-all", headers=p1_headers)
    assert (await client.get("/api/v1/notifications/unread-count", headers=p1_headers)).json()["unread_count"] == 0

    # 5. Reporting overview + CSV export
    rep = await client.get("/api/v1/admin/reports/overview", headers=admin_headers)
    assert rep.status_code == 200
    assert len(rep.json()["cities"]) == 1

    csv_res = await client.get("/api/v1/admin/reports/export.csv", headers=admin_headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Bengaluru" in csv_res.text


@pytest.mark.asyncio
async def test_m9_health_ready_security_headers_and_sms_fail_closed(client, monkeypatch):
    # 1. Security headers + /health/ready
    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    data = ready.json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert data["redis"] == "ok"
    assert ready.headers["X-Content-Type-Options"] == "nosniff"
    assert ready.headers["X-Frame-Options"] == "DENY"

    # 2. Pluggable SMS providers fail closed with 503 when misconfigured
    settings = get_settings()
    monkeypatch.setattr(settings, "SMS_PROVIDER", "twilio")
    monkeypatch.setattr(settings, "TWILIO_ACCOUNT_SID", "")
    res_twilio = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": "9876500001"},
    )
    assert res_twilio.status_code == 503

    monkeypatch.setattr(settings, "SMS_PROVIDER", "development")
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    res_prod_dev = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": "9876500001"},
    )
    assert res_prod_dev.status_code == 503


@pytest.mark.asyncio
async def test_m10_production_config_validation_and_ready_health(client, monkeypatch):
    from app.core.config import validate_production_settings

    base_settings = get_settings()

    # Non-production settings are allowed even with dev defaults
    validate_production_settings(
        base_settings.model_copy(
            update={"ENVIRONMENT": "development", "SECRET_KEY": "short", "SMS_PROVIDER": "development"}
        )
    )

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "too-short-secret",
                    "SMS_PROVIDER": "msg91",
                    "CORS_ORIGINS": "https://app.reisen.in",
                }
            )
        )

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "REPLACE_WITH_A_RANDOM_64_CHAR_HEX_STRING_FOR_PRODUCTION",
                    "SMS_PROVIDER": "msg91",
                    "CORS_ORIGINS": "https://app.reisen.in",
                }
            )
        )

    with pytest.raises(RuntimeError, match="SMS_PROVIDER"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "a" * 40,
                    "SMS_PROVIDER": "development",
                    "CORS_ORIGINS": "https://app.reisen.in",
                }
            )
        )

    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "a" * 40,
                    "SMS_PROVIDER": "msg91",
                    "CORS_ORIGINS": "*",
                }
            )
        )

    with pytest.raises(RuntimeError, match="GEOAPIFY_API_KEY"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "x" * 40,
                    "SMS_PROVIDER": "msg91",
                    "CORS_ORIGINS": "https://reisen.youthempowerment.in",
                    "MAPS_PROVIDER": "geoapify_ors",
                    "GEOAPIFY_API_KEY": "",
                    "OPENROUTESERVICE_API_KEY": "ors-test-key",
                    "MAP_TILE_URL": "https://maps.example.com/tiles/{z}/{x}/{y}.png",
                }
            )
        )

    with pytest.raises(RuntimeError, match="tile.openstreetmap.org"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "x" * 40,
                    "SMS_PROVIDER": "msg91",
                    "CORS_ORIGINS": "https://reisen.youthempowerment.in",
                    "MAPS_PROVIDER": "geoapify_ors",
                    "GEOAPIFY_API_KEY": "geo-test-key",
                    "OPENROUTESERVICE_API_KEY": "ors-test-key",
                    "MAP_TILE_URL": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                }
            )
        )

    validate_production_settings(
        base_settings.model_copy(
            update={
                "ENVIRONMENT": "production",
                "SECRET_KEY": "x" * 40,
                "SMS_PROVIDER": "msg91",
                "CORS_ORIGINS": "https://reisen.youthempowerment.in",
                "MAPS_PROVIDER": "auto",
                "GEOAPIFY_API_KEY": "geo-test-key",
                "OPENROUTESERVICE_API_KEY": "ors-test-key",
                "MAP_TILE_URL": "https://maps.example.com/tiles/{z}/{x}/{y}.png",
            }
        )
    )

    # Trailing slashes in CORS_ORIGINS are normalized cleanly for browser Origin matching
    normalized_cors_settings = base_settings.model_copy(
        update={"CORS_ORIGINS": "https://reisen-sage.vercel.app/, https://reisen.youthempowerment.in/"}
    )
    assert normalized_cors_settings.cors_origins_list == [
        "https://reisen-sage.vercel.app",
        "https://reisen.youthempowerment.in",
    ]

    # /health/ready marks production degraded (503) when SMS_PROVIDER=development
    monkeypatch.setattr(base_settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(base_settings, "SMS_PROVIDER", "development")
    ready = await client.get("/health/ready")
    assert ready.status_code == 503
    body = ready.json()
    assert body["status"] == "degraded"
    assert body["sms_ready"] is False

    # OTP_PROVIDER=disabled is allowed safely at boot/readiness in production,
    # while OTP send endpoints fail closed cleanly with HTTP 503 until DLT + creds are ready.
    monkeypatch.setattr(base_settings, "SMS_PROVIDER", None)
    monkeypatch.setattr(base_settings, "OTP_PROVIDER", "disabled")
    monkeypatch.setattr(base_settings, "GEOAPIFY_API_KEY", "geo-test-key")
    monkeypatch.setattr(base_settings, "OPENROUTESERVICE_API_KEY", "ors-test-key")
    monkeypatch.setattr(base_settings, "MAP_TILE_URL", "https://maps.example.com/tiles/{z}/{x}/{y}.png")
    ready_disabled = await client.get("/health/ready")
    assert ready_disabled.status_code == 200
    dbody = ready_disabled.json()
    assert dbody["otp_provider"] == "disabled"
    assert dbody["otp_enabled"] is False
    otp_blocked = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": "9876500001"},
    )
    assert otp_blocked.status_code == 503

    # Indian SMS providers require DLT config in production before dispatch
    monkeypatch.setattr(base_settings, "OTP_PROVIDER", "fast2sms")
    monkeypatch.setattr(base_settings, "FAST2SMS_API_KEY", "fast-key-only")
    monkeypatch.setattr(base_settings, "DLT_ENTITY_ID", "")
    dlt_missing = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": "9876500001"},
    )
    assert dlt_missing.status_code == 503

    # Fast2SMS WhatsApp OTP requires phone_number_id + message_id/template_name (no Indian DLT needed)
    monkeypatch.setattr(base_settings, "OTP_PROVIDER", "fast2sms_whatsapp")
    monkeypatch.setattr(base_settings, "FAST2SMS_WHATSAPP_PHONE_NUMBER_ID", "")
    monkeypatch.setattr(base_settings, "FAST2SMS_WHATSAPP_MESSAGE_ID", "")
    monkeypatch.setattr(base_settings, "FAST2SMS_WHATSAPP_TEMPLATE_NAME", "")
    wa_missing = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": "9876500001"},
    )
    assert wa_missing.status_code == 503

    # Mock Fast2SMS WhatsApp GET dispatch and verify expected query params + auth header
    from app.services import otp_service

    captured_wa: dict = {}

    class _FakeResp:
        status_code = 200

        def json(self):
            return {"status": True, "message": "Message sent successfully", "request_id": "wa-test-1"}

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, *, headers=None, params=None):
            captured_wa["method"] = "GET"
            captured_wa["url"] = url
            captured_wa["headers"] = headers
            captured_wa["params"] = params
            return _FakeResp()

    monkeypatch.setattr(otp_service.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(base_settings, "FAST2SMS_WHATSAPP_PHONE_NUMBER_ID", "1532974966557567")
    monkeypatch.setattr(base_settings, "FAST2SMS_WHATSAPP_MESSAGE_ID", "47999")
    ready_wa = await client.get("/health/ready")
    assert ready_wa.status_code == 200
    assert ready_wa.json()["otp_provider"] == "fast2sms_whatsapp"
    assert ready_wa.json()["otp_enabled"] is True

    wa_ok = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": "+919876500001"},
    )
    assert wa_ok.status_code == 200
    assert captured_wa["method"] == "GET"
    assert captured_wa["url"] == "https://www.fast2sms.com/dev/whatsapp"
    assert captured_wa["headers"]["Authorization"] == "fast-key-only"
    assert captured_wa["params"]["phone_number_id"] == "1532974966557567"
    assert captured_wa["params"]["message_id"] == "47999"
    assert captured_wa["params"]["numbers"] == "9876500001"
    assert len(captured_wa["params"]["variables_values"]) == 6

    # COOKIE_SECURE=false is rejected in production
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        validate_production_settings(
            base_settings.model_copy(
                update={
                    "ENVIRONMENT": "production",
                    "SECRET_KEY": "x" * 40,
                    "OTP_PROVIDER": "disabled",
                    "SMS_PROVIDER": None,
                    "COOKIE_SECURE": False,
                    "CORS_ORIGINS": "https://reisen.youthempowerment.in",
                    "MAPS_PROVIDER": "auto",
                    "GEOAPIFY_API_KEY": "geo-test-key",
                    "OPENROUTESERVICE_API_KEY": "ors-test-key",
                    "MAP_TILE_URL": "https://maps.example.com/tiles/{z}/{x}/{y}.png",
                }
            )
        )


@pytest.mark.asyncio
async def test_m10_maps_status_uses_geoapify_and_ors_in_production_and_blocks_dev(client, monkeypatch):
    from fastapi import HTTPException
    from app.services.maps_service import get_maps_provider

    settings = get_settings()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "MAPS_PROVIDER", "auto")
    monkeypatch.setattr(settings, "GEOAPIFY_API_KEY", "")
    monkeypatch.setattr(settings, "OPENROUTESERVICE_API_KEY", "")
    monkeypatch.setattr(settings, "MAP_TILE_URL", "")

    res_unconf = await client.get("/api/v1/maps/status")
    assert res_unconf.status_code == 200
    assert res_unconf.json()["ready"] is False

    monkeypatch.setattr(settings, "GEOAPIFY_API_KEY", "test-geoapify-key")
    monkeypatch.setattr(settings, "OPENROUTESERVICE_API_KEY", "test-ors-key")
    monkeypatch.setattr(settings, "MAP_TILE_URL", "https://maps.example.com/v1/tile/{z}/{x}/{y}.png")

    res_ok = await client.get("/api/v1/maps/status")
    assert res_ok.status_code == 200
    data_ok = res_ok.json()
    assert data_ok["provider"] == "geoapify+openrouteservice"
    assert data_ok["ready"] is True
    assert data_ok["tile_configured"] is True

    cfg_res = await client.get("/api/v1/maps/config")
    assert cfg_res.status_code == 200
    cfg = cfg_res.json()
    assert cfg["tile_url"] == "https://maps.example.com/v1/tile/{z}/{x}/{y}.png"
    assert "test-geoapify-key" not in str(cfg)
    assert "test-ors-key" not in str(cfg)

    monkeypatch.setattr(settings, "MAPS_PROVIDER", "dev")
    with pytest.raises(HTTPException) as exc:
        get_maps_provider()
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_m10_admin_login_brute_force_rate_limit(client):
    import pyotp
    from uuid import uuid4
    from app.core.database import get_db
    from app.core.security import hash_password
    from app.main import app
    from app.models.user import User, UserRole, UserType
    from app.services.rbac_seed import seed_roles_and_permissions

    unique_hex = uuid4().hex[:8]
    email = f"sec_admin_{unique_hex}@reisen.in"
    totp_secret = pyotp.random_base32()

    db_dep = app.dependency_overrides.get(get_db, get_db)
    db_gen = db_dep()
    db = await anext(db_gen)
    try:
        role_map = await seed_roles_and_permissions(db)
        admin_user = User(
            mobile_number=f"99{int(unique_hex, 16) % 100000000:08d}",
            email=email,
            hashed_password=hash_password("CorrectAdminPass!123"),
            totp_secret=totp_secret,
            user_type=UserType.admin,
            is_active=True,
            is_verified=True,
        )
        db.add(admin_user)
        await db.flush()
        db.add(UserRole(user_id=admin_user.id, role_id=role_map["Super Admin"].id))
        await db.commit()
    finally:
        await db_gen.aclose()

    # Successful login works first
    ok_res = await client.post(
        "/api/v1/auth/admin/login",
        json={
            "email": email,
            "password": "CorrectAdminPass!123",
            "totp_code": pyotp.TOTP(totp_secret).now(),
        },
    )
    assert ok_res.status_code == 200

    # 10 failed attempts -> 401; 11th -> 429 lockout
    for i in range(10):
        bad_res = await client.post(
            "/api/v1/auth/admin/login",
            json={
                "email": email,
                "password": f"WrongPass_{i}",
                "totp_code": "000000",
            },
        )
        assert bad_res.status_code == 401

    locked_res = await client.post(
        "/api/v1/auth/admin/login",
        json={
            "email": email,
            "password": "CorrectAdminPass!123",
            "totp_code": pyotp.TOTP(totp_secret).now(),
        },
    )
    assert locked_res.status_code == 429


@pytest.mark.asyncio
async def test_m10_kyc_document_validation_and_admin_file_download(client, monkeypatch, tmp_path):
    from uuid import uuid4
    from app.core.database import get_db
    from app.core.security import create_access_token
    from app.main import app
    from app.models.user import User, UserRole, UserType
    from app.services.rbac_seed import seed_roles_and_permissions

    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    # Authenticate a fresh captain via dev OTP
    cap_mobile = f"98{uuid4().int % 100000000:08d}"
    otp_req = await client.post(
        "/api/v1/auth/captain/request-otp",
        json={"mobile_number": cap_mobile},
    )
    assert otp_req.status_code == 200
    otp_code = otp_req.json().get("dev_otp") or "123456"
    cap_auth = await client.post(
        "/api/v1/auth/captain/verify-otp",
        json={"mobile_number": cap_mobile, "otp": otp_code},
    )
    assert cap_auth.status_code == 200
    cap_headers = {"Authorization": f"Bearer {cap_auth.json()['access_token']}"}

    # Fetch captain ID
    cap_me = await client.get("/api/v1/captains/me", headers=cap_headers)
    assert cap_me.status_code == 200
    captain_id = cap_me.json()["id"]

    # Create Super Admin token for downloading KYC files using the active test DB dependency
    db_dep = app.dependency_overrides.get(get_db, get_db)
    db_gen = db_dep()
    db = await anext(db_gen)
    try:
        role_map = await seed_roles_and_permissions(db)
        admin_user = User(
            mobile_number=f"97{uuid4().int % 100000000:08d}",
            email=f"kyc_viewer_{uuid4().hex[:8]}@reisen.in",
            user_type=UserType.admin,
            is_active=True,
            is_verified=True,
        )
        db.add(admin_user)
        await db.flush()
        db.add(UserRole(user_id=admin_user.id, role_id=role_map["Super Admin"].id))
        await db.commit()
        admin_token = create_access_token(str(admin_user.id), {"user_type": "admin"})
    finally:
        await db_gen.aclose()

    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Reject disallowed extension and empty files
    bad_ext = await client.post(
        "/api/v1/captains/me/documents",
        headers=cap_headers,
        data={"document_type": "driving_license_front"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    empty_file = await client.post(
        "/api/v1/captains/me/documents",
        headers=cap_headers,
        data={"document_type": "driving_license_front"},
        files={"file": ("dl.png", b"", "image/png")},
    )
    assert empty_file.status_code == 400

    # In production mode, enforce file magic bytes match extension
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    spoofed_png = await client.post(
        "/api/v1/captains/me/documents",
        headers=cap_headers,
        data={"document_type": "driving_license_front"},
        files={"file": ("spoof.png", b"<html>not-a-png</html>", "image/png")},
    )
    assert spoofed_png.status_code == 400

    valid_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    ok_upload = await client.post(
        "/api/v1/captains/me/documents",
        headers=cap_headers,
        data={"document_type": "driving_license_front"},
        files={"file": ("dl.png", valid_png, "image/png")},
    )
    assert ok_upload.status_code in (200, 201)
    doc_id = ok_upload.json()["id"]

    # Admin can download/view the uploaded KYC document bytes
    dl_res = await client.get(
        f"/api/v1/admin/captains/{captain_id}/documents/{doc_id}/file",
        headers=admin_headers,
    )
    assert dl_res.status_code == 200
    assert dl_res.content == valid_png
