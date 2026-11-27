"""
Geographic & PostGIS spatial validation service.

Provides:
- Shapely polygon validation and EWKT construction (SRID 4326)
- WKB/WKT to GeoJSON + coordinate ring conversion
- Operating hours evaluation in city timezones (normal + overnight windows)
- Haversine straight-line distance calculation
- PostGIS ST_Contains point coverage checking
- End-to-end trip geography validation
- Live captain availability count per service zone
"""

from datetime import datetime, time, timezone
import math
from typing import Any, List, Optional
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from geoalchemy2.elements import WKBElement, WKTElement
from geoalchemy2.shape import to_shape
from shapely import wkb as shapely_wkb
from shapely import wkt as shapely_wkt
from shapely.geometry import Polygon
from shapely.validation import explain_validity
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.captain import Captain, CaptainStatus
from app.models.city import City, CitySettings, ServiceZone


def validate_and_build_polygon_ewkt(coordinates: List[List[float]]) -> str:
    """
    Validate a list of [lng, lat] pairs and return EWKT `SRID=4326;POLYGON((...))`.
    Auto-closes the ring if the first and last coordinate differ.
    """
    if not coordinates or len(coordinates) < 3:
        raise ValueError("A polygon requires at least 3 points")

    cleaned: List[tuple[float, float]] = []
    for idx, pt in enumerate(coordinates):
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            raise ValueError(f"Coordinate at index {idx} must be [lng, lat]")
        lng, lat = float(pt[0]), float(pt[1])
        if not (-180.0 <= lng <= 180.0):
            raise ValueError(f"Longitude {lng} at index {idx} out of bounds [-180, 180]")
        if not (-90.0 <= lat <= 90.0):
            raise ValueError(f"Latitude {lat} at index {idx} out of bounds [-90, 90]")
        cleaned.append((lng, lat))

    unique_pts = set(cleaned)
    if len(unique_pts) < 3:
        raise ValueError("A polygon requires at least 3 distinct points")

    if cleaned[0] != cleaned[-1]:
        cleaned.append(cleaned[0])

    poly = Polygon(cleaned)
    if poly.is_empty:
        raise ValueError("Polygon geometry is empty")
    if not poly.is_valid:
        raise ValueError(f"Invalid polygon geometry: {explain_validity(poly)}")
    if poly.area <= 0:
        raise ValueError("Polygon area must be greater than zero (points cannot be collinear)")

    ring_str = ", ".join(f"{lng} {lat}" for lng, lat in cleaned)
    return f"SRID=4326;POLYGON(({ring_str}))"


def geometry_to_geojson_and_coords(
    boundary: Any,
) -> tuple[Optional[dict[str, Any]], Optional[List[List[float]]]]:
    """
    Convert a GeoAlchemy2 WKBElement, WKTElement, or EWKT/WKT string
    into (GeoJSON dict, [[lng, lat], ...] exterior ring).
    """
    if boundary is None:
        return None, None

    geom = None
    if isinstance(boundary, WKBElement):
        geom = to_shape(boundary)
    elif isinstance(boundary, WKTElement):
        raw = str(boundary.data)
        if raw.upper().startswith("SRID="):
            raw = raw.split(";", 1)[1]
        geom = shapely_wkt.loads(raw)
    elif isinstance(boundary, str):
        raw = boundary.strip()
        if raw.upper().startswith("SRID="):
            raw = raw.split(";", 1)[1]
        if raw.upper().startswith(("POLYGON", "MULTIPOLYGON")):
            geom = shapely_wkt.loads(raw)
        else:
            try:
                geom = shapely_wkb.loads(bytes.fromhex(raw))
            except Exception:
                return None, None
    else:
        return None, None

    if not isinstance(geom, Polygon):
        return None, None

    coords = [[float(x), float(y)] for x, y in geom.exterior.coords]
    geojson = {
        "type": "Polygon",
        "coordinates": [coords],
    }
    return geojson, coords


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two lat/lng points."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return earth_radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _parse_hhmm(value: str) -> time:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format '{value}', expected HH:MM")
    hour, minute = int(parts[0]), int(parts[1])
    return time(hour=hour, minute=minute)


def is_within_operating_hours(
    start_hhmm: Optional[str],
    end_hhmm: Optional[str],
    tz_name: str = "Asia/Kolkata",
    now_utc: Optional[datetime] = None,
) -> bool:
    """
    Evaluate whether `now_utc` falls inside [start_hhmm, end_hhmm] in `tz_name`.
    Supports 24/7 (when either bound is None), standard daytime windows (06:00-23:00),
    and overnight windows (22:00-04:00).
    """
    if not start_hhmm or not end_hhmm:
        return True

    start_t = _parse_hhmm(start_hhmm)
    end_t = _parse_hhmm(end_hhmm)
    if start_t == end_t:
        return True

    ref_utc = now_utc or datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)

    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("Asia/Kolkata")

    local_t = ref_utc.astimezone(tz).time().replace(tzinfo=None)
    if start_t <= end_t:
        return start_t <= local_t <= end_t
    return local_t >= start_t or local_t <= end_t


async def check_point_coverage(
    lat: float,
    lng: float,
    db: AsyncSession,
    mode: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Check if a coordinate point is covered by any ServiceZone using PostGIS ST_Contains.
    Optionally checks pickup/dropoff mode ('pickup' | 'dropoff').
    """
    point_ewkt = f"SRID=4326;POINT({lng} {lat})"
    stmt = (
        select(ServiceZone, City)
        .join(City, City.id == ServiceZone.city_id)
        .where(
            ServiceZone.deleted_at.is_(None),
            City.deleted_at.is_(None),
            ServiceZone.boundary.is_not(None),
            func.ST_Contains(ServiceZone.boundary, func.ST_GeomFromEWKT(point_ewkt)),
        )
    )
    rows = (await db.execute(stmt)).all()

    if not rows:
        return {
            "covered": False,
            "latitude": lat,
            "longitude": lng,
            "city": None,
            "is_city_authorized": False,
            "is_city_active": False,
            "within_operating_hours": False,
            "zones": [],
            "message": "Location is outside all configured service zones",
        }

    zones_payload = []
    any_valid = False
    failure_reasons: List[str] = []

    primary_city = rows[0][1]
    city_hours_ok = is_within_operating_hours(
        primary_city.operating_hours_start,
        primary_city.operating_hours_end,
        primary_city.timezone,
        now_utc=now_utc,
    )

    for zone, city in rows:
        z_start = zone.operating_hours_start or city.operating_hours_start
        z_end = zone.operating_hours_end or city.operating_hours_end
        zone_hours_ok = is_within_operating_hours(
            z_start, z_end, city.timezone, now_utc=now_utc
        )
        mode_ok = True
        if mode == "pickup" and not zone.allows_pickup:
            mode_ok = False
            failure_reasons.append(f"Zone '{zone.name}' does not allow pickups")
        elif mode == "dropoff" and not zone.allows_dropoff:
            mode_ok = False
            failure_reasons.append(f"Zone '{zone.name}' does not allow dropoffs")

        if not city.is_operationally_authorized:
            failure_reasons.append(f"City '{city.name}' is not operationally authorized")
        elif not city.is_active:
            failure_reasons.append(f"City '{city.name}' is currently inactive")
        elif not zone.is_active:
            failure_reasons.append(f"Zone '{zone.name}' is inactive")
        elif not zone_hours_ok:
            failure_reasons.append(f"Zone '{zone.name}' is outside operating hours")

        if (
            city.is_operationally_authorized
            and city.is_active
            and zone.is_active
            and zone_hours_ok
            and mode_ok
        ):
            any_valid = True

        zones_payload.append(
            {
                "id": str(zone.id),
                "name": zone.name,
                "slug": zone.slug,
                "zone_type": zone.zone_type.value if hasattr(zone.zone_type, "value") else str(zone.zone_type),
                "is_active": zone.is_active,
                "allows_pickup": zone.allows_pickup,
                "allows_dropoff": zone.allows_dropoff,
                "within_operating_hours": zone_hours_ok,
            }
        )

    message = (
        f"Location is covered in {primary_city.name}"
        if any_valid
        else "; ".join(dict.fromkeys(failure_reasons)) or "Location is not serviceable"
    )

    return {
        "covered": any_valid,
        "latitude": lat,
        "longitude": lng,
        "city": {
            "id": str(primary_city.id),
            "name": primary_city.name,
            "slug": primary_city.slug,
        },
        "is_city_authorized": primary_city.is_operationally_authorized,
        "is_city_active": primary_city.is_active,
        "within_operating_hours": city_hours_ok,
        "zones": zones_payload,
        "message": message,
    }


async def _find_zones_at_point(
    lat: float, lng: float, db: AsyncSession
) -> List[tuple[ServiceZone, City]]:
    point_ewkt = f"SRID=4326;POINT({lng} {lat})"
    stmt = (
        select(ServiceZone, City)
        .join(City, City.id == ServiceZone.city_id)
        .where(
            ServiceZone.deleted_at.is_(None),
            City.deleted_at.is_(None),
            ServiceZone.boundary.is_not(None),
            func.ST_Contains(ServiceZone.boundary, func.ST_GeomFromEWKT(point_ewkt)),
        )
    )
    return list((await db.execute(stmt)).all())


async def validate_trip_geography(
    pickup_lat: float,
    pickup_lng: float,
    dropoff_lat: float,
    dropoff_lng: float,
    db: AsyncSession,
    now_utc: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    Validate pickup and dropoff geography against PostGIS service zones,
    city authorization, operating hours, pickup/dropoff flags, inter-zone rules,
    coordinate validity, and distance limits.
    """
    for coord in (pickup_lat, pickup_lng, dropoff_lat, dropoff_lng):
        if not math.isfinite(coord):
            return {
                "is_valid": False,
                "reason_code": "INVALID_COORDINATES",
                "message": "Pickup and destination coordinates must be finite numbers",
                "city_id": None,
                "city_name": None,
                "pickup_zone_id": None,
                "pickup_zone_name": None,
                "destination_zone_id": None,
                "destination_zone_name": None,
                "straight_line_distance_km": 0.0,
            }

    distance_km = round(haversine_km(pickup_lat, pickup_lng, dropoff_lat, dropoff_lng), 3)
    if distance_km < 0.05:
        return {
            "is_valid": False,
            "reason_code": "LOCATIONS_TOO_CLOSE",
            "message": "Pickup and destination locations must be at least 50 meters apart",
            "city_id": None,
            "city_name": None,
            "pickup_zone_id": None,
            "pickup_zone_name": None,
            "destination_zone_id": None,
            "destination_zone_name": None,
            "straight_line_distance_km": distance_km,
        }

    pickup_matches = await _find_zones_at_point(pickup_lat, pickup_lng, db)
    if not pickup_matches:
        return {
            "is_valid": False,
            "reason_code": "PICKUP_OUTSIDE_SERVICE_ZONE",
            "message": "Pickup location is outside all service zones",
            "city_id": None,
            "city_name": None,
            "pickup_zone_id": None,
            "pickup_zone_name": None,
            "destination_zone_id": None,
            "destination_zone_name": None,
            "straight_line_distance_km": distance_km,
        }

    dropoff_matches = await _find_zones_at_point(dropoff_lat, dropoff_lng, db)
    if not dropoff_matches:
        p_zone, p_city = pickup_matches[0]
        return {
            "is_valid": False,
            "reason_code": "DROPOFF_OUTSIDE_SERVICE_ZONE",
            "message": "Dropoff location is outside all service zones",
            "city_id": p_city.id,
            "city_name": p_city.name,
            "pickup_zone_id": p_zone.id,
            "pickup_zone_name": p_zone.name,
            "destination_zone_id": None,
            "destination_zone_name": None,
            "straight_line_distance_km": distance_km,
        }

    # Prefer active matching pair allowing both pickup & dropoff in the same city
    selected_pair: Optional[tuple[ServiceZone, City, ServiceZone, City]] = None
    best_rank = -1
    for pz, pc in pickup_matches:
        for dz, dc in dropoff_matches:
            if pc.id != dc.id:
                continue
            rank = 0
            if pz.is_active and dz.is_active:
                rank += 2
            if pz.allows_pickup and dz.allows_dropoff:
                rank += 4
            if pc.is_operationally_authorized and pc.is_active:
                rank += 1
            if rank > best_rank:
                best_rank = rank
                selected_pair = (pz, pc, dz, dc)

    if selected_pair is None:
        pz, pc = pickup_matches[0]
        dz, _ = dropoff_matches[0]
        return {
            "is_valid": False,
            "reason_code": "CROSS_CITY_NOT_SUPPORTED",
            "message": "Pickup and dropoff must be within the same city",
            "city_id": pc.id,
            "city_name": pc.name,
            "pickup_zone_id": pz.id,
            "pickup_zone_name": pz.name,
            "destination_zone_id": dz.id,
            "destination_zone_name": dz.name,
            "straight_line_distance_km": distance_km,
        }

    pickup_zone, city, dropoff_zone, _ = selected_pair

    def _fail(code: str, msg: str) -> dict[str, Any]:
        return {
            "is_valid": False,
            "reason_code": code,
            "message": msg,
            "city_id": city.id,
            "city_name": city.name,
            "pickup_zone_id": pickup_zone.id,
            "pickup_zone_name": pickup_zone.name,
            "destination_zone_id": dropoff_zone.id,
            "destination_zone_name": dropoff_zone.name,
            "straight_line_distance_km": distance_km,
        }

    if not city.is_operationally_authorized:
        return _fail("CITY_NOT_AUTHORIZED", f"City '{city.name}' is not operationally authorized")
    if not city.is_active:
        return _fail("CITY_INACTIVE", f"City '{city.name}' is currently inactive")
    if not pickup_zone.is_active:
        return _fail("PICKUP_ZONE_INACTIVE", f"Pickup zone '{pickup_zone.name}' is inactive")
    if not dropoff_zone.is_active:
        return _fail("DROPOFF_ZONE_INACTIVE", f"Dropoff zone '{dropoff_zone.name}' is inactive")
    if not pickup_zone.allows_pickup:
        return _fail("PICKUP_RESTRICTED", f"Pickups are disabled in '{pickup_zone.name}'")
    if not dropoff_zone.allows_dropoff:
        return _fail("DROPOFF_RESTRICTED", f"Dropoffs are disabled in '{dropoff_zone.name}'")

    if not is_within_operating_hours(
        city.operating_hours_start, city.operating_hours_end, city.timezone, now_utc=now_utc
    ):
        return _fail("OUTSIDE_CITY_OPERATING_HOURS", f"City '{city.name}' is outside operating hours")

    if not is_within_operating_hours(
        pickup_zone.operating_hours_start, pickup_zone.operating_hours_end, city.timezone, now_utc=now_utc
    ):
        return _fail("OUTSIDE_ZONE_OPERATING_HOURS", f"Pickup zone '{pickup_zone.name}' is outside operating hours")

    if not is_within_operating_hours(
        dropoff_zone.operating_hours_start, dropoff_zone.operating_hours_end, city.timezone, now_utc=now_utc
    ):
        return _fail("OUTSIDE_ZONE_OPERATING_HOURS", f"Dropoff zone '{dropoff_zone.name}' is outside operating hours")

    settings_row = (
        await db.execute(select(CitySettings).where(CitySettings.city_id == city.id))
    ).scalar_one_or_none()

    if settings_row:
        if pickup_zone.id != dropoff_zone.id and not settings_row.allow_inter_zone_rides:
            return _fail("INTER_ZONE_DISABLED", "Inter-zone rides are disabled in this city")
        if distance_km < settings_row.min_ride_distance_km:
            return _fail(
                "DISTANCE_TOO_SHORT",
                f"Ride distance ({distance_km} km) is below minimum ({settings_row.min_ride_distance_km} km)",
            )
        if distance_km > settings_row.max_ride_distance_km:
            return _fail(
                "DISTANCE_TOO_LONG",
                f"Ride distance ({distance_km} km) exceeds maximum ({settings_row.max_ride_distance_km} km)",
            )

    return {
        "is_valid": True,
        "reason_code": "VALID",
        "message": "Trip geography is valid",
        "city_id": city.id,
        "city_name": city.name,
        "pickup_zone_id": pickup_zone.id,
        "pickup_zone_name": pickup_zone.name,
        "destination_zone_id": dropoff_zone.id,
        "destination_zone_name": dropoff_zone.name,
        "straight_line_distance_km": distance_km,
    }


async def get_zone_captain_availability(
    city_id: UUID,
    db: AsyncSession,
) -> List[dict[str, Any]]:
    """
    Count online and available approved captains inside each ServiceZone of `city_id`
    using PostGIS ST_Contains(ServiceZone.boundary, ST_SetSRID(ST_MakePoint(...), 4326)).
    """
    zones = (
        await db.execute(
            select(ServiceZone)
            .where(ServiceZone.city_id == city_id, ServiceZone.deleted_at.is_(None))
            .order_by(ServiceZone.name.asc())
        )
    ).scalars().all()

    results: List[dict[str, Any]] = []
    for zone in zones:
        online_count = 0
        available_count = 0
        if zone.boundary is not None:
            captain_point = func.ST_SetSRID(
                func.ST_MakePoint(Captain.current_longitude, Captain.current_latitude),
                4326,
            )
            in_zone = func.ST_Contains(ServiceZone.boundary, captain_point)

            online_count = (
                await db.execute(
                    select(func.count(Captain.id))
                    .join(ServiceZone, ServiceZone.id == zone.id)
                    .where(
                        Captain.city_id == city_id,
                        Captain.status == CaptainStatus.approved,
                        Captain.is_online.is_(True),
                        Captain.current_latitude.is_not(None),
                        Captain.current_longitude.is_not(None),
                        in_zone,
                    )
                )
            ).scalar() or 0

            available_count = (
                await db.execute(
                    select(func.count(Captain.id))
                    .join(ServiceZone, ServiceZone.id == zone.id)
                    .where(
                        Captain.city_id == city_id,
                        Captain.status == CaptainStatus.approved,
                        Captain.is_online.is_(True),
                        Captain.is_available.is_(True),
                        Captain.current_latitude.is_not(None),
                        Captain.current_longitude.is_not(None),
                        in_zone,
                    )
                )
            ).scalar() or 0

        results.append(
            {
                "zone_id": zone.id,
                "zone_name": zone.name,
                "zone_type": zone.zone_type.value if hasattr(zone.zone_type, "value") else str(zone.zone_type),
                "is_active": zone.is_active,
                "online_captains": int(online_count),
                "available_captains": int(available_count),
            }
        )
    return results
