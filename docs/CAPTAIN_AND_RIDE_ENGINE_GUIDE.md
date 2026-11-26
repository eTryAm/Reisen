# Captain Application & Ride Engine Learning Guide (Milestones 4 & 5)

This guide explains the end-to-end **Passenger ↔ Captain ↔ Admin** ride dispatch, execution, financial completion, and WebSocket real-time synchronization architecture implemented in Reisen.

---

## 1. What Is Being Implemented?

Across Milestones 4, 5, and the single-worker WebSocket real-time layer, Reisen connects all three portals with zero mock placeholders:

- **Captain Onboarding & Verification Gate (`/captain`, `/captain/profile`, `/captain/documents`, `/admin/captains`)**:
  - Captains select an active, operationally authorized operating city (`PUT /captains/me`), register their motorcycle (`POST /captains/me/vehicle`), and upload KYC/vehicle documents (`POST /captains/me/documents`).
  - Admins inspect enriched captain records (`GET /admin/captains`), approve or reject individual KYC documents (`POST /admin/captains/{id}/documents/{doc_id}/review`), and approve/reject/suspend captains — notifying the captain's session over WebSocket (`captain_status_updated`).
  - Unapproved captains (`status != "approved"`) or captains without an active authorized city are blocked from going online (`403`/`400`), with `online_block_reason` surfaced clearly on `/captain`.
- **Ride Dispatch & Atomic Acceptance (`/captains/me/offers`, `/captains/me/rides/{request_id}/accept`)**:
  - When a passenger requests a ride (`POST /rides/request`), the backend broadcasts `new_ride_offer` via WebSocket to all online, approved captains in `city_id`.
  - Captains view open non-expired offers in their city (with countdown `seconds_remaining` and estimated captain earnings), decline offers (`RideAssignment(rejected)`), or accept one atomically using a Redis `SETNX` lock (`ride_accept_lock:{request_id}`).
- **4-Stage Trip Execution & Start-Ride PIN**:
  - `CAPTAIN_ASSIGNED` → `CAPTAIN_ARRIVING` (`POST /arriving`) → `CAPTAIN_ARRIVED` (`POST /arrived`) → `IN_PROGRESS` (`POST /start` or `/verify-otp` with the passenger's 4-digit PIN) → `COMPLETED` (`POST /complete`), plus pre-start cancellations and post-ride 1–5 star ratings (`POST /rides/{id}/rate`).
- **Financial Accounting on Ride Completion**:
  - Computes waiting charges (`captain_arrived_at` → `ride_started_at`), resolves the active `CommissionConfiguration` (default `15.0%`), and writes `FareBreakdown`, `CashCollection`, and 3 `FinancialLedger` rows in a single transaction while updating `Captain` and `Passenger` totals.
- **WebSocket + Polling Dual-Layer Sync (`WS /api/v1/ws?token=...`)**:
  - Streams live `captain_location`, `new_ride_offer`, `offer_taken`, `ride_status_update`, and `captain_status_updated` events while React Query polling acts as a resilient fallback.

---

## 2. Why Is It Necessary?

1. **Atomic Redis Locking Prevents Double-Booking**:
   If two online captains tap **Accept** on the same Bengaluru ride within the same millisecond, only one can win. `redis.set(f"ride_accept_lock:{request_id}", str(captain.id), nx=True, ex=15)` ensures only the first worker enters the DB assignment transaction while the second receives `409 Conflict` (`offer_taken` notifies other captains).
2. **Server-Side Start-Ride PIN Verification Prevents Fraud**:
   The 4-digit PIN generated at acceptance is hashed with `hash_otp` in `Ride.start_otp` and `RideOTP.otp_hash`. The plaintext PIN is cached temporarily in Redis (`ride_otp:{request_id}`) and returned **only** to the owning passenger (`include_passenger_otp=True`), never to `CaptainActiveRideResponse`. Failed attempts are rate-limited (`MAX_RIDE_OTP_ATTEMPTS = 5` → `429`).
3. **Server-Side Fare & Commission Calculation Protects Accounting**:
   Waiting charges, minimum fare floors, promo discounts (`REISEN20`), platform commission, and captain net earnings are all computed on the server at `/complete` from the snapshotted policy (`fare_breakdown_snapshot` / `FareConfiguration`) and active `CommissionConfiguration`.

---

## 3. Which Technologies Are Involved?

| Layer | Technology | Role |
|---|---|---|
| **Real-Time Channel** | FastAPI WebSockets (`ws.py`, `ConnectionManager`) | Authenticated bidirectional channel (`?token=<jwt>`, `4001` reject, `ping`/`pong`) |
| **Concurrency & OTP Cache** | Redis (`SETNX` locks, `ride_otp:*`, `ride_otp_attempts:*`) | Atomic single-captain claim lock, temporary passenger PIN storage, brute-force lockouts |
| **Database & Accounting** | PostgreSQL + SQLAlchemy Async (`ride_engine_service.py`) | `Ride`, `RideAssignment`, `RideOTP`, `RideStatusHistory`, `LocationUpdate`, `FareBreakdown`, `CashCollection`, `FinancialLedger`, `Rating`, `Review` |
| **Frontend Real-Time Hook** | `useReisenSocket.ts` + React Query (`useCaptain.ts`, `useRides.ts`) | Auto-reconnect with backoff, 25s heartbeat `ping`, instant React Query cache invalidation |
| **Live Map Tracking** | `PassengerRideMapInner.tsx` (Leaflet / Google Maps) | Renders live `captainLocation` marker updates alongside pickup/destination & route polyline |

---

## 4. How Do the Frontend and Backend Communicate?

```
Passenger (/ride)                  Backend (FastAPI + Redis + DB)            Captain (/captain)
─────────────────                  ──────────────────────────────            ──────────────────
POST /rides/request  ──────────►   Creates RideRequest (searching)
                                   WS push: new_ride_offer  ───────────────► Refetches GET /captains/me/offers
                                                                             (also polls as fallback)
                                   Redis SETNX ride_accept_lock:{id} ◄────── POST /captains/me/rides/{id}/accept
                                   Creates Ride + RideOTP + caches PIN
WS ride_status_update ◄─────────   Broadcasts CAPTAIN_ASSIGNED   ──────────► Transitions to active trip panel
(shows 4-digit start_otp +         Broadcasts offer_taken to other captains
 Captain & Vehicle card)

                                   Updates Captain + LocationUpdate ◄─────── WS / POST /captains/me/location
WS captain_location  ◄──────────   Forwards live lat/lng to Passenger

                                   Marks captain_arriving / arrived ◄─────── POST /arriving, /arrived
                                   Verifies PIN -> IN_PROGRESS      ◄─────── POST /start {otp}
WS ride_status_update ◄─────────   Broadcasts IN_PROGRESS           ───────► Shows "Complete Ride" control

                                   Writes FareBreakdown,            ◄─────── POST /complete
                                   CashCollection & 3 Ledger rows
WS ride_status_update ◄─────────   Broadcasts COMPLETED             ───────► Frees is_available = is_online
POST /rides/{id}/rate ─────────►   Creates Rating/Review & updates avg
```

Using **WebSockets + React Query polling together** gives instant UI transitions when the socket is connected, while guaranteeing state recovery after a page refresh or brief mobile network drop.

---

## 5. How Is the Database Involved?

When a ride progresses from acceptance to completion, the database records a complete, auditable trail:

1. **Acceptance**:
   - `rides`: Inserted with `request_id`, `passenger_id`, `captain_id`, `assigned_at`, and hashed `start_otp`.
   - `ride_otps`: Stores `otp_hash`, `expires_at`, and `is_used = False`.
   - `ride_assignments`: Records `response = 'accepted'` (or `'rejected'` on decline).
   - `ride_status_history`: Logs status transition (`searching` → `assigned`).
   - `captains`: Sets `is_available = False`.
2. **During Trip**:
   - `location_updates`: Appends GPS breadcrumbs (`captain_id`, `ride_id`, `latitude`, `longitude`, `timestamp`) and updates `captains.current_latitude` / `current_longitude`. `get_captain_earnings_summary` also uses today's `LocationUpdate` timestamp span to compute `today_hours_online`.
3. **Completion (`complete_ride`)**:
   - `rides` & `ride_requests`: Updates `actual_distance_km`, `actual_duration_minutes`, `final_fare_paise`, `ride_completed_at`, and `status = 'completed'`.
   - `fare_breakdowns`: Records itemized `base_fare_paise`, `distance_fare_paise`, `waiting_fare_paise`, `promo_discount_paise`, `final_fare_paise`, and `snapshot_config`.
   - `cash_collections`: Records `total_fare_paise`, `commission_paise`, and `captain_earning_paise`.
   - `financial_ledger`: Appends **3 immutable rows** with running `balance_after_paise`:
     1. Captain `ride_earning` (`+final_fare_paise`)
     2. Captain `commission` (`-commission_paise`)
     3. Platform `commission` (`+commission_paise`, entity `PLATFORM_LEDGER_ENTITY_ID`)
   - `captains` & `passengers`: Increments `total_rides`, `total_earnings_paise`, `outstanding_dues_paise`, and restores `captain.is_available = captain.is_online`.
4. **Rating (`POST /rides/{id}/rate`)**:
   - `ratings` & `reviews`: Stores 1–5 score and optional text comment, and recalculates `captains.rating_average` and `rating_count`.

---

## 6. Important Code Files

### Backend (`backend/`)
- `app/websockets/manager.py` — In-memory `ConnectionManager` (`ws_manager`) keyed by `user_id`
- `app/api/v1/endpoints/ws.py` — `WS /api/v1/ws?token=...` auth, `ping`/`pong`, and `captain_location` forwarding
- `app/services/ride_engine_service.py` — Captain readiness gate, city offers, Redis `SETNX` accept, OTP verification, trip transitions, `FareBreakdown`/`CashCollection`/`FinancialLedger`, earnings & history
- `app/services/ride_query_service.py` — Canonical uppercase `normalize_ride_status`, `serialize_ride_request` (passenger-only `start_otp` + `captain` summary), `expire_stale_searching_requests`
- `app/api/v1/endpoints/captains.py` & `app/schemas/captain.py` — All `/captains/me*` endpoints and schemas
- `app/api/v1/endpoints/rides.py` & `app/schemas/ride.py` — `new_ride_offer` WS push, `300s` dev expiry, `/cancel`, and `/rate`
- `app/api/v1/endpoints/admin.py` — Enriched `GET /admin/captains`, `POST /admin/captains/{id}/documents/{doc_id}/review`, WS `captain_status_updated` on approve/reject/suspend
- `scripts/seed_dev.py` — Seeds approved Bengaluru Captain **Vikram Nair** (`9000000010`, Honda Activa 6G `KA-03-MN-4829`) and promo `REISEN20`
- `tests/integration/test_captain_and_ride_engine.py` — End-to-end integration tests for onboarding, dispatch, PIN, completion/ledger, cancel, rating, and WebSocket

### Frontend (`frontend/src/`)
- `hooks/useReisenSocket.ts` — Authenticated WS client with reconnect backoff, 25s ping, and event dispatch
- `hooks/useCaptain.ts`, `hooks/useRides.ts`, `hooks/useAdmin.ts` — Captain, Ride rating/sync, and Admin review hooks
- `types/index.ts` — `CaptainDetail`, `CaptainVehicle`, `CaptainRideOffer`, `CaptainActiveRide`, `CaptainRideHistoryItem`, `AssignedCaptainInfo`, `ActiveRideRequest`
- `app/(captain)/layout.tsx` & `app/(captain)/captain/{page,rides,earnings,documents,profile}/page.tsx` — Complete Captain portal
- `app/(admin)/admin/captains/page.tsx` — Admin captain & KYC document review UI
- `app/(passenger)/ride/page.tsx` & `components/maps/PassengerRideMapInner.tsx` — Live 4-stage passenger timeline, Start-Ride PIN box, live `captainLocation` marker, and rating modal

---

## 7. How Can the Functionality Be Tested?

### A. Automated Backend & Frontend Verification
```bash
# Backend full suite (unit + integration including test_captain_and_ride_engine.py)
cd backend
python -m pytest tests/ -v --tb=short

# Reseed local PostgreSQL dev data (creates Captain Vikram Nair & REISEN20)
python -m scripts.seed_dev
```
```bash
# Frontend type-check, lint, and production build
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

### B. End-to-End Interactive Walkthrough (Seeded Dev Captain + Passenger)
1. **Captain Session (Browser Window 1)**:
   - Open `/auth/captain`, sign in with seeded Bengaluru Captain mobile **`9000000010`** (**Vikram Nair**, vehicle **`KA-03-MN-4829`**) using the dev OTP.
   - On `/captain`, toggle **Go Online** (`PUT /captains/me/availability`).
2. **Passenger Session (Browser Window 2 / Incognito)**:
   - Open `/auth/passenger`, sign in with a passenger mobile (e.g. `9876543210`).
   - On `/ride`, select Indiranagar → Koramangala, optionally apply promo **`REISEN20`** (`₹20` off on rides `>= ₹25`), and click **Confirm Bike Ride**.
3. **Live Dispatch & Execution**:
   - Window 1 (`/captain`) immediately receives the `new_ride_offer` WebSocket event and displays the offer card. Click **Accept**.
   - Window 2 (`/ride`) immediately transitions to `CAPTAIN_ASSIGNED`, displaying Vikram Nair's card, `KA-03-MN-4829`, and the **4-digit Start-Ride PIN**.
   - On `/captain`, click **Start Pickup** (`arriving`) → **Mark Arrived** (`arrived`), enter the 4-digit PIN from Window 2 → **Verify PIN & Start Ride** (`IN_PROGRESS`), then **Complete Ride**.
   - Window 2 displays the completion summary and 5-star rating dialog (`POST /rides/{id}/rate`); `/captain/earnings` reflects the new `CashCollection` and `FinancialLedger` totals!
4. **Admin Captain Review (`/admin/captains`)**:
   - Sign up a brand-new captain (e.g. `8303583433`), select Bengaluru, add a bike, upload KYC docs, then sign in as `admin@reisen.in` at `/admin/captains` to approve documents and click **Approve Captain** (which pushes `captain_status_updated` via WS).

---

## 8. Common Errors & How to Resolve Them

| Error / Symptom | Root Cause | Resolution |
|---|---|---|
| **`403 Forbidden`: `"Cannot go online while account status is 'pending_verification'"`** | New captain signed up but has not yet been approved by an admin | Complete city selection, vehicle registration, and KYC document uploads on `/captain/profile` & `/captain/documents`, then approve the captain from `/admin/captains`. |
| **`400 Bad Request`: `"Please select an operating city in your profile before going online"`** | `captain.city_id` is `null` | Choose an active, operationally authorized city (e.g., Bengaluru) on `/captain/profile` (`PUT /captains/me`). |
| **`409 Conflict`: `"Ride offer is already being claimed"` or `"Ride already assigned..."`** | Another captain acquired `ride_accept_lock:{request_id}` or already claimed the offer | Wait for the next offer; `/captain` automatically removes offers when `offer_taken` arrives over WebSocket. |
| **Ride offer disappears / `400 Bad Request`: `"Ride offer has expired"`** | Passenger's `RideRequest.expires_at` elapsed (`300s` in dev, `120s`+ in prod) before any captain accepted | Have the passenger submit a fresh ride request on `/ride`. |
| **`400 Bad Request`: `"Invalid start-ride PIN"` / `429 Too Many Requests`** | Captain entered a wrong 4-digit PIN (locked after `5` failed attempts via `ride_otp_attempts:{request_id}`) | Read the exact 4-digit PIN shown on the passenger's `/ride` screen; if locked (`429`), cancel and create a new ride request. |
| **WebSocket closes immediately with code `4001`** | Missing, expired, or invalid JWT access token in `?token=` query parameter | Refresh the access token via `POST /api/v1/auth/refresh` or sign in again; `useReisenSocket` will reconnect automatically once a valid token is present. |
| **Captain location updates don't move the passenger's map marker** | Captain is not on an active ride (`assigned` / `captain_arrived` / `in_progress`) or WS is disconnected | Ensure the ride is accepted and active; `ws.py` and `POST /captains/me/location` forward `captain_location` only to the passenger of an active ride. |
