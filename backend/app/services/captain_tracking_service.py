"""
Captain Live Location Tracking, Anti-Spoofing, Current-Location Store & DB Retention Service.

Architecture:
- Live GPS state (`latitude`, `longitude`, `accuracy_meters`, `speed_kmh`, `bearing`,
  `updated_at`, `is_stale`) is stored in Redis with TTL so reads stay fast without
  flooding PostgreSQL.
- Historical `LocationUpdate` DB rows are throttled by movement threshold
  (`CAPTAIN_LOCATION_MIN_MOVE_METERS`) or minimum DB interval
  (`CAPTAIN_LOCATION_DB_WRITE_SECONDS`) to avoid unnecessary database writes.
- Real-time location updates are pushed strictly to the ride's authorized passenger
  and any authorized WebSocket ride subscribers.
"""

from datetime import datetime, timezone
import json
import math
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.captain import Captain, CaptainStatus
from app.models.passenger import Passenger
from app.models.ride import LocationUpdate, Ride, RideRequest, RideRequestStatus
from app.models.user import User, UserType
from app.services.geo_service import haversine_km
from app.websockets.manager import ws_manager


def _parse_iso_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    try:
        lat_f = round(float(latitude), 6)
        lng_f = round(float(longitude), 6)
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid coordinates")
    if not (math.isfinite(lat_f) and math.isfinite(lng_f)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Non-finite coordinates")
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Coordinates out of bounds [-90..90, -180..180]",
        )
    return lat_f, lng_f


class CaptainTrackingService:
    """Modular tracking & retention service for Captain live GPS coordinates."""

    @staticmethod
    async def record_captain_location(
        db: AsyncSession,
        redis: Any,
        captain: Captain,
        latitude: float,
        longitude: float,
        *,
        accuracy_meters: Optional[float] = None,
        speed_kmh: Optional[float] = None,
        bearing: Optional[float] = None,
        ride_id: Optional[UUID] = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        lat_f, lng_f = _validate_coordinates(latitude, longitude)
        now_utc = datetime.now(timezone.utc)

        if accuracy_meters is not None and (not math.isfinite(accuracy_meters) or accuracy_meters < 0):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid GPS accuracy")

        # Read previous coordinate snapshot for anti-spoofing + DB write throttling
        prev_lat = captain.current_latitude
        prev_lng = captain.current_longitude
        prev_ts = _as_utc(captain.location_updated_at)
        last_db_ts = prev_ts

        if redis is not None:
            try:
                raw_cached = await redis.get(f"captain:loc:{captain.id}")
                if raw_cached:
                    cached_obj = json.loads(raw_cached)
                    prev_lat = cached_obj.get("latitude", prev_lat)
                    prev_lng = cached_obj.get("longitude", prev_lng)
                    prev_ts = _parse_iso_dt(cached_obj.get("updated_at")) or prev_ts
                raw_db_ts = await redis.get(f"captain:loc_db:{captain.id}")
                if raw_db_ts:
                    last_db_ts = _parse_iso_dt(raw_db_ts) or last_db_ts
            except Exception:
                pass

        # Basic GPS anti-spoofing: reject impossible teleportation jumps
        if prev_lat is not None and prev_lng is not None and prev_ts is not None:
            dt_sec = (now_utc - prev_ts).total_seconds()
            jump_km = haversine_km(float(prev_lat), float(prev_lng), lat_f, lng_f)
            if 0 <= dt_sec <= 300 and jump_km > 0.5:
                implied_speed = jump_km / (max(dt_sec, 1.0) / 3600.0)
                if implied_speed > settings.MAX_CAPTAIN_SPEED_KMH:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Implausible GPS jump rejected",
                    )

        # Resolve active ride belonging strictly to this captain
        active_ride: Optional[Ride] = None
        active_req: Optional[RideRequest] = None
        if ride_id is not None:
            active_ride = (
                await db.execute(
                    select(Ride).where(Ride.id == ride_id, Ride.captain_id == captain.id)
                )
            ).scalar_one_or_none()
            if active_ride:
                active_req = (
                    await db.execute(select(RideRequest).where(RideRequest.id == active_ride.request_id))
                ).scalar_one_or_none()
        else:
            row = (
                await db.execute(
                    select(Ride, RideRequest)
                    .join(RideRequest, RideRequest.id == Ride.request_id)
                    .where(
                        Ride.captain_id == captain.id,
                        RideRequest.status.in_(
                            [
                                RideRequestStatus.assigned,
                                RideRequestStatus.captain_arrived,
                                RideRequestStatus.in_progress,
                            ]
                        ),
                    )
                    .order_by(Ride.created_at.desc())
                    .limit(1)
                )
            ).first()
            if row:
                active_ride, active_req = row

        # Update Captain current coordinates cleanly
        captain.current_latitude = lat_f
        captain.current_longitude = lng_f
        captain.location_updated_at = now_utc

        moved_m = (
            haversine_km(float(prev_lat), float(prev_lng), lat_f, lng_f) * 1000.0
            if prev_lat is not None and prev_lng is not None
            else float("inf")
        )
        elapsed_db_s = (now_utc - last_db_ts).total_seconds() if last_db_ts is not None else float("inf")
        should_write_history = (
            moved_m >= settings.CAPTAIN_LOCATION_MIN_MOVE_METERS
            or elapsed_db_s >= settings.CAPTAIN_LOCATION_DB_WRITE_SECONDS
            or active_ride is not None and prev_ts is None
        )

        if should_write_history:
            db.add(
                LocationUpdate(
                    captain_id=captain.id,
                    ride_id=active_ride.id if active_ride else None,
                    latitude=lat_f,
                    longitude=lng_f,
                    accuracy_meters=accuracy_meters,
                    speed_kmh=speed_kmh,
                    bearing=bearing,
                    timestamp=now_utc,
                    is_stale=False,
                )
            )

        passenger_user_id: Optional[UUID] = None
        if active_ride and active_req:
            passenger_user_id = (
                await db.execute(select(Passenger.user_id).where(Passenger.id == active_ride.passenger_id))
            ).scalar_one_or_none()

        await db.commit()

        loc_snapshot = {
            "captain_id": str(captain.id),
            "latitude": lat_f,
            "longitude": lng_f,
            "accuracy_meters": accuracy_meters,
            "speed_kmh": speed_kmh,
            "bearing": bearing,
            "updated_at": now_utc.isoformat(),
            "is_available": captain.is_available,
            "is_online": captain.is_online,
            "city_id": str(captain.city_id) if captain.city_id else None,
            "is_stale": False,
        }
        if redis is not None:
            ttl = max(90, settings.CAPTAIN_LOCATION_STALE_SECONDS * 2)
            try:
                await redis.set(f"captain:loc:{captain.id}", json.dumps(loc_snapshot), ex=ttl)
                if should_write_history:
                    await redis.set(f"captain:loc_db:{captain.id}", now_utc.isoformat(), ex=3600)
            except Exception:
                pass

        if active_ride and active_req and (passenger_user_id or ws_manager.has_ride_subscribers(str(active_ride.id))):
            ws_payload = {
                "type": "captain_location",
                "event": "ride:captain:location",
                "request_id": str(active_req.id),
                "ride_id": str(active_ride.id),
                "captain_id": str(captain.id),
                "latitude": lat_f,
                "longitude": lng_f,
                "accuracy_meters": accuracy_meters,
                "speed_kmh": speed_kmh,
                "bearing": bearing,
                "updated_at": now_utc.isoformat(),
                "is_stale": False,
            }
            await ws_manager.broadcast_ride_location(
                str(active_ride.id),
                str(passenger_user_id) if passenger_user_id else None,
                ws_payload,
            )

        return {
            "latitude": lat_f,
            "longitude": lng_f,
            "accuracy_meters": accuracy_meters,
            "speed_kmh": speed_kmh,
            "bearing": bearing,
            "updated_at": now_utc.isoformat(),
            "history_persisted": should_write_history,
        }

    @staticmethod
    async def get_nearby_available_captains(
        lat: float,
        lng: float,
        radius_km: float,
        db: AsyncSession,
        redis: Any = None,
        vehicle_category_slug: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        lat_f, lng_f = _validate_coordinates(lat, lng)
        settings = get_settings()
        now_utc = datetime.now(timezone.utc)

        rows = (
            await db.execute(
                select(Captain).where(
                    Captain.status == CaptainStatus.approved,
                    Captain.is_online.is_(True),
                    Captain.is_available.is_(True),
                    Captain.current_latitude.is_not(None),
                    Captain.current_longitude.is_not(None),
                )
            )
        ).scalars().all()

        from app.models.captain import Vehicle
        from app.models.vehicle_category import resolve_category_slug_from_vehicle_type
        from app.services.vehicle_category_service import (
            compute_captain_eligible_category_slugs,
            get_all_vehicle_categories,
        )

        captain_ids = [c.id for c in rows]
        vehicles_by_cap: dict[UUID, list[Vehicle]] = {cid: [] for cid in captain_ids}
        if captain_ids:
            v_rows = (
                await db.execute(
                    select(Vehicle)
                    .where(Vehicle.captain_id.in_(captain_ids))
                    .order_by(Vehicle.is_active.desc(), Vehicle.created_at.desc())
                )
            ).scalars().all()
            for v in v_rows:
                vehicles_by_cap.setdefault(v.captain_id, []).append(v)

        all_cats = await get_all_vehicle_categories(db, auto_seed_if_empty=True)
        cats_by_id = {c.id: c for c in all_cats}
        cats_by_slug = {c.slug.lower(): c for c in all_cats}
        target_slug = (
            resolve_category_slug_from_vehicle_type(vehicle_category_slug)
            if vehicle_category_slug and vehicle_category_slug.strip()
            else None
        )

        nearby: list[dict[str, Any]] = []
        for cap in rows:
            eligible_slugs = await compute_captain_eligible_category_slugs(
                db,
                cap,
                vehicles=vehicles_by_cap.get(cap.id, []),
                categories_by_id=cats_by_id,
                categories_by_slug=cats_by_slug,
            )
            if not eligible_slugs:
                continue
            if target_slug is not None and target_slug not in eligible_slugs:
                continue

            primary_slug = target_slug if target_slug in eligible_slugs else next(iter(eligible_slugs))
            primary_cat = cats_by_slug.get(primary_slug)

            c_lat = cap.current_latitude
            c_lng = cap.current_longitude
            updated_at = _as_utc(cap.location_updated_at)
            bearing: Optional[float] = None

            if redis is not None:
                try:
                    raw = await redis.get(f"captain:loc:{cap.id}")
                    if raw:
                        snap = json.loads(raw)
                        c_lat = float(snap.get("latitude", c_lat))
                        c_lng = float(snap.get("longitude", c_lng))
                        updated_at = _parse_iso_dt(snap.get("updated_at")) or updated_at
                        bearing = snap.get("bearing")
                except Exception:
                    pass

            if c_lat is None or c_lng is None:
                continue

            age_seconds = int((now_utc - updated_at).total_seconds()) if updated_at else 0
            is_stale = updated_at is not None and age_seconds > settings.CAPTAIN_LOCATION_STALE_SECONDS
            if is_stale:
                continue

            dist = haversine_km(lat_f, lng_f, float(c_lat), float(c_lng))
            if dist <= radius_km:
                nearby.append(
                    {
                        "captain_id": str(cap.id),
                        "latitude": float(c_lat),
                        "longitude": float(c_lng),
                        "bearing": bearing,
                        "distance_km": round(dist, 2),
                        "updated_at": updated_at.isoformat() if updated_at else None,
                        "is_stale": False,
                        "vehicle_category_slug": primary_slug,
                        "vehicle_category_name": primary_cat.display_name if primary_cat else primary_slug.title(),
                    }
                )

        nearby.sort(key=lambda item: item["distance_km"])
        return nearby[:20]

    @staticmethod
    async def authorize_ride_location_subscription(
        user: User, ride_or_request_id: UUID, db: AsyncSession
    ) -> Ride:
        """Verify user owns or drives this active ride (or is admin) before WS tracking subscription."""
        ride = (
            await db.execute(select(Ride).where(Ride.id == ride_or_request_id))
        ).scalar_one_or_none()
        if ride is None:
            req = (
                await db.execute(select(RideRequest).where(RideRequest.id == ride_or_request_id))
            ).scalar_one_or_none()
            if req is not None:
                ride = (
                    await db.execute(select(Ride).where(Ride.request_id == req.id))
                ).scalar_one_or_none()

        if ride is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride not found")

        utype = user.user_type.value if hasattr(user.user_type, "value") else str(user.user_type)
        if utype == UserType.admin.value:
            return ride

        if utype == UserType.passenger.value:
            passenger = (
                await db.execute(select(Passenger).where(Passenger.user_id == user.id))
            ).scalar_one_or_none()
            if passenger and passenger.id == ride.passenger_id:
                return ride

        if utype == UserType.captain.value:
            captain = (
                await db.execute(select(Captain).where(Captain.user_id == user.id))
            ).scalar_one_or_none()
            if captain and captain.id == ride.captain_id:
                return ride

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to subscribe to this ride's live location",
        )
