"""Integration tests for admin login, /auth/me, /admin/dashboard/stats, /admin/rides/live, and passenger emergency contacts."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.passenger import Passenger
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.rbac_seed import seed_roles_and_permissions


@pytest.mark.asyncio
async def test_admin_login_auth_me_and_dashboard_endpoints(client, test_db: AsyncSession):
    role_map = await seed_roles_and_permissions(test_db)
    admin_user = User(
        mobile_number="9900000011",
        email="admin@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    test_db.add(admin_user)
    await test_db.flush()
    test_db.add(UserProfile(user_id=admin_user.id, full_name="Reisen Super Admin"))
    test_db.add(UserRole(user_id=admin_user.id, role_id=role_map["Super Admin"].id, city_id=None))
    await test_db.commit()

    # Wrong password -> 401
    bad_pw = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "admin@reisen.in", "password": "wrong"},
    )
    assert bad_pw.status_code == 401

    # Valid login (with extra spaces & uppercase email) -> 200
    ok_res = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "  ADMIN@Reisen.IN ", "password": "Admin@Reisen123"},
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


@pytest.mark.asyncio
async def test_password_register_login_refresh_and_cross_portal_isolation(client):
    providers_res = await client.get("/api/v1/auth/providers")
    assert providers_res.status_code == 200
    providers = providers_res.json()
    assert providers["password_enabled"] is True

    # 1. Passenger 1-time account creation (no OTP required)
    reg_res = await client.post(
        "/api/v1/auth/passenger/register",
        json={
            "full_name": "Aarav Sharma",
            "mobile_number": "+91 9811100099",
            "email": "Aarav.Sharma@Example.com",
            "password": "ReisenUser@2026",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg_tokens = reg_res.json()
    assert reg_tokens["user_type"] == "passenger"
    assert reg_tokens["needs_mobile_number"] is False
    assert reg_tokens["has_password"] is True
    assert reg_tokens["full_name"] == "Aarav Sharma"

    # Duplicate mobile or email -> 409
    dup_res = await client.post(
        "/api/v1/auth/passenger/register",
        json={
            "full_name": "Another Aarav",
            "mobile_number": "9811100099",
            "password": "Password@123",
        },
    )
    assert dup_res.status_code == 409

    # Cross-portal conflict (passenger mobile on captain portal -> 403)
    cross_res = await client.post(
        "/api/v1/auth/captain/register",
        json={
            "full_name": "Aarav Captain",
            "mobile_number": "9811100099",
            "password": "Password@123",
        },
    )
    assert cross_res.status_code == 403

    # 2. Password login works with mobile OR email without OTP
    login_mobile = await client.post(
        "/api/v1/auth/passenger/login",
        json={"identifier": "9811100099", "password": "ReisenUser@2026"},
    )
    assert login_mobile.status_code == 200, login_mobile.text

    login_email = await client.post(
        "/api/v1/auth/passenger/login",
        json={"identifier": "  aarav.sharma@example.com ", "password": "ReisenUser@2026"},
    )
    assert login_email.status_code == 200, login_email.text
    tokens = login_email.json()

    # Wrong password -> 401
    bad_pw = await client.post(
        "/api/v1/auth/passenger/login",
        json={"identifier": "9811100099", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401

    # 3. Sliding refresh returns rotated tokens
    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200, refresh_res.text
    refreshed = refresh_res.json()
    assert refreshed["access_token"]
    assert refreshed["refresh_token"]
    assert refreshed["user_type"] == "passenger"


@pytest.mark.asyncio
async def test_google_signin_signature_verification_and_mobile_onboarding(
    client, test_db: AsyncSession, monkeypatch
):
    from datetime import datetime, timedelta, timezone
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from jose import jwt as jose_jwt
    from jose.backends import RSAKey
    from app.core.config import get_settings
    from app.services import google_auth_service

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    jwk_dict = RSAKey(public_pem, algorithm="RS256").to_dict()
    jwk_dict["kid"] = "test-google-key-1"

    test_client_id = "test-reisen-web-client.apps.googleusercontent.com"
    monkeypatch.setattr(get_settings(), "GOOGLE_CLIENT_ID", test_client_id)

    async def fake_fetch_jwks(force_refresh: bool = False):
        return [jwk_dict]

    monkeypatch.setattr(google_auth_service, "_fetch_google_jwks", fake_fetch_jwks)

    providers_res = await client.get("/api/v1/auth/providers")
    assert providers_res.status_code == 200
    assert providers_res.json()["google_enabled"] is True
    assert providers_res.json()["google_client_id"] == test_client_id

    now = datetime.now(timezone.utc)
    valid_id_token = jose_jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": test_client_id,
            "sub": "google-sub-10001",
            "email": "Riya.Verma@Gmail.com",
            "email_verified": True,
            "name": "Riya Verma",
            "picture": "https://lh3.googleusercontent.com/a/default",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        private_pem,
        algorithm="RS256",
        headers={"kid": "test-google-key-1"},
    )

    # First-time Google sign-in creates account cleanly with needs_mobile_number=True
    g_res = await client.post(
        "/api/v1/auth/passenger/google",
        json={"id_token": valid_id_token},
    )
    assert g_res.status_code == 200, g_res.text
    g_tokens = g_res.json()
    assert g_tokens["needs_mobile_number"] is True
    assert g_tokens["has_password"] is False
    assert g_tokens["full_name"] == "Riya Verma"

    headers = {"Authorization": f"Bearer {g_tokens['access_token']}"}
    me_res = await client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "riya.verma@gmail.com"
    assert me_res.json()["needs_mobile_number"] is True

    # Invalid audience -> 401
    wrong_aud_token = jose_jwt.encode(
        {
            "iss": "https://accounts.google.com",
            "aud": "evil-client.apps.googleusercontent.com",
            "sub": "google-sub-evil",
            "email": "evil@gmail.com",
            "email_verified": True,
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        private_pem,
        algorithm="RS256",
        headers={"kid": "test-google-key-1"},
    )
    bad_g_res = await client.post(
        "/api/v1/auth/passenger/google",
        json={"id_token": wrong_aud_token},
    )
    assert bad_g_res.status_code == 401

    # Complete 1-time mobile number + optional password
    complete_res = await client.post(
        "/api/v1/auth/me/complete-onboarding",
        json={"mobile_number": "+91 9822233344", "password": "GooglePlusPw@1"},
        headers=headers,
    )
    assert complete_res.status_code == 200, complete_res.text
    assert complete_res.json()["mobile_number"] == "9822233344"
    assert complete_res.json()["needs_mobile_number"] is False
    assert complete_res.json()["has_password"] is True

    # User can now sign in with mobile + password OR returning Google without OTP
    pw_res = await client.post(
        "/api/v1/auth/passenger/login",
        json={"identifier": "9822233344", "password": "GooglePlusPw@1"},
    )
    assert pw_res.status_code == 200, pw_res.text
    assert pw_res.json()["needs_mobile_number"] is False

    # Captain Google flow also creates Captain entity & blocks going online if mobile missing
    cap_token = jose_jwt.encode(
        {
            "iss": "accounts.google.com",
            "aud": test_client_id,
            "sub": "google-cap-20002",
            "email": "captain.google@gmail.com",
            "email_verified": True,
            "name": "Vikram Captain",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        private_pem,
        algorithm="RS256",
        headers={"kid": "test-google-key-1"},
    )
    cap_res = await client.post(
        "/api/v1/auth/captain/google",
        json={"id_token": cap_token},
    )
    assert cap_res.status_code == 200, cap_res.text
    assert cap_res.json()["user_type"] == "captain"
    assert cap_res.json()["needs_mobile_number"] is True

    # Returning Google login reuses existing Captain without duplication
    cap_res_2 = await client.post(
        "/api/v1/auth/captain/google",
        json={"id_token": cap_token},
    )
    assert cap_res_2.status_code == 200
    assert cap_res_2.json()["user_id"] == cap_res.json()["user_id"]

    # Google OAuth2 access_token flow (from popup token client) also verifies tokeninfo aud + userinfo
    class _FakeResp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def json(self):
            return self._body

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None, headers=None):
            if "tokeninfo" in url:
                tok = (params or {}).get("access_token")
                if tok == "ya29.evil_token_aud":
                    return _FakeResp(200, {"aud": "other-client.apps.googleusercontent.com", "email_verified": "true"})
                return _FakeResp(200, {"aud": test_client_id, "email_verified": "true", "sub": "google-sub-token-300"})
            return _FakeResp(
                200,
                {
                    "sub": "google-sub-token-300",
                    "email": "popup.rider@gmail.com",
                    "email_verified": True,
                    "name": "Popup Rider",
                },
            )

    monkeypatch.setattr(google_auth_service.httpx, "AsyncClient", _FakeAsyncClient)

    bad_tok_res = await client.post(
        "/api/v1/auth/passenger/google",
        json={"access_token": "ya29.evil_token_aud"},
    )
    assert bad_tok_res.status_code == 401

    ok_tok_res = await client.post(
        "/api/v1/auth/passenger/google",
        json={"access_token": "ya29.valid_popup_access_token"},
    )
    assert ok_tok_res.status_code == 200, ok_tok_res.text
    assert ok_tok_res.json()["full_name"] == "Popup Rider"
    assert ok_tok_res.json()["needs_mobile_number"] is True

    # Google Passenger without mobile cannot book a ride until linking mobile so Captain can call at pickup
    popup_headers = {"Authorization": f"Bearer {ok_tok_res.json()['access_token']}"}
    ride_no_mob = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 28.6139,
            "pickup_longitude": 77.2090,
            "destination_latitude": 28.6315,
            "destination_longitude": 77.2167,
        },
        headers=popup_headers,
    )
    assert ride_no_mob.status_code == 400
    assert "mobile number" in ride_no_mob.json()["detail"].lower()

    # Duplicate mobile check happens before OTP dispatch
    dup_otp_req = await client.post(
        "/api/v1/auth/me/request-mobile-otp",
        json={"mobile_number": "+91 9822233344"},
        headers=popup_headers,
    )
    assert dup_otp_req.status_code == 409

    # Send 1-time OTP to verify passenger's new number
    mob_otp_req = await client.post(
        "/api/v1/auth/me/request-mobile-otp",
        json={"mobile_number": "+91 9844455566"},
        headers=popup_headers,
    )
    assert mob_otp_req.status_code == 200, mob_otp_req.text
    issued_otp = mob_otp_req.json()["dev_otp"]
    assert issued_otp

    # Wrong OTP is rejected and does NOT attach mobile number
    bad_mob_otp = await client.post(
        "/api/v1/auth/me/verify-mobile-otp",
        json={"mobile_number": "9844455566", "otp": "000000"},
        headers=popup_headers,
    )
    assert bad_mob_otp.status_code == 400

    # Valid OTP verifies & permanently saves number so next booking requires zero OTP
    ok_mob_otp = await client.post(
        "/api/v1/auth/me/verify-mobile-otp",
        json={"mobile_number": "+91 9844455566", "otp": issued_otp},
        headers=popup_headers,
    )
    assert ok_mob_otp.status_code == 200, ok_mob_otp.text
    assert ok_mob_otp.json()["mobile_number"] == "9844455566"
    assert ok_mob_otp.json()["needs_mobile_number"] is False

    # Subsequent booking passes the mobile gate cleanly (reaches geo validation since no city seeded here)
    ride_after_otp = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 28.6139,
            "pickup_longitude": 77.2090,
            "destination_latitude": 28.6315,
            "destination_longitude": 77.2167,
        },
        headers=popup_headers,
    )
    assert "mobile number" not in ride_after_otp.json().get("detail", "").lower()

    # Captain credential registration MUST include a 10-digit mobile number
    cap_no_mob_reg = await client.post(
        "/api/v1/auth/captain/register",
        json={
            "full_name": "No Mobile Captain",
            "email": "nomobilecap@example.com",
            "password": "CaptainPass@123",
        },
    )
    assert cap_no_mob_reg.status_code == 400

    # Google Captain without mobile number has online_block_reason and cannot be approved until adding mobile in /captains/me
    role_map = await seed_roles_and_permissions(test_db)
    sup_admin = User(
        mobile_number="9900000088",
        email="supadmin.capgate@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    test_db.add(sup_admin)
    await test_db.flush()
    test_db.add(UserRole(user_id=sup_admin.id, role_id=role_map["Super Admin"].id, city_id=None))
    await test_db.commit()
    sup_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(sup_admin.id), extra_claims={'user_type': 'admin'})}"
    }

    cap_google_headers = {"Authorization": f"Bearer {cap_res.json()['access_token']}"}
    cap_profile_before = await client.get("/api/v1/captains/me", headers=cap_google_headers)
    assert cap_profile_before.status_code == 200
    captain_id = cap_profile_before.json()["id"]
    assert "mobile number" in (cap_profile_before.json()["online_block_reason"] or "").lower()

    approve_without_mobile = await client.post(
        f"/api/v1/admin/captains/{captain_id}/approve",
        headers=sup_headers,
    )
    assert approve_without_mobile.status_code == 400

    cap_upd = await client.put(
        "/api/v1/captains/me",
        json={"full_name": "Vikram Captain", "mobile_number": "+91 9833344455"},
        headers=cap_google_headers,
    )
    assert cap_upd.status_code == 200, cap_upd.text
    assert cap_upd.json()["mobile_number"] == "9833344455"

    approve_after_mobile = await client.post(
        f"/api/v1/admin/captains/{captain_id}/approve",
        headers=sup_headers,
    )
    assert approve_after_mobile.status_code == 200
    assert approve_after_mobile.json()["status"] == "approved"


@pytest.mark.asyncio
async def test_dynamic_site_settings_contacts_and_sos(client, test_db: AsyncSession):
    role_map = await seed_roles_and_permissions(test_db)
    sup_admin = User(
        mobile_number="9900000101",
        email="supadmin.settings@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    city_admin = User(
        mobile_number="9900000102",
        email="cityadmin.settings@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    passenger_user = User(
        mobile_number="9900000103",
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    test_db.add_all([sup_admin, city_admin, passenger_user])
    await test_db.flush()
    test_db.add(UserRole(user_id=sup_admin.id, role_id=role_map["Super Admin"].id, city_id=None))
    test_db.add(UserRole(user_id=city_admin.id, role_id=role_map["City Admin"].id, city_id=None))
    test_db.add(Passenger(user_id=passenger_user.id))
    await test_db.commit()

    sup_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(sup_admin.id), extra_claims={'user_type': 'admin'})}"
    }
    city_admin_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(city_admin.id), extra_claims={'user_type': 'admin'})}"
    }
    pax_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(passenger_user.id), extra_claims={'user_type': 'passenger'})}"
    }

    # Public site config returns safe defaults before customization
    pub_default = await client.get("/api/v1/public/site-config")
    assert pub_default.status_code == 200, pub_default.text
    d = pub_default.json()
    assert d["brand_name"] == "reisen"
    assert "goatcounter_api_token" not in d
    assert "analytics_password_hash" not in d

    # Only global Super Admin (admin.manage) may read/modify admin site settings
    assert (await client.get("/api/v1/admin/site-settings", headers=pax_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/site-settings", headers=city_admin_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/site-settings", headers=sup_headers)).status_code == 200

    upd = await client.put(
        "/api/v1/admin/site-settings",
        json={
            "brand_name": "reisen",
            "company_name": "Reisen Urban Mobility Pvt. Ltd.",
            "support_phone": "+91 98111 22334",
            "support_email": "help@reisen.in",
            "whatsapp_support_url": "https://wa.me/919811122334",
            "hero_title": "Beat Traffic in Minutes.",
            "footer_tagline": "Safe dynamic bike commutes.",
            "goatcounter_site_code": "https://reisen.goatcounter.com/",
            "goatcounter_api_token": "gc_secret_tok_9876",
            "analytics_password": "Analytics@2026",
        },
        headers=sup_headers,
    )
    assert upd.status_code == 200, upd.text
    upd_json = upd.json()
    assert upd_json["support_phone"] == "+91 98111 22334"
    assert upd_json["support_email"] == "help@reisen.in"
    assert upd_json["goatcounter_site_code"] == "https://reisen.goatcounter.com"
    assert upd_json["has_goatcounter_api_token"] is True
    assert upd_json["goatcounter_token_hint"] == "••••9876"
    assert upd_json["has_analytics_password"] is True
    assert "gc_secret_tok_9876" not in str(upd_json)
    assert "Analytics@2026" not in str(upd_json)

    # Public config reflects updated contacts & GoatCounter script endpoint without leaking secrets
    pub_after = await client.get("/api/v1/public/site-config")
    assert pub_after.status_code == 200
    after_json = pub_after.json()
    assert after_json["support_phone"] == "+91 98111 22334"
    assert after_json["support_email"] == "help@reisen.in"
    assert after_json["whatsapp_support_url"] == "https://wa.me/919811122334"
    assert after_json["hero_title"] == "Beat Traffic in Minutes."
    assert after_json["goatcounter_url"] == "https://reisen.goatcounter.com"
    assert after_json["analytics_password_configured"] is True
    assert "gc_secret_tok_9876" not in str(after_json)

    # SOS safety helpline reads updated support_phone dynamically
    sos_res = await client.post(
        "/api/v1/passengers/me/sos",
        json={"latitude": 28.6139, "longitude": 77.2090, "notes": "Dynamic contact check"},
        headers=pax_headers,
    )
    assert sos_res.status_code == 201, sos_res.text
    helplines = {h["name"]: h["number"] for h in sos_res.json()["emergency_helplines"]}
    assert helplines["Reisen Safety Support"] == "+91 98111 22334"


@pytest.mark.asyncio
async def test_analytics_unlock_and_goatcounter_summary(client, test_db: AsyncSession, monkeypatch):
    from app.schemas.site_settings import (
        AnalyticsBrowserItem,
        AnalyticsDailyItem,
        AnalyticsTopPageItem,
    )

    role_map = await seed_roles_and_permissions(test_db)
    sup_admin = User(
        mobile_number="9900000104",
        email="supadmin.analytics@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    pax_user = User(
        mobile_number="9900000105",
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    test_db.add_all([sup_admin, pax_user])
    await test_db.flush()
    test_db.add(UserRole(user_id=sup_admin.id, role_id=role_map["Super Admin"].id, city_id=None))
    test_db.add(Passenger(user_id=pax_user.id))
    await test_db.commit()

    sup_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(sup_admin.id), extra_claims={'user_type': 'admin'})}"
    }
    pax_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(pax_user.id), extra_claims={'user_type': 'passenger'})}"
    }

    # Unconfigured summary requires auth first
    assert (await client.get("/api/v1/public/analytics/summary")).status_code == 401
    assert (await client.get("/api/v1/public/analytics/summary", headers=pax_headers)).status_code == 403

    # Configure GoatCounter code, token, and analytics viewer password
    upd = await client.put(
        "/api/v1/admin/site-settings",
        json={
            "goatcounter_site_code": "reisen",
            "goatcounter_api_token": "gc_api_secret_1234",
            "analytics_password": "WatchTraffic@99",
        },
        headers=sup_headers,
    )
    assert upd.status_code == 200, upd.text

    # Wrong password rejected
    bad_unlock = await client.post(
        "/api/v1/public/analytics/unlock",
        json={"password": "wrong-password"},
    )
    assert bad_unlock.status_code == 401

    # Valid password issues analytics_viewer JWT
    ok_unlock = await client.post(
        "/api/v1/public/analytics/unlock",
        json={"password": "WatchTraffic@99"},
    )
    assert ok_unlock.status_code == 200, ok_unlock.text
    viewer_token = ok_unlock.json()["access_token"]
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    async def _fake_fetch_gc(site_base_url: str, api_token: str, days: int = 30):
        assert site_base_url == "https://reisen.goatcounter.com"
        assert api_token == "gc_api_secret_1234"
        assert days == 7
        return {
            "connected": True,
            "error": None,
            "total_pageviews": 412,
            "total_visitors": 280,
            "top_pages": [AnalyticsTopPageItem(path="/", title="Home", count=260)],
            "browsers": [AnalyticsBrowserItem(name="Chrome", count=210)],
            "daily_stats": [AnalyticsDailyItem(day="2026-11-30", count=65)],
        }

    monkeypatch.setattr(
        "app.api.v1.endpoints.site_settings.fetch_goatcounter_stats",
        _fake_fetch_gc,
    )

    summary_res = await client.get(
        "/api/v1/public/analytics/summary?days=7",
        headers=viewer_headers,
    )
    assert summary_res.status_code == 200, summary_res.text
    summary = summary_res.json()
    assert summary["goatcounter_configured"] is True
    assert summary["goatcounter_api_connected"] is True
    assert summary["total_pageviews"] == 412
    assert summary["total_visitors"] == 280
    assert summary["top_pages"][0]["path"] == "/"
    assert summary["browsers"][0]["name"] == "Chrome"
    assert summary["platform_metrics"]["total_passengers"] >= 1

    # Admin token can also access analytics summary directly
    admin_summary = await client.get(
        "/api/v1/public/analytics/summary?days=7",
        headers=sup_headers,
    )
    assert admin_summary.status_code == 200

    # Admin can clear stored GoatCounter API token
    cleared = await client.put(
        "/api/v1/admin/site-settings",
        json={"clear_goatcounter_api_token": True},
        headers=sup_headers,
    )
    assert cleared.status_code == 200
    assert cleared.json()["has_goatcounter_api_token"] is False


@pytest.mark.asyncio
async def test_public_service_cities_syncs_with_admin_changes(client, test_db: AsyncSession):
    from datetime import datetime, timezone
    from app.models.city import City, ServiceZone, ZoneType

    role_map = await seed_roles_and_permissions(test_db)
    sup_admin = User(
        mobile_number="9900000106",
        email="supadmin.cities@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    test_db.add(sup_admin)
    await test_db.flush()
    test_db.add(UserRole(user_id=sup_admin.id, role_id=role_map["Super Admin"].id, city_id=None))

    now_utc = datetime.now(timezone.utc)
    indore = City(
        name="Indore",
        state="Madhya Pradesh",
        slug="indore",
        is_active=True,
        is_operationally_authorized=True,
        authorized_at=now_utc,
        operating_hours_start="06:00",
        operating_hours_end="23:00",
    )
    bhopal = City(
        name="Bhopal",
        state="Madhya Pradesh",
        slug="bhopal",
        is_active=False,
        is_operationally_authorized=False,
        authorized_at=None,
    )
    paused_delhi = City(
        name="Delhi NCR",
        state="Delhi",
        slug="delhi-ncr",
        is_active=False,
        is_operationally_authorized=True,
        authorized_at=now_utc,
    )
    test_db.add_all([indore, bhopal, paused_delhi])
    await test_db.flush()

    z_active = ServiceZone(
        city_id=indore.id,
        name="Vijay Nagar",
        slug="vijay-nagar",
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        zone_type=ZoneType.standard,
    )
    z_restricted = ServiceZone(
        city_id=indore.id,
        name="Airport Restricted",
        slug="airport-restricted",
        is_active=True,
        allows_pickup=False,
        allows_dropoff=False,
        zone_type=ZoneType.restricted,
    )
    z_paused = ServiceZone(
        city_id=indore.id,
        name="Rajwada Paused",
        slug="rajwada-paused",
        is_active=False,
        allows_pickup=True,
        allows_dropoff=True,
        zone_type=ZoneType.standard,
    )
    test_db.add_all([z_active, z_restricted, z_paused])
    await test_db.commit()

    sup_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(sup_admin.id), extra_claims={'user_type': 'admin'})}"
    }

    res1 = await client.get("/api/v1/public/service-cities")
    assert res1.status_code == 200, res1.text
    items1 = res1.json()
    names1 = [item["name"] for item in items1]
    assert "Indore" in names1
    assert "Bhopal" in names1
    assert "Delhi NCR" not in names1

    indore_item = next(item for item in items1 if item["name"] == "Indore")
    assert indore_item["status"] == "Active"
    assert indore_item["active_areas"] == ["Vijay Nagar"]
    assert indore_item["operating_hours_start"] == "06:00"
    assert indore_item["operating_hours_end"] == "23:00"

    bhopal_item = next(item for item in items1 if item["name"] == "Bhopal")
    assert bhopal_item["status"] == "Coming Soon"

    # Admin pauses Indore -> disappears from currently serving cities immediately
    deact = await client.post(
        f"/api/v1/cities/{indore.id}/deactivate",
        headers=sup_headers,
    )
    assert deact.status_code == 200, deact.text
    res2 = await client.get("/api/v1/public/service-cities")
    assert res2.status_code == 200
    assert all(item["name"] != "Indore" for item in res2.json())

    # Admin re-activates Indore -> reappears immediately with active areas
    act = await client.post(
        f"/api/v1/cities/{indore.id}/activate",
        headers=sup_headers,
    )
    assert act.status_code == 200, act.text
    res3 = await client.get("/api/v1/public/service-cities")
    assert res3.status_code == 200
    indore_back = next(item for item in res3.json() if item["name"] == "Indore")
    assert indore_back["status"] == "Active"
    assert indore_back["active_areas"] == ["Vijay Nagar"]


@pytest.mark.asyncio
async def test_weekly_qr_commission_dispatch_flow_and_security(client, test_db: AsyncSession):
    import io
    from PIL import Image
    from sqlalchemy import select
    from app.models.captain import Captain, CaptainStatus
    from app.models.financial import FinancialLedger, Payment, Settlement

    role_map = await seed_roles_and_permissions(test_db)
    sup_admin = User(
        mobile_number="9900000111",
        email="supadmin.dispatch@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    cap1_user = User(
        mobile_number="9900000112",
        user_type=UserType.captain,
        is_active=True,
        is_verified=True,
    )
    cap2_user = User(
        mobile_number="9900000113",
        user_type=UserType.captain,
        is_active=True,
        is_verified=True,
    )
    pax_user = User(
        mobile_number="9900000114",
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    test_db.add_all([sup_admin, cap1_user, cap2_user, pax_user])
    await test_db.flush()
    test_db.add(UserRole(user_id=sup_admin.id, role_id=role_map["Super Admin"].id, city_id=None))
    test_db.add(UserProfile(user_id=cap1_user.id, full_name="Rajesh Captain"))
    test_db.add(UserProfile(user_id=cap2_user.id, full_name="Suresh Captain"))

    cap1 = Captain(
        user_id=cap1_user.id,
        status=CaptainStatus.approved,
        outstanding_dues_paise=25000,
    )
    cap2 = Captain(
        user_id=cap2_user.id,
        status=CaptainStatus.approved,
        outstanding_dues_paise=10000,
    )
    test_db.add_all([cap1, cap2, Passenger(user_id=pax_user.id)])
    await test_db.flush()
    cap1_id = cap1.id
    await test_db.commit()

    sup_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(sup_admin.id), extra_claims={'user_type': 'admin'})}"
    }
    cap1_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(cap1_user.id), extra_claims={'user_type': 'captain'})}"
    }
    cap2_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(cap2_user.id), extra_claims={'user_type': 'captain'})}"
    }
    pax_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(pax_user.id), extra_claims={'user_type': 'passenger'})}"
    }

    # Build valid PNG in memory
    png_buf = io.BytesIO()
    Image.new("RGB", (64, 64), (249, 115, 22)).save(png_buf, format="PNG")
    valid_png = png_buf.getvalue()

    # Role checks & SVG/XSS QR rejection
    assert (await client.get("/api/v1/financial/weekly-dispatches", headers=pax_headers)).status_code == 403
    assert (await client.get("/api/v1/captains/me/weekly-dispatch", headers=pax_headers)).status_code == 403

    bad_svg = await client.put(
        "/api/v1/financial/dispatch-qr",
        data={"upi_id": "reisen@okaxis"},
        files={"qr_file": ("bad.svg", b"<svg><script>alert(1)</script></svg>", "image/svg+xml")},
        headers=sup_headers,
    )
    assert bad_svg.status_code == 400

    # Admin configures QR PNG & UPI ID cleanly
    ok_qr = await client.put(
        "/api/v1/financial/dispatch-qr",
        data={
            "upi_id": "reisen@okaxis",
            "payee_name": "Reisen Mobility",
            "payment_note": "Scan and pay weekly commission.",
        },
        files={"qr_file": ("qr.png", valid_png, "image/png")},
        headers=sup_headers,
    )
    assert ok_qr.status_code == 200, ok_qr.text
    assert ok_qr.json()["qr_configured"] is True
    assert ok_qr.json()["qr_image_data"].startswith("data:image/png;base64,")

    # Captain checks weekly dispatch overview
    cap1_ov = await client.get("/api/v1/captains/me/weekly-dispatch", headers=cap1_headers)
    assert cap1_ov.status_code == 200, cap1_ov.text
    ov1 = cap1_ov.json()
    assert ov1["outstanding_dues_paise"] == 25000
    assert ov1["dispatch_done_this_week"] is False
    assert ov1["qr_config"]["upi_id"] == "reisen@okaxis"

    # Rejects missing checkbox confirmation or tampered expected amount
    no_tick = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={"paid_confirmed": "false", "utr_reference": "432198765432", "expected_amount_paise": "25000"},
        headers=cap1_headers,
    )
    assert no_tick.status_code == 400

    tamper_amt = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={"paid_confirmed": "true", "utr_reference": "432198765432", "expected_amount_paise": "100"},
        headers=cap1_headers,
    )
    assert tamper_amt.status_code == 409

    # Valid submission by cap1
    sub1 = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={
            "paid_confirmed": "true",
            "utr_reference": "utr 432198765432",
            "expected_amount_paise": "25000",
            "captain_note": "Paid via PhonePe",
        },
        files={"proof_file": ("receipt.png", valid_png, "image/png")},
        headers=cap1_headers,
    )
    assert sub1.status_code == 201, sub1.text
    d1_id = sub1.json()["id"]
    assert sub1.json()["status"] == "submitted"
    assert sub1.json()["utr_reference"] == "UTR432198765432"
    assert sub1.json()["has_proof_image"] is True

    # Double submit while pending -> 409; UTR replay by cap2 -> 409
    dup_sub1 = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={"paid_confirmed": "true", "utr_reference": "ANOTHERUTR123", "expected_amount_paise": "25000"},
        headers=cap1_headers,
    )
    assert dup_sub1.status_code == 409

    replay_utr = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={"paid_confirmed": "true", "utr_reference": "UTR432198765432", "expected_amount_paise": "10000"},
        headers=cap2_headers,
    )
    assert replay_utr.status_code == 409

    # Cap2 submits valid UTR -> Admin rejects -> Cap2 retries with corrected UTR
    sub2 = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={"paid_confirmed": "true", "utr_reference": "999988887777", "expected_amount_paise": "10000"},
        headers=cap2_headers,
    )
    assert sub2.status_code == 201
    rej2 = await client.post(
        f"/api/v1/financial/weekly-dispatches/{sub2.json()['id']}/reject",
        json={"rejection_reason": "UTR not matched in bank statement"},
        headers=sup_headers,
    )
    assert rej2.status_code == 200
    assert rej2.json()["status"] == "rejected"

    sub2_retry = await client.post(
        "/api/v1/captains/me/weekly-dispatch/submit",
        data={"paid_confirmed": "true", "utr_reference": "999988887778", "expected_amount_paise": "10000"},
        headers=cap2_headers,
    )
    assert sub2_retry.status_code == 201

    # Admin lists pending dispatches and approves cap1 -> ledger + settlement + dues cleared
    pending_list = await client.get(
        "/api/v1/financial/weekly-dispatches?status_filter=submitted",
        headers=sup_headers,
    )
    assert pending_list.status_code == 200
    assert pending_list.json()["total"] == 2

    appr1 = await client.post(
        f"/api/v1/financial/weekly-dispatches/{d1_id}/approve",
        json={"admin_note": "Verified in HDFC statement"},
        headers=sup_headers,
    )
    assert appr1.status_code == 200, appr1.text
    assert appr1.json()["status"] == "approved"
    assert appr1.json()["settlement_id"] is not None

    # Double approval prevented -> 409
    dup_appr = await client.post(
        f"/api/v1/financial/weekly-dispatches/{d1_id}/approve",
        headers=sup_headers,
    )
    assert dup_appr.status_code == 409

    # Cap1 now sees dispatch_done_this_week=True and 0 dues
    cap1_after = await client.get("/api/v1/captains/me/weekly-dispatch", headers=cap1_headers)
    assert cap1_after.status_code == 200
    assert cap1_after.json()["outstanding_dues_paise"] == 0
    assert cap1_after.json()["dispatch_done_this_week"] is True
    assert cap1_after.json()["this_week_approved_paise"] == 25000

    # Verify Settlement, Payment, and FinancialLedger persisted accurately
    test_db.expire_all()
    settlement_row = (
        await test_db.execute(select(Settlement).where(Settlement.captain_id == cap1_id))
    ).scalar_one()
    assert settlement_row.net_payable_paise == 25000
    payment_row = (
        await test_db.execute(select(Payment).where(Payment.settlement_id == settlement_row.id))
    ).scalar_one()
    assert payment_row.reference_number == "UTR432198765432"
    ledger_row = (
        await test_db.execute(
            select(FinancialLedger).where(FinancialLedger.entity_id == cap1_id)
        )
    ).scalar_one()
    assert ledger_row.amount_paise == 25000
    assert ledger_row.reference_id == "UTR432198765432"


@pytest.mark.asyncio
async def test_captain_aadhaar_declaration_and_db_document_streaming(client, test_db: AsyncSession):
    import io
    from pathlib import Path
    from PIL import Image
    from sqlalchemy import select
    from app.models.audit import AuditLog
    from app.models.captain import Captain, CaptainDocument, CaptainStatus

    role_map = await seed_roles_and_permissions(test_db)
    sup_admin = User(
        mobile_number="9900000211",
        email="supadmin.kyc@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    cap_user = User(
        mobile_number="9900000212",
        user_type=UserType.captain,
        is_active=True,
        is_verified=True,
    )
    pax_user = User(
        mobile_number="9900000213",
        user_type=UserType.passenger,
        is_active=True,
        is_verified=True,
    )
    test_db.add_all([sup_admin, cap_user, pax_user])
    await test_db.flush()
    test_db.add(UserRole(user_id=sup_admin.id, role_id=role_map["Super Admin"].id, city_id=None))
    test_db.add(UserProfile(user_id=cap_user.id, full_name="Vikram KYC"))

    captain = Captain(
        user_id=cap_user.id,
        status=CaptainStatus.pending_verification,
    )
    test_db.add_all([captain, Passenger(user_id=pax_user.id)])
    await test_db.flush()
    captain_id = captain.id
    await test_db.commit()

    admin_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(sup_admin.id), extra_claims={'user_type': 'admin'})}"
    }
    cap_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(cap_user.id), extra_claims={'user_type': 'captain'})}"
    }
    pax_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(pax_user.id), extra_claims={'user_type': 'passenger'})}"
    }

    def _make_png(color: tuple[int, int, int]) -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buf, format="PNG")
        return buf.getvalue()

    front_png = _make_png((249, 115, 22))
    front_v2_png = _make_png((16, 185, 129))
    back_png = _make_png((30, 64, 175))

    created_disk_paths: list[Path] = []
    try:
        up_front = await client.post(
            "/api/v1/captains/me/documents",
            data={"document_type": "aadhaar_front"},
            files={"file": ("aadhaar-front.png", front_png, "image/png")},
            headers=cap_headers,
        )
        assert up_front.status_code == 201, up_front.text
        front_doc = up_front.json()
        front_doc_id = front_doc["id"]
        assert front_doc["mime_type"] == "image/png"
        assert front_doc["file_size_bytes"] == len(front_png)

        up_back = await client.post(
            "/api/v1/captains/me/documents",
            data={"document_type": "aadhaar_back"},
            files={"file": ("aadhaar-back.png", back_png, "image/png")},
            headers=cap_headers,
        )
        assert up_back.status_code == 201, up_back.text
        back_doc = up_back.json()
        back_doc_id = back_doc["id"]

        # Simulate ephemeral container restart wiping local disk uploads
        test_db.expire_all()
        docs_in_db = (
            await test_db.execute(
                select(CaptainDocument).where(CaptainDocument.captain_id == captain_id)
            )
        ).scalars().all()
        assert len(docs_in_db) == 2
        for d in docs_in_db:
            assert d.file_data is not None
            if d.file_url and not d.file_url.startswith("db://"):
                p = Path(d.file_url)
                created_disk_paths.append(p)
                p.unlink(missing_ok=True)

        # Both Admin & Captain file endpoints stream directly from DB without 404
        admin_front_res = await client.get(
            f"/api/v1/admin/captains/{captain_id}/documents/{front_doc_id}/file",
            headers=admin_headers,
        )
        assert admin_front_res.status_code == 200
        assert admin_front_res.content == front_png
        assert admin_front_res.headers["content-type"].startswith("image/png")

        cap_back_res = await client.get(
            f"/api/v1/captains/me/documents/{back_doc_id}/file",
            headers=cap_headers,
        )
        assert cap_back_res.status_code == 200
        assert cap_back_res.content == back_png

        # Role isolation check
        assert (
            await client.get(
                f"/api/v1/admin/captains/{captain_id}/documents/{front_doc_id}/file",
                headers=pax_headers,
            )
        ).status_code == 403

        # Re-uploading aadhaar_front upserts cleanly in place
        up_front_v2 = await client.post(
            "/api/v1/captains/me/documents",
            data={"document_type": "aadhaar_front"},
            files={"file": ("aadhaar-front-new.png", front_v2_png, "image/png")},
            headers=cap_headers,
        )
        assert up_front_v2.status_code == 201, up_front_v2.text
        assert up_front_v2.json()["id"] == front_doc_id

        admin_front_v2_res = await client.get(
            f"/api/v1/admin/captains/{captain_id}/documents/{front_doc_id}/file",
            headers=admin_headers,
        )
        assert admin_front_v2_res.status_code == 200
        assert admin_front_v2_res.content == front_v2_png

        # Declaration checkbox & No-Licence sanction/statement validation
        bad_unchecked = await client.put(
            "/api/v1/captains/me/kyc-declaration",
            json={
                "has_driving_license": False,
                "no_license_sanction": "RTO-DL-APP-2026-991",
                "no_license_statement": "Applied for permanent licence and operating under valid learner sanction.",
                "kyc_declaration_accepted": False,
            },
            headers=cap_headers,
        )
        assert bad_unchecked.status_code == 400

        bad_missing_sanction = await client.put(
            "/api/v1/captains/me/kyc-declaration",
            json={
                "has_driving_license": False,
                "no_license_sanction": " ",
                "no_license_statement": "Applied for permanent licence and operating under valid learner sanction.",
                "kyc_declaration_accepted": True,
            },
            headers=cap_headers,
        )
        assert bad_missing_sanction.status_code == 422

        bad_short_statement = await client.put(
            "/api/v1/captains/me/kyc-declaration",
            json={
                "has_driving_license": False,
                "no_license_sanction": "RTO-DL-APP-2026-991",
                "no_license_statement": "too short",
                "kyc_declaration_accepted": True,
            },
            headers=cap_headers,
        )
        assert bad_short_statement.status_code == 422

        ok_decl = await client.put(
            "/api/v1/captains/me/kyc-declaration",
            json={
                "has_driving_license": False,
                "no_license_sanction": "RTO-DL-APP-2026-991",
                "no_license_statement": "Applied for permanent two-wheeler licence; operating low-speed EV bike strictly as per local exemption.",
                "kyc_declaration_accepted": True,
            },
            headers=cap_headers,
        )
        assert ok_decl.status_code == 200, ok_decl.text
        decl_json = ok_decl.json()
        assert decl_json["has_driving_license"] is False
        assert decl_json["no_license_sanction"] == "RTO-DL-APP-2026-991"
        assert decl_json["kyc_declaration_accepted"] is True
        assert decl_json["kyc_declaration_accepted_at"] is not None
        assert decl_json["kyc_declaration_text"]
        assert decl_json["kyc_complete"] is True

        # Admin list endpoint surfaces complete KYC, declaration metadata, and both Aadhaar docs
        admin_list = await client.get("/api/v1/admin/captains", headers=admin_headers)
        assert admin_list.status_code == 200
        target = next(c for c in admin_list.json() if c["id"] == str(captain_id))
        assert target["has_driving_license"] is False
        assert target["no_license_sanction"] == "RTO-DL-APP-2026-991"
        assert target["kyc_declaration_accepted"] is True
        assert target["kyc_complete"] is True
        assert {d["document_type"] for d in target["documents"]} == {
            "aadhaar_front",
            "aadhaar_back",
        }

        # Audit log written for legal protection
        test_db.expire_all()
        audit_row = (
            await test_db.execute(
                select(AuditLog).where(
                    AuditLog.action == "captain.kyc_declaration",
                    AuditLog.resource_id == str(captain_id),
                )
            )
        ).scalar_one()
        assert audit_row.new_value["kyc_declaration_accepted"] is True
    finally:
        for p in created_disk_paths:
            p.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_captain_full_profile_and_vehicle_storage_for_admin_audit(
    client, test_db: AsyncSession
):
    from datetime import datetime, timezone
    from app.models.city import City

    role_map = await seed_roles_and_permissions(test_db)
    admin_user = User(
        mobile_number="9900000311",
        email="supadmin.auditcap@reisen.in",
        hashed_password=hash_password("Admin@Reisen123"),
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    city = City(
        name="Indore",
        state="Madhya Pradesh",
        slug="indore-audit",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_at=datetime.now(timezone.utc),
    )
    test_db.add_all([admin_user, city])
    await test_db.flush()
    test_db.add(UserRole(user_id=admin_user.id, role_id=role_map["Super Admin"].id, city_id=None))
    city_id = str(city.id)
    await test_db.commit()

    admin_headers = {
        "Authorization": f"Bearer {create_access_token(subject=str(admin_user.id), extra_claims={'user_type': 'admin'})}"
    }

    reg_res = await client.post(
        "/api/v1/auth/captain/register",
        json={
            "full_name": "Arjun Patidar",
            "mobile_number": "9900000312",
            "email": "arjun.patidar@reisen.in",
            "password": "Password@123",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    cap_tok = reg_res.json()["access_token"]
    cap_headers = {"Authorization": f"Bearer {cap_tok}"}

    upd_res = await client.put(
        "/api/v1/captains/me",
        json={
            "full_name": "Arjun Patidar Indore",
            "email": "arjun.updated@reisen.in",
            "mobile_number": "+919900000312",
            "city_id": city_id,
        },
        headers=cap_headers,
    )
    assert upd_res.status_code == 200, upd_res.text
    cap_id = upd_res.json()["id"]

    # Register initial bike then update with a new active registration -> active bike must lead vehicles[0]
    v1 = await client.post(
        "/api/v1/captains/me/vehicle",
        json={
            "registration_number": "MP-09-AB-1111",
            "make": "Hero",
            "model": "Splendor Plus",
            "color": "Black",
            "year": 2021,
            "vehicle_type": "motorcycle",
        },
        headers=cap_headers,
    )
    assert v1.status_code == 200

    v2 = await client.post(
        "/api/v1/captains/me/vehicle",
        json={
            "registration_number": "MP-09-XY-9876",
            "make": "Honda",
            "model": "Shine 125",
            "color": "Matte Axis Grey",
            "year": 2025,
            "vehicle_type": "motorcycle",
        },
        headers=cap_headers,
    )
    assert v2.status_code == 200, v2.text

    # Admin inspects captain record -> ALL personal, city, and active vehicle details present
    admin_list = await client.get("/api/v1/admin/captains", headers=admin_headers)
    assert admin_list.status_code == 200
    target = next(c for c in admin_list.json() if c["id"] == cap_id)
    assert target["full_name"] == "Arjun Patidar Indore"
    assert target["email"] == "arjun.updated@reisen.in"
    assert target["mobile_number"] == "9900000312"
    assert target["city_id"] == city_id
    assert target["city_name"] == "Indore"
    assert target["vehicles"][0]["registration_number"] == "MP-09-XY-9876"
    assert target["vehicles"][0]["make"] == "Honda"
    assert target["vehicles"][0]["model"] == "Shine 125"
    assert target["vehicles"][0]["color"] == "Matte Axis Grey"
    assert target["vehicles"][0]["year"] == 2025
    assert target["vehicles"][0]["is_active"] is True


@pytest.mark.asyncio
async def test_document_upload_handles_unicode_filename_and_leading_zero_mobile_auth(
    client, test_db: AsyncSession
):
    # Leading '0' in 11-digit Indian number works identically on signup & login
    reg = await client.post(
        "/api/v1/auth/captain/register",
        json={
            "full_name": "Rohan Verma",
            "mobile_number": "09811122233",
            "password": "StrongPassword!1",
        },
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert reg.status_code == 201, reg.text

    login = await client.post(
        "/api/v1/auth/captain/login",
        json={"identifier": "9811122233", "password": "StrongPassword!1"},
        headers={"X-Forwarded-For": "203.0.113.11"},
    )
    assert login.status_code == 200, login.text
    cap_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # JPEG magic bytes with non-ASCII filename + octet-stream MIME uploads cleanly & streams back
    jpeg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    upload_res = await client.post(
        "/api/v1/captains/me/documents",
        data={"document_type": "aadhaar_front"},
        files={"file": ("आधार_front.jpg", jpeg_bytes, "application/octet-stream")},
        headers=cap_headers,
    )
    assert upload_res.status_code == 201, upload_res.text
    doc_payload = upload_res.json()
    assert doc_payload["mime_type"] == "image/jpeg"

    stream_res = await client.get(
        f"/api/v1/captains/me/documents/{doc_payload['id']}/file",
        headers=cap_headers,
    )
    assert stream_res.status_code == 200
    assert stream_res.content == jpeg_bytes



