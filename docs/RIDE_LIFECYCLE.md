# Ride Lifecycle — Reisen

## 1. State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> REQUESTED : Passenger submits ride request

    REQUESTED --> SEARCHING_CAPTAIN : System begins captain search
    REQUESTED --> CANCELLED_BY_PASSENGER : Passenger cancels before search

    SEARCHING_CAPTAIN --> CAPTAIN_ASSIGNED : Captain accepts offer
    SEARCHING_CAPTAIN --> NO_CAPTAIN_AVAILABLE : All candidates rejected/timed out
    SEARCHING_CAPTAIN --> EXPIRED : Request TTL exceeded
    SEARCHING_CAPTAIN --> CANCELLED_BY_PASSENGER : Passenger cancels

    CAPTAIN_ASSIGNED --> CAPTAIN_ARRIVING : (implicit — assignment confirmed)
    CAPTAIN_ASSIGNED --> CANCELLED_BY_PASSENGER : Passenger cancels (charge may apply)
    CAPTAIN_ASSIGNED --> CANCELLED_BY_CAPTAIN : Captain cancels

    CAPTAIN_ARRIVING --> CAPTAIN_ARRIVED : Captain marks arrived
    CAPTAIN_ARRIVING --> CANCELLED_BY_PASSENGER : Passenger cancels (charge applies)
    CAPTAIN_ARRIVING --> CANCELLED_BY_CAPTAIN : Captain cancels

    CAPTAIN_ARRIVED --> IN_PROGRESS : OTP verified, ride started
    CAPTAIN_ARRIVED --> CANCELLED_BY_PASSENGER : Passenger cancels (charge applies)
    CAPTAIN_ARRIVED --> CANCELLED_BY_CAPTAIN : Captain cancels

    IN_PROGRESS --> COMPLETED : Captain ends ride
    IN_PROGRESS --> CANCELLED_BY_ADMIN : Admin emergency cancel

    COMPLETED --> [*]
    CANCELLED_BY_PASSENGER --> [*]
    CANCELLED_BY_CAPTAIN --> [*]
    CANCELLED_BY_ADMIN --> [*]
    NO_CAPTAIN_AVAILABLE --> [*]
    EXPIRED --> [*]
```

---

## 2. All States

| State | Description |
|---|---|
| `REQUESTED` | Passenger has submitted a ride request; fare estimated |
| `SEARCHING_CAPTAIN` | Assignment engine is iterating through nearby captains |
| `CAPTAIN_ASSIGNED` | A captain accepted the ride; navigating to pickup |
| `CAPTAIN_ARRIVING` | Captain has started navigation to pickup point |
| `CAPTAIN_ARRIVED` | Captain marked arrival at pickup; waiting for OTP |
| `IN_PROGRESS` | OTP verified; ride underway |
| `COMPLETED` | Captain ended the ride at destination |
| `CANCELLED_BY_PASSENGER` | Passenger cancelled |
| `CANCELLED_BY_CAPTAIN` | Captain cancelled after acceptance |
| `CANCELLED_BY_ADMIN` | Admin emergency cancellation |
| `NO_CAPTAIN_AVAILABLE` | Assignment engine exhausted all candidates |
| `EXPIRED` | Request exceeded `expires_at` without a captain |

---

## 3. Valid Transitions

| From | To | Trigger |
|---|---|---|
| `REQUESTED` | `SEARCHING_CAPTAIN` | Auto (system, on request creation) |
| `REQUESTED` | `CANCELLED_BY_PASSENGER` | Passenger API call |
| `SEARCHING_CAPTAIN` | `CAPTAIN_ASSIGNED` | Captain accepts offer |
| `SEARCHING_CAPTAIN` | `NO_CAPTAIN_AVAILABLE` | No captains left in pool |
| `SEARCHING_CAPTAIN` | `EXPIRED` | `expires_at` reached |
| `SEARCHING_CAPTAIN` | `CANCELLED_BY_PASSENGER` | Passenger API call |
| `CAPTAIN_ASSIGNED` | `CAPTAIN_ARRIVING` | Captain taps "Start Navigation" |
| `CAPTAIN_ASSIGNED` | `CANCELLED_BY_PASSENGER` | Passenger API call |
| `CAPTAIN_ASSIGNED` | `CANCELLED_BY_CAPTAIN` | Captain API call |
| `CAPTAIN_ARRIVING` | `CAPTAIN_ARRIVED` | Captain taps "I Have Arrived" |
| `CAPTAIN_ARRIVING` | `CANCELLED_BY_PASSENGER` | Passenger API call |
| `CAPTAIN_ARRIVING` | `CANCELLED_BY_CAPTAIN` | Captain API call |
| `CAPTAIN_ARRIVED` | `IN_PROGRESS` | OTP verified |
| `CAPTAIN_ARRIVED` | `CANCELLED_BY_PASSENGER` | Passenger API call |
| `CAPTAIN_ARRIVED` | `CANCELLED_BY_CAPTAIN` | Captain API call |
| `IN_PROGRESS` | `COMPLETED` | Captain taps "End Ride" |
| `IN_PROGRESS` | `CANCELLED_BY_ADMIN` | Admin API call |

Any other transition is rejected with `400 Bad Request`.

---

## 4. Assignment Engine (10 Steps)

The assignment engine runs as a background task triggered immediately when a ride enters `SEARCHING_CAPTAIN`.

```
Step 1: SPATIAL QUERY
  SELECT captains within max_search_radius_km from pickup_location
  WHERE is_online = TRUE AND status = 'active'
  AND current_location IS NOT NULL
  AND last_location_at > NOW() - INTERVAL '30 seconds'
  ORDER BY ST_Distance(current_location, pickup_point) ASC
  LIMIT 10

Step 2: FILTER ASSIGNED
  Exclude captains already assigned to an active ride.

Step 3: FILTER ZONE
  ST_Within(captain.current_location, service_zone.boundary)
  → Only captains inside an active service zone.

Step 4: RANK
  Primary sort: distance ASC
  Secondary sort: rating DESC (tie-breaker)

Step 5: OFFER (attempt loop)
  For each ranked captain (up to max_assignment_attempts):

    a. Create RideAssignment record (attempt_number, offered_at)
    b. Send WebSocket message to captain:
       { "type": "ride_offer", "ride_id": "...", "pickup": {...}, "fare": ... }
    c. Publish to Redis channel: captain:{captain_id}:offer
    d. Wait captain_acceptance_timeout_seconds for response

Step 6: ACCEPT PATH
  Captain sends { "type": "accept", "ride_id": "..." } via WebSocket
  → Update RideAssignment: response = 'accepted', responded_at = NOW()
  → Update Ride: captain_id, status = CAPTAIN_ASSIGNED
  → Notify passenger: "Captain assigned" via WebSocket
  → STOP loop

Step 7: REJECT / TIMEOUT PATH
  → Update RideAssignment: response = 'rejected' | 'timeout'
  → Move to next captain in ranked list

Step 8: DUPLICATE ACCEPTANCE GUARD
  If two WebSocket workers process acceptance simultaneously,
  use a Redis SETNX lock keyed on ride_id.
  First to acquire wins; second gets "already assigned" and ignored.

Step 9: EXHAUSTION
  If all candidates rejected/timed out:
  → Update Ride status = NO_CAPTAIN_AVAILABLE
  → Notify passenger via WebSocket

Step 10: EXPIRY WATCHDOG
  A Celery beat task runs every 30 seconds and sets
  status = EXPIRED for any REQUESTED/SEARCHING_CAPTAIN ride
  whose expires_at has passed.
```

---

## 5. Ride-Start OTP Verification

When the ride enters `CAPTAIN_ARRIVED`:

1. System generates a random 4-digit OTP.
2. OTP is hashed and stored in `Rides.otp`.
3. OTP is sent to the passenger via SMS and displayed in the passenger app.
4. Captain enters the OTP on their device.
5. `POST /api/v1/rides/{ride_id}/verify-otp` with `{ "otp": "1234" }`.
6. Backend verifies hash; if correct:
   - Sets `Rides.otp_verified_at = NOW()`
   - Transitions ride to `IN_PROGRESS`
   - Records `actual_pickup_at`
7. If incorrect: increment attempt counter; after 3 failures, alert ops team.

---

## 6. Cancellation Rules and Charges

| Scenario | Cancellation Charge |
|---|---|
| Passenger cancels in `REQUESTED` or `SEARCHING_CAPTAIN` | No charge |
| Passenger cancels in `CAPTAIN_ASSIGNED` within grace period (2 min) | No charge |
| Passenger cancels in `CAPTAIN_ASSIGNED` after grace period | Flat cancellation fee (city config) |
| Passenger cancels in `CAPTAIN_ARRIVING` | Cancellation fee |
| Passenger cancels in `CAPTAIN_ARRIVED` | Cancellation fee + waiting charges |
| Captain cancels (any post-assignment state) | No charge to passenger; captain cancellation rate tracked |
| Admin cancels | No charge; refund initiated if payment was made |

Cancellation charges are calculated at the time of cancellation and recorded in `FareBreakdowns` with `total_fare = cancellation_fee`.

**Captain Cancellation Rate**: Tracked on `Captains`. Excessive cancellations trigger an automated review flag.

---

## 7. Edge Cases

### 7.1 Request Timeout
If no captain accepts within the request's `expires_at` window (city-configurable), the Celery expiry watchdog sets `status = EXPIRED`. Passenger is notified via WebSocket and push notification.

### 7.2 Duplicate Acceptance Race Condition
When multiple WebSocket workers receive acceptance signals near-simultaneously (e.g. during horizontal scaling):

- A Redis `SETNX ride_assign:{ride_id}` lock is acquired atomically before writing the assignment.
- Only the first worker to acquire the lock proceeds; others receive a lock-failure response and reply to the captain with "ride already assigned — please wait for a new offer".

### 7.3 GPS Signal Loss (Captain)
- If `LocationUpdates` stop arriving for > 30 seconds during `IN_PROGRESS`, the passenger is shown a "Captain location unavailable" indicator.
- After 2 minutes of no location updates, the ops team is alerted via an internal notification.
- The ride is NOT auto-cancelled — it continues until the captain ends it or admin intervenes.

### 7.4 Captain App Crash During IN_PROGRESS
- Ride status remains `IN_PROGRESS` in the database.
- Captain reconnects via WebSocket; the app fetches the current ride state and resumes.
- OTP re-verification is NOT required after reconnect.

### 7.5 Network Loss on Assignment Offer
- If the captain's WebSocket disconnects mid-offer, the offer is treated as a timeout after `captain_acceptance_timeout_seconds`.
- The assignment engine proceeds to the next candidate.
