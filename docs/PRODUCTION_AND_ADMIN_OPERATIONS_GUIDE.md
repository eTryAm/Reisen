# Production Readiness & Admin Operations Guide (Milestones 6–9)

This guide walks through **Milestones 6 through 9**, covering horizontal WebSocket scaling with Redis Pub/Sub, the financial ledger & settlement engine, the full Admin Control Portal, pluggable SMS OTP delivery, and the production Docker + Nginx deployment stack.

---

## 1. What Is Being Implemented?

Milestones 6–9 complete Reisen's operational, financial, and production deployment layers:

1. **M6 — Redis Pub/Sub Cross-Worker WebSockets & Admin Live Control**:
   - `ConnectionManager` (`backend/app/websockets/manager.py`) connects to Redis Pub/Sub channel `reisen:ws:events` during FastAPI's `lifespan` (skipped when `ENVIRONMENT=testing`, failing gracefully to single-worker mode if Redis is unreachable).
   - Every outgoing WebSocket message carries `origin = instance_id` so multi-worker Uvicorn/Gunicorn processes broadcast across workers without echoing duplicates back to the originating worker.
   - `broadcast_to_admins()` streams `admin_ride_update` events to connected admin sessions, while `POST /api/v1/admin/rides/{ride_or_request_id}/cancel` enables emergency ride cancellations that free the captain, clear cached OTPs, and update all parties live.
2. **M7 — Financial System (`/api/v1/financial/*`, `/api/v1/fare/*`)**:
   - Real-time platform financial summary (`GET /financial/summary`), paginated double-entry `FinancialLedger` explorer (`GET /financial/ledger/entries`), `CashCollection` audit log (`GET /financial/cash-collections`), versioned `CommissionConfiguration` rules (`GET/POST/PUT /financial/commissions`), captain outstanding dues (`GET /financial/captain-dues`), and a two-step settlement workflow (`POST /financial/settlements/generate` → `POST /financial/settlements/{id}/mark-paid`).
3. **M8 — Admin Control Portal & Cross-Portal Communication**:
   - **Passengers** (`/admin/passengers`): Search/filter passengers and block/unblock accounts with audit-logged reasons.
   - **Fare & Commissions** (`/admin/fare`): Manage city/zone `FareConfiguration` and `CommissionConfiguration` policies.
   - **Promotions** (`/admin/promotions`): Create and toggle `fixed` or `percentage` promo codes with caps and city scopes (`409` on duplicate codes).
   - **Support Threads** (`/admin/support`, plus `SupportTicketsSection` in Passenger & Captain ride history): Full ticket threads with `is_internal_note` hidden from non-admins and automatic `Notification` + WS `notification` alerts on admin replies/status updates.
   - **Notifications** (`/admin/notifications`, plus `NotificationBell` across all three headers): Unread badge, mark-read/read-all, and targeted admin broadcasts (`all_passengers`, `all_captains`, `all_users`).
   - **Roles, Audit & Reporting** (`/admin/roles`): Per-city operational/financial overview, one-click CSV export (`GET /admin/reports/export.csv`), RBAC roles/admin directory, and `AdminActivityLog` viewer.
4. **M9 — Production Hardening, Pluggable SMS OTP & Docker Stack**:
   - Pluggable `SMSProvider` (`development`, `twilio`, `msg91`, `fast2sms`) failing closed with `HTTP 503` if misconfigured or if `development` is selected in production.
   - `dev_otp` is stripped from `/auth/*/request-otp` responses outside `ENVIRONMENT=development` + `SMS_PROVIDER=development`, and the frontend never hardcodes `"123456"`.
   - `SecurityHeadersMiddleware`, `GET /health/ready` (checking PostgreSQL, Redis, SMS, and Maps), Next.js `output: "standalone"`, Nginx WebSocket + rate-limiting proxy, and `docker/docker-compose.prod.yml`.

---

## 2. Why Is It Necessary?

- **Multi-Worker WebSockets Need Shared State**: In production, a single Python process cannot handle high concurrent load or utilize multi-core CPUs. Without Redis Pub/Sub, a passenger connected to Worker 1 would never receive a `ride_status_update` triggered by a captain's HTTP request hitting Worker 2.
- **Immutable Accounting Prevents Revenue Leakage**: Cash-first Indian bike rides mean captains collect cash directly from passengers and owe the platform its commission. Tracking `CashCollection`, running-balance `FinancialLedger` entries, and `Settlement` records ensures full financial reconciliation.
- **Fail-Closed Security Prevents Production Accidents**: Hardcoded dev OTPs (`"123456"`) or silently succeeding SMS mocks in production create critical account-takeover and operational risks. Failing closed with `HTTP 503` guarantees misconfigurations are caught before users are affected.

---

## 3. Which Technologies Are Involved?

| Component | Technology | Role |
|---|---|---|
| **Cross-Worker Messaging** | `redis.asyncio` Pub/Sub (`reisen:ws:events`) | Fan-out of `ride_status_update`, `admin_ride_update`, `notification`, and `captain_location` across Uvicorn workers |
| **Pluggable OTP Transport** | `httpx.AsyncClient` (`app/services/otp_service.py`) | Async REST calls to Twilio, MSG91, or Fast2SMS with fail-closed validation |
| **Security & Probes** | Starlette `BaseHTTPMiddleware`, SQLAlchemy `SELECT 1`, Redis `PING` | Injects security headers (`X-Frame-Options`, `HSTS`, etc.) and exposes `/health/ready` |
| **Frontend Packaging** | Next.js `output: "standalone"` + Node 20 Alpine | Minimal self-contained production container image (`server.js`) |
| **Reverse Proxy** | Nginx 1.27 (`docker/nginx/nginx.conf`) | Rate limits `/api/v1/auth/` & `/api/`, upgrades WebSockets at `/api/v1/ws`, serves frontend & TLS |
| **Orchestration** | Docker Compose (`docker/docker-compose.prod.yml`) | Runs `postgres` (PostGIS), `redis` (AOF + auth), one-shot `migrate`, `backend`, `frontend`, and `nginx` |

---

## 4. How Do the Frontend and Backend Communicate?

- **Real-Time Notifications & Live Admin Ops**:
  - When an admin cancels a ride (`POST /admin/rides/{id}/cancel`), replies to a ticket, broadcasts a notification, or marks a settlement paid, the backend persists the database changes and publishes to `ws_manager`.
  - Connected `useReisenSocket` clients receive `admin_ride_update` or `notification` and immediately invalidate React Query keys (`["admin", "rides"]`, `["admin", "stats"]`, `["notifications"]`, `["notifications", "unread-count"]`).
- **Dynamic Dev OTP vs Production OTP**:
  - On `/auth/passenger` and `/auth/captain`, `requestOTP.mutateAsync()` reads `res.dev_otp`.
  - When `SMS_PROVIDER=development` and `ENVIRONMENT=development`, `dev_otp` is returned and the UI renders a dev notice with a one-click **"Fill {devOtp}"** button.
  - In production (or when using Twilio/MSG91/Fast2SMS), `dev_otp` is `null` and no dev helper box appears — the user enters the OTP received on their phone.

---

## 5. How Is the Database Involved?

- **`financial_ledger` & `payments`**: Marking a settlement paid (`POST /financial/settlements/{id}/mark-paid`) updates `settlements.status = 'paid'`, inserts a `payments` row (`status='completed'`), appends a `FinancialLedger(settlement)` credit entry, reduces `captains.outstanding_dues_paise` (floored at `0`), writes an `AdminActivityLog`, and creates a `Notification` for the captain.
- **`support_tickets` & `ticket_messages`**: Internal ops notes (`is_internal_note=True`) are stored alongside public replies and stripped by `GET /support/tickets/{id}` whenever the caller is not an admin.
- **`promotions` & `notifications`**: Promo codes enforce unique uppercase codes (`409 Conflict` on duplicate); targeted notifications insert `Notification` rows per recipient and push live WS alerts.

---

## 6. Important Code Files

### Backend (`backend/`)
- `app/websockets/manager.py` — Redis Pub/Sub `reisen:ws:events` listener/publisher + `broadcast_to_admins`
- `app/main.py` — `SecurityHeadersMiddleware`, `lifespan` Redis hooks, `/health/ready`
- `app/services/otp_service.py` & `app/core/config.py` — `SMSProvider` implementations + provider env vars
- `app/services/notification_service.py` — `create_and_push_notification()`
- `app/api/v1/endpoints/financial.py` — Summary, paginated ledger, cash collections, commissions, captain dues, settlement generate/mark-paid
- `app/api/v1/endpoints/support.py` — Ownership-enforced ticket threads, internal notes, owner notifications
- `app/api/v1/endpoints/notifications.py` — Unread count, read-all, admin broadcast
- `app/api/v1/endpoints/admin.py` — Emergency ride cancel, passenger list/block/unblock, promotions CRUD, reports overview & CSV export
- `tests/integration/test_m6_to_m9_platform.py` — End-to-end M6–M9 integration tests

### Frontend (`frontend/src/`) & Deployment (`docker/`)
- `next.config.ts` — `output: "standalone"`
- `hooks/usePlatform.ts` & `hooks/useReisenSocket.ts` — Typed M6–M9 React Query hooks + `admin_ride_update`/`notification` invalidation
- `components/shared/NotificationBell.tsx` & `components/shared/SupportTicketsSection.tsx` — Cross-portal notification bell & ticket thread modal
- `app/(public)/auth/{passenger,captain}/page.tsx` — Dynamic `dev_otp` handling (no hardcoded `"123456"`)
- `app/(admin)/admin/{passengers,fare,ledger,settlements,promotions,support,notifications,roles,rides}/page.tsx` — Complete Admin Control Portal
- `docker/Dockerfile.backend`, `docker/Dockerfile.frontend`, `docker/nginx/nginx.conf`, `docker/docker-compose.prod.yml`, `.env.production.example`

---

## 7. Switching from Dev OTP to Production SMS & Deploying via Docker

### A. Switching from Local Dev OTP to Real SMS in Production
1. **Local Dev Mode**: In `backend/.env`, set `ENVIRONMENT=development` and `SMS_PROVIDER=development`. The backend logs OTPs and returns `dev_otp` for the UI's one-click **"Fill {devOtp}"** helper.
2. **Production Mode**: In `.env.production`, set `ENVIRONMENT=production` and choose one of the three supported providers:
   - **MSG91**: `SMS_PROVIDER=msg91`, `MSG91_AUTH_KEY=<key>`, `MSG91_TEMPLATE_ID=<dlt-approved-template-id>` (falls back to `SMS_API_KEY` if `MSG91_AUTH_KEY` is blank).
   - **Twilio**: `SMS_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID=<sid>`, `TWILIO_AUTH_TOKEN=<token>`, `TWILIO_FROM_NUMBER=+1...` (falls back to `SMS_API_KEY` for token).
   - **Fast2SMS**: `SMS_PROVIDER=fast2sms`, `FAST2SMS_API_KEY=<key>` (falls back to `SMS_API_KEY`).
3. Ensure `CORS_ORIGINS`, `NEXT_PUBLIC_API_URL`, and `NEXT_PUBLIC_WS_URL` match your public HTTPS domain (e.g. `https://app.reisen.in` and `wss://app.reisen.in`).

### B. Production Deployment with Docker Compose
```bash
# 1. Create production env file from template and fill in all secrets
cp .env.production.example .env.production

# 2. Build and launch Postgres+PostGIS, Redis, DB migrations, Backend, Frontend & Nginx
docker compose -f docker/docker-compose.prod.yml --env-file .env.production up -d --build

# 3. Seed RBAC roles/permissions (& optionally create initial Super Admin)
docker compose -f docker/docker-compose.prod.yml --env-file .env.production exec backend python -m scripts.bootstrap_prod

# 4. Verify readiness probe through Nginx
curl -f http://localhost/health/ready
```

### C. Running M6–M9 Automated Tests
```bash
cd backend
python -m pytest tests/integration/test_m6_to_m9_platform.py -v
```
```bash
cd frontend
npx tsc --noEmit && npm run lint && npm run build
```

---

## 8. Common Errors & How to Resolve Them

| Error / Symptom | Root Cause | Resolution |
|---|---|---|
| **`503 Service Unavailable`: `"SMS_PROVIDER=development is forbidden in production"`** | `ENVIRONMENT=production` while `SMS_PROVIDER=development` | Set `SMS_PROVIDER` to `twilio`, `msg91`, or `fast2sms` and supply valid provider credentials in `.env.production`. |
| **`503 Service Unavailable`: `"MSG91 / Twilio / Fast2SMS provider is not configured"`** | Missing provider credentials or placeholder `not-needed-in-dev` left in env | Provide `MSG91_AUTH_KEY` + `MSG91_TEMPLATE_ID`, `TWILIO_*`, or `FAST2SMS_API_KEY`. |
| **WebSocket drops or fails through Nginx (`400` / `502`)** | Missing `Upgrade` / `Connection` headers or short proxy timeout | Use `docker/nginx/nginx.conf`, which sets `proxy_http_version 1.1`, `Upgrade`, `Connection $connection_upgrade`, and `3600s` timeouts on `/api/v1/ws`. |
| **Duplicate WebSocket messages across workers** | Multiple workers publishing without deduplication | Handled automatically by `ConnectionManager.instance_id` check in `_pubsub_loop`; ensure all workers share the same `REDIS_URL`. |
| **Frontend `next build` fails inside Docker** | Missing `NEXT_PUBLIC_*` build args or `output: "standalone"` disabled | Pass `NEXT_PUBLIC_*` via `docker-compose.prod.yml` `build.args` and keep `output: "standalone"` in `frontend/next.config.ts`. |
| **`409 Conflict` when creating a promotion** | Promo `code` (case-insensitive) already exists in `promotions` | Choose a unique promo code or edit the existing promotion via `PUT /api/v1/admin/promotions/{id}`. |
