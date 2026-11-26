# 🚴 Reisen — Bike-Only Ride-Hailing for Indian Cities

Reisen (German: *to travel*) is a production-grade, bike-only ride-hailing platform built specifically for the density and traffic patterns of Indian cities. It connects passengers with verified bike captains for fast, affordable, last-mile connectivity.

---

## 🏗 Tech Stack

| Layer | Technology |
|---|---|
| **Backend API** | Python 3.12 · FastAPI · SQLAlchemy (async) · Alembic |
| **Database** | PostgreSQL 16 + PostGIS 3.4 |
| **Cache / Pub-Sub** | Redis 7 |
| **Real-time** | WebSockets (native FastAPI) |
| **Frontend** | Next.js 15 (App Router) · TypeScript · Tailwind CSS · Leaflet |
| **Maps** | OpenStreetMap (Leaflet · Geoapify Geocoding · OpenRouteService v2 Routing) |
| **Auth** | JWT (access + refresh tokens) · OTP (`disabled` until DLT + SMS creds) · TOTP MFA for admins |
| **Task Queue** | Celery + Redis (background jobs) |
| **Containerisation** | Docker · Docker Compose |
| **Testing** | pytest · httpx · Playwright |

---

## 🚀 Quick Start

### Prerequisites

- Python 3.12+
- Node.js 20+ and pnpm 9+
- PostgreSQL 16 with PostGIS extension
- Redis 7
- Docker & Docker Compose (optional but recommended)

### 1. Clone & configure

```bash
git clone https://github.com/your-org/reisen.git
cd reisen
```

### 2. Backend setup

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — set DATABASE_URL, REDIS_URL, SECRET_KEY, GEOAPIFY_API_KEY, OPENROUTESERVICE_API_KEY, MAP_TILE_URL

# Run database migrations
alembic upgrade head

# Start the development server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API docs (Swagger UI): `http://localhost:8000/api/docs`  
Full API Reference: [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md)

To seed local development roles, admins, and sample cities (Bengaluru, Hyderabad, Jaipur):

```bash
python -m scripts.seed_dev
```

### 3. Frontend setup

```bash
cd frontend

# Install dependencies
pnpm install

# Configure environment
cp .env.local.example .env.local
# Edit .env.local — set NEXT_PUBLIC_API_URL, NEXT_PUBLIC_WS_URL, NEXT_PUBLIC_MAP_TILE_URL

# Start development server
pnpm dev
```

Passenger app: `http://localhost:3000` (`/ride`, `/ride/history`, `/profile`)  
Captain app: `http://localhost:3000/captain` (`/captain`, `/captain/rides`, `/captain/earnings`, `/captain/documents`, `/captain/profile`)  
Admin panel: `http://localhost:3000/admin` (`/admin`, `/admin/rides`, `/admin/cities`, `/admin/zones`, `/admin/captains`, `/admin/passengers`, `/admin/fare`, `/admin/ledger`, `/admin/settlements`, `/admin/promotions`, `/admin/support`, `/admin/notifications`, `/admin/roles`)

### 4. Docker Compose (recommended for local dev)

```bash
# From project root
docker compose -f docker/docker-compose.dev.yml up -d
```

This starts PostgreSQL+PostGIS, Redis, the FastAPI backend, and the Next.js frontend in one command.

---

## 📂 Folder Structure

```
reisen/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/   # Route handlers (FastAPI routers)
│   │   ├── core/               # Config, security, middleware
│   │   ├── models/             # SQLAlchemy ORM models
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   ├── services/           # Business logic layer
│   │   ├── repositories/       # Database access layer
│   │   ├── utils/              # Helpers (OTP, geo, formatting)
│   │   ├── websockets/         # WebSocket connection managers
│   │   └── tasks/              # Celery background tasks
│   ├── alembic/                # Database migrations
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── e2e/
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── (passenger)/    # Passenger-facing pages
│   │   │   ├── (captain)/      # Captain-facing pages
│   │   │   ├── (admin)/        # Admin panel pages
│   │   │   └── (public)/       # Public pages (login, landing)
│   │   ├── components/
│   │   │   ├── ui/             # Reusable UI primitives
│   │   │   ├── maps/           # Map components
│   │   │   └── shared/         # Cross-app shared components
│   │   ├── lib/                # API client, utilities
│   │   ├── hooks/              # Custom React hooks
│   │   ├── store/              # Zustand state stores
│   │   ├── types/              # TypeScript type definitions
│   │   └── styles/             # Global styles
│   ├── public/icons/
│   └── .env.local.example
├── docs/                       # Architecture and domain documentation
├── scripts/                    # Dev / ops utility scripts
├── docker/                     # Docker Compose and Dockerfile files
└── README.md
```

---

## 🔐 Environment Variables

See [`docs/ENVIRONMENT_VARIABLES.md`](docs/ENVIRONMENT_VARIABLES.md) for the complete reference.  
Quick start templates: [`backend/.env.example`](backend/.env.example) · [`frontend/.env.local.example`](frontend/.env.local.example)

---

## 📚 Documentation

- [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md) — Modular monolith architecture & real-time design
- [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md) — Complete `/api/v1` REST API reference & examples
- [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md) — PostgreSQL + PostGIS schema, ER diagram, & migrations
- [`docs/AUTHENTICATION_AND_PERMISSIONS.md`](docs/AUTHENTICATION_AND_PERMISSIONS.md) — OTP, TOTP MFA, JWT, & city-scoped RBAC
- [`docs/MAP_AND_LOCATION_INTEGRATION.md`](docs/MAP_AND_LOCATION_INTEGRATION.md) — PostGIS spatial validation, Google Maps & Leaflet adapters
- [`docs/MILESTONE_2_GUIDE.md`](docs/MILESTONE_2_GUIDE.md) — Beginner-friendly walkthrough of Milestone 2 (Geographic Management)
- [`docs/MILESTONE_3_GUIDE.md`](docs/MILESTONE_3_GUIDE.md) — Beginner-friendly walkthrough of Milestone 3 (Passenger Application)
- [`docs/CAPTAIN_AND_RIDE_ENGINE_GUIDE.md`](docs/CAPTAIN_AND_RIDE_ENGINE_GUIDE.md) — Walkthrough of Captain Onboarding, Ride Dispatch Engine, Accounting, & WebSockets (Milestones 4 & 5)
- [`docs/PRODUCTION_AND_ADMIN_OPERATIONS_GUIDE.md`](docs/PRODUCTION_AND_ADMIN_OPERATIONS_GUIDE.md) — Walkthrough of Redis Pub/Sub WS, Financial Settlements, Admin Controls, SMS OTP & Docker Production (Milestones 6–9)
- [`docs/TESTING_GUIDE.md`](docs/TESTING_GUIDE.md) — `pytest`, SQLite spatial UDFs, Alembic offline check, & Playwright
- [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md) — Local setup, Docker Compose (dev & prod), & Nginx reverse proxy

---

## 📋 Milestone Status

| Milestone | Description | Status |
|---|---|---|
| **M1** | Architecture and Foundation — DB schema · Auth (OTP + JWT + TOTP + RBAC) · App shells | ✅ Complete |
| **M2** | Geographic Management — Cities · Compliance Gate · PostGIS Zones · City-Scoped RBAC · Maps UI | ✅ Complete |
| **M3** | Passenger Application — Booking map · Fare & promo engine · Saved places · History · Receipts · SOS | ✅ Complete |
| **M4** | Captain Application — KYC onboarding · Vehicle registration · Availability gate · Offers · Earnings | ✅ Complete |
| **M5** | Ride Engine — Atomic Redis `SETNX` accept · 4-stage lifecycle · 4-digit start PIN · Ratings · Ledger | ✅ Complete |
| **M6** | Real-Time Functionality — Authenticated `WS /api/v1/ws` · Redis Pub/Sub cross-worker fan-out · Live GPS & admin ride updates | ✅ Complete |
| **M7** | Financial System — Financial summary · Ledger & cash collections · Commission rules · Captain dues & settlements | ✅ Complete |
| **M8** | Administrative Control — Passengers block/unblock · Promotions · Support threads · Broadcast notifications · Reports & CSV export | ✅ Complete |
| **M9** | Production Readiness — Pluggable SMS OTP (`twilio`/`msg91`/`fast2sms`) · `/health/ready` · Security headers · Standalone Next.js · Docker + Nginx prod stack | ✅ Complete |

---

## 🤝 Contributing

1. Fork the repository and create a feature branch from `main`.
2. Follow the coding conventions in [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md).
3. Write tests for all new logic (see [`docs/TESTING_GUIDE.md`](docs/TESTING_GUIDE.md)).
4. Open a pull request with a clear description and link to the relevant milestone/issue.
5. All PRs require at least one approval and passing CI before merge.

---

## 📄 License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

> Built with ❤️ for Indian roads. Reisen — travel smarter, travel greener.
