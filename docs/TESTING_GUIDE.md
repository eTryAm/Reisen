# Testing Guide — Reisen

## 1. Testing Philosophy & Pyramid

| Layer | Framework | Location | Purpose |
|---|---|---|---|
| **Backend Unit** | `pytest` + `pytest-asyncio` | `backend/tests/unit/` | Pure business logic (fare formulas, commission math, state machine rules, JWT/OTP helpers) with mocked repositories |
| **Backend Integration** | `pytest` + `httpx.AsyncClient` | `backend/tests/integration/` | FastAPI endpoints against a real PostgreSQL+PostGIS test DB and Redis |
| **Backend E2E** | `pytest` + WebSocket test client | `backend/tests/e2e/` | Multi-step workflows (OTP login → ride request → captain match → OTP ride start → completion → ledger entry) |
| **Frontend E2E** | `Playwright` | `frontend/tests/e2e/` | Browser flows across Passenger, Captain, and Admin route groups |

---

## 2. Backend Tests (`pytest`)

### 2.1 Test Database Modes (Fast SQLite Spatial UDFs vs Live PostgreSQL+PostGIS)

`backend/tests/conftest.py` supports two test database modes:

1. **Default — In-memory SQLite with Shapely-backed Spatial UDFs (Zero-Setup, Fast CI)**:
   - GeoAlchemy2 issues SpatiaLite DDL functions (`RecoverGeometryColumn`, `DiscardGeometryColumn`, `CreateSpatialIndex`, `DisableSpatialIndex`, `CheckSpatialIndex`) during `Base.metadata.create_all`. `conftest.py` registers no-op SQLite connection hooks for those DDL calls so schema creation succeeds cleanly.
   - Real **Shapely-backed SQLite UDFs** are registered for `ST_GeomFromEWKT`, `ST_Contains`, `ST_Within`, `ST_IsValid`, `ST_AsGeoJSON`, `ST_SetSRID`, and `ST_MakePoint`. This allows full PostGIS SQLAlchemy queries (`check-coverage`, `validate-trip`, `captain-availability`) to execute accurately in-memory without a running Postgres server.
2. **Live PostgreSQL + PostGIS Mode (`TEST_POSTGRES_URL`)**:
   - Set `TEST_POSTGRES_URL=postgresql+asyncpg://reisen:reisen_dev_pass@localhost:5432/reisen_test_db` to run the entire integration suite against real PostGIS 3.4 and PostgreSQL enums/GIST indexes.

```sql
CREATE DATABASE reisen_test_db OWNER reisen;
\c reisen_test_db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
```

Use a dedicated Redis DB index (e.g. `redis://localhost:6379/1`) or an in-memory fake Redis fixture in `conftest.py` for unit/integration runs.

### 2.2 Test Environment Variables
Create `backend/.env.test` (never commit secrets; use local test values):

```env
ENVIRONMENT=testing
SECRET_KEY=test-secret-key-at-least-64-chars-long-for-local-testing-only-123456
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

DATABASE_URL=postgresql+asyncpg://reisen:reisen_dev_pass@localhost:5432/reisen_test_db
SYNC_DATABASE_URL=postgresql://reisen:reisen_dev_pass@localhost:5432/reisen_test_db
REDIS_URL=redis://localhost:6379/1

SMS_PROVIDER=development
GOOGLE_MAPS_API_KEY=mock-maps-key
OTP_EXPIRE_MINUTES=10
OTP_MAX_ATTEMPTS=3
OTP_RATE_LIMIT_PER_HOUR=100
CORS_ORIGINS=http://localhost:3000
```

External APIs (Google Maps Directions/Distance Matrix, SMS provider) are mocked in tests using `unittest.mock` / `respx` so tests are deterministic, offline-safe, and incur zero API billing.

### 2.3 What Is Tested

- **Auth & RBAC (`tests/unit/test_security.py`)**: Password hashing, OTP generation/verification, JWT creation/decoding, TOTP MFA verification.
- **Geo & Polygon Logic (`tests/unit/test_geo.py`)**: Polygon validation (`<3` points rejected, self-intersecting bowtie polygons rejected, out-of-bounds `[lng, lat]` rejected, auto-closing ring), EWKT/WKB/GeoJSON conversion, operating hours including overnight windows & IANA timezones, haversine distance calculation.
- **Geographic Management & City Isolation (`tests/integration/test_geographic_management.py`)**:
  - New cities start `is_active=False`, `is_operationally_authorized=False`, with default `CitySettings` and 7 unverified `ComplianceRecord` rows.
  - Public `GET /api/v1/cities` excludes unauthorized or inactive cities.
  - Compliance gate blocks `/authorize` and `is_active=True` with `HTTP 400` until all required records are compliant and non-expired; expired records block authorization.
  - **City Admin isolation**: City Admin assigned to City A can manage City A, but receives `HTTP 403 Forbidden` on City B (`PUT /cities/{B}`, `POST /zones`, compliance updates, performance) and only sees City A in `GET /admin/cities`.
  - Service zone CRUD, polygon reshaping, soft delete, `check-coverage` (inside, outside, pickup/dropoff restrictions, operating hours), `validate-trip` (valid, outside zone, inter-city rejected, inter-zone rules), and `captain-availability` by zone.
  - Fare & commission policy versioning (`effective_until` closed on old row, historical records preserved).
  - Maps endpoints (`GET /api/v1/maps/status`, dev fallback autocomplete/reverse-geocode/directions).
  - `AdminActivityLog` entries recorded for city create, compliance verify, authorize, and zone changes.
- **Fare Engine (`tests/unit/test_fare.py`)**: Base + distance + waiting + minimum fare floor, promo discounts.

### 2.4 Alembic Offline SQL Verification
Before deploying or committing schema changes, verify that Alembic renders valid PostgreSQL + PostGIS DDL with zero errors:

```bash
cd backend
alembic upgrade head --sql
```

### 2.5 Running Backend Tests

```bash
cd backend

# Run all tests
pytest

# Run by tier
pytest tests/unit/
pytest tests/integration/
pytest tests/e2e/

# Run with coverage report
pytest --cov=app --cov-report=term-missing --cov-report=html
```

---

## 3. Frontend Tests (`Playwright`)

### 3.1 Setup
```bash
cd frontend
pnpm exec playwright install
```

### 3.2 What Is Tested
- **Passenger flow**: Login via OTP (dev mode), enter pickup/drop, view fare estimate, book ride, watch live status & map updates, view receipt.
- **Captain flow**: Login via OTP, toggle online status, accept incoming ride offer, enter ride-start OTP, complete ride, view earnings summary.
- **Admin flow**: Email + password + TOTP login, approve/reject captain KYC documents, create/edit service zone and fare config, verify city-scoped isolation.

### 3.3 Running Frontend Tests

```bash
cd frontend

# Run headless across configured browsers
pnpm exec playwright test

# Run with interactive UI
pnpm exec playwright test --ui

# View HTML report after a run
pnpm exec playwright show-report
```

---

## 4. Running the Full Test Suite

Before merging any PR:

```bash
# 1. Backend lint & type check
cd backend
ruff check app tests
mypy app

# 2. Backend full test suite with coverage
pytest --cov=app --cov-fail-under=80

# 3. Frontend lint, type check & Playwright suite
cd ../frontend
pnpm lint
pnpm tsc --noEmit
pnpm exec playwright test
```

---

## 5. Coverage Targets

| Scope | Minimum Coverage | Target |
|---|---|---|
| Overall backend (`app/`) | 80% | 85%+ |
| Core financial & fare logic (`services/fare*`, `services/ledger*`, `services/settlement*`) | 95% | 100% |
| Auth, JWT, & RBAC (`core/security.py`, `services/auth*`) | 95% | 100% |
| Ride state machine & assignment engine | 90% | 95%+ |
| Critical frontend user journeys (Playwright E2E) | 100% of happy + key failure paths | — |

---

## 6. Local Manual End-to-End Testing (Real-Time Rides & Minimal Captain Onboarding)

### 6.1 Start Infrastructure & Services

From the workspace root (`c:\Users\dell\OneDrive\Desktop\Reisen`):

```powershell
# 1. Start PostgreSQL (PostGIS on port 5433) + Redis (port 6379)
docker compose -f docker/docker-compose.dev.yml up -d

# 2. Run Alembic migrations & dev seed
cd backend
alembic upgrade head
python -m scripts.seed_dev

# 3. Start FastAPI backend (port 8000, supports WebSockets /api/v1/ws)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 4. In a second terminal, start Next.js frontend (port 3000)
cd frontend
npm run dev
```

Verify readiness before opening browsers:
- Backend health: `http://127.0.0.1:8000/health/ready` → `{"status":"ok","database":"ok","redis":"ok"}`
- Frontend home: `http://localhost:3000`

> **Important Browser Isolation Note**: Access tokens are stored in browser `localStorage`. To test Passenger, Captain, and Admin simultaneously on the same machine, use **separate browser profiles or Incognito/Private windows** (one window for Passenger, one for Captain, one for Admin).

---

### 6.2 Scenario A — Real-Time Ride Booking, Accepting & Full Trip Lifecycle

Use **seeded Captain Vikram Nair** (already approved for Bengaluru):

1. **Captain Window (Browser Profile A / Normal Window)**:
   - Open `http://localhost:3000/auth/captain`
   - Enter mobile: `9000000010` → click **Get OTP** → fill the shown `Dev OTP` (`123456`) → click **Verify & Open Dashboard**
   - Confirm badge shows **Socket Connected** (`WS /api/v1/ws`)
   - Toggle the **Duty Switch** to **Online & Accepting Rides**
2. **Passenger Window (Browser Profile B / Incognito Window)**:
   - Open `http://localhost:3000/auth/passenger`
   - Enter any valid 10-digit Indian mobile (e.g., `9876543210`) → click **Get OTP** → fill `123456` → **Verify**
   - Default city is **Bengaluru** and default pickup is inside **Indiranagar** (`12.9784, 77.6408`)
   - Type `Koramangala` in **Where to?** and pick **Koramangala 4th Block, Bengaluru, Karnataka**
   - Verify the **Live** WebSocket badge is green and click **Confirm Bike Ride**
3. **Verify Real-Time Offer Push & Accept**:
   - Without refreshing, **Captain Window** immediately displays a toast + incoming `OfferCard` with fare, route, and countdown
   - Click **Accept Ride** in **Captain Window**
   - Without refreshing, **Passenger Window** immediately transitions from **Finding captain...** to **Captain assigned** with Vikram Nair's bike details (`KA-03-MN-4829`) and a **4-digit Start-Ride PIN**
4. **Verify Real-Time Lifecycle (Arriving → Arrived → Start → Complete)**:
   - Click **On the Way to Pickup** → **Passenger Window** updates to **Captain on the way**
   - Click **Mark Arrived at Pickup** → **Passenger Window** updates to **Captain arrived**
   - Enter the **4-digit Start-Ride PIN** shown in the Passenger Window and click **Verify PIN & Start Ride** → **Passenger Window** updates to **On the way** (`IN_PROGRESS`)
   - Click **Complete Ride** → **Passenger Window** immediately opens the **Ride Completed! & Rate your Captain** modal while Captain earnings update
5. **Verify Real-Time Search Cancellation**:
   - Book another ride in **Passenger Window** → wait for **OfferCard** to appear in **Captain Window** → click **Cancel Ride Request** in **Passenger Window** → the offer disappears immediately from **Captain Window**

---

### 6.3 Scenario B — New Captain Minimal Onboarding & Admin Approval

1. **Captain Signup (New Phone)**:
   - Open `http://localhost:3000/auth/captain` in a fresh browser profile/Incognito window
   - Sign up with a new 10-digit number (e.g., `9876500099`, OTP `123456`)
   - On `/captain`, you will see the **Complete Captain Onboarding to Go Online** checklist (`pending_verification`)
2. **Complete Profile, Bike & Minimal KYC (Only 1 Document)**:
   - Go to `/captain/profile`:
     - Fill **Full Name**, select **Operating City** (`Bengaluru`), click **Save Profile & City**
     - Fill **Registered Two-Wheeler** details (`KA-05-AB-1234`, `Honda`, `Activa`, `Black`, `2024`), click **Save Vehicle Details**
   - Click **Open Minimal KYC** (`/captain/documents`):
     - Minimal Verification Mode requires only **1 document**: **Driving Licence (Required — Minimal KYC)** (the other 9 optional KYC/vehicle slots are collapsed)
     - Upload any small image (`.jpg`/`.png`) or `.pdf` file
3. **Admin Approval & Live Unblock**:
   - Open `http://localhost:3000/auth/admin` in an Admin browser window
   - Email: `admin@reisen.in` | Password: `Admin@Reisen123`
   - Generate 6-digit TOTP code in PowerShell / Python:
     ```powershell
     python -c "import pyotp; print(pyotp.TOTP('JBSWY3DPEHPK3PXP').now())"
     ```
   - Go to **Captains** (`/admin/captains`), ensure top-right **City Scope** is **All Cities** (or **Bengaluru**)
   - Click **Approve** on the new captain (approving automatically marks any submitted minimal KYC docs as `approved` too)
   - Without refreshing, the **Captain Window** (`/captain`) updates live via WebSocket to **Approved** — toggle **Online** to start accepting rides!
