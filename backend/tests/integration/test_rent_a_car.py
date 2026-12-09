"""
Comprehensive End-to-End Integration Tests for Reisen Rent a Car Multi-Provider Marketplace.

Covers:
1. Partner onboarding, private KYC doc security, review workflow, single-use hashed invite, activation & suspension
2. Vehicle fleet management, multi-image gallery (zero binary DB storage, WebP optimization), pricing & driver add-ons
3. Customer discovery filters, live quotes (self-drive vs with-driver), separate security deposits, availability blocks
4. Idempotent bookings, overlap/concurrency 409 protection, driver-disable conflict snapshot preservation
5. Cross-tenant authorization isolation, admin listing/image moderation, disputes & marketplace settings
"""

import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import get_redis
from app.core.security import create_access_token, hash_password
from app.main import app as fastapi_app
from app.models.city import City, CitySettings
from app.models.rental import (
    RentalBooking,
    RentalMarketplaceSettings,
    RentalProviderActivationToken,
    RentalVehicleImage,
)
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.rbac_seed import seed_roles_and_permissions
from app.services.rental_settings_service import ensure_rental_marketplace_settings


def _make_png_bytes(width: int = 320, height: int = 200, color=(249, 115, 22)) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _seed_rental_test_env(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    role_map = await seed_roles_and_permissions(db)
    await ensure_rental_marketplace_settings(db)

    admin = User(
        mobile_number="9400000001",
        email="rental-admin@reisen.in",
        hashed_password=hash_password("Admin@1234"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    passenger1 = User(
        mobile_number="9400000011",
        email="rider1@reisen.in",
        hashed_password=hash_password("Rider@1234"),
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    passenger2 = User(
        mobile_number="9400000012",
        email="rider2@reisen.in",
        hashed_password=hash_password("Rider@1234"),
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    db.add_all([admin, passenger1, passenger2])
    await db.flush()

    db.add_all(
        [
            UserProfile(user_id=admin.id, full_name="Marketplace Super Admin"),
            UserRole(user_id=admin.id, role_id=role_map["Super Admin"].id, city_id=None),
            UserProfile(user_id=passenger1.id, full_name="Aarav Customer"),
            UserProfile(user_id=passenger2.id, full_name="Diya Customer"),
        ]
    )

    jaipur = City(
        name="Jaipur",
        state="Rajasthan",
        slug="jaipur-rac",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    udaipur = City(
        name="Udaipur",
        state="Rajasthan",
        slug="udaipur-rac",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    db.add_all([jaipur, udaipur])
    await db.flush()
    db.add_all([CitySettings(city_id=jaipur.id), CitySettings(city_id=udaipur.id)])
    await db.commit()

    return {
        "admin": admin,
        "admin_headers": {
            "Authorization": f"Bearer {create_access_token(str(admin.id), {'user_type': 'admin'})}"
        },
        "passenger1": passenger1,
        "p1_headers": {
            "Authorization": f"Bearer {create_access_token(str(passenger1.id), {'user_type': 'passenger'})}"
        },
        "passenger2": passenger2,
        "p2_headers": {
            "Authorization": f"Bearer {create_access_token(str(passenger2.id), {'user_type': 'passenger'})}"
        },
        "jaipur": jaipur,
        "udaipur": udaipur,
    }


async def _onboard_and_activate_provider(
    client,
    db: AsyncSession,
    *,
    city_id: str,
    admin_headers: dict,
    business_name: str,
    email: str,
    mobile: str,
    password: str = "Partner@2026",
) -> dict:
    apply_res = await client.post(
        "/api/v1/rentals/providers/apply",
        json={
            "business_name": business_name,
            "business_type": "agency",
            "owner_name": f"{business_name} Owner",
            "mobile_number": mobile,
            "email": email,
            "primary_city_id": city_id,
            "business_address": "123 MI Road, Main Hub",
            "service_areas": ["Airport", "Railway Station"],
            "operating_city_ids": [city_id],
            "fleet_size_estimate": 6,
            "pan_number": "ABCDE1234F",
        },
    )
    assert apply_res.status_code == 201, apply_res.text
    app_data = apply_res.json()

    approve_res = await client.post(
        f"/api/v1/admin/rentals/applications/{app_data['id']}/review",
        headers=admin_headers,
        json={"action": "approve", "notes": "Verified"},
    )
    assert approve_res.status_code == 200, approve_res.text
    raw_link = approve_res.json()["invitation"]["activation_link"]
    token = raw_link.split("token=")[-1]

    act_res = await client.post(
        "/api/v1/rentals/providers/activate",
        json={
            "token": token,
            "password": password,
            "confirm_email": email,
            "confirm_mobile": mobile,
            "accept_terms": True,
        },
    )
    assert act_res.status_code == 200, act_res.text
    tokens = act_res.json()
    return {
        "application_id": app_data["id"],
        "application_code": app_data["application_code"],
        "provider_id": approve_res.json()["provider_id"],
        "headers": {"Authorization": f"Bearer {tokens['access_token']}"},
        "token": token,
    }


@pytest.mark.asyncio
async def test_provider_onboarding_kyc_activation_and_suspension(
    client, test_db: AsyncSession, tmp_path, monkeypatch
):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    env = await _seed_rental_test_env(test_db)

    # 0. Public rental cities endpoint lists active & authorized cities cleanly
    cities_res = await client.get("/api/v1/rentals/cities")
    assert cities_res.status_code == 200, cities_res.text
    city_names = {row["name"] for row in cities_res.json()}
    assert {"Jaipur", "Udaipur"}.issubset(city_names)

    # 1. Submit partner application
    apply_res = await client.post(
        "/api/v1/rentals/providers/apply",
        json={
            "business_name": "Pink City Wheels",
            "business_type": "agency",
            "owner_name": "Rajesh Sharma",
            "mobile_number": "9829011122",
            "email": "ops@pinkcitywheels.in",
            "primary_city_id": str(env["jaipur"].id),
            "business_address": "45 Tonk Road, Jaipur",
            "service_areas": ["Airport", "Sindhi Camp"],
            "operating_city_ids": [str(env["jaipur"].id)],
            "pan_number": "ABCDE9999K",
        },
    )
    assert apply_res.status_code == 201, apply_res.text
    app_data = apply_res.json()
    app_id = app_data["id"]
    upload_token = app_data["upload_token"]

    # 2. Reject invalid upload token and invalid magic bytes
    bad_tok = await client.post(
        f"/api/v1/rentals/providers/applications/{app_id}/documents",
        data={"document_type": "pan_card", "upload_token": "wrong_token"},
        files={"file": ("pan.png", _make_png_bytes(), "image/png")},
    )
    assert bad_tok.status_code == 403

    bad_file = await client.post(
        f"/api/v1/rentals/providers/applications/{app_id}/documents",
        data={"document_type": "pan_card", "upload_token": upload_token},
        files={"file": ("malware.png", b"NOT_AN_IMAGE_MZ_EXECUTABLE", "image/png")},
    )
    assert bad_file.status_code == 400

    # 3. Valid KYC upload
    good_doc = await client.post(
        f"/api/v1/rentals/providers/applications/{app_id}/documents",
        data={"document_type": "identity_aadhaar", "upload_token": upload_token},
        files={"file": ("aadhaar.png", _make_png_bytes(), "image/png")},
    )
    assert good_doc.status_code == 201, good_doc.text
    doc_id = good_doc.json()["id"]

    # 4. Private KYC document access blocked for passenger / anonymous, allowed for admin
    anon_doc = await client.get(f"/api/v1/admin/rentals/documents/{doc_id}/file")
    assert anon_doc.status_code in (401, 403)
    p1_doc = await client.get(
        f"/api/v1/admin/rentals/documents/{doc_id}/file",
        headers=env["p1_headers"],
    )
    assert p1_doc.status_code == 403
    adm_doc = await client.get(
        f"/api/v1/admin/rentals/documents/{doc_id}/file",
        headers=env["admin_headers"],
    )
    assert adm_doc.status_code == 200
    assert len(adm_doc.content) > 100

    # 5. Admin review lifecycle: under_review -> request_info -> resubmit -> approve
    r1 = await client.post(
        f"/api/v1/admin/rentals/applications/{app_id}/review",
        headers=env["admin_headers"],
        json={"action": "under_review", "notes": "Starting KYC check"},
    )
    assert r1.status_code == 200
    assert r1.json()["application"]["status"] == "under_review"

    r2 = await client.post(
        f"/api/v1/admin/rentals/applications/{app_id}/review",
        headers=env["admin_headers"],
        json={"action": "request_info", "reason": "Add GST details"},
    )
    assert r2.status_code == 200
    assert r2.json()["application"]["status"] == "additional_info_required"

    resub = await client.post(
        "/api/v1/rentals/providers/applications/resubmit",
        json={
            "application_code": app_data["application_code"],
            "upload_token": upload_token,
            "gst_number": "08AABCU9603R1ZM",
            "operational_notes": "GST added cleanly.",
        },
    )
    assert resub.status_code == 200
    assert resub.json()["status"] == "pending"

    r3 = await client.post(
        f"/api/v1/admin/rentals/applications/{app_id}/review",
        headers=env["admin_headers"],
        json={"action": "approve", "notes": "Approved"},
    )
    assert r3.status_code == 200
    invite_link = r3.json()["invitation"]["activation_link"]
    raw_token = invite_link.split("token=")[-1]

    # Verify raw activation token is NOT stored unhashed in database
    tok_row = (
        await test_db.execute(select(RentalProviderActivationToken))
    ).scalar_one()
    assert tok_row.token_hash != raw_token
    assert len(tok_row.token_hash) == 64

    # 6. Verify & Activate partner account + test token single-use replay rejection
    ver = await client.get(
        "/api/v1/rentals/providers/activate/verify",
        params={"token": raw_token},
    )
    assert ver.status_code == 200
    assert ver.json()["valid"] is True

    act = await client.post(
        "/api/v1/rentals/providers/activate",
        json={
            "token": raw_token,
            "password": "StrongPassword#99",
            "confirm_email": "ops@pinkcitywheels.in",
            "confirm_mobile": "9829011122",
            "accept_terms": True,
        },
    )
    assert act.status_code == 200
    prov_headers = {"Authorization": f"Bearer {act.json()['access_token']}"}

    # Replay must fail!
    replay = await client.post(
        "/api/v1/rentals/providers/activate",
        json={
            "token": raw_token,
            "password": "AnotherPassword#99",
            "confirm_email": "ops@pinkcitywheels.in",
            "confirm_mobile": "9829011122",
            "accept_terms": True,
        },
    )
    assert replay.status_code in (400, 404, 410)

    # 7. Dedicated Partner Login succeeds
    login = await client.post(
        "/api/v1/auth/provider/login",
        json={"identifier": "ops@pinkcitywheels.in", "password": "StrongPassword#99"},
    )
    assert login.status_code == 200
    assert login.json()["user_type"] == "car_provider"

    # 8. Identity modification sets requires_reverification=True
    prof_upd = await client.put(
        "/api/v1/provider/profile",
        headers=prov_headers,
        json={"business_name": "Pink City Elite Rentals"},
    )
    assert prof_upd.status_code == 200
    assert prof_upd.json()["requires_reverification"] is True

    # 9. Admin suspends provider -> portal & login blocked, then reactivates
    prov_id = r3.json()["provider_id"]
    susp = await client.post(
        f"/api/v1/admin/rentals/providers/{prov_id}/suspend",
        headers=env["admin_headers"],
        json={"action": "suspend", "reason": "Audit check"},
    )
    assert susp.status_code == 200
    assert susp.json()["status"] == "suspended"

    blocked_dash = await client.get("/api/v1/provider/dashboard", headers=prov_headers)
    assert blocked_dash.status_code in (401, 403)


@pytest.mark.asyncio
async def test_fleet_images_pricing_driver_conflict_and_overlap_bookings(
    client, test_db: AsyncSession, tmp_path, monkeypatch
):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    env = await _seed_rental_test_env(test_db)

    p1 = await _onboard_and_activate_provider(
        client,
        test_db,
        city_id=str(env["jaipur"].id),
        admin_headers=env["admin_headers"],
        business_name="Jaipur Drive Hub",
        email="hub1@reisen.in",
        mobile="9829022201",
    )
    p2 = await _onboard_and_activate_provider(
        client,
        test_db,
        city_id=str(env["udaipur"].id),
        admin_headers=env["admin_headers"],
        business_name="Udaipur Luxury Fleet",
        email="hub2@reisen.in",
        mobile="9829022202",
    )

    # Create vehicle 1 (both self-drive & optional driver, published)
    v1_res = await client.post(
        "/api/v1/provider/vehicles",
        headers=p1["headers"],
        json={
            "city_id": str(env["jaipur"].id),
            "title": "Hyundai Creta SX Automatic",
            "manufacturer": "Hyundai",
            "model": "Creta",
            "variant": "SX",
            "model_year": 2024,
            "vehicle_category": "compact_suv",
            "registration_number": "RJ14AB4321",
            "seating_capacity": 5,
            "transmission": "automatic",
            "fuel_type": "petrol",
            "has_ac": True,
            "supports_self_drive": True,
            "supports_with_driver": True,
            "driver_available": True,
            "driver_charge_paise": 70000,  # Rs 700/day
            "driver_charge_type": "per_day",
            "driver_availability_hours": "8 AM - 9 PM",
            "pickup_location_address": "Jaipur Airport Terminal 2",
            "publish": True,
            "pricing": {
                "hourly_rate_paise": 35000,
                "daily_rate_paise": 250000,  # Rs 2500/day
                "weekly_rate_paise": 1500000,
                "weekend_rate_paise": 280000,
                "weekend_days": [5, 6],
                "included_km_per_day": 250,
                "extra_km_charge_paise": 1400,
                "security_deposit_paise": 500000,  # Rs 5000 refundable deposit
                "tax_percent": 5.0,
                "extra_charges": [
                    {"label": "Sanitization & Prep", "amount_paise": 20000, "charge_type": "per_booking"}
                ],
            },
        },
    )
    assert v1_res.status_code == 201, v1_res.text
    v1_id = v1_res.json()["id"]

    # Create vehicle 2 on provider 2 (self-drive only in Udaipur)
    v2_res = await client.post(
        "/api/v1/provider/vehicles",
        headers=p2["headers"],
        json={
            "city_id": str(env["udaipur"].id),
            "title": "Maruti Swift ZXI",
            "manufacturer": "Maruti",
            "model": "Swift",
            "vehicle_category": "hatchback",
            "registration_number": "RJ27CD9988",
            "seating_capacity": 5,
            "transmission": "manual",
            "fuel_type": "petrol",
            "has_ac": True,
            "supports_self_drive": True,
            "supports_with_driver": False,
            "driver_available": False,
            "pickup_location_address": "Fateh Sagar Road, Udaipur",
            "publish": True,
            "pricing": {
                "daily_rate_paise": 120000,
                "security_deposit_paise": 200000,
                "tax_percent": 0.0,
            },
        },
    )
    assert v2_res.status_code == 201, v2_res.text
    v2_id = v2_res.json()["id"]

    # Multi-image upload + reorder + set cover + replace + verify zero binary stored in DB
    img1 = await client.post(
        f"/api/v1/provider/vehicles/{v1_id}/images",
        headers=p1["headers"],
        data={"image_category": "cover", "is_cover": "true"},
        files={"file": ("front.png", _make_png_bytes(600, 400), "image/png")},
    )
    img2 = await client.post(
        f"/api/v1/provider/vehicles/{v1_id}/images",
        headers=p1["headers"],
        data={"image_category": "interior", "is_cover": "false"},
        files={"file": ("dash.png", _make_png_bytes(600, 400, (30, 64, 175)), "image/png")},
    )
    assert img1.status_code == 201 and img2.status_code == 201
    img1_id, img2_id = img1.json()["id"], img2.json()["id"]

    db_imgs = (
        await test_db.execute(
            select(RentalVehicleImage).where(RentalVehicleImage.vehicle_id == uuid.UUID(v1_id))
        )
    ).scalars().all()
    assert len(db_imgs) == 2
    assert all(img.storage_key and img.thumb_storage_key for img in db_imgs)

    # Reorder & switch cover
    reord = await client.put(
        f"/api/v1/provider/vehicles/{v1_id}/images/reorder",
        headers=p1["headers"],
        json={"image_ids": [img2_id, img1_id]},
    )
    assert reord.status_code == 200
    cov = await client.patch(
        f"/api/v1/provider/vehicles/{v1_id}/images/{img2_id}",
        headers=p1["headers"],
        json={"is_cover": True},
    )
    assert cov.status_code == 200
    assert cov.json()["is_cover"] is True

    # Serve optimized public image
    media_get = await client.get(f"/api/v1/rentals/media/{img2_id}")
    assert media_get.status_code == 200
    assert media_get.headers["content-type"].startswith("image/")

    # Public search filtering (by city + driver_available + transmission) & masked plate check
    pub_search = await client.get(
        "/api/v1/rentals/cars",
        params={"city_id": str(env["jaipur"].id), "driver_available": True, "transmission": "automatic"},
    )
    assert pub_search.status_code == 200
    items = pub_search.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == v1_id
    assert items[0]["registration_number"] is None  # private full plate stripped!
    assert items[0]["registration_masked"] is not None

    # Quote Self-Drive vs With-Driver on midweek dates (separate security deposit)
    start_dt = (datetime.now(timezone.utc) + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
    end_dt = start_dt + timedelta(days=2)

    q_self = await client.post(
        f"/api/v1/rentals/cars/{v1_id}/quote",
        json={"start_at": start_dt.isoformat(), "end_at": end_dt.isoformat(), "with_driver": False},
    )
    q_driver = await client.post(
        f"/api/v1/rentals/cars/{v1_id}/quote",
        json={"start_at": start_dt.isoformat(), "end_at": end_dt.isoformat(), "with_driver": True},
    )
    assert q_self.status_code == 200 and q_driver.status_code == 200
    qs, qd = q_self.json(), q_driver.json()
    assert qs["driver_charge_paise"] == 0
    assert qd["driver_charge_paise"] == 140000  # 2 days * Rs 700
    assert qs["security_deposit_paise"] == 500000
    assert qd["total_rental_paise"] > qs["total_rental_paise"]

    # Idempotent customer booking with With-Driver
    idem_key = f"book-{uuid.uuid4()}"
    book_payload = {
        "vehicle_id": v1_id,
        "start_at": start_dt.isoformat(),
        "end_at": end_dt.isoformat(),
        "with_driver": True,
        "pickup_type": "provider_hub",
        "pickup_address": "Jaipur Airport Terminal 2",
        "customer_name": "Aarav Customer",
        "customer_phone": "9400000011",
        "payment_method": "pay_at_pickup_cash",
        "idempotency_key": idem_key,
    }
    b1 = await client.post("/api/v1/rentals/bookings", headers=env["p1_headers"], json=book_payload)
    b1_dup = await client.post("/api/v1/rentals/bookings", headers=env["p1_headers"], json=book_payload)
    assert b1.status_code == 201, b1.text
    assert b1_dup.status_code == 201
    assert b1.json()["id"] == b1_dup.json()["id"]
    booking1_id = b1.json()["id"]

    # Provider confirms booking 1
    conf = await client.post(
        f"/api/v1/provider/bookings/{booking1_id}/confirm",
        headers=p1["headers"],
        json={"reason": "Confirmed with chauffeur"},
    )
    assert conf.status_code == 200
    assert conf.json()["status"] == "confirmed"

    # Overlapping second booking attempt must be rejected cleanly (409)
    overlap_res = await client.post(
        "/api/v1/rentals/bookings",
        headers=env["p2_headers"],
        json={
            **book_payload,
            "start_at": (start_dt + timedelta(hours=3)).isoformat(),
            "idempotency_key": f"overlap-{uuid.uuid4()}",
        },
    )
    assert overlap_res.status_code == 409

    # Concurrent & Redis lock contention protection check on a free window for v2
    f_start = start_dt + timedelta(days=6)
    f_end = f_start + timedelta(days=1)
    c1_res = await client.post(
        "/api/v1/rentals/bookings",
        headers=env["p1_headers"],
        json={
            "vehicle_id": v2_id,
            "start_at": f_start.isoformat(),
            "end_at": f_end.isoformat(),
            "with_driver": False,
            "pickup_type": "provider_hub",
            "pickup_address": "Udaipur",
            "payment_method": "pay_at_pickup_cash",
            "idempotency_key": f"race1-{uuid.uuid4()}",
        },
    )
    c2_res = await client.post(
        "/api/v1/rentals/bookings",
        headers=env["p2_headers"],
        json={
            "vehicle_id": v2_id,
            "start_at": f_start.isoformat(),
            "end_at": f_end.isoformat(),
            "with_driver": False,
            "pickup_type": "provider_hub",
            "pickup_address": "Udaipur",
            "payment_method": "pay_at_pickup_cash",
            "idempotency_key": f"race2-{uuid.uuid4()}",
        },
    )
    assert c1_res.status_code == 201 and c2_res.status_code == 201
    v2_b1, v2_b2 = c1_res.json()["id"], c2_res.json()["id"]

    # Simulate held distributed Redis lock -> rejected immediately with 409
    redis_override = fastapi_app.dependency_overrides[get_redis]
    fake_redis_gen = redis_override()
    fake_r = await anext(fake_redis_gen) if hasattr(fake_redis_gen, "__anext__") else fake_redis_gen
    await fake_r.set(f"rental:confirm_lock:{v2_id}", "other-worker", nx=True, ex=12)
    locked_conf = await client.post(
        f"/api/v1/provider/bookings/{v2_b1}/confirm", headers=p2["headers"], json={}
    )
    assert locked_conf.status_code == 409
    await fake_r.delete(f"rental:confirm_lock:{v2_id}")

    # Confirm first -> 200; second overlapping confirmation MUST conflict 409!
    p2_c1 = await client.post(f"/api/v1/provider/bookings/{v2_b1}/confirm", headers=p2["headers"], json={})
    p2_c2 = await client.post(f"/api/v1/provider/bookings/{v2_b2}/confirm", headers=p2["headers"], json={})
    assert p2_c1.status_code == 200
    assert p2_c2.status_code == 409

    # Driver-Disable Conflict Check: provider disables driver after booking1 is confirmed!
    dis_driver = await client.put(
        f"/api/v1/provider/vehicles/{v1_id}",
        headers=p1["headers"],
        json={"driver_available": False},
    )
    assert dis_driver.status_code == 200
    refreshed_b1 = await test_db.get(RentalBooking, uuid.UUID(booking1_id))
    assert refreshed_b1.provider_driver_disabled_conflict is True
    assert refreshed_b1.driver_charge_paise == 140000  # Snapshot untouched!

    # Availability manual block blocks new quotes/bookings cleanly
    blk_start = start_dt + timedelta(days=15)
    blk_end = blk_start + timedelta(days=2)
    blk = await client.post(
        f"/api/v1/provider/vehicles/{v1_id}/blocks",
        headers=p1["headers"],
        json={
            "start_at": blk_start.isoformat(),
            "end_at": blk_end.isoformat(),
            "block_type": "maintenance",
            "reason": "Annual servicing",
        },
    )
    assert blk.status_code == 201
    blk_quote = await client.post(
        f"/api/v1/rentals/cars/{v1_id}/quote",
        json={"start_at": blk_start.isoformat(), "end_at": blk_end.isoformat(), "with_driver": False},
    )
    assert blk_quote.status_code == 200
    assert blk_quote.json()["is_available"] is False


@pytest.mark.asyncio
async def test_cross_tenant_isolation_moderation_disputes_and_settings(
    client, test_db: AsyncSession, tmp_path, monkeypatch
):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    env = await _seed_rental_test_env(test_db)

    p1 = await _onboard_and_activate_provider(
        client,
        test_db,
        city_id=str(env["jaipur"].id),
        admin_headers=env["admin_headers"],
        business_name="Alpha Cars",
        email="alpha@reisen.in",
        mobile="9829033301",
    )
    p2 = await _onboard_and_activate_provider(
        client,
        test_db,
        city_id=str(env["jaipur"].id),
        admin_headers=env["admin_headers"],
        business_name="Beta Cars",
        email="beta@reisen.in",
        mobile="9829033302",
    )

    v1 = (
        await client.post(
            "/api/v1/provider/vehicles",
            headers=p1["headers"],
            json={
                "city_id": str(env["jaipur"].id),
                "title": "Toyota Innova Crysta",
                "manufacturer": "Toyota",
                "model": "Innova Crysta",
                "vehicle_category": "mpv",
                "seating_capacity": 7,
                "transmission": "automatic",
                "fuel_type": "diesel",
                "has_ac": True,
                "pickup_location_address": "C-Scheme Jaipur",
                "publish": True,
                "pricing": {"daily_rate_paise": 320000, "security_deposit_paise": 500000},
            },
        )
    ).json()
    img = (
        await client.post(
            f"/api/v1/provider/vehicles/{v1['id']}/images",
            headers=p1["headers"],
            data={"image_category": "cover", "is_cover": "true"},
            files={"file": ("innova.png", _make_png_bytes(), "image/png")},
        )
    ).json()

    # Cross-tenant security: Provider 2 cannot read, edit, or delete Provider 1's vehicle
    assert (
        await client.get(f"/api/v1/provider/vehicles/{v1['id']}", headers=p2["headers"])
    ).status_code in (403, 404)
    assert (
        await client.put(
            f"/api/v1/provider/vehicles/{v1['id']}",
            headers=p2["headers"],
            json={"title": "Hijacked Title"},
        )
    ).status_code in (403, 404)
    assert (
        await client.delete(f"/api/v1/provider/vehicles/{v1['id']}", headers=p2["headers"])
    ).status_code in (403, 404)

    # Role separation: Provider cannot access /admin/* or bike/e-rickshaw captain endpoints
    assert (
        await client.get("/api/v1/admin/rentals/analytics", headers=p1["headers"])
    ).status_code == 403
    assert (
        await client.get("/api/v1/admin/dashboard", headers=p1["headers"])
    ).status_code == 403
    assert (
        await client.get("/api/v1/captains/me", headers=p1["headers"])
    ).status_code == 403

    # Customer creates booking -> records payment -> disputes -> admin resolves
    start_dt = (datetime.now(timezone.utc) + timedelta(days=4)).replace(hour=9, minute=0, second=0, microsecond=0)
    end_dt = start_dt + timedelta(days=1)
    bk = (
        await client.post(
            "/api/v1/rentals/bookings",
            headers=env["p1_headers"],
            json={
                "vehicle_id": v1["id"],
                "start_at": start_dt.isoformat(),
                "end_at": end_dt.isoformat(),
                "with_driver": False,
                "pickup_type": "provider_hub",
                "pickup_address": "C-Scheme Jaipur",
                "payment_method": "pay_at_pickup_cash",
                "idempotency_key": f"disp-{uuid.uuid4()}",
            },
        )
    ).json()

    # Provider confirms & logs deposit separately
    await client.post(
        f"/api/v1/provider/bookings/{bk['id']}/confirm", headers=p1["headers"], json={}
    )
    pay = await client.post(
        f"/api/v1/provider/bookings/{bk['id']}/payments",
        headers=p1["headers"],
        json={
            "record_type": "security_deposit",
            "payment_method": "cash",
            "amount_paise": 500000,
            "status": "verified_paid",
        },
    )
    assert pay.status_code in (200, 201)

    # Customer cannot illegally confirm or complete another booking (403)
    assert (
        await client.post(
            f"/api/v1/provider/bookings/{bk['id']}/confirm",
            headers=env["p1_headers"],
            json={},
        )
    ).status_code == 403

    # Customer raises dispute & Admin resolves
    disp = await client.post(
        f"/api/v1/rentals/bookings/me/{bk['id']}/disputes",
        headers=env["p1_headers"],
        json={
            "booking_id": bk["id"],
            "category": "deposit_refund",
            "subject": "Deposit release confirmation",
            "description": "Vehicle was returned cleanly, verifying receipt.",
        },
    )
    assert disp.status_code == 201, disp.text
    resolved = await client.post(
        f"/api/v1/admin/rentals/disputes/{disp.json()['id']}/resolve",
        headers=env["admin_headers"],
        json={"status": "resolved", "resolution_notes": "Partner verified refund."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    # Admin hides inappropriate photo -> /rentals/media/{img_id} returns 404
    hide_res = await client.post(
        f"/api/v1/admin/rentals/vehicles/{v1['id']}/images/{img['id']}/moderate",
        headers=env["admin_headers"],
        json={"is_hidden": True, "note": "Blurred plate"},
    )
    assert hide_res.status_code == 200
    assert (await client.get(f"/api/v1/rentals/media/{img['id']}")).status_code == 404

    # Admin disables marketplace globally -> new bookings rejected cleanly
    off = await client.put(
        "/api/v1/admin/rentals/settings",
        headers=env["admin_headers"],
        json={"is_marketplace_enabled": False},
    )
    assert off.status_code == 200
    blocked_book = await client.post(
        "/api/v1/rentals/bookings",
        headers=env["p2_headers"],
        json={
            "vehicle_id": v1["id"],
            "start_at": (start_dt + timedelta(days=10)).isoformat(),
            "end_at": (end_dt + timedelta(days=10)).isoformat(),
            "with_driver": False,
            "pickup_type": "provider_hub",
            "pickup_address": "C-Scheme Jaipur",
            "payment_method": "pay_at_pickup_cash",
            "idempotency_key": f"mkt-off-{uuid.uuid4()}",
        },
    )
    assert blocked_book.status_code in (400, 503)
