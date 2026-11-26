# Map & Location Integration — Reisen

## 1. Google Maps APIs Used

| API | Used By | Purpose |
|---|---|---|
| **Places Autocomplete** | Frontend (passenger) | Pickup and drop address search suggestions |
| **Geocoding API** | Backend | Convert lat/lng → human-readable address; validate addresses |
| **Directions API** | Backend | Calculate route, distance, and ETA for fare estimation and display |
| **Distance Matrix API** | Backend | Multi-captain proximity scoring during assignment engine |
| **Static Maps API** | Backend (optional) | Generate ride summary map images for receipts |

---

## 2. API Key Security

### Two Keys, Two Scopes

| Key | Used By | Restrictions |
|---|---|---|
| `GOOGLE_MAPS_API_KEY` (server-side) | FastAPI backend | Restricted to server IP; enables Geocoding, Directions, Distance Matrix |
| `NEXT_PUBLIC_GOOGLE_MAPS_KEY` (browser-side) | Next.js frontend | Restricted to `HTTP Referrer` (your domain); enables only Places, Maps JS |

**Never expose the server-side key to the browser.** The backend key has no referrer restrictions and would be abused if leaked.

### Key Rotation
- Both keys are stored in environment variables only (never committed to source control).
- In production, they are injected via a secrets manager (Google Secret Manager or AWS Secrets Manager).
- Keys should be rotated every 90 days or immediately on suspected compromise.

---

## 3. Captain Live Location Architecture

```
Captain Browser / PWA
  │
  │  navigator.geolocation.watchPosition()
  │  (called every 5 seconds while ride is active)
  │
  ▼
WebSocket client sends:
  {
    "type": "location_update",
    "latitude": 12.9716,
    "longitude": 77.5946,
    "speed": 24.5,
    "heading": 183.0,
    "timestamp": "2024-01-15T10:30:00Z"
  }
  │
  ▼
FastAPI WebSocket endpoint: /ws/captain/{captain_id}
  │
  ├─ Validates captain is on an active ride
  ├─ Updates Captains.current_location in PostgreSQL
  ├─ Writes LocationUpdates record (time-series log)
  ├─ Updates Redis key: captain:location:{captain_id}
  │   (TTL: 60 seconds — auto-expires if captain disconnects)
  │
  └─ PUBLISH Redis channel: ride:location:{ride_id}
       Payload: { "lat": 12.9716, "lng": 77.5946, "heading": 183 }
       │
       ▼
  Subscriber: WebSocket manager for passenger connections
       │
       └─ Pushes location update to passenger's WebSocket
            /ws/passenger/{ride_id}
            │
            ▼
       Passenger Browser updates map marker in real time
```

---

## 4. Location Update Frequency

| Ride State | Update Frequency | Notes |
|---|---|---|
| Captain online (no active ride) | Every 30 seconds | Used for assignment proximity queries |
| `CAPTAIN_ASSIGNED` / `CAPTAIN_ARRIVING` | Every 10 seconds | ETA calculation for passenger |
| `CAPTAIN_ARRIVED` | Paused / every 30 s | Captain is stationary |
| `IN_PROGRESS` | Every 5 seconds | Live tracking; recorded in LocationUpdates |
| Offline | No updates | Redis key expires; PostGIS location goes stale |

---

## 5. Stale Location Detection

A captain's location is considered **stale** if:
```
NOW() - Captains.last_location_at > 30 seconds
```

Stale captains are **excluded from the assignment engine** (Step 1 of the assignment engine filters `last_location_at > NOW() - INTERVAL '30 seconds'`).

The passenger app shows a "Captain location unavailable" indicator when no location update has been received for > 30 seconds during `IN_PROGRESS`.

**Redis TTL approach**: The Redis key `captain:location:{captain_id}` has a 60-second TTL. If the captain's WebSocket disconnects, the key expires, and the assignment engine automatically excludes them.

---

## 6. PostGIS Spatial Operations & Geo Service

All spatial validation and PostGIS query orchestration lives in `backend/app/services/geo_service.py`.

### Shapely Polygon Validation (`validate_and_build_polygon_ewkt`)
Before any polygon reaches PostGIS, `geo_service.py` validates the `[lng, lat]` coordinate array:
1. **Bounds check**: `-180 <= lng <= 180` and `-90 <= lat <= 90` for every vertex.
2. **Minimum vertices**: Requires at least 3 distinct points.
3. **Auto-closing**: Automatically appends the first coordinate to the end if the ring is not already closed (`coords[0] != coords[-1]`).
4. **Topological validity**: Constructs a `shapely.geometry.Polygon` and enforces `polygon.is_valid`, `not polygon.is_empty`, and `polygon.area > 0` (rejects self-intersecting "bowtie" polygons and collinear points with `shapely.validation.explain_validity()`).
5. **EWKT output**: Formats as `SRID=4326;POLYGON((lng1 lat1, lng2 lat2, ...))` for insertion via `ST_GeomFromEWKT(...)`.

`geometry_to_geojson_and_coords(boundary)` handles both GeoAlchemy2 `WKBElement` (PostgreSQL/PostGIS) via `geoalchemy2.shape.to_shape` and EWKT/WKT strings (SQLite unit/integration tests).

### Service Zone Boundary Check (`ST_Contains`)
```sql
SELECT sz.id, sz.name, c.id AS city_id, c.name AS city_name
FROM service_zones sz
JOIN cities c ON c.id = sz.city_id
WHERE sz.deleted_at IS NULL
  AND sz.is_active = TRUE
  AND c.deleted_at IS NULL
  AND ST_Contains(
    sz.boundary,
    ST_GeomFromEWKT('SRID=4326;POINT(77.5946 12.9716)')
  );
```
Used by `GET /api/v1/zones/check-coverage`, `POST /api/v1/zones/validate-trip`, and `GET /api/v1/zones/captain-availability` (which uses `ST_SetSRID(ST_MakePoint(current_longitude, current_latitude), 4326)` or EWKT points to count online/available captains per zone).

### Trip Geography Validation Pipeline (`validate_trip_geography`)
`POST /api/v1/zones/validate-trip` executes a deterministic 7-stage pipeline:
1. **Pickup & dropoff coverage**: Runs PostGIS `ST_Contains` on both points against active non-deleted `ServiceZone` polygons.
2. **City authorization & active gate**: Verifies the enclosing city has `is_operationally_authorized = TRUE` and `is_active = TRUE`.
3. **Zone pickup/dropoff permissions**: Checks `pickup_zone.allows_pickup` and `dropoff_zone.allows_dropoff`.
4. **Operating hours (city timezone)**: Evaluates `is_within_operating_hours()` using `ZoneInfo(city.timezone)` for both city hours and zone-level `operating_hours_start` / `operating_hours_end` (supporting normal windows like `06:00-23:00`, overnight windows like `22:00-04:00`, and 24/7 when unset).
5. **Same-city enforcement**: Rejects cross-city trips (`pickup_zone.city_id != dropoff_zone.city_id`).
6. **Inter-zone rule**: If pickup and dropoff fall in different zones within the same city, enforces `CitySettings.allow_inter_zone_rides`.
7. **Distance bounds**: Computes straight-line distance via `haversine_km()` and verifies `min_ride_distance_km <= distance <= max_ride_distance_km`.

### Proximity Search for Assignment
```sql
SELECT c.id, ST_Distance(c.current_location, :pickup_point) AS distance_m
FROM captains c
WHERE c.is_online = TRUE
  AND c.status = 'active'
  AND c.last_location_at > NOW() - INTERVAL '30 seconds'
  AND ST_DWithin(
    c.current_location::geography,
    ST_GeomFromText('POINT(77.5946 12.9716)', 4326)::geography,
    :radius_meters
  )
ORDER BY distance_m ASC
LIMIT 10;
```

---

## 7. Server-Side Maps Provider Adapter (`maps_service.py`)

`backend/app/services/maps_service.py` decouples the API from Google Maps via an abstract `MapsProvider` interface exposed at `/api/v1/maps/*`:

- **`GoogleMapsProvider`**: Uses `httpx.AsyncClient` with `settings.GOOGLE_MAPS_SERVER_KEY` to call Places Autocomplete, Geocoding, Reverse Geocoding, and Directions APIs.
- **`DevFallbackMapsProvider`**: Active **only** when `ENVIRONMENT` is `development` or `testing` and no Google Maps key is configured. Returns deterministic Indian city/coordinate mock results so local development and CI run without billing or network keys.
- **Production fail-closed guard**: If `ENVIRONMENT=production` and `GOOGLE_MAPS_SERVER_KEY` is missing, maps endpoints raise `HTTP 503 Service Unavailable` (`Maps provider not configured`) rather than silently returning fake coordinates.

---

## 8. Frontend Dual-Engine `ServiceZoneMap`

`frontend/src/components/maps/ServiceZoneMap.tsx` (wrapped with `dynamic(..., { ssr: false })` to avoid SSR `window` errors) powers the Admin Geographic Workbench (`/admin/zones` and `/admin/cities`):

- **Engine selection**: Automatically renders **Google Maps** when `NEXT_PUBLIC_GOOGLE_MAPS_KEY` is configured with a real key, and falls back seamlessly to **Leaflet + OpenStreetMap** (`leaflet`) when unconfigured — displaying a clear engine badge (`"Google Maps Platform"` vs `"Leaflet / OpenStreetMap"`).
- **Color-coded polygons**: `standard` active (`#f97316`), `airport` active (`#2563eb`), `restricted` active (`#dc2626`), inactive (slate dashed `#64748b`).
- **Interactive polygon drawing & reshaping**: Supports click-to-add vertices (`[lng, lat]`), Undo Point, Clear, Finish Polygon, and draggable/removable vertices for editing existing zone boundaries.
- **City centering & coverage pinning**: Uses `CityCenterHelper.ts` for Indian city default centres and provides a Test Coverage Pin mode wired to `GET /api/v1/zones/check-coverage` and `POST /api/v1/zones/validate-trip`.

---

## 9. Distance and ETA Calculation

### Pre-Ride Estimate
```
POST /api/v1/rides/estimate
Body: { "pickup": { lat, lng }, "drop": { lat, lng } }

Backend calls:
  Google Maps Directions API
    origin: pickup lat/lng
    destination: drop lat/lng
    mode: "driving" (bikes follow driving routes)
    departure_time: "now"

Returns:
  estimated_distance_km: 8.3
  estimated_duration_min: 22
  estimated_fare: 136.00
  polyline: "<encoded polyline for map display>"
```

### Post-Ride Actual Distance
At ride completion, actual distance is calculated from:
1. **GPS path** (`LocationUpdates` records during `IN_PROGRESS`) — preferred; uses haversine summation of successive points.
2. **Directions API fallback** — if fewer than 3 GPS points recorded (e.g. GPS loss), the Directions API calculates route distance between pickup and drop coordinates.

---

## 10. Browser Geolocation & PWA Limitations

### Challenges on Mobile Web / PWA
| Limitation | Impact | Mitigation |
|---|---|---|
| Background location not available in mobile browsers | Captain app stops sending location when screen is off | Instruct captains to keep screen on during rides; show persistent wake-lock prompt |
| iOS Safari background execution suspended after 30 s | Location updates stop after lock screen | Use Screen Wake Lock API; display banner warning captains |
| GPS accuracy varies indoors | Poor accuracy near malls, basements | Use `enableHighAccuracy: true` in `watchPosition`; filter out points with `accuracy > 50 m` |
| Cold start (no last location) | Captain not found in assignment engine | Show "enable location" prompt before going online; validate location on toggle |

### Implementation
```javascript
// Captain app — location watcher
const watchId = navigator.geolocation.watchPosition(
  (position) => {
    if (position.coords.accuracy > 50) return; // filter low-accuracy
    ws.send(JSON.stringify({
      type: "location_update",
      latitude: position.coords.latitude,
      longitude: position.coords.longitude,
      speed: position.coords.speed,
      heading: position.coords.heading,
      timestamp: new Date().toISOString()
    }));
  },
  (error) => console.error("Geolocation error:", error),
  {
    enableHighAccuracy: true,
    timeout: 10000,
    maximumAge: 5000
  }
);
```

### Screen Wake Lock
```javascript
// Prevent screen sleep while captain is on a ride
if ('wakeLock' in navigator) {
  const wakeLock = await navigator.wakeLock.request('screen');
}
```
