"""Integration tests for Milestone 3 Passenger Application APIs."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import DEV_OTP, create_access_token, hash_password
from app.models.city import City, CitySettings, ServiceZone, ZoneType
from app.models.fare import FareConfiguration
from app.models.promotion import DiscountType, Promotion
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.geo_service import validate_and_build_polygon_ewkt
from app.services.rbac_seed import seed_roles_and_permissions


async def _seed_cities_zones_and_promos(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    role_map = await seed_roles_and_permissions(db)

    admin = User(
        mobile_number="9111111111",
        email="m3admin@reisen.in",
        hashed_password=hash_password("Pass@123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    await db.flush()
    db.add(UserRole(user_id=admin.id, role_id=role_map["Super Admin"].id, city_id=None))

    blr = City(
        name="Bengaluru",
        state="Karnataka",
        slug="bengaluru-m3",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    jaipur = City(
        name="Jaipur",
        state="Rajasthan",
        slug="jaipur-m3",
        timezone="Asia/Kolkata",
        is_active=False,
        is_operationally_authorized=False,
    )
    db.add_all([blr, jaipur])
    await db.flush()

    db.add_all([CitySettings(city_id=blr.id), CitySettings(city_id=jaipur.id)])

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
    restricted_zone = ServiceZone(
        city_id=blr.id,
        name="No Pickup Zone",
        slug="no-pickup-zone",
        zone_type=ZoneType.restricted,
        is_active=True,
        allows_pickup=False,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[77.560, 12.960], [77.600, 12.960], [77.600, 12.995], [77.560, 12.995]]
        ),
    )
    jaipur_zone = ServiceZone(
        city_id=jaipur.id,
        name="MI Road",
        slug="mi-road",
        zone_type=ZoneType.standard,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[75.790, 26.900], [75.830, 26.900], [75.830, 26.935], [75.790, 26.935]]
        ),
    )
    db.add_all([indiranagar, koramangala, restricted_zone, jaipur_zone])
    await db.flush()

    db.add(
        FareConfiguration(
            city_id=blr.id,
            name="Bengaluru City Bike Fare",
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
        Promotion(
            code="REISEN20",
            description="Flat ₹20 off",
            discount_type=DiscountType.fixed,
            discount_value_paise=2000,
            minimum_fare_paise=2500,
            start_at=now - timedelta(days=1),
            end_at=now + timedelta(days=30),
            city_id=blr.id,
            is_active=True,
        )
    )
    await db.commit()
    return {"blr": blr, "jaipur": jaipur}


async def _login_passenger_via_otp(client, mobile: str = "9876543210") -> dict[str, str]:
    req_res = await client.post(
        "/api/v1/auth/passenger/request-otp",
        json={"mobile_number": mobile},
    )
    assert req_res.status_code == 200, req_res.text
    assert req_res.json()["dev_otp"] == DEV_OTP

    ver_res = await client.post(
        "/api/v1/auth/passenger/verify-otp",
        json={"mobile_number": mobile, "otp": DEV_OTP},
    )
    assert ver_res.status_code == 200, ver_res.text
    token = ver_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_passenger_profile_saved_places_searches_contacts_sos_and_account_delete(
    client, test_db: AsyncSession
):
    headers = await _login_passenger_via_otp(client, "9876543210")

    # 1. Get & update profile
    me = (await client.get("/api/v1/passengers/me", headers=headers)).json()
    assert me["mobile_number"] == "9876543210"

    upd = await client.put(
        "/api/v1/passengers/me",
        json={"full_name": "Aarav Sharma", "email": "aarav@example.com", "gender": "male"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Aarav Sharma"
    assert upd.json()["email"] == "aarav@example.com"

    # 2. Saved locations: Home upserts, Work upserts, custom creates, delete works
    home1 = await client.post(
        "/api/v1/passengers/me/saved-locations",
        json={
            "label": "Home",
            "location_type": "home",
            "address": "Old Home, Indiranagar",
            "latitude": 12.9784,
            "longitude": 77.6408,
        },
        headers=headers,
    )
    assert home1.status_code == 201
    home1_id = home1.json()["id"]

    home2 = await client.post(
        "/api/v1/passengers/me/saved-locations",
        json={
            "label": "Home",
            "location_type": "home",
            "address": "100 Ft Road, Indiranagar",
            "latitude": 12.9790,
            "longitude": 77.6412,
        },
        headers=headers,
    )
    assert home2.status_code == 201
    assert home2.json()["id"] == home1_id  # Upserted!
    assert home2.json()["address"] == "100 Ft Road, Indiranagar"

    other_loc = await client.post(
        "/api/v1/passengers/me/saved-locations",
        json={
            "label": "Gym",
            "location_type": "other",
            "address": "Koramangala 4th Block",
            "latitude": 12.9352,
            "longitude": 77.6245,
        },
        headers=headers,
    )
    assert other_loc.status_code == 201
    locs = (await client.get("/api/v1/passengers/me/saved-locations", headers=headers)).json()
    assert len(locs) == 2

    del_loc = await client.delete(
        f"/api/v1/passengers/me/saved-locations/{other_loc.json()['id']}",
        headers=headers,
    )
    assert del_loc.status_code == 200
    assert len((await client.get("/api/v1/passengers/me/saved-locations", headers=headers)).json()) == 1

    # 3. Recent searches deduplication & clear
    s1 = await client.post(
        "/api/v1/passengers/me/recent-searches",
        json={
            "query_text": "Koramangala",
            "formatted_address": "Koramangala 4th Block, Bengaluru",
            "latitude": 12.9352,
            "longitude": 77.6245,
        },
        headers=headers,
    )
    assert s1.status_code == 201
    s2 = await client.post(
        "/api/v1/passengers/me/recent-searches",
        json={
            "query_text": "Kora",
            "formatted_address": "Koramangala 4th Block, Bengaluru",
            "latitude": 12.9352,
            "longitude": 77.6245,
        },
        headers=headers,
    )
    assert s2.status_code == 201
    assert s2.json()["id"] == s1.json()["id"]
    assert len((await client.get("/api/v1/passengers/me/recent-searches", headers=headers)).json()) == 1
    assert (await client.delete("/api/v1/passengers/me/recent-searches", headers=headers)).status_code == 200
    assert len((await client.get("/api/v1/passengers/me/recent-searches", headers=headers)).json()) == 0

    # 4. Emergency contacts + SOS
    ec = await client.post(
        "/api/v1/passengers/me/emergency-contacts",
        json={"name": "Priya", "mobile_number": "9811111111", "relationship": "Sister"},
        headers=headers,
    )
    assert ec.status_code == 201
    ec_id = ec.json()["id"]
    assert len((await client.get("/api/v1/passengers/me/emergency-contacts", headers=headers)).json()) == 1

    sos = await client.post(
        "/api/v1/passengers/me/sos",
        json={"latitude": 12.9784, "longitude": 77.6408, "notes": "Test safety check"},
        headers=headers,
    )
    assert sos.status_code == 201
    sos_data = sos.json()
    assert sos_data["alert_delivered"] is False
    assert sos_data["status"] == "recorded_no_external_dispatch"
    assert sos_data["recorded_contacts_count"] == 1
    assert any(h["number"] == "112" for h in sos_data["emergency_helplines"])

    assert (await client.delete(f"/api/v1/passengers/me/emergency-contacts/{ec_id}", headers=headers)).status_code == 200

    # 5. Soft-delete account -> subsequent authenticated calls fail 401
    del_acc = await client.delete("/api/v1/passengers/me/account", headers=headers)
    assert del_acc.status_code == 200
    after_del = await client.get("/api/v1/passengers/me", headers=headers)
    assert after_del.status_code == 401


@pytest.mark.asyncio
async def test_ride_estimate_booking_active_history_receipt_and_cancel(
    client, test_db: AsyncSession
):
    await _seed_cities_zones_and_promos(test_db)
    headers = await _login_passenger_via_otp(client, "9876543211")

    # 1. Estimate inside Bengaluru (Indiranagar -> Koramangala) with promo
    est_ok = await client.post(
        "/api/v1/rides/estimate",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "destination_latitude": 12.9352,
            "destination_longitude": 77.6245,
            "promo_code": "REISEN20",
        },
        headers=headers,
    )
    assert est_ok.status_code == 200, est_ok.text
    est = est_ok.json()
    assert est["is_serviceable"] is True
    assert est["city_name"] == "Bengaluru"
    assert est["pickup_zone_name"] == "Indiranagar"
    assert est["destination_zone_name"] == "Koramangala"
    assert est["pricing_scope"] == "city"
    assert est["promo_discount_paise"] == 2000
    assert est["estimated_fare_paise"] > 0
    assert len(est["route_coordinates"]) >= 2

    # 2. Estimate outside service zones -> is_serviceable=False
    est_out = (
        await client.post(
            "/api/v1/rides/estimate",
            json={
                "pickup_latitude": 13.50,
                "pickup_longitude": 77.50,
                "destination_latitude": 12.9352,
                "destination_longitude": 77.6245,
            },
            headers=headers,
        )
    ).json()
    assert est_out["is_serviceable"] is False
    assert est_out["reason_code"] == "PICKUP_OUTSIDE_SERVICE_ZONE"

    # 3. Estimate in inactive/unauthorized Jaipur -> is_serviceable=False
    est_jpr = (
        await client.post(
            "/api/v1/rides/estimate",
            json={
                "pickup_latitude": 26.9157,
                "pickup_longitude": 75.8055,
                "destination_latitude": 26.9200,
                "destination_longitude": 75.8100,
            },
            headers=headers,
        )
    ).json()
    assert est_jpr["is_serviceable"] is False
    assert est_jpr["reason_code"] == "CITY_NOT_AUTHORIZED"

    # 4. Estimate in pickup-restricted zone -> is_serviceable=False
    est_rest = (
        await client.post(
            "/api/v1/rides/estimate",
            json={
                "pickup_latitude": 12.978,
                "pickup_longitude": 77.580,
                "destination_latitude": 12.9352,
                "destination_longitude": 77.6245,
            },
            headers=headers,
        )
    ).json()
    assert est_rest["is_serviceable"] is False
    assert est_rest["reason_code"] == "PICKUP_RESTRICTED"

    # 5. Booking in unserviceable location fails with 400
    bad_book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 26.9157,
            "pickup_longitude": 75.8055,
            "destination_latitude": 26.9200,
            "destination_longitude": 75.8100,
        },
        headers=headers,
    )
    assert bad_book.status_code == 400

    # 6. Valid booking stores snapshot & ignores any tampered client fare fields
    book_res = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "pickup_address": "Indiranagar 100 Ft Road, Bengaluru",
            "destination_latitude": 12.9352,
            "destination_longitude": 77.6245,
            "destination_address": "Koramangala 4th Block, Bengaluru",
            "promo_code": "REISEN20",
            "estimated_fare_paise": 1,  # extra client field ignored
        },
        headers=headers,
    )
    assert book_res.status_code == 201, book_res.text
    booked = book_res.json()
    req_id = booked["id"]
    assert booked["status"] == "SEARCHING_CAPTAIN"
    assert booked["estimated_fare_paise"] == est["estimated_fare_paise"]
    assert booked["fare_breakdown_snapshot"]["promo_discount_paise"] == 2000

    # 7. Duplicate active booking returns 409 Conflict
    dup_book = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "destination_latitude": 12.9352,
            "destination_longitude": 77.6245,
        },
        headers=headers,
    )
    assert dup_book.status_code == 409

    # 8. Active ride request endpoint returns it
    active_res = await client.get("/api/v1/rides/requests/active", headers=headers)
    assert active_res.status_code == 200
    assert active_res.json()["id"] == req_id

    # 9. History & Receipt
    hist_res = await client.get("/api/v1/rides/history?page=1&size=10&status_filter=active", headers=headers)
    assert hist_res.status_code == 200
    assert hist_res.json()["total"] == 1
    assert hist_res.json()["items"][0]["id"] == req_id

    me_rides = await client.get("/api/v1/passengers/me/rides", headers=headers)
    assert me_rides.status_code == 200
    assert me_rides.json()["total"] == 1

    rcpt_res = await client.get(f"/api/v1/rides/{req_id}/receipt", headers=headers)
    assert rcpt_res.status_code == 200
    rcpt = rcpt_res.json()
    assert rcpt["final_fare_paise"] == est["estimated_fare_paise"]
    assert rcpt["promo_discount_paise"] == 2000
    assert rcpt["payment_method"] == "Cash"

    # 10. Cancel unaccepted RideRequest -> CANCELLED_BY_PASSENGER
    cancel_res = await client.post(
        f"/api/v1/rides/{req_id}/cancel",
        json={"reason": "Changed plans"},
        headers=headers,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED_BY_PASSENGER"

    # Active ride is now null; cancelled filter shows 1
    assert (await client.get("/api/v1/rides/requests/active", headers=headers)).json() is None
    cancelled_hist = (
        await client.get("/api/v1/rides/history?status_filter=cancelled", headers=headers)
    ).json()
    assert cancelled_hist["total"] == 1
    assert cancelled_hist["items"][0]["status"] == "CANCELLED_BY_PASSENGER"
    assert cancelled_hist["items"][0]["cancel_reason"] == "Changed plans"
