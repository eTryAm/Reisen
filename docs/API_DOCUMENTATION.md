# API Documentation — Reisen (`/api/v1`)

Base URL (local development): `http://localhost:8000/api/v1`  
Interactive Swagger UI (non-production): `http://localhost:8000/api/docs`  
ReDoc (non-production): `http://localhost:8000/api/redoc`  
Liveness check (unversioned): `GET http://localhost:8000/health`  
Readiness check (unversioned): `GET http://localhost:8000/health/ready`

### `GET /health/ready` *(Public)*
Probes async PostgreSQL (`SELECT 1`), Redis (`PING`), configured `sms_provider`, and `maps_provider`. Returns `200 OK` when healthy or `503 Service Unavailable` when `status == "degraded"`.

```json
{
  "status": "ok",
  "database": "ok",
  "redis": "ok",
  "sms_provider": "development",
  "maps_provider": "dev_fallback"
}
```

---

## 1. Conventions

### 1.1 API Versioning
All endpoints are prefixed with `/api/v1`. Breaking changes will be introduced under `/api/v2` while preserving `/api/v1` compatibility during transition windows.

### 1.2 Authentication Headers
Protected endpoints require an access JWT in the `Authorization` header:

```http
Authorization: Bearer <access_token>
```

Tokens are short-lived (15 minutes by default). Use `POST /api/v1/auth/refresh` with your `refresh_token` to obtain a fresh access token.

### 1.3 Monetary Units & Coordinates
- **Currency**: All monetary fields are integers in **paise** (`1 INR = 100 paise`, e.g., `1500` = ₹15.00) to avoid floating-point rounding bugs.
- **Coordinates**:
  - Query/JSON scalar fields use `latitude` (lat, `-90..90`) and `longitude` (lng, `-180..180`).
  - GeoJSON & polygon `coordinates` arrays strictly follow GeoJSON `[longitude, latitude]` (`[lng, lat]`) order!

### 1.4 Pagination Conventions
List endpoints support offset-based pagination via query parameters:

| Parameter | Type | Default | Constraints |
|---|---|---|---|
| `skip` | integer | `0` | `>= 0` |
| `limit` | integer | `20` (or `50` on ledger) | `1 <= limit <= 100` (or `200` on ledger) |

### 1.5 Standard Error Formats
FastAPI returns JSON error objects with a `detail` field (string or validation error list):

| Status | Meaning | Example Response |
|---|---|---|
| `400 Bad Request` | Business rule violation (e.g., invalid polygon, incomplete compliance, invalid state transition) | `{"detail": "Cannot authorize city: missing required compliance records: aggregator_license, insurance_requirement"}` |
| `401 Unauthorized` | Missing, malformed, expired, or revoked JWT; invalid OTP/password/TOTP | `{"detail": "Could not validate credentials"}` |
| `403 Forbidden` | Insufficient permission, wrong user type, suspended account, or cross-city access denied | `{"detail": "Access denied for city <uuid>"}` |
| `404 Not Found` | Resource does not exist or is soft-deleted | `{"detail": "City not found"}` |
| `409 Conflict` | Duplicate unique resource (e.g., duplicate city/zone slug or registration number) | `{"detail": "Zone with slug 'indiranagar' already exists in this city"}` |
| `422 Unprocessable Entity` | Pydantic schema/type validation error | `{"detail": [{"loc": ["body", "mobile_number"], "msg": "Value error, Invalid Indian mobile number", "type": "value_error"}]}` |
| `429 Too Many Requests` | OTP rate limit or verification attempt limit exceeded | `{"detail": "OTP rate limit exceeded. Please try again later."}` |
| `503 Service Unavailable` | External provider unavailable (e.g., Google Maps key missing in production) | `{"detail": "Maps provider not configured"}` |

---

## 2. Authentication (`/api/v1/auth`)

### `POST /auth/passenger/request-otp`
Send login/signup OTP to an Indian 10-digit mobile number (accepts `+91`, spaces, hyphens).

**Request:**
```json
{
  "mobile_number": "+919876543210"
}
```

**Response (`200 OK`):**
```json
{
  "message": "OTP sent successfully",
  "dev_otp": "482910"
}
```
> `dev_otp` is only populated when `ENVIRONMENT=development`; in production it is `null`.

---

### `POST /auth/passenger/verify-otp`
Verify OTP and return JWT tokens. Auto-creates `User`, `UserProfile`, and `Passenger` on first login.

**Request:**
```json
{
  "mobile_number": "9876543210",
  "otp": "482910"
}
```

**Response (`200 OK`):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user_type": "passenger",
  "user_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

### `POST /auth/captain/request-otp`
Same payload/response as passenger OTP request, rate-limited under the `captain` scope.

### `POST /auth/captain/verify-otp`
Verify OTP and return JWT tokens (`user_type: "captain"`). Rejects with `403 Forbidden` if the mobile number is already registered under a different `user_type` or deactivated.

---

### `POST /auth/admin/login`
Authenticate an admin account using email, password, and 6-digit TOTP MFA code.

**Request:**
```json
{
  "email": "admin@reisen.in",
  "password": "StrongAdminPassword!",
  "totp_code": "123456"
}
```

**Response (`200 OK`):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user_type": "admin",
  "user_id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
}
```

---

### `POST /auth/refresh`
Exchange a valid refresh token for a new access token (checks Redis `revoked_token:{jti}` blocklist).

**Request:**
```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIs..."
}
```

### `POST /auth/logout` *(Auth required)*
Revoke the provided refresh token by storing its `jti` in Redis until expiry.

**Request:** `{"refresh_token": "eyJhbGciOiJIUzI1NiIs..."}`  
**Response (`200 OK`):** `{"message": "Logged out successfully"}`

### `GET /auth/me` *(Auth required)*
Return the authenticated user's profile summary, `roles`, `permissions`, and `accessible_city_ids` (`null` for global roles).

---

## 3. Passengers (`/api/v1/passengers`)

All endpoints require `passenger` authentication (`Bearer <access_token>` with `user_type = "passenger"`).

| Method | Path | Description |
|---|---|---|
| `GET` | `/passengers/me` | Get `PassengerDetailResponse` (joins `User` + `UserProfile`) |
| `PUT` | `/passengers/me` | Update passenger profile (`full_name`, `email`, `gender`, `date_of_birth`) |
| `DELETE` | `/passengers/me/account` | Soft-delete account (`deleted_at=now()`, `is_active=false`), cancel active requests, log audit event |
| `GET` | `/passengers/me/saved-locations` | List saved places (`home`, `work`, `other`) |
| `POST` | `/passengers/me/saved-locations` | Save a location (upserts `home`/`work` so at most one each; creates `other`) |
| `DELETE` | `/passengers/me/saved-locations/{location_id}` | Delete a saved location (ownership checked) |
| `GET` | `/passengers/me/recent-searches` | Get newest 10 destination searches |
| `POST` | `/passengers/me/recent-searches` | Record/deduplicate a search by `formatted_address` |
| `DELETE` | `/passengers/me/recent-searches` | Clear passenger recent search history |
| `GET` | `/passengers/me/emergency-contacts` | List SOS emergency contacts |
| `POST` | `/passengers/me/emergency-contacts` | Add an SOS emergency contact (`201 Created`) |
| `DELETE` | `/passengers/me/emergency-contacts/{contact_id}` | Delete an emergency contact (ownership checked) |
| `POST` | `/passengers/me/sos` | Log an SOS incident in `passenger_sos_alerts` and return dispatch status + helplines |
| `GET` | `/passengers/me/rides?page=1&size=20` | Paginated passenger ride history (`PaginatedResponse`) |

### `GET /passengers/me` & `PUT /passengers/me`

**`PUT` Request:**
```json
{
  "full_name": "Aarav Mehta",
  "email": "aarav.mehta@example.in",
  "gender": "male",
  "date_of_birth": "1997-04-12T00:00:00Z"
}
```

**Response (`200 OK`):**
```json
{
  "id": "660e8400-e29b-41d4-a716-446655440001",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "mobile_number": "9876543210",
  "email": "aarav.mehta@example.in",
  "full_name": "Aarav Mehta",
  "gender": "male",
  "date_of_birth": "1997-04-12T00:00:00Z",
  "profile_photo_url": null,
  "total_rides": 4,
  "rating_average": 4.9,
  "rating_count": 4,
  "is_blocked": false,
  "created_at": "2025-01-10T08:00:00Z"
}
```

### `DELETE /passengers/me/account`
Soft-deletes the user (`deleted_at = NOW()`, `is_active = false`), cancels any active `pending`/`searching` `RideRequest`, and records an `AuditLog` entry.

**Response (`200 OK`):**
```json
{
  "message": "Account deactivated and scheduled for deletion"
}
```

### `POST /passengers/me/saved-locations`
Upserts `home` or `work` (replacing any existing record of that type for the passenger) or creates a new `other` place.

**Request:**
```json
{
  "label": "Work",
  "location_type": "work",
  "address": "Embassy TechVillage, Outer Ring Road, Bengaluru",
  "latitude": 12.9279,
  "longitude": 77.6810,
  "place_id": "ChIJx9..."
}
```

**Response (`201 Created`):**
```json
{
  "id": "770e8400-e29b-41d4-a716-446655440002",
  "passenger_id": "660e8400-e29b-41d4-a716-446655440001",
  "label": "Work",
  "location_type": "work",
  "address": "Embassy TechVillage, Outer Ring Road, Bengaluru",
  "latitude": 12.9279,
  "longitude": 77.6810,
  "place_id": "ChIJx9...",
  "created_at": "2025-01-15T09:10:00Z"
}
```

### `POST /passengers/me/recent-searches`
**Request:**
```json
{
  "query_text": "MG Road Metro",
  "formatted_address": "MG Road Metro Station, Bengaluru, Karnataka",
  "latitude": 12.9756,
  "longitude": 77.6066,
  "place_id": "dev_place_mg_road"
}
```

**Response (`201 Created`):**
```json
{
  "id": "880e8400-e29b-41d4-a716-446655440003",
  "query_text": "MG Road Metro",
  "formatted_address": "MG Road Metro Station, Bengaluru, Karnataka",
  "latitude": 12.9756,
  "longitude": 77.6066,
  "place_id": "dev_place_mg_road",
  "searched_at": "2025-01-15T09:15:00Z"
}
```

### `POST /passengers/me/emergency-contacts`
**Request:**
```json
{
  "name": "Ananya Sharma",
  "mobile_number": "+919811122233",
  "relationship": "Sister"
}
```

### `POST /passengers/me/sos`
Records a `PassengerSOSAlert` in the database and counts saved emergency contacts.

> [!IMPORTANT]
> When no external SMS/emergency dispatch gateway is configured, `alert_delivered` is honestly returned as `false` with `status: "recorded_no_external_dispatch"` and Indian emergency helpline numbers (`112`, `100`) so passengers are never misled into assuming automated police/SMS dispatch occurred.

**Request:**
```json
{
  "ride_request_id": "990e8400-e29b-41d4-a716-446655440004",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "notes": "Unsafe riding near Indiranagar 100 Ft Rd"
}
```

**Response (`201 Created`):**
```json
{
  "id": "aa0e8400-e29b-41d4-a716-446655440005",
  "status": "recorded_no_external_dispatch",
  "alert_delivered": false,
  "message": "SOS incident logged. No external SMS/emergency dispatch gateway is configured in this environment — please call 112 immediately in a real emergency.",
  "emergency_helplines": [
    {"name": "National Emergency (India)", "number": "112"},
    {"name": "Police", "number": "100"},
    {"name": "Reisen Safety Support", "number": "+91-9999999999"}
  ],
  "recorded_contacts_count": 2,
  "created_at": "2025-01-15T09:20:00Z"
}
```

---

## 4. Captains (`/api/v1/captains`)

All endpoints require `captain` authentication (`Bearer <access_token>` with `user_type = "captain"`).

| Method | Path | Description |
|---|---|---|
| `GET` | `/captains/me` | Get `CaptainDetailResponse` (`online_block_reason`, `documents`, `vehicles`, city & user details) |
| `PUT` | `/captains/me` | Update profile (`full_name`, `email`, `city_id` — validates city is active & authorized) |
| `POST` | `/captains/me/vehicle` | Create or update active motorcycle (`registration_number`, `make`, `model`, `color`, `year`, `vehicle_type`) |
| `GET` | `/captains/me/documents` | List uploaded KYC and vehicle documents (`CaptainDocumentResponse[]`) |
| `POST` | `/captains/me/documents` | Upload KYC/vehicle document (`multipart/form-data`: `document_type`, `file`) |
| `PUT` / `PATCH` | `/captains/me/availability` | Toggle `is_online` and optionally update `latitude`/`longitude` (enforces `status == "approved"` + valid `city_id`) |
| `POST` | `/captains/me/location` | Store `LocationUpdate`, update captain GPS, push WS `captain_location` if on active ride |
| `GET` | `/captains/me/offers` | List open non-expired `searching` ride offers in captain's city (`approved` + `is_online`) |
| `GET` | `/captains/me/rides/active` | Get captain's current active ride (`CaptainActiveRideResponse` or `null`, never exposes `start_otp`) |
| `POST` | `/captains/me/rides/{request_id}/accept` | Atomically accept offer via Redis `SETNX` lock (`ride_accept_lock:{request_id}`) & generate 4-digit PIN |
| `POST` | `/captains/me/rides/{request_id}/decline` | Decline offer (`RideAssignment(rejected)`) so it leaves this captain's queue |
| `POST` | `/captains/me/rides/{ride_or_request_id}/arriving` | Transition `CAPTAIN_ASSIGNED` → `CAPTAIN_ARRIVING` |
| `POST` | `/captains/me/rides/{ride_or_request_id}/arrived` | Transition to `CAPTAIN_ARRIVED` (`captain_arrived_at = NOW()`) |
| `POST` | `/captains/me/rides/{ride_or_request_id}/start` (alias `/verify-otp`) | Verify passenger's 4-digit PIN (`{otp}`, max 5 attempts → `429`) and transition to `IN_PROGRESS` |
| `POST` | `/captains/me/rides/{ride_or_request_id}/complete` | Complete ride (`{actual_distance_km?}`), compute fare/waiting/commission, write `FareBreakdown`, `CashCollection`, `FinancialLedger` |
| `POST` | `/captains/me/rides/{ride_or_request_id}/cancel` | Cancel assigned ride before `IN_PROGRESS` (`{reason?}`), restore `is_available = is_online` |
| `GET` | `/captains/me/rides?page=1&size=10` | Paginated captain ride history with fare and commission earnings |
| `GET` | `/captains/me/earnings` | Earnings summary (`today`, `week`, `month`, `total`, `outstanding_dues_paise`, `today_hours_online`, `recent_collections`) |

### Allowed `DocumentType` Values (`POST /captains/me/documents`)
`profile_photo`, `aadhaar_front`, `aadhaar_back`, `pan_card`, `driving_license_front`, `driving_license_back`, `vehicle_rc`, `vehicle_insurance`, `vehicle_permit`, `vehicle_fitness`, `other`.

### `POST /captains/me/vehicle`
**Request:**
```json
{
  "registration_number": "KA-03-MN-4829",
  "make": "Honda",
  "model": "Activa 6G",
  "color": "Matte Axis Grey",
  "year": 2023,
  "vehicle_type": "motorcycle"
}
```
Returns `200 OK` (`VehicleResponse`). Returns `409 Conflict` if `registration_number` belongs to another captain.

### `PUT /captains/me/availability` (and `PATCH /captains/me/availability`)
**Request:**
```json
{
  "is_online": true,
  "latitude": 12.9784,
  "longitude": 77.6408
}
```
- Returns `403 Forbidden` if `captain.status != "approved"`.
- Returns `400 Bad Request` if `captain.city_id` is unset or the city is not active & operationally authorized.

### `POST /captains/me/rides/{request_id}/accept`
Acquires an atomic Redis `SETNX` lock (`ride_accept_lock:{request_id}`, 15s TTL), creates `Ride`, `RideAssignment(accepted)`, and hashed 4-digit `RideOTP` (caching the plaintext PIN in Redis `ride_otp:{request_id}` strictly for the owning passenger), sets `captain.is_available = false`, emits WS `ride_status_update` (`CAPTAIN_ASSIGNED`) to Passenger & Captain, and broadcasts `offer_taken` to other online captains in the city. Returns `409 Conflict` if already claimed.

**Response (`200 OK` — `CaptainActiveRideResponse`):**
```json
{
  "ride_id": "bb0e8400-e29b-41d4-a716-446655440010",
  "request_id": "990e8400-e29b-41d4-a716-446655440004",
  "status": "CAPTAIN_ASSIGNED",
  "city_name": "Bengaluru",
  "pickup_zone_name": "Indiranagar",
  "destination_zone_name": "Koramangala",
  "passenger_masked_name": "Aarav M.",
  "passenger_rating": 4.9,
  "pickup_address": "Indiranagar 100 Feet Road, Bengaluru",
  "pickup_latitude": 12.9750,
  "pickup_longitude": 77.6400,
  "destination_address": "Koramangala 4th Block, Bengaluru",
  "destination_latitude": 12.9352,
  "destination_longitude": 77.6245,
  "estimated_distance_km": 5.4,
  "estimated_duration_minutes": 14,
  "estimated_fare_paise": 5056,
  "final_fare_paise": null,
  "commission_paise": null,
  "captain_earning_paise": null,
  "route_coordinates": [[12.9750, 77.6400], [12.9352, 77.6245]],
  "assigned_at": "2025-01-15T09:25:12Z",
  "captain_arrived_at": null,
  "ride_started_at": null,
  "ride_completed_at": null
}
```

### `POST /captains/me/rides/{ride_or_request_id}/start` (alias `/verify-otp`)
**Request:**
```json
{
  "otp": "4829"
}
```
Verifies the 4-digit PIN against `RideOTP.otp_hash`. Mismatches increment `ride_otp_attempts:{request_id}` (`400 Bad Request`; `429 Too Many Requests` after 5 failures). On success, marks `RideOTP.is_used = true`, deletes `ride_otp:{request_id}` from Redis, sets `ride_started_at`, transitions to `IN_PROGRESS`, and pushes WS `ride_status_update`.

### `POST /captains/me/rides/{ride_or_request_id}/complete`
**Optional Request:**
```json
{
  "actual_distance_km": 5.6
}
```
Computes waiting charges (`captain_arrived_at` → `ride_started_at`) and final fare via `calculate_fare`, writes `FareBreakdown`, resolves `CommissionConfiguration` (default `15.0%` if none configured), creates `CashCollection`, appends 3 `FinancialLedger` rows (`captain` ride earning `+final_fare`, `captain` commission debit `-commission`, `platform` commission credit `+commission`), increments captain/passenger ride counters, sets `captain.is_available = captain.is_online`, and pushes WS `COMPLETED`.

### `GET /captains/me/earnings`
**Response (`200 OK`):**
```json
{
  "captain_id": "cc0e8400-e29b-41d4-a716-446655440020",
  "total_earned_paise": 128500,
  "month_earned_paise": 42500,
  "week_earned_paise": 12400,
  "today_earned_paise": 4300,
  "outstanding_dues_paise": 760,
  "today_rides_count": 1,
  "total_rides": 24,
  "today_hours_online": 3.5,
  "currency": "INR",
  "recent_collections": [
    {
      "id": "dd0e8400-e29b-41d4-a716-446655440030",
      "ride_id": "bb0e8400-e29b-41d4-a716-446655440010",
      "pickup_address": "Indiranagar 100 Feet Road, Bengaluru",
      "destination_address": "Koramangala 4th Block, Bengaluru",
      "total_fare_paise": 5056,
      "commission_paise": 758,
      "captain_earning_paise": 4298,
      "collected_at": "2025-01-15T09:41:00Z"
    }
  ]
}
```

---

## 5. Cities & Compliance (`/api/v1/cities` & `/api/v1/admin/cities`)

Cities follow a **two-stage safety gate**:
1. Newly created cities ALWAYS start with `is_active = false` and `is_operationally_authorized = false`, plus default `CitySettings` and 7 required `ComplianceRecord` items (`is_compliant = false`).
2. A city can only be authorized (`POST /cities/{city_id}/authorize`) once all required compliance records are compliant and non-expired.
3. A city can only be activated (`is_active = true`) after it has been operationally authorized.

### `GET /cities` *(Public)*
List cities open for public ride operations. **Strictly filters** `is_active = true`, `is_operationally_authorized = true`, and `deleted_at IS NULL`.

**Response (`200 OK`):**
```json
[
  {
    "id": "11111111-1111-1111-1111-111111111111",
    "name": "Bengaluru",
    "state": "Karnataka",
    "country": "India",
    "slug": "bengaluru",
    "timezone": "Asia/Kolkata",
    "is_active": true,
    "is_operationally_authorized": true,
    "operating_hours_start": "05:00",
    "operating_hours_end": "23:59",
    "created_at": "2025-01-10T08:00:00Z"
  }
]
```

---

### `GET /admin/cities` (alias `GET /cities/manage`) *(Admin + `city.view`)*
Returns all non-deleted cities accessible to the authenticated admin (`Super Admin` sees all; `City Admin` sees only assigned cities). Returns `CityDetailResponse` including counts, `compliance_summary`, and `settings`.

**Response (`200 OK`):**
```json
[
  {
    "id": "11111111-1111-1111-1111-111111111111",
    "name": "Bengaluru",
    "state": "Karnataka",
    "country": "India",
    "slug": "bengaluru",
    "timezone": "Asia/Kolkata",
    "is_active": true,
    "is_operationally_authorized": true,
    "operating_hours_start": "05:00",
    "operating_hours_end": "23:59",
    "authorized_by": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
    "authorized_at": "2025-01-11T10:30:00Z",
    "zones_count": 3,
    "captains_count": 42,
    "active_rides_count": 5,
    "compliance_summary": {
      "required_total": 7,
      "required_compliant": 7,
      "expired_count": 0,
      "ready_for_authorization": true
    },
    "settings": {
      "id": "22222222-2222-2222-2222-222222222222",
      "city_id": "11111111-1111-1111-1111-111111111111",
      "default_language": "en",
      "supported_languages": ["en", "kn", "hi"],
      "currency": "INR",
      "max_ride_distance_km": 50.0,
      "min_ride_distance_km": 0.5,
      "captain_search_radius_km": 5.0,
      "request_expiry_seconds": 30,
      "max_assignment_attempts": 5,
      "allow_inter_zone_rides": true
    },
    "created_at": "2025-01-10T08:00:00Z"
  }
]
```

---

### `POST /cities` & `POST /admin/cities` *(Permission: `city.create` global)*
Create a new city. Automatically provisions default `CitySettings` and 7 required `ComplianceRecord` items. Always sets `is_active=false` and `is_operationally_authorized=false`.

**Request:**
```json
{
  "name": "Pune",
  "state": "Maharashtra",
  "country": "India",
  "slug": "pune",
  "timezone": "Asia/Kolkata",
  "operating_hours_start": "06:00",
  "operating_hours_end": "23:30"
}
```

**Response (`201 Created`):** `CityDetailResponse` with `is_active: false`, `is_operationally_authorized: false`, `compliance_summary.ready_for_authorization: false`.

---

### `GET /cities/{city_id}`
Public if city is both `is_active=true` and `is_operationally_authorized=true`. Otherwise requires an authenticated admin with access to `city_id` (`403 Forbidden` for cross-city admins).

### `PUT /cities/{city_id}` *(Permission: `city.update` + city access)*
Update city metadata (`name`, `state`, `operating_hours_start`, `operating_hours_end`, `is_active`). Rejects `is_active: true` with `400 Bad Request` if `is_operationally_authorized` is `false`.

---

### `POST /cities/{city_id}/authorize` *(Permission: `city.authorize` + city access)*
Verify all `is_required=true` compliance records are `is_compliant=true` and not expired (`valid_until IS NULL OR valid_until > NOW()`). Stamps `authorized_by` and `authorized_at`.

**Optional Request:**
```json
{
  "activate": true
}
```
**Error (`400 Bad Request`) if incomplete/expired:**
```json
{
  "detail": "City cannot be authorized. Incomplete or expired required compliance records: aggregator_license, insurance_requirement"
}
```

### `POST /cities/{city_id}/revoke-authorization` *(Permission: `city.authorize` + city access)*
Immediately sets `is_operationally_authorized = false` and `is_active = false`.

### `POST /cities/{city_id}/activate` & `POST /cities/{city_id}/deactivate` *(Permission: `city.update` + city access)*
Activate fails with `400 Bad Request` if `is_operationally_authorized` is `false`. Deactivate pauses city operations while retaining authorization.

---

### `GET /cities/{city_id}/settings` & `PUT /cities/{city_id}/settings` *(City access + `city.view` / `city.update`)*
**`PUT` Request:**
```json
{
  "default_language": "en",
  "supported_languages": ["en", "kn", "hi"],
  "max_ride_distance_km": 45.0,
  "min_ride_distance_km": 0.5,
  "captain_search_radius_km": 4.0,
  "request_expiry_seconds": 45,
  "max_assignment_attempts": 5,
  "allow_inter_zone_rides": true
}
```

---

### Compliance Endpoints (`/cities/{city_id}/compliance`)
- `GET /cities/{city_id}/compliance` *(Permission: `compliance.view` + city access)* — list all compliance records for the city.
- `POST /cities/{city_id}/compliance` *(Permission: `compliance.manage` + city access)* — add a compliance check (`201 Created`).
- `PUT /cities/{city_id}/compliance/{record_id}` *(Permission: `compliance.manage` + city access)* — update `is_compliant`, `document_reference`, `document_url`, `approved_at`, `valid_from`, `valid_until`, `notes`. Automatically stamps `verified_by` and `verified_at`.

**Example `PUT /cities/{city_id}/compliance/{record_id}`:**
```json
{
  "is_compliant": true,
  "document_reference": "KA-AGG-2025-00412",
  "document_url": "https://docs.reisen.in/compliance/ka-agg-2025.pdf",
  "approved_at": "2025-01-10T09:00:00Z",
  "valid_from": "2025-01-10T00:00:00Z",
  "valid_until": "2027-01-10T00:00:00Z",
  "notes": "Verified against Karnataka Transport Dept portal"
}
```

---

### City Admin Assignment Endpoints (`/cities/{city_id}/admins`)
- `GET /cities/{city_id}/admins` *(Permission: `admin.manage` or `city.view` + city access)* — list admins scoped to `city_id`.
- `POST /cities/{city_id}/admins` *(Permission: `admin.manage`)* — assign a user to `City Admin` (or specified role) scoped to `city_id`.
- `DELETE /cities/{city_id}/admins/{user_id}` *(Permission: `admin.manage`)* — revoke city-scoped role assignment.

**Example `POST /cities/{city_id}/admins`:**
```json
{
  "user_id": "b7e2c1a0-1234-4abc-9def-1234567890ab",
  "role_name": "City Admin"
}
```

---

### City Performance & Pricing Endpoints
- `GET /cities/{city_id}/performance` *(Admin + city access)* — returns operational metrics (`city_id`, `city_name`, `total_captains`, `online_captains`, `approved_captains`, `total_zones`, `active_zones`, `total_rides`, `active_rides`, `completed_rides`, `total_revenue_paise`).
- `GET /cities/{city_id}/pricing` *(Permission: `city.view` + city access)* — returns `active_fare_config`, `fare_history`, `active_commission_config`, and `commission_history`.
- `PUT /cities/{city_id}/fare-policy` *(Permission: `fare.update` + city access)* — versions `FareConfiguration`: closes the previous active config (`is_active=false`, `effective_until=now`) and inserts a new active record so historical rides remain untouched.
- `PUT /cities/{city_id}/commission-policy` *(Permission: `commission.update` + city access)* — versions `CommissionConfiguration` without mutating historical rates.

**Example `PUT /cities/{city_id}/fare-policy`:**
```json
{
  "name": "Bengaluru Standard 2025",
  "base_fare_paise": 2000,
  "per_km_fare_paise": 800,
  "minimum_fare_paise": 2500,
  "waiting_charge_per_min_paise": 100,
  "cancellation_charge_paise": 1500,
  "free_waiting_minutes": 3
}
```

**Example `PUT /cities/{city_id}/commission-policy`:**
```json
{
  "commission_rate_percent": 18.0,
  "minimum_commission_paise": 300
}
```

---

## 6. Service Zones (`/api/v1/zones`)

### `GET /zones`
List service zones (optionally filtered by `city_id`, `zone_type`, `is_active`). Returns `coordinates` (`[[lng, lat], ...]`), `geojson`, and `operating_hours_start`/`end`.

### `POST /zones` *(Permission: `zone.manage` + city access)*
Create a new service zone. Validates `[lng, lat]` coordinates using Shapely (`is_valid`, non-empty, `area > 0`, auto-closes polygon ring) and stores as PostGIS `GEOMETRY(POLYGON, 4326)`.

**Request:**
```json
{
  "city_id": "11111111-1111-1111-1111-111111111111",
  "name": "Indiranagar",
  "slug": "indiranagar",
  "description": "Central Bengaluru high-demand zone",
  "zone_type": "standard",
  "allows_pickup": true,
  "allows_dropoff": true,
  "operating_hours_start": "06:00",
  "operating_hours_end": "23:30",
  "coordinates": [
    [77.6300, 12.9650],
    [77.6520, 12.9650],
    [77.6520, 12.9850],
    [77.6300, 12.9850],
    [77.6300, 12.9650]
  ]
}
```

**Response (`201 Created`):**
```json
{
  "id": "33333333-3333-3333-3333-333333333333",
  "city_id": "11111111-1111-1111-1111-111111111111",
  "name": "Indiranagar",
  "slug": "indiranagar",
  "description": "Central Bengaluru high-demand zone",
  "is_active": true,
  "allows_pickup": true,
  "allows_dropoff": true,
  "zone_type": "standard",
  "operating_hours_start": "06:00",
  "operating_hours_end": "23:30",
  "coordinates": [
    [77.63, 12.965],
    [77.652, 12.965],
    [77.652, 12.985],
    [77.63, 12.985],
    [77.63, 12.965]
  ],
  "geojson": {
    "type": "Polygon",
    "coordinates": [[[77.63, 12.965], [77.652, 12.965], [77.652, 12.985], [77.63, 12.985], [77.63, 12.965]]]
  },
  "created_at": "2025-01-12T10:00:00Z"
}
```

---

### `GET /zones/{zone_id}`
Fetch single zone details including `coordinates` and `geojson`.

### `PUT /zones/{zone_id}` *(Permission: `zone.manage` + city access)*
Update zone metadata, `is_active`, `allows_pickup`, `allows_dropoff`, `operating_hours_start`, `operating_hours_end`, or reshape polygon `coordinates`.

### `DELETE /zones/{zone_id}` *(Permission: `zone.manage` + city access)*
Soft-deletes the zone (`deleted_at = NOW()`, `is_active = false`).

---

### `GET /zones/check-coverage?lat=12.975&lng=77.640` *(Public)*
Runs PostGIS `ST_Contains` to check whether `(lat, lng)` falls inside an active service zone and reports city authorization/activation and operating hours.

**Response (`200 OK`):**
```json
{
  "covered": true,
  "latitude": 12.975,
  "longitude": 77.64,
  "city": {
    "id": "11111111-1111-1111-1111-111111111111",
    "name": "Bengaluru",
    "slug": "bengaluru"
  },
  "is_city_authorized": true,
  "is_city_active": true,
  "within_operating_hours": true,
  "zones": [
    {
      "id": "33333333-3333-3333-3333-333333333333",
      "name": "Indiranagar",
      "slug": "indiranagar",
      "zone_type": "standard",
      "is_active": true,
      "allows_pickup": true,
      "allows_dropoff": true,
      "within_operating_hours": true
    }
  ],
  "message": "Location is covered in Bengaluru"
}
```

---

### `POST /zones/validate-trip` *(Public / Ride Pre-Check)*
Full PostGIS trip geography validation: city active & authorized, zone active, pickup/dropoff flags, operating hours in city timezone, same-city check, `allow_inter_zone_rides`, and distance bounds (`min_ride_distance_km` .. `max_ride_distance_km`).

**Request:**
```json
{
  "pickup_latitude": 12.9750,
  "pickup_longitude": 77.6400,
  "dropoff_latitude": 12.9352,
  "dropoff_longitude": 77.6245
}
```

**Response (`200 OK`):**
```json
{
  "is_valid": true,
  "reason_code": "VALID",
  "message": "Trip geography is valid",
  "city_id": "11111111-1111-1111-1111-111111111111",
  "city_name": "Bengaluru",
  "pickup_zone_id": "33333333-3333-3333-3333-333333333333",
  "pickup_zone_name": "Indiranagar",
  "destination_zone_id": "44444444-4444-4444-4444-444444444444",
  "destination_zone_name": "Koramangala",
  "straight_line_distance_km": 4.73
}
```

---

### `GET /zones/captain-availability?city_id=<uuid>` *(Admin + city access)*
Uses PostGIS `ST_Contains` against online/approved captain coordinates to report `online_captains` and `available_captains` per zone.

### `PUT /zones/{zone_id}/fare-policy` *(Permission: `fare.update` + city access)*
Creates a new versioned `FareConfiguration` scoped to `zone_id`, deactivating any prior config for that zone.

---

## 7. Maps Adapter (`/api/v1/maps`)

Server-side proxy over `GoogleMapsProvider` (or `DevFallbackMapsProvider` in development/testing; returns `503` in production if unconfigured).

| Method | Path | Query Parameters | Description |
|---|---|---|---|
| `GET` | `/maps/status` | — | Returns `{provider, google_maps_configured, environment}` (never exposes keys) |
| `GET` | `/maps/autocomplete` | `query`, optional `lat`, `lng` | Address autocomplete predictions |
| `GET` | `/maps/geocode` | `address` | Forward geocode address → lat/lng |
| `GET` | `/maps/reverse-geocode` | `lat`, `lng` | Reverse geocode lat/lng → formatted address |
| `GET` | `/maps/directions` | `origin_lat`, `origin_lng`, `dest_lat`, `dest_lng` | Route distance (km), duration (min), and encoded polyline |

**Example `GET /maps/status`:**
```json
{
  "provider": "dev_fallback",
  "google_maps_configured": false,
  "environment": "development"
}
```

---

## 8. Admin Operations (`/api/v1/admin`)

| Method | Path | Permission | Description |
|---|---|---|---|
| `GET` | `/admin/dashboard` | `require_admin` | Platform summary counts |
| `GET` | `/admin/dashboard/stats` | `require_admin` | Detailed KPIs (`total_passengers`, `approved_captains`, `pending_approvals`, `active_rides`, today's fare/commission) |
| `GET` | `/admin/rides/live` | `require_admin` | Paginated live ride feed (`items`, `total`, `page`, `size`, `pages`) |
| `GET` | `/admin/cities` | `city.view` | List accessible cities (`CityDetailResponse`) |
| `POST` | `/admin/cities` | `city.create` | Create city (inactive & unauthorized) |
| `GET` | `/admin/captains` | `require_admin` | List enriched `AdminCaptainResponse` (filterable by `status`, `city_id`; includes `full_name`, `mobile_number`, `city_name`, `documents_status`, `documents`, `vehicles`) |
| `POST` | `/admin/captains/{captain_id}/documents/{doc_id}/review` | `captain.approve` | Approve or reject a specific KYC document (`{status: "approved" | "rejected", rejection_reason?}`) + `AdminActivityLog` |
| `POST` | `/admin/captains/{captain_id}/approve` | `captain.approve` | Approve captain KYC, log `AdminActivityLog`, push WS `captain_status_updated` |
| `POST` | `/admin/captains/{captain_id}/reject` | `captain.approve` | Reject captain (`{reason}`), go offline, log `AdminActivityLog`, push WS `captain_status_updated` |
| `POST` | `/admin/captains/{captain_id}/suspend` | `captain.suspend` | Suspend captain, go offline, log `AdminActivityLog`, push WS `captain_status_updated` |
| `GET` | `/admin/passengers` | `require_admin` | List enriched passengers (`?search=&blocked=&skip=0&limit=50`; returns `id`, `user_id`, `full_name`, `mobile_number`, `email`, `total_rides`, `rating_average`, `rating_count`, `is_blocked`, `block_reason`, `created_at`) |
| `POST` | `/admin/passengers/{passenger_id}/block` | `passenger.manage` | Block passenger account (`{reason}`) + `AdminActivityLog` |
| `POST` | `/admin/passengers/{passenger_id}/unblock` | `passenger.manage` | Unblock passenger account + `AdminActivityLog` |
| `POST` | `/admin/rides/{ride_or_request_id}/cancel` | `ride.cancel` | Emergency cancel ride (`{reason?}`), free captain, clear OTP, log `AdminActivityLog`, broadcast WS `CANCELLED_BY_ADMIN` + `admin_ride_update` |
| `GET` | `/admin/promotions` | `require_admin` | List all promotion codes |
| `POST` | `/admin/promotions` | `fare.update` | Create promo code (`201 Created`, `409` on duplicate uppercase `code`) |
| `PUT` | `/admin/promotions/{promo_id}` | `fare.update` | Update promotion code |
| `GET` | `/admin/reports/overview?city_id=` | `require_admin` | Operational & financial reporting summary across accessible cities |
| `GET` | `/admin/reports/export.csv?city_id=` | `reports.export` | Download per-city operational & financial report as `text/csv` |
| `GET` | `/admin/roles` | `admin.manage` | List available RBAC roles |
| `GET` | `/admin/users` | `admin.manage` | List admin users (for city-admin assignment) |
| `GET` | `/admin/activity-logs` | `require_admin` | Inspect `AdminActivityLog` audit trail (city-filtered for `City Admin`) |

**Example `POST /admin/promotions`:**
```json
{
  "code": "BIKE15",
  "description": "15% off on city rides up to ₹30",
  "discount_type": "percentage",
  "discount_percent": 15.0,
  "minimum_fare_paise": 3000,
  "maximum_discount_paise": 3000,
  "start_at": "2025-01-01T00:00:00Z",
  "end_at": "2025-12-31T23:59:59Z",
  "usage_limit": 5000,
  "city_id": null,
  "is_active": true
}
```

**Example `GET /admin/reports/overview` Response (`200 OK`):**
```json
{
  "total_rides": 120,
  "completed_rides": 98,
  "cancelled_rides": 14,
  "gross_fare_paise": 542000,
  "total_commission_paise": 81300,
  "cities": [
    {
      "city_id": "11111111-1111-1111-1111-111111111111",
      "city_name": "Bengaluru",
      "rides_count": 90,
      "completed_count": 76,
      "gross_fare_paise": 420000,
      "commission_paise": 63000,
      "captains_count": 18,
      "active_zones_count": 3
    }
  ]
}
```

---

## 9. Rides (`/api/v1/rides`)

All ride fares are computed **exclusively on the server** in paise (`1 INR = 100 paise`). Any client-supplied fare values are ignored.

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/rides/estimate` | Any user | PostGIS serviceability check + zone/city/platform fare priority + promo evaluation + route coordinates |
| `POST` | `/rides/request` | Passenger | Validate geography, recompute fare, snapshot pricing, create `RideRequest` (`201 Created`) |
| `GET` | `/rides/requests/active` | Passenger | Get current non-terminal `RideRequest` (or `null`) |
| `GET` | `/rides/history?page=1&size=20&status_filter=all` | Passenger | Paginated ride history (`all`, `active`, `completed`, `cancelled`) |
| `GET` | `/rides/{ride_or_request_id}` | Passenger / Admin | Fetch ride or ride-request details (ownership enforced) |
| `GET` | `/rides/{ride_or_request_id}/receipt` | Passenger / Admin | Itemised fare receipt from `FareBreakdown` or `fare_breakdown_snapshot` |
| `POST` | `/rides/{ride_or_request_id}/cancel` | Passenger | Cancel an unaccepted `RideRequest` or an active `Ride`, restore captain availability, emit WS `CANCELLED_BY_PASSENGER` |
| `POST` | `/rides/{ride_or_request_id}/rate` | Passenger | Rate Captain after `COMPLETED` (`{score: 1..5, comment?}`) — creates `Rating`/`Review` & updates `captain.rating_average` |
| `GET` | `/rides/{ride_or_request_id}/status` | Any user | Current normalized status by `Ride.id` or `RideRequest.id` |

---

### `POST /rides/estimate`
Runs `validate_trip_geography()` (PostGIS `ST_Contains`, city authorization/active gates, zone pickup/dropoff flags, operating hours in city timezone, inter-zone rules, distance bounds), calls `MapsProvider.directions()` for route geometry, resolves the highest-priority active `FareConfiguration` (`zone` → `city` → `platform_default` → `system_default`), and evaluates an optional `promo_code`.

> If the trip is outside service coverage or violates a geographic rule, `POST /rides/estimate` still returns `200 OK` with `is_serviceable: false`, `reason_code`, and `validation_message` so the UI can explain the issue gracefully.

**Request:**
```json
{
  "pickup_latitude": 12.9750,
  "pickup_longitude": 77.6400,
  "destination_latitude": 12.9352,
  "destination_longitude": 77.6245,
  "promo_code": "REISEN20"
}
```

**Response (`200 OK` — Serviceable):**
```json
{
  "is_serviceable": true,
  "reason_code": "OK",
  "validation_message": "Trip geography is valid",
  "city_id": "11111111-1111-1111-1111-111111111111",
  "city_name": "Bengaluru",
  "pickup_zone_id": "33333333-3333-3333-3333-333333333333",
  "pickup_zone_name": "Indiranagar",
  "destination_zone_id": "44444444-4444-4444-4444-444444444444",
  "destination_zone_name": "Koramangala",
  "estimated_distance_km": 5.4,
  "estimated_duration_minutes": 14,
  "route_polyline": null,
  "route_coordinates": [
    [12.9750, 77.6400],
    [12.9655, 77.6365],
    [12.9551, 77.6322],
    [12.9448, 77.6281],
    [12.9352, 77.6245]
  ],
  "distance_source": "directions_api",
  "currency": "INR",
  "fare_configuration_id": "55555555-5555-5555-5555-555555555555",
  "fare_configuration_name": "Bengaluru Standard 2025",
  "pricing_scope": "city",
  "base_fare_paise": 2000,
  "distance_fare_paise": 4320,
  "minimum_fare_paise": 2500,
  "minimum_fare_adjustment_paise": 0,
  "waiting_charge_per_min_paise": 100,
  "free_waiting_minutes": 3,
  "cancellation_charge_paise": 1500,
  "promo_code": "REISEN20",
  "promo_discount_paise": 1264,
  "promo_error": null,
  "estimated_fare_paise": 5056
}
```

**Response (`200 OK` — Outside Service Area):**
```json
{
  "is_serviceable": false,
  "reason_code": "PICKUP_OUTSIDE_SERVICE_ZONE",
  "validation_message": "Pickup location is outside any active service zone",
  "city_id": null,
  "city_name": null,
  "pickup_zone_id": null,
  "pickup_zone_name": null,
  "destination_zone_id": null,
  "destination_zone_name": null,
  "estimated_distance_km": 42.15,
  "estimated_duration_minutes": 0,
  "route_polyline": null,
  "route_coordinates": [[13.5, 77.5], [12.9352, 77.6245]],
  "distance_source": "haversine",
  "currency": "INR",
  "fare_configuration_id": null,
  "fare_configuration_name": null,
  "pricing_scope": null,
  "base_fare_paise": 0,
  "distance_fare_paise": 0,
  "minimum_fare_paise": 0,
  "minimum_fare_adjustment_paise": 0,
  "waiting_charge_per_min_paise": 0,
  "free_waiting_minutes": 0,
  "cancellation_charge_paise": 0,
  "promo_code": null,
  "promo_discount_paise": 0,
  "promo_error": null,
  "estimated_fare_paise": 0
}
```

---

### `POST /rides/request` *(Passenger)*
Creates a new `RideRequest`, snapshots `fare_breakdown_snapshot`, logs `RideStatusHistory`, records destination in `passenger_recent_searches`, sets `expires_at` (`max(city_settings.request_expiry_seconds, 300)` in development / `120` in production), and broadcasts WebSocket `new_ride_offer` to all online approved captains in `city_id`.
- Rejects unserviceable locations or invalid promo codes with `400 Bad Request`.
- Rejects duplicate active bookings (`pending`, `searching`, `assigned`, `captain_arrived`, `in_progress`) with `409 Conflict`.

**Request:**
```json
{
  "pickup_latitude": 12.9750,
  "pickup_longitude": 77.6400,
  "pickup_address": "Indiranagar 100 Feet Road, Bengaluru",
  "destination_latitude": 12.9352,
  "destination_longitude": 77.6245,
  "destination_address": "Koramangala 4th Block, Bengaluru",
  "promo_code": "REISEN20"
}
```

**Response (`201 Created` — `RideRequestResponse`):**
```json
{
  "id": "990e8400-e29b-41d4-a716-446655440004",
  "ride_id": null,
  "passenger_id": "660e8400-e29b-41d4-a716-446655440001",
  "city_id": "11111111-1111-1111-1111-111111111111",
  "city_name": "Bengaluru",
  "pickup_zone_id": "33333333-3333-3333-3333-333333333333",
  "pickup_zone_name": "Indiranagar",
  "destination_zone_id": "44444444-4444-4444-4444-444444444444",
  "destination_zone_name": "Koramangala",
  "pickup_latitude": 12.9750,
  "pickup_longitude": 77.6400,
  "pickup_address": "Indiranagar 100 Feet Road, Bengaluru",
  "destination_latitude": 12.9352,
  "destination_longitude": 77.6245,
  "destination_address": "Koramangala 4th Block, Bengaluru",
  "estimated_distance_km": 5.4,
  "estimated_duration_minutes": 14,
  "estimated_fare_paise": 5056,
  "final_fare_paise": null,
  "fare_breakdown_snapshot": {
    "pricing_scope": "city",
    "fare_configuration_name": "Bengaluru Standard 2025",
    "base_fare_paise": 2000,
    "distance_fare_paise": 4320,
    "minimum_fare_paise": 2500,
    "minimum_fare_adjustment_paise": 0,
    "promo_code": "REISEN20",
    "promo_discount_paise": 1264,
    "estimated_fare_paise": 5056
  },
  "route_coordinates": [
    [12.9750, 77.6400],
    [12.9655, 77.6365],
    [12.9551, 77.6322],
    [12.9448, 77.6281],
    [12.9352, 77.6245]
  ],
  "status": "SEARCHING_CAPTAIN",
  "start_otp": null,
  "captain": null,
  "assigned_at": null,
  "captain_arrived_at": null,
  "ride_started_at": null,
  "ride_completed_at": null,
  "created_at": "2025-01-15T09:25:00Z",
  "expires_at": "2025-01-15T09:30:00Z"
}
```

> Once a captain accepts (`CAPTAIN_ASSIGNED`, `CAPTAIN_ARRIVING`, or `CAPTAIN_ARRIVED`), `GET /rides/requests/active` and `GET /rides/{id}` populate `ride_id`, `captain` (`id`, `full_name`, `mobile_number`, `rating_average`, `total_rides`, live `current_latitude`/`current_longitude`, `vehicle_registration`, `vehicle_make`, `vehicle_model`, `vehicle_color`), `assigned_at`, and—**strictly for the owning passenger**—the 4-digit `start_otp` read from Redis `ride_otp:{request_id}`.

---

### `GET /rides/requests/active` *(Passenger)*
Returns the passenger's active enriched `RideRequestResponse` if one exists in `REQUESTED`, `SEARCHING_CAPTAIN`, `CAPTAIN_ASSIGNED`, `CAPTAIN_ARRIVING`, `CAPTAIN_ARRIVED`, or `IN_PROGRESS`, or `null` when idle. Expired `pending`/`searching` requests are transitioned to `EXPIRED` automatically on check.

### `GET /rides/history?page=1&size=20&status_filter=all` *(Passenger)*
Returns paginated rides (`items`, `total`, `page`, `size`, `pages`). `status_filter` accepts `all`, `active`, `completed`, or `cancelled`.

**Response (`200 OK`):**
```json
{
  "items": [
    {
      "id": "990e8400-e29b-41d4-a716-446655440004",
      "ride_id": null,
      "status": "CANCELLED_BY_PASSENGER",
      "city_name": "Bengaluru",
      "pickup_zone_name": "Indiranagar",
      "destination_zone_name": "Koramangala",
      "pickup_address": "Indiranagar 100 Feet Road, Bengaluru",
      "destination_address": "Koramangala 4th Block, Bengaluru",
      "pickup_latitude": 12.975,
      "pickup_longitude": 77.64,
      "destination_latitude": 12.9352,
      "destination_longitude": 77.6245,
      "estimated_distance_km": 5.4,
      "actual_distance_km": null,
      "estimated_duration_minutes": 14,
      "actual_duration_minutes": null,
      "estimated_fare_paise": 5056,
      "final_fare_paise": null,
      "cancel_reason": "Booked wrong destination",
      "created_at": "2025-01-15T09:25:00Z",
      "ride_completed_at": null,
      "cancelled_at": "2025-01-15T09:27:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "size": 20,
  "pages": 1
}
```

### `GET /rides/{ride_or_request_id}` *(Passenger / Admin)*
Accepts either a `Ride.id` or `RideRequest.id` and returns full ride/request state (enforces ownership for passengers).

### `GET /rides/{ride_or_request_id}/receipt` *(Passenger / Admin)*
Returns the itemised fare receipt built from `FareBreakdown` (completed rides) or `RideRequest.fare_breakdown_snapshot`.

**Response (`200 OK`):**
```json
{
  "request_id": "990e8400-e29b-41d4-a716-446655440004",
  "ride_id": null,
  "status": "SEARCHING_CAPTAIN",
  "city_name": "Bengaluru",
  "pickup_address": "Indiranagar 100 Feet Road, Bengaluru",
  "destination_address": "Koramangala 4th Block, Bengaluru",
  "pickup_zone_name": "Indiranagar",
  "destination_zone_name": "Koramangala",
  "distance_km": 5.4,
  "duration_minutes": 14,
  "pricing_policy_name": "Bengaluru Standard 2025",
  "base_fare_paise": 2000,
  "distance_fare_paise": 4320,
  "waiting_fare_paise": 0,
  "minimum_fare_adjustment_paise": 0,
  "promo_discount_paise": 1264,
  "final_fare_paise": 5056,
  "currency": "INR",
  "payment_method": "Cash",
  "created_at": "2025-01-15T09:25:00Z",
  "ride_started_at": null,
  "ride_completed_at": null,
  "cancelled_at": null,
  "support_phone": "+91-9999999999",
  "support_email": "support@reisen.in"
}
```

### `POST /rides/{ride_or_request_id}/cancel` *(Passenger)*
Cancels either an unaccepted `RideRequest` (`pending` / `searching`) or an active `Ride` (`assigned` / `captain_arrived`). Blocks cancelling completed or already-cancelled rides (`400 Bad Request`).

**Request:**
```json
{
  "reason": "Change of plans"
}
```

**Response (`200 OK`):**
```json
{
  "message": "Ride cancelled",
  "request_id": "990e8400-e29b-41d4-a716-446655440004",
  "ride_id": null,
  "status": "CANCELLED_BY_PASSENGER"
}
```

### `POST /rides/{ride_or_request_id}/rate` *(Passenger)*
Submits a 1–5 star rating and optional comment for the Captain after a ride reaches `COMPLETED`. Rejects duplicate ratings with `409 Conflict` and updates `Captain.rating_average` / `Captain.rating_count`.

**Request:**
```json
{
  "score": 5,
  "comment": "Safe helmet provided and smooth riding"
}
```

**Response (`200 OK`):**
```json
{
  "message": "Rating submitted",
  "ride_id": "bb0e8400-e29b-41d4-a716-446655440010",
  "score": 5,
  "captain_rating_average": 4.91
}
```

---

## 10. Fare Configuration (`/api/v1/fare`)

| Method | Path | Permission | Description |
|---|---|---|---|
| `GET` | `/fare/configurations` | `require_admin` | List all fare configurations |
| `POST` | `/fare/configurations` | `fare.update` | Create fare configuration (`201 Created`) |
| `GET` | `/fare/configurations/{config_id}` | `require_admin` | Get fare configuration |
| `PUT` | `/fare/configurations/{config_id}` | `fare.update` | Update fare configuration |

---

## 11. Financial (`/api/v1/financial`)

| Method | Path | Permission | Description |
|---|---|---|---|
| `GET` | `/financial/summary?city_id=` | `require_admin` | Gross fare, commission, captain payout, dues, settled total, and today's metrics |
| `GET` | `/financial/ledger` | `require_admin` | Legacy list of ledger entries (`?entity_id=&skip=0&limit=50`) |
| `GET` | `/financial/ledger/entries` | `require_admin` | Paginated ledger (`?page=1&size=20&entity_type=&transaction_type=`) |
| `GET` | `/financial/cash-collections` | `require_admin` | Paginated cash collections (`?page=1&size=20`) with `captain_name` |
| `GET` | `/financial/commissions` | `require_admin` | List all `CommissionConfiguration` rows with `city_name` |
| `POST` | `/financial/commissions` | `commission.update` | Create versioned commission rule (`201 Created`; deactivates prior active config for scope) |
| `PUT` | `/financial/commissions/{config_id}` | `commission.update` | Update commission rule |
| `GET` | `/financial/captain-dues` | `require_admin` | List captains ordered by `outstanding_dues_paise` |
| `GET` | `/financial/settlements` | `require_admin` | Paginated settlements (`?page=1&size=20&status_filter=`) |
| `POST` | `/financial/settlements` | `settlement.manage` | Create manual settlement (`201 Created`) |
| `POST` | `/financial/settlements/generate` | `settlement.manage` | Aggregate captain collections/dues into pending `Settlement` (`201 Created`) |
| `POST` | `/financial/settlements/{settlement_id}/mark-paid` | `settlement.manage` | Mark settlement paid, create `Payment`, append `FinancialLedger(settlement)`, clear dues, notify captain |
| `GET` | `/financial/captains/{captain_id}/balance` | `require_admin` | Captain ledger balance, earnings, and dues |

**Example `GET /financial/summary` Response (`200 OK`):**
```json
{
  "total_gross_fare_paise": 542000,
  "total_commission_paise": 81300,
  "total_captain_payout_paise": 460700,
  "outstanding_captain_dues_paise": 12400,
  "settled_total_paise": 68900,
  "pending_settlements_count": 2,
  "collections_count": 98,
  "today_gross_fare_paise": 18500,
  "today_commission_paise": 2775
}
```

**Example `POST /financial/settlements/generate` & `POST /financial/settlements/{id}/mark-paid`:**
```json
// Generate request
{
  "captain_id": "cc0e8400-e29b-41d4-a716-446655440020",
  "adjustments_paise": 0,
  "notes": "Weekly commission settlement"
}

// Mark paid request
{
  "payment_method": "bank_transfer",
  "reference_number": "UTR-20250115-99182"
}
```

---

## 12. Support (`/api/v1/support`)

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/support/tickets` | Any user | Open support ticket (`201 Created`) |
| `GET` | `/support/tickets?status_filter=` | Any user | List own tickets (or all for admin) with `passenger_name` & `captain_name` |
| `GET` | `/support/tickets/{ticket_id}` | Owner / Admin | Get ticket + message thread (`is_internal_note=True` stripped for non-admins) |
| `PUT` | `/support/tickets/{ticket_id}` | `require_admin` | Update `status`, `priority`, or `assigned_to`, log `AdminActivityLog`, notify owner |
| `POST` | `/support/tickets/{ticket_id}/messages` | Owner / Admin | Append reply (`is_internal_note` honoured for admins only; public admin replies notify owner) |

---

## 13. Notifications (`/api/v1/notifications`)

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/notifications?skip=0&limit=20` | Any user | List user notifications (includes `metadata`) |
| `GET` | `/notifications/unread-count` | Any user | Return `{"unread_count": <int>}` |
| `PUT` | `/notifications/read-all` | Any user | Mark all unread notifications for current user as read |
| `PUT` | `/notifications/{notification_id}/read` | Any user | Mark a single notification as read |
| `POST` | `/notifications/broadcast` | `require_admin` | Broadcast in-app notification + WS `notification` (`{target: "all_passengers"|"all_captains"|"all_users", city_id?, subject, body}`) |

---

## 14. WebSocket Real-Time Channel (`WS /api/v1/ws`)

Real-time ride dispatch, status transitions, live GPS streaming, and captain approval updates run over a single authenticated WebSocket endpoint (`backend/app/api/v1/endpoints/ws.py` backed by `ws_manager` in `backend/app/websockets/manager.py`).

### Connection & Authentication
```text
ws://localhost:8000/api/v1/ws?token=<access_token>
```
- The server decodes the JWT (`type == "access"`) and verifies the user exists, `is_active = True`, and `deleted_at IS NULL`.
- Invalid, missing, or inactive tokens are accepted and immediately closed with WebSocket code **`4001`**.
- On success, the server immediately sends:
  ```json
  { "type": "connected", "user_id": "<uuid>", "user_type": "passenger | captain | admin" }
  ```

### Client → Server Messages

| Type | Sender | Payload | Server Behaviour |
|---|---|---|---|
| `ping` | Any client | `{"type": "ping"}` | Replies immediately with `{"type": "pong"}` (frontend sends every 25s) |
| `captain_location` | Captain | `{"type": "captain_location", "latitude": 12.9784, "longitude": 77.6408, "ride_id"?: "<uuid>"}` | Updates `Captain` GPS coordinates, writes `LocationUpdate` row, and forwards `captain_location` to the assigned passenger if on an active ride |

### Server → Client Push Events

| Event `type` | Recipients | Payload |
|---|---|---|
| `new_ride_offer` | Online approved captains in `city_id` | `{"type": "new_ride_offer", "request_id": "<uuid>", "city_id": "<uuid>"}` |
| `offer_taken` | Other online captains in `city_id` | `{"type": "offer_taken", "request_id": "<uuid>"}` |
| `ride_status_update` | Assigned Passenger + Captain | `{"type": "ride_status_update", "request_id": "<uuid>", "ride_id": "<uuid>|null", "status": "CAPTAIN_ASSIGNED|CAPTAIN_ARRIVING|CAPTAIN_ARRIVED|IN_PROGRESS|COMPLETED|CANCELLED_BY_PASSENGER|CANCELLED_BY_CAPTAIN|CANCELLED_BY_ADMIN"}` |
| `admin_ride_update` | Connected Admins | `{"type": "admin_ride_update", "request_id": "<uuid>", "ride_id": "<uuid>|null", "status": "..."}` |
| `captain_location` | Assigned Passenger | `{"type": "captain_location", "request_id": "<uuid>", "ride_id": "<uuid>", "latitude": 12.9784, "longitude": 77.6408}` |
| `captain_status_updated` | Captain | `{"type": "captain_status_updated", "captain_id": "<uuid>", "status": "approved|rejected|suspended"}` |
| `notification` | Target User(s) | `{"type": "notification", "id": "<uuid>", "subject": "...", "body": "...", "metadata": {...}, "created_at": "..."}` |

> **Horizontal Scaling**: `ConnectionManager` subscribes to Redis Pub/Sub channel `reisen:ws:events` with `origin = instance_id` deduplication so events fan out cleanly across multiple Uvicorn/Gunicorn workers (falling back gracefully to single-worker mode if Redis is offline).
