# Deployment Guide — Reisen (`reisen.youthempowerment.in`)

---

## 1. Local Development Setup

### 1.1 Prerequisites
- **Python 3.12+** (`python --version`)
- **Node.js 20+** and **npm / pnpm** (`node -v`, `npm -v`)
- **PostgreSQL 16** with **PostGIS 3.4** (`docker compose -f docker/docker-compose.dev.yml up -d`)
- **Redis 7** (included in `docker/docker-compose.dev.yml`)

### 1.2 Environment & Migrations (Local Dev)
```bash
# Backend
cp backend/.env.example backend/.env
# In local dev, OTP_PROVIDER=development & MAPS_PROVIDER=auto work out of the box without external keys.

cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Unix: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m scripts.seed_dev
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

```bash
# Frontend (new terminal)
cp frontend/.env.local.example frontend/.env.local
cd frontend
npm install
npm run dev
```

Local URLs:
- Passenger App: `http://localhost:3000/ride` (`http://localhost:3000/auth/passenger`)
- Captain App: `http://localhost:3000/captain` (`http://localhost:3000/auth/captain`)
- Admin Panel: `http://localhost:3000/admin` (`http://localhost:3000/auth/admin`)
- Swagger API Docs: `http://localhost:8000/api/docs`

---

## 2. Production Hosting Architectures

### Option A (Recommended): Docker Compose Stack on a Single Cloud VPS
- Runs [`docker/docker-compose.prod.yml`](../docker/docker-compose.prod.yml): `postgres` (PostGIS `16-3.4-alpine`), `redis` (`7-alpine`), `migrate`, `backend` (`uvicorn` 2 workers), `frontend` (`node server.js` standalone), and `nginx` reverse proxy.
- **Unified Domain**: `https://reisen.youthempowerment.in` serves both Next.js `/` and FastAPI `/api/` + `wss://reisen.youthempowerment.in/api/v1/ws` from the same origin (zero CORS preflight latency, zero cross-site cookie restrictions, persistent `reisen_prod_uploads` volume).
- **TLS**: Terminated either via Cloudflare Proxy (`Full (Strict)` + automatic edge certs) or Let's Encrypt Certbot directly in Nginx (`TLSv1.2 TLSv1.3`, automatic HTTP->HTTPS 301 redirect).

### Option B: Separate Frontend & Backend Deployment
- **Frontend**: Managed Next.js platform (e.g. Vercel or Cloudflare Pages) at `https://reisen.youthempowerment.in`.
- **Backend + DB + Redis**: Container PaaS (e.g. Railway or Render — must support persistent WebSockets and an attached disk volume for `UPLOAD_DIR=/app/uploads`) at `https://api.reisen.youthempowerment.in`, connected to Managed PostgreSQL (with `postgis` extension) + Managed Redis (`rediss://`).
- Set `NEXT_PUBLIC_API_URL=https://api.reisen.youthempowerment.in`, `NEXT_PUBLIC_WS_URL=wss://api.reisen.youthempowerment.in`, and `CORS_ORIGINS=https://reisen.youthempowerment.in`.

> Note: Next.js & FastAPI **must not** deploy FastAPI to stateless serverless functions because `/api/v1/ws` holds persistent stateful WebSocket connections bridged across workers via Redis Pub/Sub.

---

## 3. GoDaddy DNS Configuration (`youthempowerment.in`)

> [!IMPORTANT]
> Only add subdomain records (`reisen`, and `api.reisen` if split). **Do not edit or remove** existing root (`@`), `www`, `MX`, `SPF`, `DKIM`, or `TXT` email records on `youthempowerment.in`.

### Unified Hosting (Option A — Single VPS / Load Balancer)
| Type | Name / Host | Value / Target | TTL | Notes |
|---|---|---|---|---|
| `A` | `reisen` | `<YOUR_VPS_PUBLIC_IPV4>` | `600` (10 min during cutover) | Points `reisen.youthempowerment.in` to Nginx/reverse proxy |
| `TXT` *(optional)* | `_acme-challenge.reisen` | *(provided by Certbot/CA only if using DNS-01)* | `600` | Not required for standard HTTP-01 TLS or hosting CNAME verification |

### Separate Frontend & Backend Hosting (Option B — Vercel / Railway / Render)
| Type | Name / Host | Value / Target | TTL | Notes |
|---|---|---|---|---|
| `CNAME` | `reisen` | `<FRONTEND_PROVIDER_CNAME_TARGET>` | `600` | Example placeholder provided by Vercel/Cloudflare dashboard |
| `CNAME` | `api.reisen` | `<BACKEND_PROVIDER_CNAME_TARGET>` | `600` | Example placeholder provided by Railway/Render custom domain settings |
| `TXT` | *(per provider UI, e.g. `_vercel` or `asuid.api.reisen`)* | *(provider verification token)* | `600` | Added only if requested by the hosting provider's Custom Domain verification screen |

---

## 4. Production Deployment & Rollback Procedure

### Docker Compose Deployment (Chosen Architecture — Unified VPS)
```bash
# 1. Populate secrets and mapping keys in `.env.production`:
#    GEOAPIFY_API_KEY, OPENROUTESERVICE_API_KEY, MAP_TILE_URL, NEXT_PUBLIC_MAP_TILE_URL
cp .env.production.example .env.production

# 2. Validate compose configuration (default + TLS profile)
docker compose --env-file .env.production -f docker/docker-compose.prod.yml config -q
docker compose --env-file .env.production -f docker/docker-compose.prod.yml --profile tls config -q

# 3. Initial boot (serves HTTP :80 and ACME challenge for Let's Encrypt)
docker compose --env-file .env.production -f docker/docker-compose.prod.yml up -d --build

# 4. Issue TLS certificate for reisen.youthempowerment.in (after GoDaddy A record points to VPS IP)
docker compose --profile tls --env-file .env.production -f docker/docker-compose.prod.yml run --rm certbot \
  certonly --webroot -w /var/www/certbot -d reisen.youthempowerment.in \
  --email admin@youthempowerment.in --agree-tos --no-eff-email

# 5. Switch Nginx to TLS 1.2/1.3 + HTTP->HTTPS 301 redirect in `.env.production`:
#    NGINX_CONF_FILE=./nginx/nginx.ssl.conf
docker compose --env-file .env.production -f docker/docker-compose.prod.yml up -d nginx

# 6. Auto-renew certificates twice daily (add to root crontab: crontab -e)
# 0 3,15 * * * docker compose --profile tls --env-file /path/to/Reisen/.env.production -f /path/to/Reisen/docker/docker-compose.prod.yml run --rm certbot renew --quiet && docker compose --env-file /path/to/Reisen/.env.production -f /path/to/Reisen/docker/docker-compose.prod.yml exec -T nginx nginx -s reload

# 7. Verify HTTPS readiness
curl -fsS https://reisen.youthempowerment.in/health/ready
```

### Rollback Procedure
```bash
# Tag known-good images before deploying an update:
docker tag docker-backend:latest docker-backend:prev
docker tag docker-frontend:latest docker-frontend:prev

# If a release fails health checks:
docker tag docker-backend:prev docker-backend:latest
docker tag docker-frontend:prev docker-frontend:latest
docker compose --env-file .env.production -f docker/docker-compose.prod.yml up -d --no-build backend frontend

# If a DB schema migration must be rolled back (verify SQL first!):
docker compose --env-file .env.production -f docker/docker-compose.prod.yml run --rm migrate alembic downgrade -1
```

---

## 5. Production Readiness & Verification Checklist

- [ ] `ENVIRONMENT=production`, `DEBUG=false`, `COOKIE_SECURE=true`
- [ ] Strong 64+ char `SECRET_KEY` and DB/Redis passwords stored only in backend secrets
- [ ] `GEOAPIFY_API_KEY`, `OPENROUTESERVICE_API_KEY`, `OPENROUTESERVICE_BASE_URL=https://api.heigit.org/openrouteservice/v2`, and commercial `MAP_TILE_URL` / `NEXT_PUBLIC_MAP_TILE_URL` configured (never `tile.openstreetmap.org`)
- [ ] `OTP_PROVIDER=disabled` until Indian DLT Entity ID, Sender ID, DLT Template ID, and Fast2SMS/MSG91 credentials are confirmed
- [ ] `CORS_ORIGINS=https://reisen.youthempowerment.in` (exact HTTPS origin, no wildcard `*`)
- [ ] TLS `1.2+` active with auto-renewal and HTTP -> HTTPS redirection verified on `reisen.youthempowerment.in` (and `api.reisen.youthempowerment.in` if split)
- [ ] `wss://.../api/v1/ws` WebSocket upgrade verified across 2 backend workers via Redis Pub/Sub
- [ ] `/health` returns `200`, `/health/ready` returns `200` (`database: "ok"`, `redis: "ok"`), and `/auth/passenger/request-otp` returns `503` cleanly while `OTP_PROVIDER=disabled`
