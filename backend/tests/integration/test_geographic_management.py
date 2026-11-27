"""Integration tests for Milestone 2 Geographic Management, Compliance Gate,
City-Scoped RBAC Isolation, PostGIS Zones, Pricing Versioning, Maps, and Audit Logs."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.audit import AdminActivityLog
from app.models.captain import Captain, CaptainStatus
from app.models.city import City
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.rbac_seed import seed_roles_and_permissions


async def _create_admin(
    db: AsyncSession,
    email: str,
    mobile: str,
    role_name: str,
    city_id: UUID | None = None,
) -> tuple[User, dict[str, str]]:
    role_map = await seed_roles_and_permissions(db)
    user = User(
        mobile_number=mobile,
        email=email,
        hashed_password=hash_password("Pass@1234"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()
    db.add(UserProfile(user_id=user.id, full_name=email.split("@")[0]))
    db.add(UserRole(user_id=user.id, role_id=role_map[role_name].id, city_id=city_id))
    await db.commit()
    token = create_access_token(subject=str(user.id), extra_claims={"user_type": "admin"})
    return user, {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_city_creation_compliance_gate_and_activation(client, test_db: AsyncSession):
    _, super_headers = await _create_admin(test_db, "super@reisen.in", "9100000001", "Super Admin")

    # 1. Create city -> inactive & unauthorized by default, creates 7 unverified compliance checks
    res = await client.post(
        "/api/v1/admin/cities",
        json={
            "name": "Bengaluru",
            "state": "Karnataka",
            "slug": "bengaluru",
            "timezone": "Asia/Kolkata",
        },
        headers=super_headers,
    )
    assert res.status_code == 201, res.text
    city_data = res.json()
    city_id = city_data["id"]
    assert city_data["is_active"] is False
    assert city_data["is_operationally_authorized"] is False
    assert city_data["compliance_summary"]["required_total"] == 7
    assert city_data["compliance_summary"]["required_compliant"] == 0
    assert city_data["compliance_summary"]["ready_for_authorization"] is False
    assert city_data["settings"]["supported_languages"] == ["en", "hi"]

    # 2. Public GET /cities must NOT list inactive or unauthorized cities
    pub_res = await client.get("/api/v1/cities")
    assert pub_res.status_code == 200
    assert pub_res.json() == []

    # 3. Attempting authorize or activate before compliance fails with 400
    auth_fail = await client.post(f"/api/v1/cities/{city_id}/authorize", headers=super_headers)
    assert auth_fail.status_code == 400
    act_fail = await client.put(
        f"/api/v1/cities/{city_id}", json={"is_active": True}, headers=super_headers
    )
    assert act_fail.status_code == 400

    # 4. Mark 6 of 7 compliant and 1 expired -> still blocked
    comp_res = await client.get(f"/api/v1/cities/{city_id}/compliance", headers=super_headers)
    assert comp_res.status_code == 200
    records = comp_res.json()
    assert len(records) == 7

    now_utc = datetime.now(timezone.utc)
    for idx, rec in enumerate(records):
        valid_until = (
            (now_utc - timedelta(days=1)).isoformat()
            if idx == 6
            else (now_utc + timedelta(days=180)).isoformat()
        )
        upd = await client.put(
            f"/api/v1/cities/{city_id}/compliance/{rec['id']}",
            json={
                "is_compliant": True,
                "document_reference": f"KA-REF-{idx}",
                "valid_from": (now_utc - timedelta(days=10)).isoformat(),
                "valid_until": valid_until,
            },
            headers=super_headers,
        )
        assert upd.status_code == 200

    auth_expired = await client.post(f"/api/v1/cities/{city_id}/authorize", headers=super_headers)
    assert auth_expired.status_code == 400
    assert "expired" in auth_expired.json()["detail"].lower()

    # 5. Renew the expired record -> authorize + activate succeeds
    last_rec = records[6]
    renew_res = await client.put(
        f"/api/v1/cities/{city_id}/compliance/{last_rec['id']}",
        json={"is_compliant": True, "valid_until": (now_utc + timedelta(days=365)).isoformat()},
        headers=super_headers,
    )
    assert renew_res.status_code == 200

    auth_ok = await client.post(
        f"/api/v1/cities/{city_id}/authorize",
        json={"activate": False},
        headers=super_headers,
    )
    assert auth_ok.status_code == 200
    assert auth_ok.json()["is_operationally_authorized"] is True
    assert auth_ok.json()["is_active"] is False

    # Still not in public /cities until activated
    assert (await client.get("/api/v1/cities")).json() == []

    act_ok = await client.post(f"/api/v1/cities/{city_id}/activate", headers=super_headers)
    assert act_ok.status_code == 200
    assert act_ok.json()["is_active"] is True

    pub_after = await client.get("/api/v1/cities")
    assert len(pub_after.json()) == 1
    assert pub_after.json()[0]["slug"] == "bengaluru"

    # 6. Verify AdminActivityLog entries recorded
    logs_res = await client.get(f"/api/v1/admin/activity-logs?city_id={city_id}", headers=super_headers)
    assert logs_res.status_code == 200
    action_types = {row["action_type"] for row in logs_res.json()}
    assert {"city_create", "compliance_update", "city_authorize", "city_update"}.issubset(action_types)


@pytest.mark.asyncio
async def test_city_admin_isolation_enforced(client, test_db: AsyncSession):
    _, super_headers = await _create_admin(test_db, "super2@reisen.in", "9100000002", "Super Admin")

    blr = (
        await client.post(
            "/api/v1/cities",
            json={"name": "Bengaluru", "state": "Karnataka", "slug": "blr"},
            headers=super_headers,
        )
    ).json()
    hyd = (
        await client.post(
            "/api/v1/cities",
            json={"name": "Hyderabad", "state": "Telangana", "slug": "hyd"},
            headers=super_headers,
        )
    ).json()

    blr_id = UUID(blr["id"])
    hyd_id = UUID(hyd["id"])

    _, blr_headers = await _create_admin(
        test_db, "blr.admin@reisen.in", "9100000003", "City Admin", city_id=blr_id
    )

    # Admin city list returns ONLY Bengaluru
    managed = await client.get("/api/v1/admin/cities", headers=blr_headers)
    assert managed.status_code == 200
    assert [c["id"] for c in managed.json()] == [str(blr_id)]

    # Allowed on Bengaluru
    ok_upd = await client.put(
        f"/api/v1/cities/{blr_id}",
        json={"operating_hours_start": "06:00", "operating_hours_end": "23:00"},
        headers=blr_headers,
    )
    assert ok_upd.status_code == 200

    ok_zone = await client.post(
        "/api/v1/zones",
        json={
            "city_id": str(blr_id),
            "name": "Indiranagar",
            "slug": "indiranagar",
            "coordinates": [[77.62, 12.96], [77.66, 12.96], [77.66, 12.99], [77.62, 12.99]],
        },
        headers=blr_headers,
    )
    assert ok_zone.status_code == 201

    # Forbidden (403) on Hyderabad across city update, zone create, compliance, performance
    assert (
        await client.put(f"/api/v1/cities/{hyd_id}", json={"name": "Hacked"}, headers=blr_headers)
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/zones",
            json={
                "city_id": str(hyd_id),
                "name": "HITEC",
                "slug": "hitec",
                "coordinates": [[78.36, 17.43], [78.40, 17.43], [78.40, 17.46], [78.36, 17.46]],
            },
            headers=blr_headers,
        )
    ).status_code == 403
    hyd_comp = (
        await client.get(f"/api/v1/cities/{hyd_id}/compliance", headers=super_headers)
    ).json()
    assert (
        await client.put(
            f"/api/v1/cities/{hyd_id}/compliance/{hyd_comp[0]['id']}",
            json={"is_compliant": True},
            headers=blr_headers,
        )
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/cities/{hyd_id}/performance", headers=blr_headers)
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/admin/activity-logs?city_id={hyd_id}", headers=blr_headers)
    ).status_code == 403


@pytest.mark.asyncio
async def test_service_zones_spatial_coverage_trip_validation_and_captains(
    client, test_db: AsyncSession
):
    _, super_headers = await _create_admin(test_db, "super3@reisen.in", "9100000004", "Super Admin")

    # Create two authorized & active cities
    async def _setup_live_city(name: str, state: str, slug: str) -> str:
        c = (
            await client.post(
                "/api/v1/cities",
                json={"name": name, "state": state, "slug": slug},
                headers=super_headers,
            )
        ).json()
        cid = c["id"]
        recs = (await client.get(f"/api/v1/cities/{cid}/compliance", headers=super_headers)).json()
        future = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
        for r in recs:
            await client.put(
                f"/api/v1/cities/{cid}/compliance/{r['id']}",
                json={"is_compliant": True, "valid_until": future},
                headers=super_headers,
            )
        await client.post(
            f"/api/v1/cities/{cid}/authorize",
            json={"activate": True},
            headers=super_headers,
        )
        return cid

    blr_id = await _setup_live_city("Bengaluru", "Karnataka", "bengaluru-spatial")
    hyd_id = await _setup_live_city("Hyderabad", "Telangana", "hyderabad-spatial")

    # Create standard zone + no-pickup zone + Hyderabad zone
    z1_res = await client.post(
        "/api/v1/zones",
        json={
            "city_id": blr_id,
            "name": "Indiranagar",
            "slug": "indiranagar",
            "zone_type": "standard",
            "allows_pickup": True,
            "allows_dropoff": True,
            "coordinates": [[77.62, 12.96], [77.66, 12.96], [77.66, 12.99], [77.62, 12.99]],
        },
        headers=super_headers,
    )
    assert z1_res.status_code == 201
    z1_id = z1_res.json()["id"]
    assert z1_res.json()["geojson"]["type"] == "Polygon"

    # Edit polygon boundary
    upd_z1 = await client.put(
        f"/api/v1/zones/{z1_id}",
        json={"coordinates": [[77.61, 12.96], [77.66, 12.96], [77.66, 12.99], [77.61, 12.99]]},
        headers=super_headers,
    )
    assert upd_z1.status_code == 200
    assert upd_z1.json()["coordinates"][0][0] == 77.61

    # No-pickup restricted zone in Bengaluru
    z2_res = await client.post(
        "/api/v1/zones",
        json={
            "city_id": blr_id,
            "name": "Restricted Hub",
            "slug": "restricted-hub",
            "zone_type": "restricted",
            "allows_pickup": False,
            "allows_dropoff": True,
            "coordinates": [[77.56, 12.96], [77.60, 12.96], [77.60, 12.99], [77.56, 12.99]],
        },
        headers=super_headers,
    )
    assert z2_res.status_code == 201

    # Hyderabad zone
    await client.post(
        "/api/v1/zones",
        json={
            "city_id": hyd_id,
            "name": "HITEC City",
            "slug": "hitec-city",
            "coordinates": [[78.36, 17.43], [78.40, 17.43], [78.40, 17.46], [78.36, 17.46]],
        },
        headers=super_headers,
    )

    # Check coverage: inside vs outside vs pickup mode
    cov_in = (await client.get("/api/v1/zones/check-coverage?lat=12.975&lng=77.64")).json()
    assert cov_in["covered"] is True
    assert cov_in["city"]["name"] == "Bengaluru"

    cov_out = (await client.get("/api/v1/zones/check-coverage?lat=13.50&lng=77.50")).json()
    assert cov_out["covered"] is False

    cov_pickup_restricted = (
        await client.get("/api/v1/zones/check-coverage?lat=12.975&lng=77.58&mode=pickup")
    ).json()
    assert cov_pickup_restricted["covered"] is False

    cov_dropoff_ok = (
        await client.get("/api/v1/zones/check-coverage?lat=12.975&lng=77.58&mode=dropoff")
    ).json()
    assert cov_dropoff_ok["covered"] is True

    # Trip validation: valid (Indiranagar -> Restricted Hub dropoff)
    trip_ok = (
        await client.post(
            "/api/v1/zones/validate-trip",
            json={
                "pickup_latitude": 12.975,
                "pickup_longitude": 77.64,
                "dropoff_latitude": 12.975,
                "dropoff_longitude": 77.58,
            },
        )
    ).json()
    assert trip_ok["is_valid"] is True
    assert trip_ok["reason_code"] == "VALID"

    # Trip validation: pickup disabled
    trip_restricted = (
        await client.post(
            "/api/v1/zones/validate-trip",
            json={
                "pickup_latitude": 12.975,
                "pickup_longitude": 77.58,
                "dropoff_latitude": 12.975,
                "dropoff_longitude": 77.64,
            },
        )
    ).json()
    assert trip_restricted["is_valid"] is False
    assert trip_restricted["reason_code"] == "PICKUP_RESTRICTED"

    # Trip validation: cross-city rejected
    trip_cross = (
        await client.post(
            "/api/v1/zones/validate-trip",
            json={
                "pickup_latitude": 12.975,
                "pickup_longitude": 77.64,
                "dropoff_latitude": 17.445,
                "dropoff_longitude": 78.38,
            },
        )
    ).json()
    assert trip_cross["is_valid"] is False
    assert trip_cross["reason_code"] == "CROSS_CITY_NOT_SUPPORTED"

    # Captain availability inside Indiranagar
    cap_user = User(
        mobile_number="9800000001",
        user_type=UserType.captain,
        is_active=True,
        is_verified=True,
    )
    test_db.add(cap_user)
    await test_db.flush()
    test_db.add(
        Captain(
            user_id=cap_user.id,
            city_id=UUID(blr_id),
            status=CaptainStatus.approved,
            is_online=True,
            is_available=True,
            current_latitude=12.975,
            current_longitude=77.64,
        )
    )
    await test_db.commit()

    avail = (
        await client.get(f"/api/v1/zones/captain-availability?city_id={blr_id}", headers=super_headers)
    ).json()
    ind_avail = next(row for row in avail if row["zone_id"] == z1_id)
    assert ind_avail["online_captains"] == 1
    assert ind_avail["available_captains"] == 1

    # Soft delete zone -> excluded from list & coverage
    del_res = await client.delete(f"/api/v1/zones/{z1_id}", headers=super_headers)
    assert del_res.status_code == 200
    cov_after_del = (await client.get("/api/v1/zones/check-coverage?lat=12.975&lng=77.64")).json()
    assert cov_after_del["covered"] is False


@pytest.mark.asyncio
async def test_city_pricing_versioning_and_maps_endpoints(client, test_db: AsyncSession):
    _, super_headers = await _create_admin(test_db, "super4@reisen.in", "9100000005", "Super Admin")

    city = (
        await client.post(
            "/api/v1/cities",
            json={"name": "Pune", "state": "Maharashtra", "slug": "pune"},
            headers=super_headers,
        )
    ).json()
    cid = city["id"]

    # Create v1 and v2 fare policies -> v1 preserved with effective_until set
    f1 = await client.put(
        f"/api/v1/cities/{cid}/fare-policy",
        json={"name": "Pune v1", "base_fare_paise": 1500, "per_km_fare_paise": 700, "minimum_fare_paise": 2000},
        headers=super_headers,
    )
    assert f1.status_code == 200
    f2 = await client.put(
        f"/api/v1/cities/{cid}/fare-policy",
        json={"name": "Pune v2", "base_fare_paise": 1800, "per_km_fare_paise": 800, "minimum_fare_paise": 2500},
        headers=super_headers,
    )
    assert f2.status_code == 200

    c1 = await client.put(
        f"/api/v1/cities/{cid}/commission-policy",
        json={"commission_rate_percent": 15.0, "minimum_commission_paise": 200},
        headers=super_headers,
    )
    assert c1.status_code == 200
    c2 = await client.put(
        f"/api/v1/cities/{cid}/commission-policy",
        json={"commission_rate_percent": 18.0, "minimum_commission_paise": 300},
        headers=super_headers,
    )
    assert c2.status_code == 200

    pricing = (await client.get(f"/api/v1/cities/{cid}/pricing", headers=super_headers)).json()
    assert pricing["active_fare_config"]["name"] == "Pune v2"
    assert len(pricing["fare_history"]) == 2
    assert pricing["active_commission_config"]["commission_rate_percent"] == 18.0
    assert len(pricing["commission_history"]) == 2

    # Maps endpoints (dev fallback without Google Maps)
    m_status = await client.get("/api/v1/maps/status")
    assert m_status.status_code == 200
    assert m_status.json()["provider"] in ("dev_fallback", "geoapify+openrouteservice")

    ac = await client.get("/api/v1/maps/autocomplete?query=Indiranagar", headers=super_headers)
    assert ac.status_code == 200
    assert len(ac.json()["predictions"]) >= 1

    rg = await client.get("/api/v1/maps/reverse-geocode?lat=12.9784&lng=77.6408", headers=super_headers)
    assert rg.status_code == 200
    assert "formatted_address" in rg.json()

    dirs = await client.get(
        "/api/v1/maps/directions?origin_lat=12.9784&origin_lng=77.6408&dest_lat=12.9352&dest_lng=77.6245",
        headers=super_headers,
    )
    assert dirs.status_code == 200
    assert dirs.json()["distance_km"] > 0


@pytest.mark.asyncio
async def test_quick_launch_city_presets_and_metro_wide_coverage(client, test_db: AsyncSession):
    _, super_headers = await _create_admin(test_db, "super5@reisen.in", "9100000006", "Super Admin")

    # 1. Quick launch Lucknow (uses known Indian coordinates fallback without external network)
    ql_res = await client.post(
        "/api/v1/cities/quick-launch",
        json={"name": "Lucknow", "state": "Uttar Pradesh", "radius_km": 30},
        headers=super_headers,
    )
    assert ql_res.status_code == 201, ql_res.text
    ql_city = ql_res.json()
    assert ql_city["is_active"] is True
    assert ql_city["is_operationally_authorized"] is True
    assert ql_city["zones_count"] >= 1
    assert ql_city["compliance_summary"]["ready_for_authorization"] is True

    # Two widely separated points inside Lucknow (~10km apart) are serviceable 24/7
    trip_lko = (
        await client.post(
            "/api/v1/zones/validate-trip",
            json={
                "pickup_latitude": 26.8506,
                "pickup_longitude": 80.9499,
                "dropoff_latitude": 26.8680,
                "dropoff_longitude": 81.0200,
            },
        )
    ).json()
    assert trip_lko["is_valid"] is True
    assert trip_lko["city_name"] == "Lucknow"

    # 2. Launch non-Bengaluru India presets
    presets_res = await client.post("/api/v1/cities/launch-presets", headers=super_headers)
    assert presets_res.status_code == 200, presets_res.text
    public_cities = (await client.get("/api/v1/cities")).json()
    slugs = {c["slug"] for c in public_cities}
    assert {"delhi", "mumbai", "hyderabad", "pune", "jaipur", "lucknow"}.issubset(slugs)
    assert "bengaluru" not in slugs
    assert "bangalore" not in slugs

    # 3. Manual city + quick-approve compliance + auto metro zone
    manual = (
        await client.post(
            "/api/v1/cities",
            json={"name": "Kanpur", "state": "Uttar Pradesh", "slug": "kanpur"},
            headers=super_headers,
        )
    ).json()
    cid = manual["id"]
    assert manual["is_active"] is False

    qa_res = await client.post(
        f"/api/v1/cities/{cid}/quick-approve-compliance",
        headers=super_headers,
    )
    assert qa_res.status_code == 200, qa_res.text
    assert qa_res.json()["is_active"] is True
    assert qa_res.json()["is_operationally_authorized"] is True

    az_res = await client.post(
        f"/api/v1/cities/{cid}/auto-metro-zone",
        json={"radius_km": 25},
        headers=super_headers,
    )
    assert az_res.status_code == 200, az_res.text
    assert az_res.json()["zones_count"] >= 1
