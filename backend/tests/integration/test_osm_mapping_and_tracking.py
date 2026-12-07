"""Integration & unit tests for OpenStreetMap/Geoapify/OpenRouteService mapping, strict routing fare, and real-time captain tracking."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException, status
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import DEV_OTP, create_access_token
from app.main import app as fastapi_app
from app.models.captain import Captain, CaptainStatus
from app.models.city import City, CitySettings, ServiceZone, ZoneType
from app.models.fare import FareConfiguration
from app.models.ride import LocationUpdate
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.geo_service import validate_and_build_polygon_ewkt
from app.services.maps_service import (
    GeoapifyGeocodingProvider,
    OpenRouteServiceRoutingProvider,
)
from app.services.rbac_seed import seed_roles_and_permissions


async def _seed_osm_city(db: AsyncSession) -> str:
    now = datetime.now(timezone.utc)
    role_map = await seed_roles_and_permissions(db)
    admin = User(
        mobile_number="9500000001",
        email="osm_admin@reisen.in",
        user_type=UserType.admin,
        is_active=True,
        is_verified=True,
    )
    db.add(admin)
    await db.flush()
    db.add(UserProfile(user_id=admin.id, full_name="OSM Ops"))
    db.add(UserRole(user_id=admin.id, role_id=role_map["Super Admin"].id))

    city = City(
        name="Bengaluru",
        state="Karnataka",
        slug="blr-osm",
        timezone="Asia/Kolkata",
        is_active=True,
        is_operationally_authorized=True,
        authorized_by=admin.id,
        authorized_at=now,
    )
    db.add(city)
    await db.flush()
    db.add(CitySettings(city_id=city.id))

    zone = ServiceZone(
        city_id=city.id,
        name="Central BLR",
        slug="central-blr",
        zone_type=ZoneType.standard,
        is_active=True,
        allows_pickup=True,
        allows_dropoff=True,
        boundary=validate_and_build_polygon_ewkt(
            [[77.580, 12.910], [77.670, 12.910], [77.670, 13.000], [77.580, 13.000]]
        ),
    )
    db.add(zone)
    db.add(
        FareConfiguration(
            city_id=city.id,
            name="OSM Test Bike Fare",
            base_fare_paise=1500,
            per_km_fare_paise=1000,
            minimum_fare_paise=2000,
            is_active=True,
            effective_from=now - timedelta(days=1),
        )
    )
    await db.commit()
    return str(city.id)


async def _auth_user(client, role: str, mobile: str) -> tuple[str, dict[str, str]]:
    r1 = await client.post(f"/api/v1/auth/{role}/request-otp", json={"mobile_number": mobile})
    assert r1.status_code == 200
    r2 = await client.post(
        f"/api/v1/auth/{role}/verify-otp",
        json={"mobile_number": mobile, "otp": DEV_OTP},
    )
    assert r2.status_code == 200
    tok = r2.json()["access_token"]
    return tok, {"Authorization": f"Bearer {tok}"}


@pytest.mark.asyncio
async def test_locations_routes_strict_fare_caching_and_rate_limiting(
    client, test_db: AsyncSession, monkeypatch
):
    await _seed_osm_city(test_db)
    _, p_headers = await _auth_user(client, "passenger", "9500001001")

    settings = get_settings()
    monkeypatch.setattr(settings, "GEOAPIFY_API_KEY", "test-geoapify-key")
    monkeypatch.setattr(settings, "OPENROUTESERVICE_API_KEY", "test-ors-key")

    call_counts = {"search": 0, "reverse": 0, "route": 0}

    async def fake_search(self, query, lat=None, lng=None):
        call_counts["search"] += 1
        return [
            {
                "place_id": "geoapify-1",
                "description": "Indiranagar 100 Ft Rd, Bengaluru",
                "main_text": "Indiranagar 100 Ft Rd",
                "secondary_text": "Bengaluru, Karnataka",
                "latitude": 12.9784,
                "longitude": 77.6408,
            }
        ]

    async def fake_reverse(self, lat, lng):
        call_counts["reverse"] += 1
        return {
            "formatted_address": "100 Feet Road, Indiranagar, Bengaluru",
            "latitude": round(lat, 6),
            "longitude": round(lng, 6),
            "place_id": "geoapify-rev-1",
        }

    async def fake_route(self, o_lat, o_lng, d_lat, d_lng):
        call_counts["route"] += 1
        return {
            "distanceMeters": 6200,
            "durationSeconds": 840,
            "distance_km": 6.2,
            "duration_minutes": 14,
            "geometry": {
                "type": "LineString",
                "coordinates": [[o_lng, o_lat], [77.632, 12.956], [d_lng, d_lat]],
            },
            "polyline": None,
            "route_coordinates": [[o_lat, o_lng], [12.956, 77.632], [d_lat, d_lng]],
            "provider": "openrouteservice",
            "profile": "driving-car",
        }

    monkeypatch.setattr(GeoapifyGeocodingProvider, "search_places", fake_search)
    monkeypatch.setattr(GeoapifyGeocodingProvider, "reverse_geocode", fake_reverse)
    monkeypatch.setattr(OpenRouteServiceRoutingProvider, "calculate_route", fake_route)

    # 1. /locations/search hits Geoapify once, second call served from Redis cache
    s1 = await client.get("/api/v1/locations/search?q=Indiranagar", headers=p_headers)
    assert s1.status_code == 200
    assert s1.json()["provider"] == "geoapify"
    assert s1.json()["cached"] is False
    s2 = await client.get("/api/v1/locations/search?q=Indiranagar", headers=p_headers)
    assert s2.status_code == 200
    assert s2.json()["cached"] is True
    assert call_counts["search"] == 1

    # 2. /locations/reverse accepts `lon` and caches cleanly
    rev1 = await client.get("/api/v1/locations/reverse?lat=12.9784&lon=77.6408", headers=p_headers)
    assert rev1.status_code == 200
    assert "Indiranagar" in rev1.json()["formatted_address"]
    rev2 = await client.get("/api/v1/locations/reverse?lat=12.9784&lon=77.6408", headers=p_headers)
    assert rev2.status_code == 200
    assert call_counts["reverse"] == 1

    # 3. /routes/calculate returns ORS geometry + distanceMeters + durationSeconds
    r_ok = await client.post(
        "/api/v1/routes/calculate",
        json={
            "pickup": {"latitude": 12.9784, "longitude": 77.6408},
            "destination": {"latitude": 12.9352, "longitude": 77.6245},
        },
        headers=p_headers,
    )
    assert r_ok.status_code == 200
    rdata = r_ok.json()
    assert rdata["distanceMeters"] == 6200
    assert rdata["durationSeconds"] == 840
    assert rdata["geometry"]["type"] == "LineString"
    assert rdata["provider"] == "openrouteservice"

    # 4. /rides/estimate calculates fare strictly from road distance (6.2 km -> 1500 + 6200 = 7700 paise)
    est = await client.post(
        "/api/v1/rides/estimate",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "destination_latitude": 12.9352,
            "destination_longitude": 77.6245,
        },
        headers=p_headers,
    )
    assert est.status_code == 200
    edata = est.json()
    assert edata["is_serviceable"] is True
    assert edata["route_available"] is True
    assert edata["fare_type"] == "estimated"
    assert edata["distance_source"] == "openrouteservice"
    assert edata["estimated_distance_km"] == 6.2
    assert edata["estimated_fare_paise"] == 7700

    # 5. Pickup == destination (< 50m) rejected cleanly
    est_same = await client.post(
        "/api/v1/rides/estimate",
        json={
            "pickup_latitude": 12.9784,
            "pickup_longitude": 77.6408,
            "destination_latitude": 12.97845,
            "destination_longitude": 77.64085,
        },
        headers=p_headers,
    )
    assert est_same.status_code == 200
    assert est_same.json()["is_serviceable"] is False
    assert est_same.json()["reason_code"] == "LOCATIONS_TOO_CLOSE"

    # 6. Invalid coordinates rejected with 422
    bad_coord = await client.post(
        "/api/v1/routes/calculate",
        json={
            "pickup": {"latitude": 120.0, "longitude": 77.6408},
            "destination": {"latitude": 12.9352, "longitude": 77.6245},
        },
        headers=p_headers,
    )
    assert bad_coord.status_code == 422

    # 7. When routing fails, DO NOT fall back to straight-line fare calculation
    async def failing_route(self, o_lat, o_lng, d_lat, d_lng):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenRouteService unavailable",
        )

    monkeypatch.setattr(OpenRouteServiceRoutingProvider, "calculate_route", failing_route)
    est_fail = await client.post(
        "/api/v1/rides/estimate",
        json={
            "pickup_latitude": 12.9710,
            "pickup_longitude": 77.6300,
            "destination_latitude": 12.9400,
            "destination_longitude": 77.6100,
        },
        headers=p_headers,
    )
    assert est_fail.status_code == 200
    ef_data = est_fail.json()
    assert ef_data["is_serviceable"] is False
    assert ef_data["route_available"] is False
    assert ef_data["reason_code"] == "ROUTE_UNAVAILABLE"
    assert ef_data["estimated_fare_paise"] == 0

    req_fail = await client.post(
        "/api/v1/rides/request",
        json={
            "pickup_latitude": 12.9710,
            "pickup_longitude": 77.6300,
            "destination_latitude": 12.9400,
            "destination_longitude": 77.6100,
        },
        headers=p_headers,
    )
    assert req_fail.status_code == 503

    # 8. Rate-limiting enforcement on /routes/calculate
    monkeypatch.setattr(settings, "ROUTES_RATE_LIMIT_PER_MINUTE", 2)
    _, p2_headers = await _auth_user(client, "passenger", "9500001002")
    monkeypatch.setattr(OpenRouteServiceRoutingProvider, "calculate_route", fake_route)
    for idx in range(2):
        res_ok = await client.post(
            "/api/v1/routes/calculate",
            json={
                "pickup": {"latitude": 12.96 + idx * 0.001, "longitude": 77.63},
                "destination": {"latitude": 12.93, "longitude": 77.62},
            },
            headers=p2_headers,
        )
        assert res_ok.status_code == 200
    res_429 = await client.post(
        "/api/v1/routes/calculate",
        json={
            "pickup": {"latitude": 12.965, "longitude": 77.63},
            "destination": {"latitude": 12.93, "longitude": 77.62},
        },
        headers=p2_headers,
    )
    assert res_429.status_code == 429


@pytest.mark.asyncio
async def test_captain_location_throttling_nearby_discovery_and_ws_subscription_auth(
    tmp_path, fake_redis
):
    from sqlalchemy import event, text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from app.core.database import Base
    from tests.conftest import _register_sqlite_spatial_hooks

    db_url = f"sqlite+aiosqlite:///{tmp_path / 'tracking.db'}"
    engine = create_async_engine(db_url, echo=False)
    event.listen(engine.sync_engine, "connect", _register_sqlite_spatial_hooks)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        cols = (await conn.execute(text('PRAGMA table_info("service_zones")'))).fetchall()
        if not any(c[1] == "boundary" for c in cols):
            await conn.execute(text('ALTER TABLE "service_zones" ADD COLUMN "boundary" BLOB'))

    sess_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with sess_factory() as s:
        city_id = await _seed_osm_city(s)
        admin_user = (
            await s.execute(select(User).where(User.email == "osm_admin@reisen.in"))
        ).scalar_one()
        admin_tok = create_access_token(str(admin_user.id), {"user_type": "admin"})
        admin_headers = {"Authorization": f"Bearer {admin_tok}"}

    async def override_get_db():
        async with sess_factory() as session:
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
            # Auth Owner Passenger, Intruder Passenger, and Captain
            tc.post("/api/v1/auth/passenger/request-otp", json={"mobile_number": "9511100001"})
            p1_tok = tc.post(
                "/api/v1/auth/passenger/verify-otp",
                json={"mobile_number": "9511100001", "otp": DEV_OTP},
            ).json()["access_token"]
            p1_headers = {"Authorization": f"Bearer {p1_tok}"}

            tc.post("/api/v1/auth/passenger/request-otp", json={"mobile_number": "9511100002"})
            intruder_tok = tc.post(
                "/api/v1/auth/passenger/verify-otp",
                json={"mobile_number": "9511100002", "otp": DEV_OTP},
            ).json()["access_token"]

            tc.post("/api/v1/auth/captain/request-otp", json={"mobile_number": "9511100003"})
            cap_tok = tc.post(
                "/api/v1/auth/captain/verify-otp",
                json={"mobile_number": "9511100003", "otp": DEV_OTP},
            ).json()["access_token"]
            cap_headers = {"Authorization": f"Bearer {cap_tok}"}

            cap_id = tc.get("/api/v1/captains/me", headers=cap_headers).json()["id"]
            tc.put("/api/v1/captains/me", json={"full_name": "Ravi Bike", "city_id": city_id}, headers=cap_headers)
            tc.post(f"/api/v1/admin/captains/{cap_id}/approve", headers=admin_headers)
            tc.put(
                "/api/v1/captains/me/availability",
                json={"is_online": True, "latitude": 12.9780, "longitude": 77.6400},
                headers=cap_headers,
            )

            # 1. Alias POST /captains/location writes first LocationUpdate row; tiny <25m step throttles DB write
            l1 = tc.post(
                "/api/v1/captains/location",
                json={"latitude": 12.9784, "longitude": 77.6408, "accuracy_meters": 10},
                headers=cap_headers,
            )
            assert l1.status_code == 200
            assert l1.json()["history_persisted"] is True

            l2 = tc.post(
                "/api/v1/captains/location",
                json={"latitude": 12.97842, "longitude": 77.64082, "accuracy_meters": 10},
                headers=cap_headers,
            )
            assert l2.status_code == 200
            assert l2.json()["history_persisted"] is False

            # Implausible teleportation jump (>160 km/h) rejected
            l_jump = tc.post(
                "/api/v1/captains/location",
                json={"latitude": 13.5000, "longitude": 78.2000},
                headers=cap_headers,
            )
            assert l_jump.status_code == 400

            # 2. Passenger discovers nearby anonymized captain without PII
            near = tc.get("/api/v1/captains/nearby?lat=12.9780&lng=77.6405", headers=p1_headers)
            assert near.status_code == 200
            caps = near.json()["captains"]
            assert len(caps) == 1
            assert "mobile_number" not in caps[0]
            assert "full_name" not in caps[0]

            # 3. Book + accept ride -> test authorized vs unauthorized WS subscription & live captain_location
            req = tc.post(
                "/api/v1/rides/request",
                json={
                    "pickup_latitude": 12.9784,
                    "pickup_longitude": 77.6408,
                    "destination_latitude": 12.9352,
                    "destination_longitude": 77.6245,
                },
                headers=p1_headers,
            )
            assert req.status_code == 201
            req_id = req.json()["id"]

            acc = tc.post(f"/api/v1/captains/me/rides/{req_id}/accept", headers=cap_headers)
            assert acc.status_code == 200
            ride_id = acc.json()["ride_id"]

            with (
                tc.websocket_connect(f"/api/v1/ws?token={p1_tok}") as ws_p1,
                tc.websocket_connect(f"/api/v1/ws?token={intruder_tok}") as ws_intruder,
                tc.websocket_connect(f"/api/v1/ws?token={cap_tok}") as ws_cap,
            ):
                assert ws_p1.receive_json()["type"] == "connected"
                assert ws_intruder.receive_json()["type"] == "connected"
                assert ws_cap.receive_json()["type"] == "connected"

                # Unauthorized passenger cannot subscribe to another user's ride location
                ws_intruder.send_json({"type": "ride:location:subscribe", "ride_id": ride_id})
                err_ev = ws_intruder.receive_json()
                assert err_ev["type"] == "error"
                assert err_ev["code"] == 403

                # Owning passenger subscribes cleanly
                ws_p1.send_json({"type": "ride:location:subscribe", "ride_id": ride_id})
                sub_ev = ws_p1.receive_json()
                assert sub_ev["type"] == "ride:location:subscribed"

                # Captain sends location over standardized WS event
                ws_cap.send_json(
                    {
                        "type": "captain:location:update",
                        "latitude": 12.9792,
                        "longitude": 77.6415,
                        "accuracy_meters": 12,
                        "bearing": 45.0,
                        "ride_id": ride_id,
                    }
                )
                loc_ev = ws_p1.receive_json()
                assert loc_ev["type"] == "captain_location"
                assert loc_ev["event"] == "ride:captain:location"
                assert loc_ev["latitude"] == pytest.approx(12.9792, abs=1e-4)
                assert loc_ev["is_stale"] is False
    finally:
        fastapi_app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.asyncio
async def test_openrouteservice_uses_configured_heigit_base_url(monkeypatch):
    from app.services import maps_service

    settings = get_settings()
    assert settings.OPENROUTESERVICE_BASE_URL == "https://api.heigit.org/openrouteservice/v2"

    captured: dict[str, str] = {}

    async def fake_http(method, url, **kwargs):
        captured["url"] = url
        return {
            "features": [
                {
                    "properties": {"summary": {"distance": 3200, "duration": 480}},
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[77.6408, 12.9784], [77.6245, 12.9352]],
                    },
                }
            ]
        }

    monkeypatch.setattr(maps_service, "_http_request_json", fake_http)
    provider = OpenRouteServiceRoutingProvider(
        "test-ors-key",
        profile="driving-car",
        base_url=settings.OPENROUTESERVICE_BASE_URL,
    )
    res = await provider.calculate_route(12.9784, 77.6408, 12.9352, 77.6245)
    assert captured["url"] == "https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson"
    assert res["distanceMeters"] == 3200
    assert res["provider"] == "openrouteservice"
    assert res["steps"] == []


@pytest.mark.asyncio
async def test_rich_location_search_zone_enrichment_photon_merge_and_ors_steps(
    client, test_db: AsyncSession, monkeypatch
):
    from app.services import maps_service

    city_id = await _seed_osm_city(test_db)
    _, p_headers = await _auth_user(client, "passenger", "9500002222")

    # 1. Verify /locations/search matches local active ServiceZone on just 3 letters ("cen" -> "Central BLR")
    z_res = await client.get(
        f"/api/v1/locations/search?q=cen&city_id={city_id}&city_name=Bengaluru",
        headers=p_headers,
    )
    assert z_res.status_code == 200, z_res.text
    z_preds = z_res.json()["predictions"]
    assert any(
        p.get("result_type") == "service_zone" and p["main_text"] == "Central BLR"
        for p in z_preds
    )

    # 2. Verify GeoapifyGeocodingProvider blends Geoapify + Photon results without duplicate clutter
    async def fake_geoapify(method, url, **kwargs):
        return {
            "results": [
                {
                    "place_id": "geo-1",
                    "address_line1": "Vijay Nagar Square",
                    "address_line2": "Indore, Madhya Pradesh",
                    "lat": 22.7533,
                    "lon": 75.8937,
                    "result_type": "amenity",
                }
            ]
        }

    async def fake_photon(query, lat=None, lng=None, limit=8):
        return [
            {
                "place_id": "photon-dup",
                "description": "Vijay Nagar Square, Indore, Madhya Pradesh",
                "main_text": "Vijay Nagar Square",
                "secondary_text": "Indore, Madhya Pradesh",
                "latitude": 22.7533,
                "longitude": 75.8937,
                "result_type": "bus_stop",
                "confidence": None,
            },
            {
                "place_id": "photon-mall",
                "description": "C21 Mall Vijay Nagar, Indore, Madhya Pradesh",
                "main_text": "C21 Mall Vijay Nagar",
                "secondary_text": "AB Road, Indore, Madhya Pradesh",
                "latitude": 22.7441,
                "longitude": 75.8943,
                "result_type": "mall",
                "confidence": None,
            },
        ]

    monkeypatch.setattr(maps_service, "_http_request_json", fake_geoapify)
    monkeypatch.setattr(maps_service, "_fetch_photon_india", fake_photon)
    geo = GeoapifyGeocodingProvider("test-key")
    merged = await geo.search_places("vij", lat=22.72, lng=75.86)
    assert len(merged) == 2
    assert merged[0]["main_text"] == "Vijay Nagar Square"
    assert merged[1]["main_text"] == "C21 Mall Vijay Nagar"

    # 3. Verify ORS provider extracts turn-by-turn steps from segments cleanly
    async def fake_ors(method, url, **kwargs):
        return {
            "features": [
                {
                    "properties": {
                        "summary": {"distance": 2450, "duration": 360},
                        "segments": [
                            {
                                "steps": [
                                    {
                                        "instruction": "Turn left onto AB Road",
                                        "name": "AB Road",
                                        "distance": 850,
                                        "duration": 120,
                                        "type": 0,
                                    },
                                    {
                                        "instruction": "Arrive at Vijay Nagar Square",
                                        "name": "-",
                                        "distance": 0,
                                        "duration": 0,
                                        "type": 10,
                                    },
                                ]
                            }
                        ],
                    },
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[75.86, 22.72], [75.8937, 22.7533]],
                    },
                }
            ]
        }

    monkeypatch.setattr(maps_service, "_http_request_json", fake_ors)
    ors = OpenRouteServiceRoutingProvider("test-ors-key")
    route = await ors.calculate_route(22.72, 75.86, 22.7533, 75.8937)
    assert len(route["steps"]) == 2
    assert route["steps"][0]["instruction"] == "Turn left onto AB Road"
    assert route["steps"][0]["distance_meters"] == 850


@pytest.mark.asyncio
async def test_area_scoped_search_filters_distant_cities_and_computes_distance(
    client, test_db: AsyncSession, monkeypatch
):
    from app.services import maps_service
    from app.services.maps_service import GeoapifyGeocodingProvider

    city_id = await _seed_osm_city(test_db)
    _, p_headers = await _auth_user(client, "passenger", "9500003333")

    monkeypatch.setenv("GEOAPIFY_API_KEY", "test-geoapify-key")
    maps_service.get_settings.cache_clear()
    try:
        async def fake_search_places(self, query, lat=None, lng=None):
            return maps_service.rank_and_filter_predictions(
                [
                    {
                        "place_id": "far-del",
                        "description": "Indiranagar Phase 2, Delhi, Delhi",
                        "main_text": "Indiranagar Phase 2",
                        "secondary_text": "Delhi, Delhi",
                        "latitude": 28.6139,
                        "longitude": 77.2090,
                        "result_type": "suburb",
                    },
                    {
                        "place_id": "near-blr",
                        "description": "Indiranagar 100 Ft Road, Bengaluru, Karnataka",
                        "main_text": "Indiranagar 100 Ft Road",
                        "secondary_text": "Bengaluru, Karnataka",
                        "latitude": 12.9784,
                        "longitude": 77.6408,
                        "result_type": "street",
                    },
                ],
                query,
                lat=lat,
                lng=lng,
                radius_km=50.0,
            )

        monkeypatch.setattr(GeoapifyGeocodingProvider, "search_places", fake_search_places)
        res = await client.get(
            f"/api/v1/locations/search?q=Indira&city_id={city_id}&radius_km=40",
            headers=p_headers,
        )
        assert res.status_code == 200, res.text
        preds = res.json()["predictions"]
        assert len(preds) == 1
        assert preds[0]["place_id"] == "near-blr"
        assert preds[0]["distance_km"] is not None
        assert preds[0]["distance_km"] < 20.0
    finally:
        maps_service.get_settings.cache_clear()
