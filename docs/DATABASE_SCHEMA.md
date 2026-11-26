# Database Schema — Reisen

## 1. Design Principles

- **UUID primary keys** on every table — avoids enumeration, safe in URLs, globally unique.
- **Soft deletes** — `is_deleted BOOLEAN DEFAULT FALSE` + `deleted_at TIMESTAMPTZ`. Financial and ride records are never hard-deleted.
- **Audit timestamps** — every table has `created_at` and `updated_at` (auto-updated via trigger or ORM event).
- **PostGIS geometry** — location columns use `GEOMETRY(POINT, 4326)` and boundary columns use `GEOMETRY(POLYGON, 4326)`.
- **JSONB** — flexible metadata stored as JSONB (e.g. fare breakdown line items, audit log payloads).

---

## 2. ER Diagram (Core Relationships)

```mermaid
erDiagram
    Users ||--o| UserProfiles : "has"
    Users }o--o{ Roles : "via UserRoles"
    Roles }o--o{ Permissions : "via RolePermissions"
    Users ||--o| Captains : "is-a"
    Users ||--o| Passengers : "is-a"
    Captains ||--o{ CaptainDocuments : "submits"
    Captains ||--o{ Vehicles : "owns"
    Vehicles ||--o{ VehicleDocuments : "has"
    Cities ||--o{ ServiceZones : "contains"
    Cities ||--o| CitySettings : "has"
    Captains }o--|| Cities : "operates-in"
    Passengers ||--o{ RideRequests : "makes"
    Passengers ||--o{ PassengerSavedLocations : "saves"
    Passengers ||--o{ PassengerRecentSearches : "searches"
    Passengers ||--o{ PassengerSOSAlerts : "triggers"
    RideRequests ||--o{ PassengerSOSAlerts : "context-for"
    RideRequests ||--o| Rides : "becomes"
    Rides ||--o| RideAssignments : "has"
    Rides ||--o{ RideStatusHistory : "logs"
    Rides ||--o{ LocationUpdates : "tracks"
    Rides ||--o| FareBreakdowns : "has"
    Rides ||--o{ Payments : "has"
    Rides ||--o| Ratings : "has"
    Rides ||--o| Reviews : "has"
    FareConfigurations ||--o{ FareBreakdowns : "prices"
    CommissionConfigurations ||--o{ FinancialLedger : "defines"
    FinancialLedger ||--o{ Settlements : "grouped-in"
    Captains ||--o{ CashCollections : "submits"
    Users ||--o{ SupportTickets : "raises"
    Users ||--o{ Notifications : "receives"
    NotificationTemplates ||--o{ Notifications : "generates"
    Users ||--o{ EmergencyContacts : "has"
    Users ||--o{ AuditLogs : "generates"
```

---

## 3. Table Descriptions

### 3.1 Users
Central identity table. Every human actor in the system (passenger, captain, admin) has a row here.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `mobile_number` | VARCHAR(15) UNIQUE | E.164 format; nullable for admin-only accounts |
| `email` | VARCHAR(255) UNIQUE | Nullable for passenger/captain |
| `hashed_password` | TEXT | Null for OTP-only users |
| `totp_secret` | TEXT | Encrypted; admin MFA only |
| `is_active` | BOOLEAN | Account enabled/disabled |
| `is_verified` | BOOLEAN | Mobile/email verified |
| `last_login_at` | TIMESTAMPTZ | |
| `is_deleted` / `deleted_at` | BOOLEAN / TIMESTAMPTZ | Soft delete |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

### 3.2 UserProfiles
Extended personal data separated for privacy and performance.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `user_id` | UUID FK → Users | 1:1 |
| `full_name` | VARCHAR(255) | |
| `profile_picture_url` | TEXT | |
| `date_of_birth` | DATE | |
| `gender` | VARCHAR(20) | |
| `preferred_language` | VARCHAR(10) | |

### 3.3 Roles
Named roles in the RBAC system.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `name` | VARCHAR(100) UNIQUE | e.g. `SuperAdmin`, `CityAdmin` |
| `description` | TEXT | |
| `is_system_role` | BOOLEAN | System roles cannot be deleted |

### 3.4 Permissions
Atomic permission strings checked in middleware.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `code` | VARCHAR(100) UNIQUE | e.g. `rides:view`, `captains:verify` |
| `description` | TEXT | |
| `resource` | VARCHAR(50) | Grouping (rides, captains, finance…) |

### 3.5 UserRoles
Many-to-many join: users ↔ roles. Optionally scoped to a city.

| Column | Type | Notes |
|---|---|---|
| `user_id` | UUID FK → Users | |
| `role_id` | UUID FK → Roles | |
| `city_id` | UUID FK → Cities | Nullable; scopes CityAdmin |
| `assigned_by` | UUID FK → Users | |
| `assigned_at` | TIMESTAMPTZ | |

### 3.6 RolePermissions
Many-to-many join: roles ↔ permissions.

| Column | Type | Notes |
|---|---|---|
| `role_id` | UUID FK → Roles | |
| `permission_id` | UUID FK → Permissions | |

### 3.7 Cities
Operational cities where Reisen is active. Newly created cities always start with `is_active = FALSE` and `is_operationally_authorized = FALSE` until compliance verification is completed.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `name` | VARCHAR(255) | |
| `state` | VARCHAR(255) | |
| `country` | VARCHAR(100) DEFAULT 'India' | |
| `slug` | VARCHAR(100) UNIQUE | URL-safe city identifier |
| `timezone` | VARCHAR(50) DEFAULT 'Asia/Kolkata' | IANA timezone for operating-hours checks |
| `is_active` | BOOLEAN DEFAULT FALSE | Safety gate: cannot be `TRUE` unless authorized |
| `is_operationally_authorized` | BOOLEAN DEFAULT FALSE | Compliance gate flag |
| `authorized_by` | UUID FK → Users | Nullable; admin who authorized the city |
| `authorized_at` | TIMESTAMPTZ | Nullable |
| `operating_hours_start` | VARCHAR(10) | Nullable (e.g. `"06:00"`) |
| `operating_hours_end` | VARCHAR(10) | Nullable (e.g. `"23:00"`) |
| `deleted_at` | TIMESTAMPTZ | Soft delete (`SoftDeleteMixin`) |

### 3.8 ServiceZones
Geographic polygons within a city where service is offered. Uniquely keyed per city via `UniqueConstraint("city_id", "slug", name="uq_zone_city_slug")`.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `city_id` | UUID FK → Cities | |
| `name` | VARCHAR(255) | |
| `slug` | VARCHAR(100) | Unique within `city_id` (`uq_zone_city_slug`) |
| `description` | TEXT | Nullable |
| `boundary` | GEOMETRY(POLYGON, 4326) | PostGIS WGS84 polygon |
| `zone_type` | ENUM (`zone_type_enum`) | `standard`, `airport`, `restricted` |
| `allows_pickup` | BOOLEAN DEFAULT TRUE | |
| `allows_dropoff` | BOOLEAN DEFAULT TRUE | |
| `operating_hours_start` | VARCHAR(10) | Nullable (e.g. `"06:00"`) |
| `operating_hours_end` | VARCHAR(10) | Nullable (e.g. `"23:00"`) |
| `is_active` | BOOLEAN DEFAULT TRUE | |
| `deleted_at` | TIMESTAMPTZ | Soft delete (`SoftDeleteMixin`) |

### 3.9 CitySettings
Per-city operational configuration (auto-created with defaults on city creation).

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `city_id` | UUID FK → Cities | 1:1 unique |
| `default_language` | VARCHAR(10) DEFAULT 'en' | |
| `supported_languages` | JSON | Default `["en", "hi"]` |
| `currency` | VARCHAR(10) DEFAULT 'INR' | |
| `max_ride_distance_km` | FLOAT DEFAULT 50.0 | |
| `min_ride_distance_km` | FLOAT DEFAULT 0.5 | |
| `captain_search_radius_km` | FLOAT DEFAULT 5.0 | Captain search radius |
| `request_expiry_seconds` | INTEGER DEFAULT 30 | Time before auto-cancel |
| `max_assignment_attempts` | INTEGER DEFAULT 5 | |
| `allow_inter_zone_rides` | BOOLEAN DEFAULT TRUE | Allow trips crossing zone boundaries within city |

### 3.10 ComplianceRecords
Regulatory and compliance checklist items at city level. Every new city automatically receives 7 required records covering India's bike-taxi/aggregator requirements.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `city_id` | UUID FK → Cities | |
| `record_type` | ENUM (`compliance_record_type_enum`) | `aggregator_license`, `motorcycle_permit`, `vehicle_eligibility`, `insurance_requirement`, `captain_eligibility`, `safety_requirement`, `operational_restriction`, `other` |
| `title` | VARCHAR(255) | |
| `description` | TEXT | Nullable |
| `is_required` | BOOLEAN DEFAULT TRUE | Must be compliant & non-expired to authorize city |
| `is_compliant` | BOOLEAN DEFAULT FALSE | |
| `document_reference` | VARCHAR(255) | Nullable; licence/permit reference number |
| `document_url` | VARCHAR(1024) | Nullable |
| `approved_at` | TIMESTAMPTZ | Nullable; regulatory approval date |
| `valid_from` | TIMESTAMPTZ | Nullable |
| `valid_until` | TIMESTAMPTZ | Nullable; checked for expiry at authorization |
| `verified_by` | UUID FK → Users | Nullable; admin who verified |
| `verified_at` | TIMESTAMPTZ | Nullable |
| `notes` | TEXT | Nullable |
| `created_by` | UUID FK → Users | Nullable |

### 3.11 Captains
Captain-specific data linked to a user.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `user_id` | UUID FK → Users | |
| `city_id` | UUID FK → Cities | Home city |
| `status` | VARCHAR(30) | `pending_verification`, `active`, `suspended`, `inactive` |
| `is_online` | BOOLEAN | Live availability toggle |
| `current_location` | GEOMETRY(POINT, 4326) | Updated every 5 s |
| `last_location_at` | TIMESTAMPTZ | For stale detection |
| `rating` | NUMERIC(3,2) | Computed average |
| `total_rides` | INTEGER | Denormalised counter |
| `total_earnings` | NUMERIC(12,2) | Lifetime earnings |
| `cash_balance` | NUMERIC(12,2) | Collected cash owed to platform |

### 3.12 CaptainDocuments
KYC documents uploaded by captains for verification.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `captain_id` | UUID FK → Captains | |
| `document_type` | VARCHAR(50) | `aadhaar`, `driving_licence`, `photo` |
| `document_number` | VARCHAR(100) | |
| `file_url` | TEXT | |
| `status` | VARCHAR(30) | `pending`, `approved`, `rejected` |
| `reviewed_by` | UUID FK → Users | Admin who reviewed |
| `reviewed_at` | TIMESTAMPTZ | |
| `rejection_reason` | TEXT | |
| `expires_at` | DATE | For licence expiry tracking |

### 3.13 Vehicles
Bikes registered by captains.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `captain_id` | UUID FK → Captains | |
| `registration_number` | VARCHAR(20) UNIQUE | |
| `make` | VARCHAR(50) | |
| `model` | VARCHAR(50) | |
| `year` | SMALLINT | |
| `color` | VARCHAR(30) | |
| `fuel_type` | VARCHAR(20) | `petrol`, `electric` |
| `is_active` | BOOLEAN | |
| `is_verified` | BOOLEAN | |

### 3.14 VehicleDocuments
RC book, insurance, PUC for each vehicle.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `vehicle_id` | UUID FK → Vehicles | |
| `document_type` | VARCHAR(50) | `rc`, `insurance`, `puc` |
| `file_url` | TEXT | |
| `status` | VARCHAR(30) | `pending`, `approved`, `rejected` |
| `expires_at` | DATE | |

### 3.15 Passengers
Passenger-specific data (`passengers`).

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `user_id` | UUID FK → Users | 1:1 unique |
| `total_rides` | INTEGER DEFAULT 0 | |
| `rating_average` | FLOAT DEFAULT 0.0 | Average rating from captains |
| `rating_count` | INTEGER DEFAULT 0 | |
| `is_blocked` | BOOLEAN DEFAULT FALSE | |
| `block_reason` | TEXT | Nullable |

### 3.15a PassengerSavedLocations (`passenger_saved_locations`)
Saved places (Home, Work, and custom favourites) for one-tap booking.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `passenger_id` | UUID FK → Passengers | `ON DELETE CASCADE`, indexed |
| `label` | VARCHAR(100) | e.g. `"Home"`, `"Work"`, `"Gym"` |
| `location_type` | ENUM (`saved_location_type_enum`) | `home`, `work`, `other` (upserted for `home`/`work`) |
| `address` | TEXT | Full formatted address |
| `latitude` | FLOAT | |
| `longitude` | FLOAT | |
| `place_id` | VARCHAR(255) | Nullable (Google Place ID) |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

### 3.15b PassengerRecentSearches (`passenger_recent_searches`)
Recent destination searches deduplicated per passenger by `formatted_address`.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `passenger_id` | UUID FK → Passengers | `ON DELETE CASCADE`, indexed |
| `query_text` | VARCHAR(255) | |
| `formatted_address` | TEXT | |
| `latitude` | FLOAT | |
| `longitude` | FLOAT | |
| `place_id` | VARCHAR(255) | Nullable |
| `searched_at` | TIMESTAMPTZ | Defaults to `NOW()` |

### 3.15c PassengerSOSAlerts (`passenger_sos_alerts`)
Audit record of emergency SOS triggers raised by passengers.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `passenger_id` | UUID FK → Passengers | `ON DELETE CASCADE`, indexed |
| `ride_request_id` | UUID FK → RideRequests | Nullable (`ON DELETE SET NULL`) |
| `latitude` | FLOAT | Nullable |
| `longitude` | FLOAT | Nullable |
| `notes` | TEXT | Nullable |
| `status` | VARCHAR(50) | Default `"recorded_no_external_dispatch"` |
| `notified_contacts_count` | INTEGER DEFAULT 0 | Count of passenger's saved emergency contacts |
| `created_at` | TIMESTAMPTZ | Defaults to `NOW()` |

### 3.16 RideRequests (`ride_requests`)
A passenger's request before a captain is assigned.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `passenger_id` | UUID FK → Passengers | |
| `pickup_latitude` / `pickup_longitude` | FLOAT | |
| `pickup_address` | TEXT | |
| `destination_latitude` / `destination_longitude` | FLOAT | |
| `destination_address` | TEXT | |
| `pickup_zone_id` | UUID FK → ServiceZones | Nullable |
| `destination_zone_id` | UUID FK → ServiceZones | Nullable |
| `estimated_distance_km` | FLOAT | |
| `estimated_duration_minutes` | INTEGER | |
| `estimated_fare_paise` | BIGINT | Server-computed estimate in paise |
| `fare_configuration_id` | UUID FK → FareConfigurations | Nullable |
| `promo_code_id` | UUID FK → Promotions | Nullable |
| `fare_breakdown_snapshot` | JSON | Immutable snapshot of pricing policy, components, and promo discount at booking time |
| `status` | ENUM (`ride_request_status_enum`) | `pending`, `searching`, `assigned`, `captain_arrived`, `in_progress`, `completed`, `cancelled`, `expired`, `no_captain_found` |
| `city_id` | UUID FK → Cities | |
| `expires_at` | TIMESTAMPTZ | Auto-cancel deadline |

### 3.17 Rides
The live and historical ride record.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `request_id` | UUID FK → RideRequests | |
| `captain_id` | UUID FK → Captains | |
| `passenger_id` | UUID FK → Passengers | |
| `status` | VARCHAR(40) | Full state machine (see RIDE_LIFECYCLE.md) |
| `pickup_location` | GEOMETRY(POINT, 4326) | |
| `drop_location` | GEOMETRY(POINT, 4326) | |
| `actual_pickup_at` | TIMESTAMPTZ | |
| `actual_drop_at` | TIMESTAMPTZ | |
| `actual_distance_km` | NUMERIC(8,3) | |
| `actual_duration_min` | INTEGER | |
| `otp` | VARCHAR(6) | Ride-start OTP (hashed) |
| `otp_verified_at` | TIMESTAMPTZ | |
| `cancellation_reason` | TEXT | |
| `cancelled_by` | VARCHAR(20) | `passenger`, `captain`, `admin`, `system` |

### 3.18 RideAssignments
Tracks each captain offered a ride (for the multi-attempt assignment engine).

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | |
| `captain_id` | UUID FK → Captains | |
| `offered_at` | TIMESTAMPTZ | |
| `responded_at` | TIMESTAMPTZ | |
| `response` | VARCHAR(20) | `accepted`, `rejected`, `timeout` |
| `attempt_number` | SMALLINT | |

### 3.19 RideStatusHistory
Immutable log of every status transition.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | |
| `from_status` | VARCHAR(40) | |
| `to_status` | VARCHAR(40) | |
| `changed_by` | UUID FK → Users | |
| `changed_at` | TIMESTAMPTZ | |
| `notes` | TEXT | |

### 3.20 LocationUpdates
Time-series location pings from the captain during a ride.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | |
| `captain_id` | UUID FK → Captains | |
| `location` | GEOMETRY(POINT, 4326) | |
| `speed_kmh` | NUMERIC(5,1) | |
| `heading_degrees` | NUMERIC(5,1) | |
| `recorded_at` | TIMESTAMPTZ | |

### 3.21 FareConfigurations
Versioned fare rules per city/zone.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `city_id` | UUID FK → Cities | |
| `zone_id` | UUID FK → ServiceZones | Nullable (city-wide default) |
| `base_fare` | NUMERIC(8,2) | |
| `per_km_rate` | NUMERIC(8,2) | |
| `per_minute_waiting_rate` | NUMERIC(8,2) | |
| `minimum_fare` | NUMERIC(8,2) | |
| `free_waiting_minutes` | INTEGER | |
| `is_active` | BOOLEAN | |
| `effective_from` | TIMESTAMPTZ | |
| `effective_until` | TIMESTAMPTZ | |
| `created_by` | UUID FK → Users | |

### 3.22 FareBreakdowns
Computed fare record for a completed/cancelled ride.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | 1:1 |
| `fare_config_id` | UUID FK → FareConfigurations | Snapshot reference |
| `base_fare` | NUMERIC(10,2) | |
| `distance_fare` | NUMERIC(10,2) | |
| `waiting_fare` | NUMERIC(10,2) | |
| `surge_multiplier` | NUMERIC(4,2) DEFAULT 1.0 | |
| `discount_amount` | NUMERIC(10,2) | Promo applied |
| `total_fare` | NUMERIC(10,2) | Final amount charged |
| `currency` | VARCHAR(3) DEFAULT 'INR' | |

### 3.23 CommissionConfigurations
Platform commission rules per city.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `city_id` | UUID FK → Cities | |
| `commission_rate` | NUMERIC(5,4) | e.g. 0.2000 = 20% |
| `is_active` | BOOLEAN | |
| `effective_from` | TIMESTAMPTZ | |

### 3.24 FinancialLedger
Double-entry-style ledger for every financial event.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | |
| `captain_id` | UUID FK → Captains | |
| `entry_type` | VARCHAR(50) | `ride_earning`, `commission_debit`, `bonus`, `adjustment` |
| `gross_fare` | NUMERIC(10,2) | |
| `commission_amount` | NUMERIC(10,2) | |
| `net_captain_earning` | NUMERIC(10,2) | |
| `payment_mode` | VARCHAR(20) | `cash`, `upi`, `wallet` |
| `commission_config_snapshot` | JSONB | Rate snapshot |
| `settled` | BOOLEAN DEFAULT FALSE | |
| `settlement_id` | UUID FK → Settlements | |

### 3.25 CashCollections
Records of cash collected by captains that they owe to the platform.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `captain_id` | UUID FK → Captains | |
| `ride_id` | UUID FK → Rides | |
| `amount_collected` | NUMERIC(10,2) | Full fare collected from passenger |
| `commission_owed` | NUMERIC(10,2) | Platform's cut |
| `is_remitted` | BOOLEAN | Has captain paid the platform? |
| `remitted_at` | TIMESTAMPTZ | |

### 3.26 Settlements
Batch settlement of captain earnings.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `captain_id` | UUID FK → Captains | |
| `period_start` | TIMESTAMPTZ | |
| `period_end` | TIMESTAMPTZ | |
| `total_rides` | INTEGER | |
| `gross_earnings` | NUMERIC(12,2) | |
| `total_commission` | NUMERIC(12,2) | |
| `net_payout` | NUMERIC(12,2) | |
| `status` | VARCHAR(30) | `pending`, `processing`, `paid`, `failed` |
| `paid_at` | TIMESTAMPTZ | |
| `payment_reference` | TEXT | Bank transfer / UPI reference |

### 3.27 Payments
Payment transactions (UPI, card, wallet).

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | |
| `passenger_id` | UUID FK → Passengers | |
| `amount` | NUMERIC(10,2) | |
| `payment_mode` | VARCHAR(20) | |
| `gateway_transaction_id` | TEXT | |
| `status` | VARCHAR(30) | `pending`, `success`, `failed`, `refunded` |
| `initiated_at` / `completed_at` | TIMESTAMPTZ | |

### 3.28 Ratings
Numeric rating (1–5) for a ride.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `ride_id` | UUID FK → Rides | |
| `rated_by` | UUID FK → Users | |
| `rated_user` | UUID FK → Users | |
| `role` | VARCHAR(20) | `passenger_to_captain`, `captain_to_passenger` |
| `score` | SMALLINT | 1–5 |
| `created_at` | TIMESTAMPTZ | |

### 3.29 Reviews
Optional text review accompanying a rating.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `rating_id` | UUID FK → Ratings | |
| `comment` | TEXT | |
| `is_flagged` | BOOLEAN | Flagged for moderation |

### 3.30 Promotions
Promo codes and discount rules.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `code` | VARCHAR(30) UNIQUE | |
| `description` | TEXT | |
| `discount_type` | VARCHAR(20) | `percentage`, `flat` |
| `discount_value` | NUMERIC(10,2) | |
| `max_discount_cap` | NUMERIC(10,2) | |
| `min_fare_required` | NUMERIC(10,2) | |
| `max_uses_total` | INTEGER | |
| `max_uses_per_user` | INTEGER | |
| `uses_count` | INTEGER DEFAULT 0 | |
| `valid_from` / `valid_until` | TIMESTAMPTZ | |
| `city_id` | UUID FK → Cities | Nullable = all cities |
| `is_active` | BOOLEAN | |

### 3.31 SupportTickets
Customer and captain support cases.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `raised_by` | UUID FK → Users | |
| `ride_id` | UUID FK → Rides | Nullable |
| `category` | VARCHAR(50) | `payment`, `safety`, `driver_behaviour`, `app_issue` |
| `subject` | VARCHAR(255) | |
| `description` | TEXT | |
| `status` | VARCHAR(30) | `open`, `in_progress`, `resolved`, `closed` |
| `assigned_to` | UUID FK → Users | Support exec |
| `resolved_at` | TIMESTAMPTZ | |

### 3.32 Notifications
In-app and push notification records.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `user_id` | UUID FK → Users | |
| `template_id` | UUID FK → NotificationTemplates | |
| `channel` | VARCHAR(20) | `push`, `sms`, `in_app` |
| `title` | TEXT | |
| `body` | TEXT | |
| `data` | JSONB | Extra payload |
| `is_read` | BOOLEAN | |
| `sent_at` / `read_at` | TIMESTAMPTZ | |

### 3.33 NotificationTemplates
Reusable notification content templates.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `code` | VARCHAR(100) UNIQUE | e.g. `ride_assigned`, `otp_sent` |
| `channel` | VARCHAR(20) | |
| `title_template` | TEXT | Jinja2 |
| `body_template` | TEXT | Jinja2 |
| `language` | VARCHAR(10) DEFAULT 'en' | |

### 3.34 EmergencyContacts
SOS contacts stored by users.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `user_id` | UUID FK → Users | |
| `name` | VARCHAR(100) | |
| `mobile_number` | VARCHAR(15) | |
| `relationship` | VARCHAR(50) | |

### 3.35 AuditLogs
Immutable log of security-sensitive events.

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `actor_id` | UUID FK → Users | Who performed the action |
| `action` | VARCHAR(100) | e.g. `login`, `captain_status_changed` |
| `resource_type` | VARCHAR(50) | |
| `resource_id` | UUID | |
| `before_state` | JSONB | |
| `after_state` | JSONB | |
| `ip_address` | INET | |
| `user_agent` | TEXT | |
| `created_at` | TIMESTAMPTZ | NOT NULL |

### 3.36 AdminActivityLogs
Detailed log of admin panel actions for internal ops review (`AdminActionType` enum includes `city_create`, `city_update`, `city_authorize`, `compliance_update`, `zone_manage`, `city_admin_assign`, `fare_update`, `commission_update`, `captain_approve`, `captain_reject`, `captain_suspend`, `settlement_manage`, `user_block`, `role_assign`, `ticket_update`, `other`).

| Column | Type | Notes |
|---|---|---|
| `id` | UUID PK | |
| `admin_user_id` | UUID FK → Users | |
| `action_type` | ENUM (`admin_action_type_enum`) | |
| `description` | TEXT | |
| `affected_entity_type` | VARCHAR(100) | Nullable |
| `affected_entity_id` | UUID | Nullable |
| `city_id` | UUID FK → Cities | Nullable; enables city-scoped log queries |
| `metadata` | JSON | |
| `ip_address` | VARCHAR(45) | Nullable |
| `created_at` | TIMESTAMPTZ | |

---

## 4. Indexing & Migration Strategy

### Alembic Migrations
- **`0001_initial_schema.py`** (Baseline):
  - Executes `CREATE EXTENSION IF NOT EXISTS postgis;` at the start of `upgrade()`.
  - Creates all baseline PostgreSQL enum types (`user_type_enum`, `zone_type_enum`, `compliance_record_type_enum`, `admin_action_type_enum`, etc.), tables, foreign keys, unique constraints (`uq_zone_city_slug`, `uq_role_permission`), and GIST spatial indexes.
- **`0002_milestone3_passenger_features.py`** (`down_revision = "0001_initial_schema"`):
  - Creates `saved_location_type_enum` (`home`, `work`, `other`), `passenger_saved_locations`, `passenger_recent_searches`, and `passenger_sos_alerts`.
  - Adds `fare_breakdown_snapshot` (`JSON`, nullable) to `ride_requests`.
  - Provides a clean `downgrade()` removing the column, 3 tables, and `saved_location_type_enum`.
- Both migrations are verified offline via `alembic upgrade head --sql`.

| Table | Index |
|---|---|
| `Users` | `mobile_number`, `email` |
| `PassengerSavedLocations` | `passenger_id` |
| `PassengerRecentSearches` | `passenger_id` |
| `PassengerSOSAlerts` | `passenger_id` |
| `ServiceZones` | `city_id`, `slug`, `is_active`, `boundary` (GIST spatial), `uq_zone_city_slug` |
| `Captains` | `current_location` (GIST spatial), `city_id`, `is_online`, `status` |
| `RideRequests` | `passenger_id`, `status`, `created_at`, `pickup_location` (GIST) |
| `Rides` | `captain_id`, `passenger_id`, `status`, `created_at` |
| `LocationUpdates` | `ride_id`, `recorded_at` (partial: active rides only) |
| `FinancialLedger` | `captain_id`, `settled`, `created_at` |
| `AuditLogs` | `actor_id`, `resource_type + resource_id`, `created_at` |
| `AdminActivityLogs` | `admin_user_id`, `action_type`, `city_id`, `created_at` |
| `Notifications` | `user_id`, `is_read`, `created_at` |

All spatial indexes use **GIST**. Composite indexes follow query patterns from the service layer.

---

## 5. Soft Delete Approach

Records are never hard-deleted. Instead, `SoftDeleteMixin` populates `deleted_at`:

```sql
UPDATE <table> SET deleted_at = NOW() WHERE id = $1;
```

All repository/endpoint queries append `WHERE deleted_at IS NULL` by default (e.g., `City`, `ServiceZone`, `User`). Admin endpoints that need to view deleted records explicitly opt out of the filter.

Financial records (`FinancialLedger`, `FareBreakdowns`, `Payments`) do **not** have a soft delete — they are append-only and immutable.

---

## 6. UUID Primary Key Rationale

- **Security**: Sequential integer IDs expose record counts and allow enumeration attacks via REST URLs.
- **Distribution**: UUIDs are safe to generate client-side or in distributed workers without coordination.
- **Cross-table uniqueness**: Useful in audit logs and event systems that reference multiple resource types.
- **Implementation**: PostgreSQL `gen_random_uuid()` or Python `uuid.uuid4()` via SQLAlchemy `default=uuid.uuid4`.
