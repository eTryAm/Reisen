"""Unit tests for fare calculation service."""

import pytest

from app.services.fare_service import calculate_fare


def test_standard_fare_calculation():
    # Base 15 INR (1500p) + 5 km * 7 INR (700p) = 5000p
    res = calculate_fare(
        distance_km=5.0,
        base_fare_paise=1500,
        per_km_fare_paise=700,
        minimum_fare_paise=2000,
    )
    assert res.base_fare_paise == 1500
    assert res.distance_fare_paise == 3500
    assert res.waiting_fare_paise == 0
    assert res.final_fare_paise == 5000


def test_minimum_fare_enforced():
    # 0.2 km -> 1500 + 140 = 1640p, below minimum 2000p
    res = calculate_fare(
        distance_km=0.2,
        base_fare_paise=1500,
        per_km_fare_paise=700,
        minimum_fare_paise=2000,
    )
    assert res.subtotal_paise == 2000
    assert res.final_fare_paise == 2000


def test_waiting_charges_after_free_minutes():
    # 6 minutes wait, 3 free -> 3 billable * 100p = 300p
    res = calculate_fare(
        distance_km=4.0,
        base_fare_paise=1500,
        per_km_fare_paise=700,
        minimum_fare_paise=2000,
        waiting_minutes=6.0,
        free_waiting_minutes=3,
        waiting_charge_per_min_paise=100,
    )
    assert res.waiting_fare_paise == 300
    assert res.final_fare_paise == 1500 + 2800 + 300


def test_promo_discount_capped_at_subtotal():
    res = calculate_fare(
        distance_km=2.0,
        base_fare_paise=1500,
        per_km_fare_paise=700,
        minimum_fare_paise=2000,
        promo_discount_paise=10000,
    )
    assert res.subtotal_paise == 2900
    assert res.promo_discount_paise == 2900
    assert res.final_fare_paise == 0


def test_negative_distance_raises():
    with pytest.raises(ValueError):
        calculate_fare(
            distance_km=-1.0,
            base_fare_paise=1500,
            per_km_fare_paise=700,
            minimum_fare_paise=2000,
        )
