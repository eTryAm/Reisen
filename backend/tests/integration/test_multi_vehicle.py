"""
Comprehensive Integration Tests for Multi-Vehicle Ride Booking System.

Covers:
1. Dynamic Vehicle Categories (Bike, E-Rickshaw, Auto Coming Soon, plus future Admin creation)
2. Independent Category Pricing Engine + City/Zone isolation + Config Versions
3. Single-Route Multi-Category Estimates (`POST /rides/estimates`)
4. Server-Side Coming-Soon Enforcement (`Auto` blocked until Admin activates it)
5. Area Availability Overrides (City/Zone enable & disable per vehicle category)
6. Captain Category Isolation, Multi-Vehicle Registration, Admin Vehicle Approval & Switching
7. Atomic Ride Acceptance, Nearby Captain Filtering, and Historical Fare Immutability
8. Admin Live/All Rides Filtering, Audit Trail, and RBAC Enforcement
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import get_redis
from app.core.security import DEV_OTP, create_access_token, hash_password
from app.main import app as fastapi_app
from app.models.audit import AuditLog
from app.models.city import City, CitySettings, ServiceZone, ZoneType
from app.models.fare import FareBreakdown, FareConfiguration
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.geo_service import validate_and_build_polygon_ewkt
from app.services.rbac_seed import seed_roles_and_permissions
from app.services.vehicle_category_service import ensure_default_vehicle_categories


async def _seed_multi_vehicle_env(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    role_map = await seed_roles_and_permissions(db)
    categories = await ensure_default_vehicle_categories(db, seed_default_fares=True)

    admin = User(
        mobile_number="9300000001",
        email="mvadmin@reisen.in",
        hashed_password=hash_password("Pass@123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    await db.flush()
    db.add(UserProfile(user_id=admin.id, full_name="Multi Fleet Admin"))
    db.add(UserRole(user_id=admin.id, role_id=role_map["Super Admin"].id, city_id=None))

    city = City(
        name="Indore",
        state="Madhya Pradesh",
        slug="indore-mv",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    db.add(city)
    await db.flush()
    db.add(CitySettings(city_id=city.id))

    zone_vijay = ServiceZone(
        city_id=city.id,
        name="Vijay Nagar",
        slug="vijay-nagar-mv",
        zone_type=ZoneType.standard,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[75.870, 22.730], [75.920, 22.730], [75.920, 22.770], [75.870, 22.770]]
        ),
    )
    zone_rajwada = ServiceZone(
        city_id=city.id,
        name="Rajwada",
        slug="rajwada-mv",
        zone_type=ZoneType.standard,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[75.835, 22.705], [75.875, 22.705], [75.875, 22.735], [75.835, 22.735]]
        ),
    )
    db.add_all([zone_vijay, zone_rajwada])
    await db.flush()

    # Independent city fares for Bike vs E-Rickshaw
    db.add(
        FareConfiguration(
            city_id=city.id,
            vehicle_category_id=categories["bike"].id,
            name="Indore Bike Standard",
            base_fare_paise=1500,
            per_km_fare_paise=700,
            per_minute_fare_paise=0,
            booking_fee_paise=0,
            minimum_fare_paise=2000,
            min_distance_km=0.0,
            waiting_charge_per_min_paise=100,
            cancellation_charge_paise=1500,
            free_waiting_minutes=3,
            rounding_unit_paise=1,
            surge_multiplier=1.0,
            config_version=1,
            is_active=True,
            effective_from=now - timedelta(days=1),
        )
    )
    db.add(
        FareConfiguration(
            city_id=city.id,
            vehicle_category_id=categories["e_rickshaw"].id,
            name="Indore E-Rickshaw Standard",
            base_fare_paise=2000,
            per_km_fare_paise=900,
            per_minute_fare_paise=100,
            booking_fee_paise=200,
            minimum_fare_paise=3500,
            min_distance_km=0.5,
            waiting_charge_per_min_paise=150,
            cancellation_charge_paise=2000,
            free_waiting_minutes=3,
            rounding_unit_paise=100,
            surge_multiplier=1.0,
            config_version=1,
            is_active=True,
            effective_from=now - timedelta(days=1),
        )
    )
    category_ids = {slug: str(cat.id) for slug, cat in categories.items()}
    city_id = str(city.id)
    zone_vijay_id = str(zone_vijay.id)
    zone_rajwada_id = str(zone_rajwada.id)
    await db.commit()

    admin_token = create_access_token(subject=str(admin.id), extra_claims={"user_type": "admin"})
    return {
        "admin": admin,
        "admin_headers": {"Authorization": f"Bearer {admin_token}"},
        "city_id": city_id,
        "zone_vijay_id": zone_vijay_id,
        "zone_rajwada_id": zone_rajwada_id,
        "category_ids": category_ids,
    }


async def _otp_login(client, role: str, mobile: str) -> dict[str, str]:
    r1 = await client.post(f"/api/v1/auth/{role}/request-otp", json={"mobile_number": mobile})
    assert r1.status_code == 200, r1.text
    r2 = await client.post(
        f"/api/v1/auth/{role}/verify-otp",
        json={"mobile_number": mobile, "otp": DEV_OTP},
    )
    assert r2.status_code == 200, r2.text
    return {"Authorization": f"Bearer {r2.json()['access_token']}"}


async def _setup_approved_captain(
    client,
    admin_headers: dict[str, str],
    city_id: str,
    mobile: str,
    full_name: str,
    reg_number: str,
    vehicle_category_slug: str,
    lat: float = 22.753,
    lng: float = 75.894,
) -> tuple[dict[str, str], dict]:
    headers = await _otp_login(client, "captain", mobile)
    me = (await client.get("/api/v1/captains/me", headers=headers)).json()
    await client.put(
        "/api/v1/captains/me",
        json={"full_name": full_name, "city_id": city_id},
        headers=headers,
    )
    veh = await client.post(
        "/api/v1/captains/me/vehicle",
        json={
            "registration_number": reg_number,
            "make": "Mahindra" if vehicle_category_slug == "e_rickshaw" else "Honda",
            "model": "Treo" if vehicle_category_slug == "e_rickshaw" else "Shine",
            "color": "Green" if vehicle_category_slug == "e_rickshaw" else "Black",
            "year": 2024,
            "vehicle_category_slug": vehicle_category_slug,
        },
        headers=headers,
    )
    assert veh.status_code == 200, veh.text
    assert veh.json()["vehicle_category_slug"] == vehicle_category_slug

    app_res = await client.post(f"/api/v1/admin/captains/{me['id']}/approve", headers=admin_headers)
    assert app_res.status_code == 200, app_res.text

    on_res = await client.patch(
        "/api/v1/captains/me/availability",
        json={"is_online": True, "latitude": lat, "longitude": lng},
        headers=headers,
    )
    assert on_res.status_code == 200, on_res.text
    return headers, app_res.json()


@pytest.mark.asyncio
async def test_multi_vehicle_estimates_coming_soon_block_and_category_dispatch(
    client, test_db: AsyncSession
):
    env = await _seed_multi_vehicle_env(test_db)
    admin_headers = env["admin_headers"]
    city_id = env["city_id"]

    # 1. Public category listing exposes Bike, E-Rickshaw, Auto (Coming Soon)
    pub_cats = (await client.get(f"/api/v1/vehicle-categories?city_id={city_id}")).json()
    slugs = [c["slug"] for c in pub_cats]
    assert slugs == ["bike", "e_rickshaw", "auto"]
    auto_cat = next(c for c in pub_cats if c["slug"] == "auto")
    assert auto_cat["is_coming_soon"] is True
    assert auto_cat["is_bookable"] is False

    # Setup 1 Bike Captain + 1 E-Rickshaw Captain in Indore
    bike_cap_headers, _ = await _setup_approved_captain(
        client, admin_headers, city_id, "9300001001", "Raj Bike", "MP-09-BK-1001", "bike"
    )
    erick_cap_headers, _ = await _setup_approved_captain(
        client, admin_headers, city_id, "9300001002", "Mohan ERick", "MP-09-ER-2002", "e_rickshaw"
    )

    p_headers = await _otp_login(client, "passenger", "9300002001")
    await client.put("/api/v1/passengers/me", json={"full_name": "Priya S"}, headers=p_headers)

    # 2. Multi-category estimates return distinct prices per vehicle category from a single route
    est_res = await client.post(
        "/api/v1/rides/estimates",
        json={
            "pickup_latitude": 22.7530,
            "pickup_longitude": 75.8940,
            "destination_latitude": 22.7190,
            "destination_longitude": 75.8577,
        },
        headers=p_headers,
    )
    assert est_res.status_code == 200, est_res.text
    est_data = est_res.json()
    assert est_data["is_serviceable"] is True
    est_by_slug = {c["vehicle_category_slug"]: c for c in est_data["categories"]}
    assert set(est_by_slug.keys()) == {"bike", "e_rickshaw", "auto"}
    assert est_by_slug["bike"]["is_bookable"] is True
    assert est_by_slug["e_rickshaw"]["is_bookable"] is True
    assert est_by_slug["auto"]["is_coming_soon"] is True
    assert est_by_slug["auto"]["is_bookable"] is False
    # E-Rickshaw fare differs independently from Bike fare
    assert est_by_slug["e_rickshaw"]["estimated_fare_paise"] > est_by_slug["bike"]["estimated_fare_paise"]

    # 3. Nearby captain filtering matches category strictly
    nearby_bike = (
        await client.get("/api/v1/captains/nearby?lat=22.753&lng=75.894&vehicle_category=bike", headers=p_headers)
    ).json()
    assert nearby_bike["count"] == 1
    assert nearby_bike["captains"][0]["vehicle_category_slug"] == "bike"

    nearby_erick = (
        await client.get(
            "/api/v1/captains/nearby?lat=22.753&lng=75.894&vehicle_category=e_rickshaw",
            headers=p_headers,
        )
    ).json()
    assert nearby_erick["count"] == 1
    assert nearby_erick["captains"][0]["vehicle_category_slug"] == "e_rickshaw"

    # 4. Server-side validation rejects Coming Soon category ('auto')
    auto_book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 22.7530,
            "pickup_longitude": 75.8940,
            "pickup_address": "Vijay Nagar",
            "destination_latitude": 22.7190,
            "destination_longitude": 75.8577,
            "destination_address": "Rajwada",
            "vehicle_category": "auto",
        },
        headers=p_headers,
    )
    assert auto_book.status_code == 400
    assert "coming soon" in auto_book.json()["detail"].lower()

    # 5. Passenger books an E-Rickshaw ride -> ONLY E-Rickshaw captain sees offer; Bike captain gets 0 & cannot accept
    erick_book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 22.7530,
            "pickup_longitude": 75.8940,
            "pickup_address": "Vijay Nagar Square",
            "destination_latitude": 22.7190,
            "destination_longitude": 75.8577,
            "destination_address": "Rajwada Palace",
            "vehicle_category": "e_rickshaw",
        },
        headers=p_headers,
    )
    assert erick_book.status_code == 201, erick_book.text
    req_data = erick_book.json()
    req_id = req_data["id"]
    assert req_data["vehicle_category_slug"] == "e_rickshaw"
    assert req_data["vehicle_category_name"] == "E-Rickshaw"
    assert req_data["estimated_fare_paise"] == est_by_slug["e_rickshaw"]["estimated_fare_paise"]

    bike_offers = (await client.get("/api/v1/captains/me/offers", headers=bike_cap_headers)).json()
    assert len(bike_offers) == 0

    erick_offers = (await client.get("/api/v1/captains/me/offers", headers=erick_cap_headers)).json()
    assert len(erick_offers) == 1
    assert erick_offers[0]["request_id"] == req_id
    assert erick_offers[0]["vehicle_category_slug"] == "e_rickshaw"

    # Cross-category accept attempt by Bike captain must fail with 403
    wrong_accept = await client.post(f"/api/v1/captains/me/rides/{req_id}/accept", headers=bike_cap_headers)
    assert wrong_accept.status_code == 403

    # 6. Admin live & all rides filter accurately by category
    live_erick = (
        await client.get("/api/v1/admin/rides/live?vehicle_category_slug=e_rickshaw", headers=admin_headers)
    ).json()
    assert live_erick["total"] == 1
    assert live_erick["items"][0]["vehicle_category_slug"] == "e_rickshaw"

    live_bike = (
        await client.get("/api/v1/admin/rides/live?vehicle_category_slug=bike", headers=admin_headers)
    ).json()
    assert live_bike["total"] == 0

    # 7. Historical fare immutability: Admin raises E-Rickshaw rate while booking is active -> completion keeps original booked rate
    acc = await client.post(f"/api/v1/captains/me/rides/{req_id}/accept", headers=erick_cap_headers)
    assert acc.status_code == 200, acc.text
    assert acc.json()["vehicle_category_slug"] == "e_rickshaw"

    upd_policy = await client.put(
        f"/api/v1/cities/{city_id}/fare-policy",
        json={
            "vehicle_category_slug": "e_rickshaw",
            "name": "Indore E-Rickshaw Surge Update",
            "base_fare_paise": 9900,
            "per_km_fare_paise": 5000,
            "minimum_fare_paise": 15000,
            "per_minute_fare_paise": 500,
            "booking_fee_paise": 1000,
            "waiting_charge_per_min_paise": 200,
            "cancellation_charge_paise": 3000,
            "free_waiting_minutes": 3,
            "rounding_unit_paise": 100,
            "surge_multiplier": 1.5,
        },
        headers=admin_headers,
    )
    assert upd_policy.status_code == 200, upd_policy.text

    # Verify Bike city fare config was NOT deactivated by updating E-Rickshaw fare config
    bike_pricing = (
        await client.get(f"/api/v1/cities/{city_id}/pricing?vehicle_category_slug=bike", headers=admin_headers)
    ).json()
    assert bike_pricing["active_fare_config"]["base_fare_paise"] == 1500

    # Complete ongoing E-Rickshaw ride at same distance -> uses original booked snapshot (NOT 9900p base!)
    await client.post(f"/api/v1/captains/me/rides/{req_id}/arrived", headers=erick_cap_headers)
    p_active = (await client.get("/api/v1/rides/requests/active", headers=p_headers)).json()
    start = await client.post(
        f"/api/v1/captains/me/rides/{req_id}/start",
        json={"otp": p_active["start_otp"]},
        headers=erick_cap_headers,
    )
    assert start.status_code == 200
    comp = await client.post(
        f"/api/v1/captains/me/rides/{req_id}/complete",
        json={},
        headers=erick_cap_headers,
    )
    assert comp.status_code == 200, comp.text
    assert comp.json()["final_fare_paise"] == req_data["estimated_fare_paise"]

    receipt = (await client.get(f"/api/v1/rides/{req_id}/receipt", headers=p_headers)).json()
    assert receipt["vehicle_category_slug"] == "e_rickshaw"
    assert receipt["final_fare_paise"] == req_data["estimated_fare_paise"]
    assert receipt["booking_fee_paise"] == 200


@pytest.mark.asyncio
async def test_admin_activate_auto_area_overrides_and_captain_vehicle_approval(
    client, test_db: AsyncSession
):
    env = await _seed_multi_vehicle_env(test_db)
    admin_headers = env["admin_headers"]
    city_id = env["city_id"]
    zone_vijay_id = env["zone_vijay_id"]
    category_ids = env["category_ids"]

    p_headers = await _otp_login(client, "passenger", "9300003001")
    cap_headers, cap_data = await _setup_approved_captain(
        client, admin_headers, city_id, "9300004001", "Suresh Multi", "MP-09-MB-4001", "bike"
    )

    # 1. RBAC: passenger cannot access admin category management
    forb = await client.get("/api/v1/vehicle-categories/admin", headers=p_headers)
    assert forb.status_code == 403

    # 2. Approved Bike captain tries registering Auto while Auto is Coming Soon -> rejected
    auto_veh_400 = await client.post(
        "/api/v1/captains/me/vehicle",
        json={
            "registration_number": "MP-09-AU-7777",
            "make": "Bajaj",
            "model": "RE Compact",
            "color": "Yellow",
            "year": 2024,
            "vehicle_category_slug": "auto",
        },
        headers=cap_headers,
    )
    assert auto_veh_400.status_code == 400

    # 3. Admin activates Auto category (flips is_coming_soon=False, is_active=True)
    auto_id = category_ids["auto"]
    act_auto = await client.put(
        f"/api/v1/vehicle-categories/admin/{auto_id}",
        json={"is_active": True, "is_coming_soon": False},
        headers=admin_headers,
    )
    assert act_auto.status_code == 200, act_auto.text
    assert act_auto.json()["is_bookable"] is True

    # Audit log recorded for Auto activation
    audit_row = (
        await test_db.execute(
            select(AuditLog).where(
                AuditLog.resource_id == auto_id,
                AuditLog.action == "vehicle_category_update",
            )
        )
    ).scalar_one_or_none()
    assert audit_row is not None

    # 4. Now Captain can register an Auto; it enters pending_verification without disabling their active Bike
    auto_veh = await client.post(
        "/api/v1/captains/me/vehicle",
        json={
            "registration_number": "MP-09-AU-7777",
            "make": "Bajaj",
            "model": "RE Compact",
            "color": "Yellow",
            "year": 2024,
            "vehicle_category_slug": "auto",
        },
        headers=cap_headers,
    )
    assert auto_veh.status_code == 200, auto_veh.text
    assert auto_veh.json()["approval_status"] == "pending_verification"
    assert auto_veh.json()["is_active"] is False

    # Captain cannot activate unapproved Auto yet
    premature_switch = await client.post(
        f"/api/v1/captains/me/vehicles/{auto_veh.json()['id']}/activate",
        headers=cap_headers,
    )
    assert premature_switch.status_code == 400

    # Admin reviews & approves the Captain's Auto vehicle
    rev_veh = await client.post(
        f"/api/v1/admin/captains/{cap_data['id']}/vehicles/{auto_veh.json()['id']}/review",
        json={"status": "approved"},
        headers=admin_headers,
    )
    assert rev_veh.status_code == 200, rev_veh.text

    # Captain switches operating vehicle to Auto cleanly
    sw = await client.post(
        f"/api/v1/captains/me/vehicles/{auto_veh.json()['id']}/activate",
        headers=cap_headers,
    )
    assert sw.status_code == 200, sw.text
    active_v = next(v for v in sw.json()["vehicles"] if v["is_active"])
    assert active_v["vehicle_category_slug"] == "auto"

    # Second Auto captain to test concurrent single-winner acceptance
    cap2_headers, _ = await _setup_approved_captain(
        client, admin_headers, city_id, "9300004002", "Karan Auto2", "MP-09-AU-8888", "auto"
    )

    # 5. Passenger can now book Auto!
    auto_book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 22.7530,
            "pickup_longitude": 75.8940,
            "pickup_address": "Vijay Nagar",
            "destination_latitude": 22.7190,
            "destination_longitude": 75.8577,
            "destination_address": "Rajwada",
            "vehicle_category": "auto",
        },
        headers=p_headers,
    )
    assert auto_book.status_code == 201, auto_book.text
    auto_req_id = auto_book.json()["id"]
    assert auto_book.json()["vehicle_category_slug"] == "auto"
    assert auto_book.json()["vehicle_category_name"] == "Auto"

    # Both Auto captains receive the Auto offer; enforce Redis lock contention + single-winner DB guard
    cap_offers = (await client.get("/api/v1/captains/me/offers", headers=cap_headers)).json()
    assert len(cap_offers) == 1
    assert cap_offers[0]["vehicle_category_slug"] == "auto"
    cap2_offers = (await client.get("/api/v1/captains/me/offers", headers=cap2_headers)).json()
    assert len(cap2_offers) == 1

    # Simulate distributed Redis claim lock already held by another worker -> 409 immediately
    redis_override = fastapi_app.dependency_overrides[get_redis]
    fake_redis = redis_override()
    if hasattr(fake_redis, "__anext__"):
        fake_redis = await anext(fake_redis)
    await fake_redis.set(f"ride_accept_lock:{auto_req_id}", "other-captain", nx=True, ex=15)
    locked_accept = await client.post(
        f"/api/v1/captains/me/rides/{auto_req_id}/accept", headers=cap2_headers
    )
    assert locked_accept.status_code == 409
    assert "already being claimed" in locked_accept.json()["detail"].lower()
    await fake_redis.delete(f"ride_accept_lock:{auto_req_id}")

    # First captain accepts -> 200; second captain immediately rejected -> 409
    r_a = await client.post(
        f"/api/v1/captains/me/rides/{auto_req_id}/accept", headers=cap_headers
    )
    assert r_a.status_code == 200, r_a.text
    r_b = await client.post(
        f"/api/v1/captains/me/rides/{auto_req_id}/accept", headers=cap2_headers
    )
    assert r_b.status_code == 409

    # Cancel active Auto ride before testing area override
    await client.post(f"/api/v1/rides/{auto_req_id}/cancel", headers=p_headers)

    # 6. Admin disables E-Rickshaw specifically inside Vijay Nagar zone -> blocked in Vijay Nagar, Bike still allowed
    erick_id = category_ids["e_rickshaw"]
    zone_rule = await client.put(
        f"/api/v1/vehicle-categories/admin/{erick_id}/availability",
        json={
            "city_id": city_id,
            "zone_id": zone_vijay_id,
            "is_available": False,
            "notes": "No E-Rickshaw pickup in BRT Vijay Nagar corridor",
        },
        headers=admin_headers,
    )
    assert zone_rule.status_code == 200, zone_rule.text

    blocked_erick = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 22.7530,
            "pickup_longitude": 75.8940,
            "pickup_address": "Vijay Nagar",
            "destination_latitude": 22.7190,
            "destination_longitude": 75.8577,
            "destination_address": "Rajwada",
            "vehicle_category": "e_rickshaw",
        },
        headers=p_headers,
    )
    assert blocked_erick.status_code == 400
    assert "vijay nagar" in blocked_erick.json()["detail"].lower() or "unavailable" in blocked_erick.json()["detail"].lower()
