# System Architecture — Reisen

## 1. Overview

Reisen is built as a **modular monolith** — a single deployable FastAPI application divided into well-defined internal modules (auth, rides, fares, captains, admin). This architecture is pragmatic for an early-stage platform: it enables rapid iteration, simple local development, and straightforward deployment, while keeping module boundaries clean enough to extract individual services later if scaling demands it.

---

## 2. High-Level Component Map

```
┌─────────────────────────────────────────────────────────────┐
│                        CLIENT LAYER                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │  Passenger   │  │   Captain    │  │   Admin Panel    │  │
│  │  Next.js App │  │  Next.js App │  │   Next.js App    │  │
│  └──────┬───────┘  └──────┬───────┘  └────────┬─────────┘  │
└─────────┼─────────────────┼───────────────────┼────────────┘
          │  REST + WS       │  REST + WS         │  REST
          ▼                  ▼                    ▼
┌─────────────────────────────────────────────────────────────┐
│                      FASTAPI BACKEND                        │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  API Layer  (routers, request validation, auth deps) │   │
│  └───────────────────────┬──────────────────────────────┘   │
│  ┌───────────────────────▼──────────────────────────────┐   │
│  │  Service Layer  (business logic, orchestration)      │   │
│  └───────────────────────┬──────────────────────────────┘   │
│  ┌───────────────────────▼──────────────────────────────┐   │
│  │  Repository Layer  (DB queries, PostGIS ops)         │   │
│  └───────────────────────┬──────────────────────────────┘   │
│  ┌───────────────────────▼──────────────────────────────┐   │
│  │  Model Layer  (SQLAlchemy ORM, Alembic migrations)   │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                              │
│  ┌──────────────┐  ┌────────────────┐  ┌───────────────┐   │
│  │  WebSocket   │  │  Celery Tasks  │  │  Middleware   │   │
│  │  Manager     │  │  (async jobs)  │  │  (auth, CORS) │   │
│  └──────────────┘  └────────────────┘  └───────────────┘   │
└──────────────┬──────────────────────┬───────────────────────┘
               │                      │
      ┌────────▼───────┐    ┌─────────▼──────┐
      │  PostgreSQL 16  │    │   Redis 7      │
      │  + PostGIS 3.4  │    │  (cache/pubsub)│
      └─────────────────┘    └────────────────┘
```

---

## 3. Frontend Applications

All three frontends live in the same Next.js project, separated by route groups:

| Route Group | Audience | Key Pages |
|---|---|---|
| `(public)` | Anyone | Landing, login, OTP verification |
| `(passenger)` | Logged-in passengers | Home/booking, live tracking, ride history, profile |
| `(captain)` | Verified captains | Availability toggle, incoming ride alert, navigation, earnings |
| `(admin)` | Admin staff | City config, captain verification, ride ops, finance |

Shared state is managed with **Zustand** stores. API calls are made via a typed `lib/api.ts` client that wraps `fetch` with auth header injection and token refresh.

---

## 4. Backend Layer Breakdown

### 4.1 API Layer (`app/api/v1/endpoints/`)
FastAPI routers handle HTTP routing, path/query parameter validation, authentication dependency injection, and response serialisation. Routers are thin — they delegate all logic to the service layer.

### 4.2 Service Layer (`app/services/`)
Contains all business logic. Services are plain Python classes instantiated per request (or via DI). They orchestrate calls to repositories, external APIs (Google Maps, SMS), and Redis. No SQLAlchemy sessions leak into services; all DB access goes through repositories.

### 4.3 Repository Layer (`app/repositories/`)
Encapsulates every database query. Each repository maps to one or more related models. Repositories accept SQLAlchemy async sessions injected by FastAPI's dependency system. PostGIS spatial queries live here.

### 4.4 Model Layer (`app/models/`)
SQLAlchemy 2.0 declarative models with typed columns. All primary keys are UUIDs. Soft deletes use an `is_deleted` boolean + `deleted_at` timestamp. All models inherit from a `Base` that includes `created_at`, `updated_at`.

---

## 5. Real-Time Layer

```
Captain Browser
    │  Geolocation API (every 5 s)
    ▼
WebSocket /ws/captain/{captain_id}
    │
    ▼
ConnectionManager (in-process, Redis-backed for multi-process)
    │  PUBLISH location:{ride_id}
    ▼
Redis Pub/Sub
    │  SUBSCRIBE location:{ride_id}
    ▼
WebSocket /ws/passenger/{ride_id}
    │
    ▼
Passenger Browser (live map marker update)
```

Connection state (which captain/passenger is connected to which WebSocket worker) is tracked in Redis so that horizontal scaling to multiple uvicorn/gunicorn workers is possible without sticky sessions.

---

## 6. Geographic Layer

- **PostGIS** stores service zone boundaries as `GEOMETRY(POLYGON, 4326)` columns.
- `ST_Within(captain_location, zone.boundary)` determines whether a captain is operating within an active service zone.
- `ST_Distance` / `ST_DWithin` queries find captains within a configurable radius for assignment.
- **Google Maps Directions API** (server-side) calculates the route distance and ETA used in fare computation.
- **Google Maps Distance Matrix API** (server-side) is used for multi-captain proximity scoring during assignment.

---

## 7. Authentication Flow

See [`AUTHENTICATION_AND_PERMISSIONS.md`](AUTHENTICATION_AND_PERMISSIONS.md) for the full specification. Summary:

1. **Passengers & Captains**: Mobile number → OTP SMS → verify → receive JWT pair.
2. **Admins**: Email + password → TOTP MFA → receive JWT pair.
3. All protected endpoints require a valid `Authorization: Bearer <access_token>` header.
4. The access token expires in **15 minutes**; a refresh token (httpOnly cookie, 7 days) issues a new pair.
5. RBAC is enforced via FastAPI dependencies that inspect the token's `roles` and `permissions` claims.

---

## 8. File Storage Strategy

| Environment | Strategy |
|---|---|
| Development | Local filesystem (`UPLOAD_DIR` from `.env`) |
| Production | Object storage (e.g. Google Cloud Storage or AWS S3) |

Captain documents (licence, Aadhaar, vehicle RC) are uploaded as multipart/form-data, stored with a UUID filename, and the path is recorded in the `CaptainDocuments` / `VehicleDocuments` tables. Files are served through a signed URL endpoint in production.

---

## 9. Key Design Decisions

| Decision | Rationale |
|---|---|
| **Modular monolith over microservices** | Lower operational overhead at launch; clean module boundaries allow future extraction |
| **UUID primary keys** | Avoids enumeration attacks; safe to expose in URLs; globally unique across tables |
| **Async SQLAlchemy + asyncpg** | Non-blocking DB I/O matches FastAPI's async model; essential for WebSocket workloads |
| **Soft deletes** | Ride and financial records must never be hard-deleted for audit and dispute resolution |
| **Pydantic v2 schemas** | Strict type validation at API boundary; separate request/response schemas avoid ORM leakage |
| **Repository pattern** | Keeps services testable (mock repositories); isolates query logic from business logic |
| **Redis for pub/sub and OTP** | In-memory speed for time-sensitive location data; OTP TTL managed natively by Redis EXPIRE |
| **Alembic for migrations** | Version-controlled schema changes; supports both auto-generation and hand-written migrations |

---

## 10. Scalability Path

The modular monolith is designed to be decomposed into microservices at clear seams:

1. **Location Service** — WebSocket servers + Redis pub/sub extracted first; highest write volume.
2. **Ride Assignment Service** — Stateless workers that consume from a Redis queue.
3. **Notification Service** — Async Celery workers already isolated in `app/tasks/`.
4. **Finance Service** — Ledger and settlement logic isolated in a separate DB schema.

Each module uses only its own models and repositories. Cross-module calls go through service interfaces, not direct model access, making the eventual extraction a matter of wrapping those interfaces in gRPC or HTTP clients.

---

## 11. External Integrations

| Integration | Purpose | Implementation |
|---|---|---|
| **Google Maps Places API** | Pickup/drop autocomplete (browser) | Frontend — restricted API key |
| **Google Maps Geocoding API** | Lat/lng → human address | Backend service |
| **Google Maps Directions API** | Route, distance, duration for fare | Backend service (server key) |
| **Google Maps Distance Matrix** | Multi-captain proximity ranking | Backend — assignment engine |
| **SMS OTP Provider** | OTP delivery (MSG91 / Twilio / Fast2SMS) | Pluggable `SMSProvider` interface |
| **Firebase Cloud Messaging** | Push notifications to captain/passenger apps | `app/tasks/notifications.py` |
| **TOTP (pyotp)** | Admin MFA | Backend — `app/core/security.py` |
