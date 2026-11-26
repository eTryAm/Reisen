# Milestone 2 Learning Guide — Geographic Management & PostGIS

This guide walks through everything built in **Milestone 2 (Geographic Management)** so you can understand how Reisen controls where rides are allowed to operate across Indian cities.

---

## 1. What Is Being Implemented?

Milestone 2 builds Reisen's complete **Geographic, Compliance, and City-Scoped Control System**:

- **City Lifecycle & Compliance Gate**: Creating cities safely (`is_active=false`, `is_operationally_authorized=false`), provisioning 7 mandatory regulatory compliance checks and default city settings, and blocking authorization/activation until every required compliance document is verified and unexpired.
- **PostGIS Service Zones (Geofencing)**: Drawing, storing, editing, and soft-deleting polygon boundaries (`GEOMETRY(POLYGON, 4326)`) for each city (`standard`, `airport`, and `restricted` zones), with per-zone pickup/dropoff permissions and operating hours.
- **Spatial Trip & Coverage Validation**: Checking whether a coordinate falls inside an active service zone (`ST_Contains`), validating an entire pickup→dropoff trip against city authorization, operating hours (in the city's IANA timezone), inter-zone settings, and ride distance limits, and counting online captains per zone.
- **City-Scoped RBAC & Audit Trail**: Restricting `City Admin` users to their assigned city (`403 Forbidden` on cross-city requests) while allowing `Super Admin` global access, with every sensitive change written to `AdminActivityLogs`.
- **Versioned Pricing Policies**: Updating city/zone fare rules and commission rates without overwriting historical versions.
- **Server-Side Maps Adapter & Dual-Engine Interactive Map UI**: An abstract `MapsProvider` (Google Maps + dev fallback) on the backend and a browser-safe `ServiceZoneMap` (Google Maps or Leaflet/OpenStreetMap) on the Admin `/admin/cities` and `/admin/zones` pages.

---

## 2. Why Is It Necessary?

Ride-hailing in India is regulated at the **state and city transport-authority level** (aggregator licences, yellow-board/white-board motorcycle permits, insurance, helmet/safety rules). Launching a city accidentally before compliance documents are verified creates severe legal and operational risk.

At the same time:
- **Geofencing prevents out-of-bounds rides**: Passengers shouldn't be able to book a bike 80 km outside city limits, or request a pickup inside a no-pickup airport/restricted zone.
- **City isolation prevents human error**: A Bengaluru city operations manager should never accidentally edit Hyderabad's fares or deactivate Hyderabad's zones.
- **Pricing versioning protects accounting**: Changing ₹7/km to ₹8/km today must never retroactively alter yesterday's completed ride receipts or ledger settlements.

---

## 3. Which Technologies Are Involved?

| Layer | Technology | Role in Milestone 2 |
|---|---|---|
| **Spatial Database** | PostgreSQL 16 + PostGIS 3.4 | Stores `POLYGON` geometries with SRID 4326 and runs `ST_Contains` / `ST_MakePoint` queries |
| **ORM Spatial Bridge** | GeoAlchemy2 + Shapely | Maps PostGIS columns in SQLAlchemy and validates polygon geometry in Python before DB writes |
| **Database Migrations** | Alembic (`0001_initial_schema.py`) | Creates PostGIS extension, tables, enums, constraints, and GIST spatial indexes |
| **Backend API & RBAC** | FastAPI + SQLAlchemy Async + ZoneInfo | Enforces city-scoped permissions, timezone-aware operating hours, and REST contracts |
| **Maps Adapter** | `httpx` + Google Maps Platform | Server-side Places Autocomplete, Geocoding, Reverse Geocoding, and Directions |
| **Frontend Interactive Map** | Next.js + Leaflet (`leaflet`) + Google Maps JS | Dual-engine interactive polygon drawing, editing, and coverage testing (`ssr: false`) |
| **State & Data Fetching** | React Query (`@tanstack/react-query`) | Fetches cities, zones, compliance, settings, and invalidates caches on mutation |
| **Automated Testing** | pytest + SQLite Shapely UDFs | Runs full PostGIS-compatible spatial queries in fast in-memory tests |

---

## 4. How Do the Frontend and Backend Communicate?

All communication uses typed REST JSON over HTTP with Bearer JWT authentication:

1. **City & Compliance Control (`/admin/cities`)**:
   - On page load, React Query calls `GET /api/v1/admin/cities` (returns only cities the signed-in admin is permitted to manage, along with `compliance_summary` and `settings`).
   - Creating a city (`POST /api/v1/admin/cities`) immediately creates the city (inactive & unauthorized), default `CitySettings`, and 7 unverified `ComplianceRecord` items.
   - Verifying a compliance document (`PUT /api/v1/cities/{id}/compliance/{record_id}`) updates `compliance_summary`.
   - Clicking **Authorize Operations** calls `POST /api/v1/cities/{id}/authorize` — the backend checks all required compliance records and returns `400 Bad Request` if any are incomplete or expired, or `200 OK` if ready.
2. **Service Zone Workbench (`/admin/zones`)**:
   - The admin draws vertices on `ServiceZoneMap` (or edits an existing polygon).
   - Clicking Save sends `POST /api/v1/zones` or `PUT /api/v1/zones/{zone_id}` with `coordinates: [[lng, lat], ...]`.
   - The **PostGIS Geographic Validation Tester** calls `GET /api/v1/zones/check-coverage?lat=...&lng=...` and `POST /api/v1/zones/validate-trip` to preview exact spatial pass/fail reasons live.
3. **Error Handling**:
   - FastAPI returns structured errors (`{"detail": "..."}`) on `400`, `403`, `404`, or `409`. Frontend hooks extract `detail` and display real error banners with a Retry option instead of silent fake fallbacks.

---

## 5. How Is the Database Involved?

### Tables & Relationships
- **`cities`**: Stores `is_active` (defaults to `False`), `is_operationally_authorized` (defaults to `False`), `authorized_by`, `authorized_at`, `timezone`, and operating hours.
- **`city_settings`**: 1:1 with `cities`; holds `supported_languages`, `min_ride_distance_km`, `max_ride_distance_km`, `captain_search_radius_km`, `allow_inter_zone_rides`.
- **`compliance_records`**: 7 required checks per city (`aggregator_license`, `motorcycle_permit`, `vehicle_eligibility`, `insurance_requirement`, `captain_eligibility`, `safety_requirement`, `operational_restriction`) with `is_required`, `is_compliant`, `valid_until`, `verified_by`, and `verified_at`.
- **`service_zones`**: Stores `boundary` as PostGIS `GEOMETRY(POLYGON, 4326)`, indexed with GIST, uniquely slugged per city (`uq_zone_city_slug`), soft-deleted via `deleted_at`.
- **`user_roles`**: Links an admin user to a `Role` with an optional `city_id` (`NULL` = global `Super Admin`, `<uuid>` = scoped `City Admin`).
- **`admin_activity_logs`**: Records every city, compliance, zone, admin-assignment, and pricing change.

### How PostGIS Polygons & Spatial Queries Work
1. A polygon is stored in WGS84 (`SRID=4326`, standard GPS lat/lng) as Extended Well-Known Text:
   `SRID=4326;POLYGON((77.63 12.965, 77.652 12.965, 77.652 12.985, 77.63 12.985, 77.63 12.965))`
2. Notice the **first and last coordinates match** (a closed ring) and **longitude comes before latitude** (`X Y` = `lng lat`).
3. When checking whether a passenger pickup is covered, PostgreSQL runs:
   `ST_Contains(service_zones.boundary, ST_GeomFromEWKT('SRID=4326;POINT(77.64 12.975)'))`
   Using the GIST spatial index, PostGIS answers this in milliseconds even across thousands of complex city polygons.

---

## 6. Important Code Files

### Backend (`backend/`)
- `app/models/city.py` — `City`, `ServiceZone`, `CitySettings`, `ComplianceRecord`, `ComplianceRecordType`
- `app/models/audit.py` — `AuditLog`, `AdminActivityLog`, `AdminActionType`
- `app/core/rbac.py` — `get_user_role_scopes`, `verify_city_access`, `require_city_permission`, `get_accessible_city_ids`
- `app/services/geo_service.py` — Shapely polygon validation, EWKT/GeoJSON conversion, operating hours, `check_point_coverage`, `validate_trip_geography`, `get_zone_captain_availability`
- `app/services/maps_service.py` — `MapsProvider`, `GoogleMapsProvider`, `DevFallbackMapsProvider`
- `app/services/audit_service.py` — `record_admin_action`, `record_audit_log`
- `app/services/rbac_seed.py` — Idempotent seed for all 5 roles & 20 permissions
- `app/api/v1/endpoints/cities.py`, `zones.py`, `maps.py`, `admin.py` — REST endpoints
- `alembic/versions/0001_initial_schema.py` — Full PostGIS-enabled initial schema migration
- `scripts/seed_dev.py` — Development seed data (Bengaluru, Hyderabad, Jaipur + admins)

### Frontend (`frontend/src/`)
- `types/index.ts` — M2 TypeScript interfaces (`City`, `CitySettings`, `ComplianceRecord`, `ServiceZone`, `TripGeographyValidation`, etc.)
- `hooks/useAdmin.ts` / `hooks/useGeography.ts` — React Query hooks & mutations
- `components/maps/ServiceZoneMap.tsx` — Dual-engine (Google Maps + Leaflet/OSM) polygon map
- `components/maps/CityCenterHelper.ts` — Default coordinates for Indian cities
- `app/(admin)/layout.tsx` — Admin shell & dynamic City Scope selector
- `app/(admin)/admin/cities/page.tsx` — City & Compliance Control Center (5-tab workspace)
- `app/(admin)/admin/zones/page.tsx` — Map-first Service Zone Workbench & PostGIS validation tester

---

## 7. How Can the Functionality Be Tested?

### A. Automated Backend Tests (`pytest`)
```bash
cd backend
python -m pytest tests/unit/test_geo.py tests/integration/test_geographic_management.py -v
```
To verify Alembic migration SQL generation offline:
```bash
alembic upgrade head --sql
```

### B. Seed Local Development Data
```bash
cd backend
python -m scripts.seed_dev
```
This seeds roles/permissions, `admin@reisen.in` (Super Admin), `blr.admin@reisen.in` (Bengaluru City Admin), **Bengaluru** & **Hyderabad** (compliant + authorized + active with sample zones), and **Jaipur** (incomplete compliance, unauthorized, inactive).

### C. Manual API Walkthrough (`curl`)
1. **Check public cities** (Jaipur will NOT appear):
   ```bash
   curl http://localhost:8000/api/v1/cities
   ```
2. **Test PostGIS coverage inside Indiranagar (Bengaluru)**:
   ```bash
   curl "http://localhost:8000/api/v1/zones/check-coverage?lat=12.975&lng=77.640"
   ```
3. **Validate a trip across zones**:
   ```bash
   curl -X POST http://localhost:8000/api/v1/zones/validate-trip \
     -H "Content-Type: application/json" \
     -d '{"pickup_latitude":12.975,"pickup_longitude":77.640,"dropoff_latitude":12.9352,"dropoff_longitude":77.6245}'
   ```

### D. Admin UI Walkthrough
1. Start backend (`uvicorn app.main:app --reload`) and frontend (`pnpm dev`).
2. Log in at `/auth/admin` and open `/admin/cities`.
3. Create a new city (e.g., Pune) → observe it is **Inactive** and **Unauthorized** (`0/7` compliance) and **Authorize Operations** is blocked.
4. Complete all 7 compliance checks in the **Compliance Checklist** tab → click **Authorize Operations** → **Activate**.
5. Open `/admin/zones` → click **Draw New Zone** → click polygon points on the map → save → test a pickup/dropoff pin with the **PostGIS Geographic Validation Tester**.

---

## 8. Common Errors & How to Resolve Them

| Error / Symptom | Root Cause | Resolution |
|---|---|---|
| `ValueError: Self-intersection` when saving a zone | Polygon edges cross each other (a "bowtie" shape) | Click vertices in clockwise or counter-clockwise order without crossing lines; use Undo Point in `ServiceZoneMap`. |
| Polygon rejected for `< 3 points` or `area == 0` | Fewer than 3 distinct vertices, or all points lie on a straight line | Place at least 3 non-collinear vertices forming an enclosed area. |
| Zone appears in the Arabian Sea / wrong hemisphere! | **Coordinate order swapped (`[lat, lng]` instead of `[lng, lat]`)** | GeoJSON & `geo_service.py` expect **`[longitude, latitude]`** (e.g. `[77.64, 12.97]` for Bengaluru, where `lng` is ~`68–97` and `lat` is ~`8–37` in India). Leaflet internally uses `[lat, lng]`, so convert at the boundary! |
| Unclosed ring warning in raw SQL | Manual WKT omitted repeating the first coordinate at the end | Always pass coordinates through `validate_and_build_polygon_ewkt()` which auto-closes the ring. |
| `400 Bad Request` on `POST /cities/{id}/authorize` | One or more `is_required=True` compliance records are `is_compliant=False` or have `valid_until <= now` | Open the **Compliance Checklist** tab, mark every required category compliant with a future `valid_until` date, then retry authorization. |
| `400 Bad Request` when toggling `is_active=True` | City is not operationally authorized yet | Authorize the city via `POST /cities/{id}/authorize` before activating it. |
| `403 Forbidden` when viewing/editing a city | Signed-in user is a `City Admin` assigned to a different `city_id` | Assign the user a role for that city via `POST /cities/{id}/admins`, or sign in as `Super Admin` (`city_id = NULL`). |
| `ReferenceError: window is not defined` in Next.js | Importing `leaflet` directly in a Server Component or SSR module | Always load `ServiceZoneMap` via `dynamic(() => import(...), { ssr: false })` and ensure `"use client"` is at the top of map components. |
| Missing `/marker-icon.png` 404 on Leaflet vertices | Default Leaflet marker icons look for static PNG assets | Use `L.divIcon` or `L.circleMarker` for polygon vertex handles instead of default `L.Icon.Default`. |
