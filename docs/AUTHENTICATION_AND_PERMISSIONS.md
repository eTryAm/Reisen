# Authentication & Permissions — Reisen

## 1. Overview

Reisen uses three distinct authentication flows depending on the actor type:

| Actor | Method |
|---|---|
| **Passenger** | Mobile number + SMS OTP → JWT pair |
| **Captain** | Mobile number + SMS OTP → JWT pair |
| **Admin** | Email + password + TOTP MFA → JWT pair |

All protected API endpoints require a valid `Authorization: Bearer <access_token>` header. Role-based access control (RBAC) is enforced via FastAPI dependency injection.

---

## 2. Passenger Authentication Flow

```
1. POST /api/v1/auth/passenger/request-otp
   Body: { "mobile_number": "+919876543210" }
   → Generates 6-digit OTP, stores in Redis with TTL (OTP_EXPIRE_MINUTES)
   → Sends SMS via configured provider
   → Returns: { "message": "OTP sent", "expires_in": 600 }

2. POST /api/v1/auth/passenger/verify-otp
   Body: { "mobile_number": "+919876543210", "otp": "482910" }
   → Validates OTP from Redis (checks attempts, expiry, rate limit)
   → Creates user record if first login (auto-registration)
   → Deletes OTP from Redis
   → Returns: {
       "access_token": "<jwt>",
       "token_type": "bearer",
       "user_id": "<uuid>",
       "is_new_user": true
     }
   → Sets httpOnly cookie: refresh_token=<jwt>; Path=/api/v1/auth/refresh
```

**Rate Limiting**:
- Maximum `OTP_RATE_LIMIT_PER_HOUR` OTP requests per mobile number per hour (enforced via Redis counter with 1-hour TTL).
- Maximum `OTP_MAX_ATTEMPTS` verification attempts before OTP is invalidated.

---

## 3. Captain Authentication Flow

Identical to passenger OTP flow but uses captain-specific endpoints:

```
POST /api/v1/auth/captain/request-otp
POST /api/v1/auth/captain/verify-otp
```

After OTP verification, the JWT payload includes `"role": "captain"`. If no captain record exists, only a base user is created; full onboarding (documents, vehicle) is a separate flow.

Captains with status `suspended` receive a 403 response even with a valid OTP.

---

## 4. Admin Authentication Flow

```
1. POST /api/v1/auth/admin/login
   Body: { "email": "admin@reisen.in", "password": "••••••••" }
   → Verifies email exists and password hash matches (bcrypt)
   → Returns: { "mfa_required": true, "mfa_token": "<short-lived-token>" }
     (mfa_token valid for 5 minutes, stored in Redis)

2. POST /api/v1/auth/admin/verify-totp
   Body: { "mfa_token": "<short-lived-token>", "totp_code": "123456" }
   → Verifies TOTP using pyotp (30-second window, ±1 step tolerance)
   → Invalidates mfa_token in Redis
   → Returns: { "access_token": "<jwt>", "token_type": "bearer" }
   → Sets httpOnly refresh cookie
```

Admin TOTP secrets are stored encrypted (AES-256) in `Users.totp_secret`. First-time setup generates a QR code URI for authenticator app enrollment.

---

## 5. JWT Structure

### Access Token (15 minutes)

```json
{
  "sub": "<user_uuid>",
  "type": "access",
  "role": "passenger | captain | admin",
  "roles": ["CityAdmin"],
  "permissions": ["rides:view", "captains:manage"],
  "city_ids": ["<uuid>"],
  "iat": 1700000000,
  "exp": 1700000900
}
```

### Refresh Token (7 days)

```json
{
  "sub": "<user_uuid>",
  "type": "refresh",
  "jti": "<unique-token-id>",
  "iat": 1700000000,
  "exp": 1700604800
}
```

The `jti` (JWT ID) is stored in Redis. On refresh, the backend verifies the `jti` exists, issues a new pair, **and immediately invalidates the old `jti`** (rotation). This prevents refresh token replay.

**Algorithm**: HS256 with `SECRET_KEY` (minimum 64 characters of random entropy).

---

## 6. Token Refresh Flow

```
POST /api/v1/auth/refresh
Cookie: refresh_token=<token>  (httpOnly)

→ Decode refresh token, extract jti
→ Check jti exists in Redis
→ Delete old jti from Redis
→ Issue new access + refresh token pair
→ Store new jti in Redis (TTL: REFRESH_TOKEN_EXPIRE_DAYS)
→ Return new access_token + set new refresh cookie
```

If the `jti` is not found in Redis (revoked or expired), return `401 Unauthorized`. Logout explicitly deletes the `jti` from Redis.

---

## 7. Role Definitions

| Role | Scope | Description |
|---|---|---|
| `Super Admin` | Global (`UserRole.city_id = NULL`) | Full platform access across all cities; manage cities, admins, roles, and global configuration |
| `City Admin` | City-scoped (`UserRole.city_id = <uuid>`) | Full operational control within their assigned city/cities only |
| `Operations Manager` | City-scoped | Manage rides, captains, service zones, and compliance within assigned city; no finance access |
| `Support Executive` | City-scoped | View rides and resolve support tickets within assigned city |
| `Finance Manager` | City-scoped | View ledger and manage captain settlements within assigned city |

Admin users can hold multiple `UserRole` rows across one or more cities. A role with `UserRole.city_id = NULL` grants unrestricted global access for the permissions attached to that role.

---

## 8. Permission List

Permissions follow the `resource.action` naming convention seeded idempotently by `backend/app/services/rbac_seed.py` (`seed_roles_and_permissions`).

### Cities, Zones & Compliance
| Permission | Description |
|---|---|
| `city.create` | Create new cities (global scope required) |
| `city.view` | View city details, settings, and pricing |
| `city.update` | Update city metadata, settings, activate/deactivate |
| `city.authorize` | Authorize city operations or revoke authorization |
| `zone.view` | View service zones and coverage |
| `zone.manage` | Create, edit, reshape, and soft-delete service zones |
| `compliance.view` | View city regulatory compliance checklist |
| `compliance.manage` | Create, update, and verify city compliance records |

### Captains & Passengers
| Permission | Description |
|---|---|
| `captain.approve` | Approve or reject captain KYC applications |
| `captain.suspend` | Suspend or reactivate captain accounts |
| `passenger.manage` | Manage/block passenger accounts |

### Rides
| Permission | Description |
|---|---|
| `ride.view` | View ride details, status, and history |
| `ride.assign` | Manually assign captains to ride requests |
| `ride.cancel` | Cancel active rides as admin |

### Finance & Pricing
| Permission | Description |
|---|---|
| `fare.update` | Create/update city or zone fare policies (versioned) |
| `commission.update` | Update city commission policies (versioned) |
| `payment.view` | View financial ledger, cash collections, and payments |
| `settlement.manage` | Create and settle captain payouts |

### Admin & Reporting
| Permission | Description |
|---|---|
| `reports.export` | Export operational and financial reports |
| `admin.manage` | Assign/revoke city admins, view roles and admin users |

---

## 9. RBAC & City-Scoped Isolation

### Middleware & Token Verification
`get_current_user` (`app/core/rbac.py`) extracts and validates the Bearer access token on every protected request. Permissions are resolved live from PostgreSQL (`UserRole` → `RolePermission` → `Permission`) rather than trusting stale token claims, so role revocations take effect immediately.

### Permission Check Dependency
```python
@router.post("/cities")
async def create_city(
    payload: CityCreate,
    current_user: User = Depends(require_permission("city.create")),
    db: AsyncSession = Depends(get_db),
):
    ...
```

### City-Scoped Access Enforcement
City isolation is enforced via three helpers in `app/core/rbac.py`:

1. **`get_user_role_scopes(user_id, permission_code, db)`**:
   - Inspects all `UserRole` rows for `user_id` whose `Role` grants `permission_code`.
   - If any matching `UserRole` has `city_id IS NULL`, sets `has_global = True`.
   - Otherwise collects the set of `UserRole.city_id` values.
2. **`verify_city_access(user_id, city_id, permission_code, db)`** (and dependency factory `require_city_permission(permission_code, city_id_param="city_id")`):
   - Allows access if `has_global` is `True` or `city_id` is in the user's scoped `city_ids`.
   - Otherwise immediately raises **`HTTP 403 Forbidden`** (e.g., a `City Admin` assigned to Bengaluru attempting to view, edit, verify compliance, create zones, or view performance for Hyderabad receives `403 Forbidden`).
3. **`get_accessible_city_ids(user_id, db)`**:
   - Returns `None` for global admins (`Super Admin`), or `set[UUID]` for city-scoped admins.
   - Endpoints like `GET /api/v1/admin/cities` and `GET /api/v1/admin/activity-logs` filter their SQL queries using this set so scoped admins never see other cities' records.

---

## 10. Audit Logging

Sensitive actions are persisted via `app/services/audit_service.py` (`record_admin_action` and `record_audit_log`) into both `AuditLogs` and `AdminActivityLogs`:

- City creation, update, activation/deactivation, authorization, and revocation (`city_create`, `city_update`, `city_authorize`)
- Compliance record creation and verification (`compliance_update`)
- Service zone creation, polygon updates, and soft deletion (`zone_manage`)
- City admin role assignment and revocation (`city_admin_assign`)
- City/zone fare and commission policy versioning (`fare_update`, `commission_update`)
- Captain approval, rejection, and suspension (`captain_approve`, `captain_reject`, `captain_suspend`)
- Unauthorized cross-city access attempts and security events

Each `AdminActivityLog` record captures `admin_user_id`, `action_type`, `description`, `affected_entity_type`, `affected_entity_id`, `city_id`, `metadata`, and `ip_address`.
