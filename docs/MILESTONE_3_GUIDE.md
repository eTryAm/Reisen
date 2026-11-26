# Milestone 3 Learning Guide — Passenger Application

This guide explains everything built in **Milestone 3 (Passenger Application)**: the booking flow, interactive route map, server-side fare & promo engine, saved places, ride history & receipts, and passenger safety/SOS system.

---

## 1. What Is Being Implemented?

Milestone 3 turns the passenger shell into a full, end-to-end ride-booking experience:

- **Interactive Booking Map & Search (`/ride`)**:
  - Autocomplete pickup & destination inputs powered by `/api/v1/maps/autocomplete`.
  - **Browser Geolocation ("Locate Me")** and **draggable pickup / click-to-drop destination pins** on `PassengerRideMap` (dual-engine Google Maps or Leaflet/OpenStreetMap), with subtle `ServiceZone` polygons overlaid so passengers can see where Reisen operates.
  - **Saved Places Bar** (`Home`, `Work`, and custom favourites) and **Recent Searches** for one-tap destination selection.
- **Server-Side Fare, Zone & Promo Engine (`POST /api/v1/rides/estimate`)**:
  - Validates pickup and destination against PostGIS `ServiceZone` polygons, city authorization/activation gates, operating hours, inter-zone rules, and distance limits.
  - Computes route coordinates and distance via `MapsProvider.directions()`, resolves the highest-priority active `FareConfiguration` (`zone` → `city` → `platform_default` → `system_default`), applies promo codes, and enforces `minimum_fare_paise`.
- **Booking, Active Status & Cancellation (`POST /rides/request`, `GET /rides/requests/active`, `POST /rides/{id}/cancel`)**:
  - Re-validates geography and recomputes fares strictly on the server (ignoring any client-supplied numbers), snapshots `fare_breakdown_snapshot` on `RideRequest`, prevents duplicate active bookings (`409 Conflict`), and lets passengers cancel an unaccepted `RideRequest` or an active `Ride`.
- **Ride History, Receipts & Support (`/ride/history`)**:
  - Real paginated history (`All`, `Active`, `Completed`, `Cancelled`), an itemised **Receipt Modal** (`GET /rides/{id}/receipt`), and a quick **Need Help / Raise Complaint** form (`POST /api/v1/support/tickets`).
- **Profile, Saved Places, Safety Contacts & SOS (`/profile`)**:
  - Personal profile editing (`GET/PUT /passengers/me`), account soft-deletion (`DELETE /passengers/me/account`), Saved Places CRUD, Emergency Contacts CRUD, and an honest **SOS Incident Logger** (`POST /passengers/me/sos`).

---

## 2. Why Is It Necessary?

1. **Never Trust Frontend Fares**:
   A browser client can be inspected and modified with DevTools. If the backend accepted `estimated_fare_paise` from the browser request body, an attacker could book a 15 km ride for ₹1. By recomputing `build_ride_estimate()` inside `POST /rides/request` and storing an immutable `fare_breakdown_snapshot`, pricing integrity is guaranteed on the server.
2. **Service Area Validation Before Dispatch**:
   Validating PostGIS coverage *during* `/rides/estimate` gives passengers immediate, clear feedback if their pin is outside an active city/zone or in a no-pickup zone, instead of letting them wait for a captain who can never be matched.
3. **Honest SOS Disclosure**:
   In a real emergency, misleading a user into believing an automated SMS/police dispatch succeeded when no external SMS/dispatch gateway is configured can endanger lives. Returning `alert_delivered: false`, `status: "recorded_no_external_dispatch"`, and prominent Indian emergency helpline numbers (`112`, `100`) ensures full transparency.

---

## 3. Which Technologies Are Involved?

| Layer | Technology | Role in Milestone 3 |
|---|---|---|
| **Browser Geolocation API** | `navigator.geolocation.getCurrentPosition()` | Detects passenger's current GPS coordinates for pickup |
| **Maps & Polyline Rendering** | Google Maps Places/Directions + `Leaflet` / OpenStreetMap | Address autocomplete, route polyline decoding (`route_coordinates`), draggable pickup marker |
| **Spatial Database** | PostgreSQL 16 + PostGIS `ST_Contains` | Checks if pickup & dropoff points fall inside active authorized service zones |
| **Backend ORM & Migrations** | SQLAlchemy Async + Alembic (`0002_milestone3_passenger_features.py`) | Stores saved places, recent searches, SOS alerts, and `fare_breakdown_snapshot` JSON |
| **Data Fetching & Caching** | React Query (`@tanstack/react-query`) | Automatic estimate recalculation, 5s polling for active rides, optimistic/invalidated CRUD mutations |
| **Backend Testing** | `pytest` + fake async Redis + SQLite Shapely UDFs | Tests OTP auth, spatial estimates, promo caps, duplicate `409` guard, receipts, and SOS |

---

## 4. How Do the Frontend and Backend Communicate During the Booking Flow?

```
1. Passenger opens /ride
   ├─ GET /api/v1/cities & GET /api/v1/zones?is_active=true  → renders zone overlays
   ├─ GET /api/v1/passengers/me/saved-locations              → populates Home/Work bar
   ├─ GET /api/v1/passengers/me/recent-searches              → populates Recent Searches
   └─ GET /api/v1/rides/requests/active                      → resumes active ride card if any

2. Passenger types destination or drags pickup pin
   ├─ GET /api/v1/maps/autocomplete?query=...                → live address suggestions
   ├─ GET /api/v1/maps/reverse-geocode?lat=...&lng=...       → updates address after pin drag
   └─ POST /api/v1/rides/estimate { pickup, dest, promo }    → returns serviceability, route_coordinates & fare breakdown

3. Passenger taps "Confirm Bike Ride"
   ├─ POST /api/v1/rides/request                             → backend re-runs estimate, snapshots fare, returns 201
   └─ useActiveRideRequest polls GET /api/v1/rides/requests/active every 5s

4. Passenger taps "Cancel Ride Request"
   └─ POST /api/v1/rides/{id}/cancel { reason }              → sets status=CANCELLED_BY_PASSENGER
```

---

## 5. How Is the Database Involved?

Migration `0002_milestone3_passenger_features.py` extends the schema with three passenger tables and one `ride_requests` column:

- **`passenger_saved_locations`**: Stores `home`, `work`, and `other` coordinates (`latitude`, `longitude`, `address`, `place_id`). When saving `home` or `work`, the backend upserts so a passenger never accumulates duplicate Home/Work pins.
- **`passenger_recent_searches`**: Stores destination lookups and deduplicates by `formatted_address` per passenger, bumping `searched_at` to keep the newest 10 clean.
- **`passenger_sos_alerts`**: Immutable safety log storing `passenger_id`, optional `ride_request_id`, GPS coordinates, notes, `status`, and `notified_contacts_count`.
- **`ride_requests.fare_breakdown_snapshot`**: JSON snapshot containing `pricing_scope`, `fare_configuration_name`, `base_fare_paise`, `distance_fare_paise`, `minimum_fare_adjustment_paise`, `promo_discount_paise`, and `estimated_fare_paise`. Even if an admin changes city fares seconds later, `/rides/{id}/receipt` reads the exact prices promised at booking.
- **`ride_status_history`**: Records every transition (`SEARCHING_CAPTAIN` → `CANCELLED_BY_PASSENGER`) with `changed_by_user_id`.

---

## 6. Important Code Files

### Backend (`backend/`)
- `app/models/passenger.py` — `Passenger`, `EmergencyContact`, `PassengerSavedLocation`, `SavedLocationType`, `PassengerRecentSearch`, `PassengerSOSAlert`
- `app/models/ride.py` — `RideRequest` (with `fare_breakdown_snapshot`), `Ride`, `RideStatusHistory`
- `alembic/versions/0002_milestone3_passenger_features.py` — Milestone 3 schema migration
- `app/services/maps_service.py` — 10 Indian city landmarks + 5-point `route_coordinates` curve in `DevFallbackMapsProvider` & polyline decoder in `GoogleMapsProvider`
- `app/services/fare_service.py` — `resolve_active_fare_config()`, `evaluate_promotion_discount()`, `build_ride_estimate()`
- `app/api/v1/endpoints/passengers.py` & `app/schemas/passenger.py` — Profile, account delete, saved places, recent searches, contacts, SOS
- `app/api/v1/endpoints/rides.py` & `app/schemas/ride.py` — Estimate, request, active request, history, detail, receipt, cancel
- `tests/unit/test_fare_engine.py` & `tests/integration/test_passenger_application.py` — Unit & integration tests

### Frontend (`frontend/src/`)
- `types/index.ts` — `PassengerProfile`, `SavedLocation`, `RecentSearch`, `RideEstimate`, `ActiveRideRequest`, `PassengerRideItem`, `RideReceipt`, `SOSAlertResponse`
- `hooks/usePassenger.ts` & `hooks/useRides.ts` — React Query hooks & API error extraction
- `components/maps/PassengerRideMap.tsx` & `PassengerRideMapInner.tsx` — SSR-safe dual-engine map with draggable pickup pin, click-to-drop destination, zone overlays, and route polyline
- `components/shared/FareDisplay.tsx` — Itemised paise-to-INR fare breakdown component
- `app/(passenger)/ride/page.tsx` — Booking interface, promo application, active booking & SOS modal
- `app/(passenger)/ride/history/page.tsx` — Paginated history, filter tabs, Receipt Modal, Raise Complaint modal
- `app/(passenger)/profile/page.tsx` — Profile, Saved Places Manager, Safety Contacts, SOS Card, Delete Account

---

## 7. How Can the Functionality Be Tested?

### Automated Tests
```bash
cd backend
python -m pytest tests/unit/test_fare_engine.py tests/integration/test_passenger_application.py -v
alembic upgrade head --sql
```
```bash
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

### Manual End-to-End Walkthrough
1. **OTP Login**: Open `/auth/passenger`, enter `9876543210`, click **Get OTP**, enter the dev OTP (`dev_otp` returned in dev mode), and verify redirect to `/ride`.
2. **Autocomplete & Route**: Type `"Indiranagar"` for pickup and `"Koramangala"` for destination — verify `PassengerRideMap` draws the orange route polyline and `FareDisplay` shows distance, ETA, and INR breakdown.
3. **Out-of-Area Estimate**: Click outside the green/orange zone polygons on the map — verify the estimate card shows `is_serviceable: false` with a clear warning and disables **Confirm Bike Ride**.
4. **Booking & Duplicate Guard**: Select valid Bengaluru points and click **Confirm Bike Ride** → `ActiveRideRequest` card appears with status `SEARCHING_CAPTAIN`. Attempting a second booking via API returns `409 Conflict`.
5. **Cancel & History Receipt**: Click **Cancel Ride Request**, navigate to `/ride/history`, switch to **Cancelled**, and click **View Receipt** to inspect the snapshotted breakdown.
6. **Profile, Saved Places & SOS**: Open `/profile`, save **Home** and **Work**, add an emergency contact, trigger **SOS**, and verify the modal displays `alert_delivered: false` with `112` / `100` emergency numbers.

---

## 8. Common Errors & How to Resolve Them

| Error / Symptom | Root Cause | Resolution |
|---|---|---|
| **Browser Geolocation permission denied** | User clicked "Block" on location prompt or accessed site over non-HTTPS origin (other than `localhost`) | Allow location permissions in browser site settings, serve over `https://` in production, or pick/drag the pickup pin manually on the map. |
| **Estimate returns `is_serviceable: false` (`PICKUP_OUTSIDE_SERVICE_ZONE`)** | Pickup or destination coordinate lies outside any active `ServiceZone` polygon or inside an unauthorized city | Move pins inside an active zone (e.g. Indiranagar / Koramangala in Bengaluru), or check city authorization & zone active status in `/admin/zones`. |
| **`409 Conflict` (`You already have an active ride request`)** | Passenger already has a non-terminal request (`REQUESTED`, `SEARCHING_CAPTAIN`, `CAPTAIN_ASSIGNED`, `CAPTAIN_ARRIVED`, `IN_PROGRESS`) | Cancel the existing active request on `/ride` (or wait for expiry) before requesting a new ride. |
| **`400 Bad Request` on promo code (`Minimum fare ... required`)** | `Promotion.minimum_fare_paise` exceeds the ride's pre-discount subtotal, or the promo is expired / inactive / wrong city | Remove the promo code or choose a longer trip meeting the promo's minimum fare threshold. |
| **Client-supplied fare ignored on `POST /rides/request`** | Expected security behaviour: backend always recomputes fare via `build_ride_estimate()` | Do not send fare fields from the frontend; rely on `POST /rides/estimate` for display and let `POST /rides/request` compute the authoritative total. |
| **Leaflet `window is not defined` during Next.js build** | Importing `PassengerRideMapInner.tsx` directly without `ssr: false` | Always import `PassengerRideMap.tsx`, which wraps the inner map with `dynamic(..., { ssr: false })`. |
