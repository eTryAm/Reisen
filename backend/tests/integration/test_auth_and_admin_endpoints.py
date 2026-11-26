"""Integration tests for admin login, /auth/me, /admin/dashboard/stats, /admin/rides/live, and passenger emergency contacts."""

import pyotp
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.passenger import Passenger
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.rbac_seed import seed_roles_and_permissions


@pytest.mark.asyncio
async def test_admin_login_auth_me_and_dashboard_endpoints(client, test_db: AsyncSession):
    role_map = await seed_roles_and_permissions(test_db)
    secret = "JBSWY3DPEHPK3PXP"
    admin_user = User(
        mobile_number="9900000011",
        email="admin@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        totp_secret=secret,
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    test_db.add(admin_user)
    await test_db.flush()
    test_db.add(UserProfile(user_id=admin_user.id, full_name="Reisen Super Admin"))
    test_db.add(UserRole(user_id=admin_user.id, role_id=role_map["Super Admin"].id, city_id=None))
    await test_db.commit()

    valid_totp = pyotp.TOTP(secret).now()

    # Wrong password -> 401
    bad_pw = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@reisen.in", "password": "wrong", "totp_code": valid_totp},
    )
    assert bad_pw.status_code == 401

    # Wrong TOTP -> 401
    bad_totp = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@reisen.in", "password": "Admin@Reisen123", "totp_code": "000000"},
    )
    assert bad_totp.status_code == 401

    # Valid login (with extra spaces & uppercase email) -> 200
    ok_res = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "  ADMIN@Reisen.IN ", "password": "Admin@Reisen123", "totp_code": valid_totp},
    )
    assert ok_res.status_code == 200, ok_res.text
    tokens = ok_res.json()
    assert tokens["user_type"] == "admin"
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # /auth/me
    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    me = me_res.json()
    assert me["email"] == "admin@reisen.in"
    assert me["full_name"] == "Reisen Super Admin"
    assert me["roles"][0]["name"] == "Super Admin"
    assert me["accessible_city_ids"] is None

    # /admin/dashboard/stats & /admin/rides/live
    stats_res = await client.get("/api/v1/admin/dashboard/stats", headers=headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()
    for key in (
        "total_passengers",
        "total_captains",
        "approved_captains",
        "pending_approvals",
        "total_rides",
        "active_rides",
        "completed_today",
        "cancelled_today",
        "platform_commission_today_paise",
        "total_fare_today_paise",
        "outstanding_settlements_paise",
    ):
        assert key in stats

    live_res = await client.get("/api/v1/admin/rides/live", headers=headers)
    assert live_res.status_code == 200
    live = live_res.json()
    assert live["items"] == []
    assert live["total"] == 0


@pytest.mark.asyncio
async def test_passenger_emergency_contact_roundtrip(client, test_db: AsyncSession):
    p_user = User(
        mobile_number="9900000022",
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    test_db.add(p_user)
    await test_db.flush()
    test_db.add(Passenger(user_id=p_user.id))
    await test_db.commit()

    token = create_access_token(subject=str(p_user.id), extra_claims={"user_type": "passenger"})
    headers = {"Authorization": f"Bearer {token}"}

    create_res = await client.post(
        "/api/v1/passengers/me/emergency-contacts",
        json={"name": "Ananya", "mobile_number": "9811122233", "relationship": "Sister"},
        headers=headers,
    )
    assert create_res.status_code == 201, create_res.text
    assert create_res.json()["relationship"] == "Sister"

    list_res = await client.get("/api/v1/passengers/me/emergency-contacts", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1
    assert list_res.json()[0]["relationship"] == "Sister"
