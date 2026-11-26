# Environment Variables & Hosting Secrets Reference — Reisen

> [!CAUTION]
> Never commit populated `.env`, `.env.local`, or `.env.production` files to Git. Keep all database passwords, signing secrets, mapping API keys (`GEOAPIFY_API_KEY`, `OPENROUTESERVICE_API_KEY`), and SMS/DLT credentials strictly in your hosting provider's backend secret store or protected root `.env.production` — never inside `NEXT_PUBLIC_*` frontend variables.

---

## 1. Template Files Overview

| File | Audience / Hosting Mode |
|---|---|
| [`.env.example`](../.env.example) | Combined reference template for full-stack setups |
| [`.env.production.example`](../.env.production.example) | Production template for unified Docker Compose + Nginx deployment |
| [`backend/.env.example`](../backend/.env.example) | Local backend development (`OTP_PROVIDER=development`, local Postgres/Redis) |
| [`backend/.env.production.example`](../backend/.env.production.example) | Production backend environment template (Docker or standalone PaaS like Railway / Render) |
| [`frontend/.env.local.example`](../frontend/.env.local.example) | Local Next.js development |
| [`frontend/.env.production.example`](../frontend/.env.production.example) | Production Next.js template (only `NEXT_PUBLIC_*` browser-safe vars) |

---

## 2. Backend Environment Variables (Server-Side Only)

### Application, TLS Cookies & CORS

| Variable | Production Default / Example | Description |
|---|---|---|
| `APP_NAME` | `Reisen` | Application name |
| `ENVIRONMENT` | `production` | Runtime mode (`development`, `testing`, `production`). Enables `validate_production_settings()` checks |
| `DEBUG` | `false` | Must remain `false` in production |
| `API_V1_PREFIX` | `/api/v1` | REST & WebSocket API prefix |
| `SECRET_KEY` | *(required, 64+ hex chars)* | JWT signing secret (`openssl rand -hex 64`) |
| `ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Short-lived access JWT lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh JWT lifetime |
| `COOKIE_SECURE` | `true` | Automatically enforced `true` in production; cannot be `false` when `ENVIRONMENT=production` |
| `COOKIE_SAMESITE` | `lax` | SameSite cookie policy (`lax` / `strict` / `none`) |
| `CORS_ORIGINS` | `https://reisen.youthempowerment.in` | Exact comma-separated allowed browser origins (no trailing slashes, no `*`) |
| `TOTP_ISSUER` | `Reisen` | Authenticator issuer label for Admin TOTP MFA |

### Database & Redis

| Variable | Example | Description |
|---|---|---|
| `POSTGRES_USER` | `reisen` | Used by `docker/docker-compose.prod.yml` Postgres container |
| `POSTGRES_PASSWORD` | *(strong random secret)* | Postgres password (`?ssl=require` recommended for external managed Postgres) |
| `POSTGRES_DB` | `reisen_db` | PostGIS-enabled database name |
| `DATABASE_URL` | `postgresql+asyncpg://reisen:PASS@HOST:5432/reisen_db` | Async SQLAlchemy + `asyncpg` connection string (`?ssl=require` on managed Postgres) |
| `SYNC_DATABASE_URL` | `postgresql://reisen:PASS@HOST:5432/reisen_db` | Synchronous `psycopg2` connection string used by Alembic |
| `REDIS_PASSWORD` | *(strong random secret)* | Redis AUTH password for Docker Compose |
| `REDIS_URL` | `redis://:PASS@redis:6379/0` | Redis URL (`rediss://...` when managed Redis uses TLS) for OTP cache, Geo/Route cache, captain GPS store, atomic locks, and WebSocket Pub/Sub (`reisen:ws:events`) |

### OpenStreetMap, Geoapify & OpenRouteService Mapping (Backend Only)

| Variable | Production Value / Example | Description |
|---|---|---|
| `MAPS_PROVIDER` | `auto` | `auto` \| `geoapify_ors` \| `osm` (`dev` is blocked in production) |
| `GEOAPIFY_API_KEY` | *(server-side secret)* | Private Geoapify key for `/api/v1/locations/search` & `/reverse` |
| `OPENROUTESERVICE_API_KEY` | *(server-side secret)* | Private OpenRouteService key for `/api/v1/routes/calculate` & fare routing |
| `OPENROUTESERVICE_BASE_URL` | `https://api.heigit.org/openrouteservice/v2` | OpenRouteService Directions v2 endpoint base URL |
| `OPENROUTESERVICE_PROFILE` | `driving-car` | Routing profile (`driving-car`; standard ORS v2 has no dedicated motorcycle profile) |
| `MAP_TILE_URL` | *(commercial tile template)* | Commercial OSM raster tile URL (must NOT point to `tile.openstreetmap.org` in production) |
| `MAP_TILE_ATTRIBUTION` | `&copy; OpenStreetMap contributors` | Map attribution rendered in Leaflet |
| `MAPS_CACHE_TTL_SEARCH_SECONDS` | `600` | Redis TTL for place autocomplete responses |
| `MAPS_CACHE_TTL_REVERSE_SECONDS` | `3600` | Redis TTL for reverse geocode responses |
| `MAPS_CACHE_TTL_ROUTE_SECONDS` | `900` | Redis TTL for calculated routes |
| `MAPS_RATE_LIMIT_PER_MINUTE` | `60` | Per-actor search/reverse rate limit |
| `ROUTES_RATE_LIMIT_PER_MINUTE` | `30` | Per-actor route calculation rate limit |
| `CAPTAIN_LOCATION_INTERVAL_SECONDS` | `8` | Minimum GPS publish cadence sent to captain app via `/api/v1/maps/config` |
| `CAPTAIN_LOCATION_MIN_MOVE_METERS` | `25.0` | Minimum movement threshold before persisting GPS updates |
| `CAPTAIN_LOCATION_DB_WRITE_SECONDS` | `20` | Minimum interval between PostgreSQL `LocationUpdate` writes |
| `CAPTAIN_LOCATION_STALE_SECONDS` | `45` | Age threshold before marking a captain's coordinate stale |
| `MAX_CAPTAIN_SPEED_KMH` | `160.0` | Teleport / anti-spoofing jump threshold |

### OTP / Notification Provider & Indian DLT Compliance

| Variable | Default | Description |
|---|---|---|
| `OTP_PROVIDER` | `disabled` | `disabled` \| `development` \| `fast2sms_whatsapp` \| `fast2sms` \| `msg91` \| `twilio`. **`disabled` keeps production healthy while blocking live OTP sends (HTTP `503`) until credentials and an approved WhatsApp or DLT template are configured.** (`development` is forbidden in production.) |
| `DLT_ENTITY_ID` | `""` | Indian TRAI DLT 19-digit Principal Entity ID (required in production for SMS `fast2sms` and `msg91`; **not required for `fast2sms_whatsapp`**) |
| `FAST2SMS_API_KEY` | `""` | Fast2SMS authorization API key |
| `FAST2SMS_WHATSAPP_PHONE_NUMBER_ID` | `""` | Connected WhatsApp Business Phone Number ID from Fast2SMS WhatsApp Manager (required for `fast2sms_whatsapp`) |
| `FAST2SMS_WHATSAPP_MESSAGE_ID` | `""` | Internal Fast2SMS numeric `message_id` of an **Approved** WhatsApp OTP template (`{{1}}`) |
| `FAST2SMS_WHATSAPP_TEMPLATE_NAME` | `""` | Optional Meta Authentication template name (when using Meta Copy-Code format instead of `message_id`) |
| `FAST2SMS_WHATSAPP_LANGUAGE` | `en` | Language code for Meta template mode |
| `FAST2SMS_SENDER_ID` | `""` | DLT-approved 6-character SMS Sender ID (`fast2sms` SMS mode) |
| `FAST2SMS_TEMPLATE_ID` | `""` | DLT-approved SMS template ID (`fast2sms` SMS mode) |
| `FAST2SMS_ROUTE` | `dlt` | Fast2SMS SMS route (`dlt` recommended for Indian commercial compliance) |
| `MSG91_AUTH_KEY` | `""` | MSG91 `authkey` header |
| `MSG91_TEMPLATE_ID` | `""` | MSG91 DLT-approved OTP Template ID |
| `MSG91_SENDER_ID` | `REISEN` | DLT-approved 6-character Sender ID |
| `TWILIO_ACCOUNT_SID` | `""` | Twilio Account SID (for future enablement) |
| `TWILIO_AUTH_TOKEN` | `""` | Twilio Auth Token |
| `TWILIO_FROM_NUMBER` | `""` | Twilio E.164 sender phone number |
| `OTP_EXPIRE_MINUTES` | `10` | OTP TTL in Redis |
| `OTP_MAX_ATTEMPTS` | `3` | Max verification retries before invalidation |
| `OTP_RATE_LIMIT_PER_HOUR` | `5` | Max OTP requests per phone number per hour |

### File Uploads, Initial Admin Bootstrap & Support

| Variable | Production Example | Description |
|---|---|---|
| `MAX_FILE_SIZE_MB` | `10` | Upload cap for Captain KYC/vehicle docs |
| `UPLOAD_DIR` | `/app/uploads` | Persistent upload mount path in backend container |
| `BOOTSTRAP_ADMIN_EMAIL` | `admin@youthempowerment.in` | Initial Super Admin email created idempotently by `scripts.bootstrap_prod` |
| `BOOTSTRAP_ADMIN_PASSWORD` | *(strong 12+ char secret)* | Initial Super Admin password |
| `BOOTSTRAP_ADMIN_MOBILE` | `9999999999` | Initial Super Admin mobile number |
| `BOOTSTRAP_ADMIN_TOTP_SECRET` | *(Base32 TOTP secret)* | Optional MFA secret (auto-generated once if empty) |
| `SUPPORT_PHONE` | `+91-9999999999` | Displayed support phone |
| `SUPPORT_EMAIL` | `support@youthempowerment.in` | Support email |

---

## 3. Frontend Environment Variables (`NEXT_PUBLIC_*` Only)

> [!IMPORTANT]
> Any variable prefixed `NEXT_PUBLIC_` is compiled into the browser JavaScript bundle during `npm run build` (`docker/Dockerfile.frontend` or Vercel/Netlify/Render build). **Never place `GEOAPIFY_API_KEY`, `OPENROUTESERVICE_API_KEY`, `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, or SMS keys in frontend environment variables.**

| Variable | Unified Domain (`reisen.youthempowerment.in`) | Split Domain (`api.reisen.youthempowerment.in`) | Description |
|---|---|---|---|
| `NEXT_PUBLIC_API_URL` | *(leave blank)* | `https://api.reisen.youthempowerment.in` | Backend origin; when blank, `api-client.ts` resolves `window.location.origin` |
| `NEXT_PUBLIC_WS_URL` | *(leave blank)* | `wss://api.reisen.youthempowerment.in` | WebSocket origin; when blank, automatically upgrades to `wss://` over HTTPS |
| `NEXT_PUBLIC_MAP_TILE_URL` | *(domain-restricted tile URL)* | *(domain-restricted tile URL)* | Commercial OSM raster tile template; restrict key by HTTP Referrer (`https://reisen.youthempowerment.in/*`) |
| `NEXT_PUBLIC_MAP_TILE_ATTRIBUTION` | `&copy; OpenStreetMap contributors` | `&copy; OpenStreetMap contributors` | Leaflet map attribution |
| `NEXT_PUBLIC_APP_NAME` | `Reisen` | `Reisen` | Public brand name |
| `NEXT_PUBLIC_SUPPORT_PHONE` | `+91-9999999999` | `+91-9999999999` | Support phone shown in UI |
| `NEXT_PUBLIC_SUPPORT_EMAIL` | `support@reisen.in` | `support@reisen.in` | Support email shown in UI |

---

## 4. Hosting Secret Configuration Guide

1. **Docker Compose on Cloud VPS (DigitalOcean / Hetzner / AWS Lightsail)**:
   - Store production secrets in `.env.production` at the repo root with strict host permissions (`chmod 600 .env.production`).
   - Pass `--env-file .env.production` only when running `docker compose`; verify `.gitignore` excludes `.env.production`.
2. **Separate PaaS Hosting (Vercel Frontend + Railway/Render Backend)**:
   - **Frontend Project (Vercel)**: Add ONLY the `NEXT_PUBLIC_*` variables from [`frontend/.env.production.example`](../frontend/.env.production.example) in **Project Settings -> Environment Variables**. Mark none of the backend secrets here.
   - **Backend Service (Railway / Render)**: Add all variables from [`backend/.env.production.example`](../backend/.env.production.example) in **Service -> Variables / Secret Files** (`DATABASE_URL` and `REDIS_URL` wired to Managed PostgreSQL/PostGIS and Managed Redis).
3. **Secret Rotation**:
   - Rotate `SECRET_KEY` during low-traffic maintenance windows (all active access/refresh JWTs will require re-login).
   - Map/SMS API keys can be rotated independently via environment update + graceful rolling restart without logging users out.
