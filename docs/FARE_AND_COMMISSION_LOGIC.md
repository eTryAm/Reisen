# Fare & Commission Logic — Reisen

## 1. Fare Formula

```
total_fare = MAX(
    base_fare + (actual_distance_km × per_km_rate) + waiting_fare,
    minimum_fare
)
```

All fare parameters are sourced from the **FareConfiguration** record active at the time the ride request is created. The applicable configuration is snapshotted into `RideRequests.fare_config_snapshot` at request time, ensuring fare rule changes do not affect in-progress rides.

---

## 2. Component Breakdown

### 2.1 Base Fare
A flat amount charged for every ride regardless of distance.  
Covers: platform overhead, booking cost, minimum viable captain compensation.

```
base_fare = FareConfiguration.base_fare
```

### 2.2 Distance Fare
```
distance_fare = actual_distance_km × per_km_rate
```
`actual_distance_km` is determined by the Google Maps Directions API route at the end of the ride (using actual GPS path recorded in `LocationUpdates` for completed rides, or a straight-line fallback if GPS data is sparse).

### 2.3 Waiting Charge
Charged when a captain waits at the pickup point beyond the free waiting window.

```
billable_waiting_minutes = MAX(
    waiting_minutes_at_pickup - FareConfiguration.free_waiting_minutes,
    0
)
waiting_fare = billable_waiting_minutes × per_minute_waiting_rate
```

Waiting time is tracked from `CAPTAIN_ARRIVED` timestamp to OTP verification (`otp_verified_at`).

### 2.4 Minimum Fare Floor
```
if (base_fare + distance_fare + waiting_fare) < minimum_fare:
    total_fare = minimum_fare
```

This protects captain earnings on very short rides.

---

## 3. Surge Pricing (Designed, Not Implemented in M1)

The fare model is designed to accommodate surge pricing. The `FareBreakdowns.surge_multiplier` column defaults to `1.0`. When surge is active:

```
surged_fare = (base_fare + distance_fare + waiting_fare) × surge_multiplier
total_fare = MAX(surged_fare, minimum_fare)
```

**Future implementation plan**:
1. A Redis-backed demand monitor tracks active ride requests vs. online captains per zone.
2. When `requests / captains > surge_threshold` (city-configurable), a surge zone is created.
3. The active `FareConfiguration` for that zone has `surge_multiplier > 1.0`.
4. Passengers see a surge indicator before confirming the booking.

---

## 4. Commission Calculation

```
platform_commission = total_fare × commission_rate
captain_net_earning = total_fare - platform_commission
```

`commission_rate` is taken from the **CommissionConfiguration** active at ride completion time (not request time — final commission is computed at completion). The rate and configuration ID are stored in the `FinancialLedger` entry.

**Example** (20% commission, ₹150 ride):
```
platform_commission = 150 × 0.20 = ₹30
captain_net_earning = 150 - 30 = ₹120
```

---

## 5. Cash Flow — Cash Payment Mode

The majority of Indian rides are paid in cash. The flow is:

```
1. Passenger pays captain ₹150 cash at ride end.
2. A CashCollection record is created:
   amount_collected = ₹150
   commission_owed  = ₹30
3. Captain's cash_balance on the Captains table increases by ₹30
   (the amount owed to the platform).
4. At settlement time, the captain remits ₹30 to the platform
   (via UPI transfer to platform account, or deducted from bonus/wallet).
5. CashCollection.is_remitted = TRUE, remitted_at = NOW()
6. Captains.cash_balance decreases by ₹30.
```

Captains with `cash_balance > city threshold` are flagged and may be temporarily blocked from accepting new rides until they remit.

---

## 6. Ledger Entry Structure

Every completed ride generates a `FinancialLedger` row:

```json
{
  "ride_id": "<uuid>",
  "captain_id": "<uuid>",
  "entry_type": "ride_earning",
  "gross_fare": 150.00,
  "commission_amount": 30.00,
  "net_captain_earning": 120.00,
  "payment_mode": "cash",
  "commission_config_snapshot": {
    "commission_rate": 0.20,
    "config_id": "<uuid>",
    "effective_from": "2024-01-01T00:00:00Z"
  },
  "settled": false
}
```

The ledger is **append-only and immutable**. Corrections are made via new entries of `entry_type = "adjustment"` with positive or negative values.

---

## 7. Settlement Process

Settlements are generated on a configurable schedule (daily/weekly per city):

```
1. Query FinancialLedger WHERE captain_id = X AND settled = FALSE
2. Sum net_captain_earning across all unsettled entries
3. Subtract cash_balance (amounts captain already holds in cash)
4. Result = net_payout_to_captain (may be 0 or negative if cash balance high)
5. Create Settlement record
6. Mark all included FinancialLedger rows: settled = TRUE, settlement_id = <new settlement>
7. If net_payout > 0: initiate bank transfer / UPI payout
8. Update Settlement.status = 'paid' on successful transfer
```

---

## 8. Pricing Versioning

**Problem**: Fare rules change over time, but historical rides must reflect the rates that were active at booking time.

**Solution**:
1. `RideRequests.fare_config_snapshot` stores a JSON copy of the `FareConfiguration` at request time (for the estimated fare).
2. `FareBreakdowns.fare_config_id` references the active `FareConfiguration` at ride completion.
3. `FinancialLedger.commission_config_snapshot` stores the commission rate used.

This means disputes and audits can always reconstruct exactly why a fare was what it was, even years later.

---

## 9. City-Specific and Zone-Specific Overrides

Fare lookup priority (highest specificity wins):

```
1. Active FareConfiguration WHERE zone_id = <service_zone_of_pickup> (most specific)
2. Active FareConfiguration WHERE city_id = <city> AND zone_id IS NULL (city default)
3. Error: no fare configuration — ops team alert
```

Zone-specific configs are used for premium zones (e.g. airports, tech parks) with higher base fares, or for promotional zones with reduced rates.

---

## 10. FareBreakdown Record Example

```json
{
  "ride_id": "<uuid>",
  "fare_config_id": "<uuid>",
  "base_fare": 30.00,
  "distance_fare": 96.00,
  "waiting_fare": 10.00,
  "surge_multiplier": 1.0,
  "discount_amount": 0.00,
  "total_fare": 136.00,
  "currency": "INR"
}
```

The fare is presented to the passenger as an itemised receipt post-ride.

---

## 11. Promo Code Application

```
discounted_fare = total_fare
if promo applied:
    if promo.discount_type == 'percentage':
        discount = MIN(total_fare × promo.discount_value / 100, promo.max_discount_cap)
    else:  # flat
        discount = MIN(promo.discount_value, total_fare)
    discounted_fare = total_fare - discount
    FareBreakdowns.discount_amount = discount
    FareBreakdowns.total_fare = discounted_fare
```

The platform bears the promo discount (commission is calculated on the **pre-discount** fare to avoid captain income reduction).
