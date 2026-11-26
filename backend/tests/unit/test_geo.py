"""Unit tests for geographic & spatial validation utilities."""

from datetime import datetime, timezone
import pytest

from app.services.geo_service import (
    geometry_to_geojson_and_coords,
    haversine_km,
    is_within_operating_hours,
    validate_and_build_polygon_ewkt,
)


def test_validate_polygon_auto_closes_ring():
    coords = [
        [77.60, 12.95],
        [77.65, 12.95],
        [77.65, 12.99],
        [77.60, 12.99],
    ]
    ewkt = validate_and_build_polygon_ewkt(coords)
    assert ewkt.startswith("SRID=4326;POLYGON((")
    geojson, ring = geometry_to_geojson_and_coords(ewkt)
    assert geojson is not None
    assert geojson["type"] == "Polygon"
    assert ring is not None
    assert ring[0] == ring[-1]
    assert len(ring) == 5


def test_validate_polygon_rejects_fewer_than_three_points():
    with pytest.raises(ValueError, match="at least 3"):
        validate_and_build_polygon_ewkt([[77.6, 12.9], [77.7, 12.9]])


def test_validate_polygon_rejects_bowtie_self_intersection():
    bowtie = [
        [77.60, 12.95],
        [77.65, 12.99],
        [77.65, 12.95],
        [77.60, 12.99],
    ]
    with pytest.raises(ValueError, match="Invalid polygon geometry"):
        validate_and_build_polygon_ewkt(bowtie)


def test_validate_polygon_rejects_collinear_points():
    collinear = [
        [77.60, 12.95],
        [77.62, 12.95],
        [77.64, 12.95],
    ]
    with pytest.raises(ValueError, match="Invalid polygon geometry|area must be greater than zero"):
        validate_and_build_polygon_ewkt(collinear)


def test_validate_polygon_rejects_out_of_bounds_coords():
    with pytest.raises(ValueError, match="out of bounds"):
        validate_and_build_polygon_ewkt([[190.0, 12.9], [77.6, 12.9], [77.6, 13.0]])
    with pytest.raises(ValueError, match="out of bounds"):
        validate_and_build_polygon_ewkt([[77.6, -95.0], [77.6, 12.9], [77.7, 13.0]])


def test_haversine_distance():
    # Bengaluru Indiranagar to Koramangala (~5 km)
    d = haversine_km(12.9784, 77.6408, 12.9352, 77.6245)
    assert 4.5 <= d <= 5.8
    assert haversine_km(12.97, 77.64, 12.97, 77.64) == 0.0


def test_operating_hours_standard_and_overnight_windows():
    # 06:00 - 23:00 IST (UTC+05:30): 12:00 UTC = 17:30 IST (inside), 20:00 UTC = 01:30 IST (outside)
    inside_day = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
    outside_night = datetime(2026, 11, 25, 20, 0, tzinfo=timezone.utc)
    assert is_within_operating_hours("06:00", "23:00", "Asia/Kolkata", now_utc=inside_day) is True
    assert is_within_operating_hours("06:00", "23:00", "Asia/Kolkata", now_utc=outside_night) is False

    # Overnight window 22:00 - 04:00 IST: 17:30 IST (outside), 01:30 IST (inside)
    assert is_within_operating_hours("22:00", "04:00", "Asia/Kolkata", now_utc=inside_day) is False
    assert is_within_operating_hours("22:00", "04:00", "Asia/Kolkata", now_utc=outside_night) is True

    # 24/7 when None
    assert is_within_operating_hours(None, None, "Asia/Kolkata", now_utc=outside_night) is True
