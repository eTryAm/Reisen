"""
Idempotent RBAC Role & Permission seeding.

Defines the 5 platform roles and all granular permissions.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Permission, Role, RolePermission

PERMISSIONS: list[tuple[str, str, str, str]] = [
    ("city.create", "Create City", "Create new operational cities", "cities"),
    ("city.update", "Update City", "Edit city metadata, hours, and settings", "cities"),
    ("city.authorize", "Authorize City", "Grant or revoke city operational authorization", "cities"),
    ("city.view", "View Cities", "View city details and performance", "cities"),
    ("zone.manage", "Manage Zones", "Create, edit, and delete service zones", "zones"),
    ("zone.view", "View Zones", "View service zones and coverage", "zones"),
    ("compliance.manage", "Manage Compliance", "Verify and update city compliance records", "compliance"),
    ("compliance.view", "View Compliance", "View city compliance status", "compliance"),
    ("captain.approve", "Approve Captains", "Approve or reject captain onboarding", "captains"),
    ("captain.suspend", "Suspend Captains", "Suspend active captains", "captains"),
    ("passenger.manage", "Manage Passengers", "View and block/unblock passengers", "passengers"),
    ("ride.view", "View Rides", "View ride requests and active/completed rides", "rides"),
    ("ride.assign", "Assign Rides", "Manually assign rides to captains", "rides"),
    ("ride.cancel", "Cancel Rides", "Cancel rides as admin", "rides"),
    ("fare.update", "Update Fare Policy", "Create or update fare configurations", "pricing"),
    ("commission.update", "Update Commission Policy", "Create or update commission rates", "pricing"),
    ("payment.view", "View Payments", "View financial ledger and payments", "financial"),
    ("settlement.manage", "Manage Settlements", "Create and settle captain payouts", "financial"),
    ("reports.export", "Export Reports", "Export operational and financial reports", "reports"),
    ("admin.manage", "Manage Admins", "Assign and revoke admin roles", "admin"),
    ("rental.provider.manage", "Manage Car Providers", "Review, approve, reject, invite, and suspend Rent-a-Car providers", "rentals"),
    ("rental.listing.manage", "Moderate Car Listings", "Review, approve, hide images, and suspend rental vehicles", "rentals"),
    ("rental.booking.view", "View Rental Bookings", "Inspect all marketplace car rental bookings", "rentals"),
    ("rental.booking.manage", "Manage Rental Bookings", "Handle escalated rental cancellations and status overrides", "rentals"),
    ("rental.dispute.manage", "Manage Rental Disputes", "Investigate and resolve customer/provider rental disputes", "rentals"),
    ("rental.finance.manage", "Manage Rental Finance", "Oversee rental commissions, payments, and settlements", "rentals"),
    ("rental.settings.manage", "Configure Rental Marketplace", "Manage platform-wide Rent-a-Car settings and policies", "rentals"),
]

ROLE_DEFINITIONS: dict[str, tuple[str, list[str]]] = {
    "Super Admin": (
        "Platform-wide super administrator with unrestricted permissions",
        [code for code, _, _, _ in PERMISSIONS],
    ),
    "City Admin": (
        "City-scoped administrator managing operations, compliance, zones, and pricing",
        [
            "city.update",
            "city.view",
            "zone.manage",
            "zone.view",
            "compliance.manage",
            "compliance.view",
            "captain.approve",
            "captain.suspend",
            "passenger.manage",
            "ride.view",
            "ride.assign",
            "ride.cancel",
            "fare.update",
            "commission.update",
            "payment.view",
            "reports.export",
            "rental.provider.manage",
            "rental.listing.manage",
            "rental.booking.view",
            "rental.booking.manage",
            "rental.dispute.manage",
        ],
    ),
    "Operations Manager": (
        "Manages service zones, captains, and live ride dispatches",
        [
            "city.view",
            "zone.manage",
            "zone.view",
            "compliance.view",
            "captain.approve",
            "captain.suspend",
            "ride.view",
            "ride.assign",
            "ride.cancel",
            "reports.export",
            "rental.provider.manage",
            "rental.listing.manage",
            "rental.booking.view",
            "rental.booking.manage",
        ],
    ),
    "Support Executive": (
        "Handles passenger and ride support escalations",
        [
            "city.view",
            "zone.view",
            "ride.view",
            "ride.cancel",
            "passenger.manage",
            "rental.booking.view",
            "rental.dispute.manage",
        ],
    ),
    "Finance Manager": (
        "Manages fares, commissions, ledger inspection, and captain settlements",
        [
            "city.view",
            "fare.update",
            "commission.update",
            "payment.view",
            "settlement.manage",
            "reports.export",
            "rental.booking.view",
            "rental.finance.manage",
        ],
    ),
}


async def seed_roles_and_permissions(db: AsyncSession) -> dict[str, Role]:
    """Idempotently ensure all RBAC roles, permissions, and mappings exist."""
    perm_map: dict[str, Permission] = {}
    existing_perms = (await db.execute(select(Permission))).scalars().all()
    for p in existing_perms:
        perm_map[p.code] = p

    for code, name, desc, module in PERMISSIONS:
        if code not in perm_map:
            perm = Permission(code=code, name=name, description=desc, module=module)
            db.add(perm)
            await db.flush()
            perm_map[code] = perm

    role_map: dict[str, Role] = {}
    existing_roles = (await db.execute(select(Role))).scalars().all()
    for r in existing_roles:
        role_map[r.name] = r

    for role_name, (role_desc, perm_codes) in ROLE_DEFINITIONS.items():
        role = role_map.get(role_name)
        if role is None:
            role = Role(name=role_name, description=role_desc, is_system_role=True)
            db.add(role)
            await db.flush()
            role_map[role_name] = role

        existing_rp_ids = set(
            (
                await db.execute(
                    select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
                )
            )
            .scalars()
            .all()
        )
        for code in perm_codes:
            perm = perm_map[code]
            if perm.id not in existing_rp_ids:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    await db.flush()
    return role_map
