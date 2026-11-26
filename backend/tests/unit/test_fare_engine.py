"""Unit tests for Milestone 3 pricing resolution, promotion validation, and polyline decoding."""

from datetime import datetime, timedelta, timezone
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.city import City, ServiceZone
from app.models.fare import FareConfiguration
from app.models.promotion import DiscountType, Promotion
from app.services.fare_service import (
    evaluate_promotion_discount,
    resolve_active_fare_config,
)
from app.services.maps_service import decode_polyline


def test_decode_google_polyline():
    # Standard Google Polyline reference example: (38.5, -120.2), (40.7, -120.95), (43.252, -126.453)
    pts = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
    assert len(pts) == 3
    assert pts[0] == pytest.approx([38.5, -120.2], abs=1e-4)
    assert pts[1] == pytest.approx([40.7, -120.95], abs=1e-4)
    assert pts[2] == pytest.approx([43.252, -126.453], abs=1e-4)


@pytest.mark.asyncio
async def test_fare_config_resolution_priority(test_db: AsyncSession):
    now = datetime.now(timezone.utc)
    city = City(name="Bengaluru", state="Karnataka", slug="blr-fare", is_active=True, is_operationally_authorized=True)
    test_db.add(city)
    await test_db.flush()

    zone_a = ServiceZone(city_id=city.id, name="Zone A", slug="zone-a")
    zone_b = ServiceZone(city_id=city.id, name="Zone B", slug="zone-b")
    test_db.add_all([zone_a, zone_b])
    await test_db.flush()

    # Fallback when nothing exists
    cfg, scope = await resolve_active_fare_config(test_db, city.id, zone_a.id, zone_b.id, now_utc=now)
    assert cfg is None
    assert scope == "system_default"

    # Platform default
    plat_cfg = FareConfiguration(
        city_id=None, zone_id=None, name="Platform Default",
        base_fare_paise=1200, per_km_fare_paise=600, minimum_fare_paise=1800,
        is_active=True, effective_from=now - timedelta(days=1),
    )
    test_db.add(plat_cfg)
    await test_db.flush()
    cfg, scope = await resolve_active_fare_config(test_db, city.id, zone_a.id, zone_b.id, now_utc=now)
    assert cfg.id == plat_cfg.id
    assert scope == "platform_default"

    # City override beats platform default
    city_cfg = FareConfiguration(
        city_id=city.id, zone_id=None, name="City Fare",
        base_fare_paise=1500, per_km_fare_paise=700, minimum_fare_paise=2000,
        is_active=True, effective_from=now - timedelta(days=1),
    )
    test_db.add(city_cfg)
    await test_db.flush()
    cfg, scope = await resolve_active_fare_config(test_db, city.id, zone_a.id, zone_b.id, now_utc=now)
    assert cfg.id == city_cfg.id
    assert scope == "city"

    # Expired zone config is ignored; active zone config beats city config
    expired_zone = FareConfiguration(
        city_id=city.id, zone_id=zone_a.id, name="Expired Zone",
        base_fare_paise=3000, per_km_fare_paise=1000, minimum_fare_paise=4000,
        is_active=True, effective_from=now - timedelta(days=5), effective_until=now - timedelta(hours=1),
    )
    active_zone = FareConfiguration(
        city_id=city.id, zone_id=zone_a.id, name="Airport Zone Fare",
        base_fare_paise=2500, per_km_fare_paise=900, minimum_fare_paise=3500,
        is_active=True, effective_from=now - timedelta(days=1),
    )
    test_db.add_all([expired_zone, active_zone])
    await test_db.flush()
    cfg, scope = await resolve_active_fare_config(test_db, city.id, zone_a.id, zone_b.id, now_utc=now)
    assert cfg.id == active_zone.id
    assert scope == "zone"


@pytest.mark.asyncio
async def test_promotion_discount_evaluation(test_db: AsyncSession):
    now = datetime.now(timezone.utc)
    city_blr = City(name="Bengaluru", state="KA", slug="blr-promo", is_active=True, is_operationally_authorized=True)
    city_hyd = City(name="Hyderabad", state="TS", slug="hyd-promo", is_active=True, is_operationally_authorized=True)
    test_db.add_all([city_blr, city_hyd])
    await test_db.flush()

    fixed_promo = Promotion(
        code="BIKE20",
        discount_type=DiscountType.fixed,
        discount_value_paise=2000,
        minimum_fare_paise=3000,
        start_at=now - timedelta(days=1),
        end_at=now + timedelta(days=5),
        city_id=city_blr.id,
        is_active=True,
    )
    pct_promo = Promotion(
        code="SAVE50",
        discount_type=DiscountType.percentage,
        discount_percent=50.0,
        minimum_fare_paise=2000,
        maximum_discount_paise=2500,
        start_at=now - timedelta(days=1),
        end_at=now + timedelta(days=5),
        is_active=True,
    )
    expired_promo = Promotion(
        code="OLD10",
        discount_type=DiscountType.fixed,
        discount_value_paise=1000,
        minimum_fare_paise=0,
        start_at=now - timedelta(days=10),
        end_at=now - timedelta(days=1),
        is_active=True,
    )
    test_db.add_all([fixed_promo, pct_promo, expired_promo])
    await test_db.flush()

    # Fixed promo valid in Bengaluru when subtotal >= 3000p
    p, disc, err = await evaluate_promotion_discount(test_db, "bike20", None, city_blr.id, 5000, now_utc=now)
    assert err is None
    assert p.id == fixed_promo.id
    assert disc == 2000

    # Rejected below minimum fare
    _, disc, err = await evaluate_promotion_discount(test_db, "BIKE20", None, city_blr.id, 2500, now_utc=now)
    assert disc == 0
    assert "Minimum fare" in err

    # Rejected in wrong city
    _, disc, err = await evaluate_promotion_discount(test_db, "BIKE20", None, city_hyd.id, 5000, now_utc=now)
    assert disc == 0
    assert "city" in err.lower()

    # Percentage promo capped at maximum_discount_paise (2500p)
    p, disc, err = await evaluate_promotion_discount(test_db, "SAVE50", None, city_hyd.id, 8000, now_utc=now)
    assert err is None
    assert disc == 2500

    # Expired promo rejected
    _, disc, err = await evaluate_promotion_discount(test_db, "OLD10", None, city_blr.id, 5000, now_utc=now)
    assert disc == 0
    assert "expired" in err.lower()
