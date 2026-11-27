"""
Idempotent production bootstrap script for Reisen.

Unlike `scripts/seed_dev.py` (which is restricted to development and seeds mock
passwords), this script is safe for staging and production:
1. Seeds the canonical RBAC roles and permissions (`seed_roles_and_permissions`).
2. If `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are provided in the
   environment (with password length >= 12), creates an initial Super Admin user
   if one with that email does not already exist.

Usage:
    cd backend
    python -m scripts.bootstrap_prod
"""

import asyncio
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.city import City
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.city_catalog import seed_default_launch_cities
from app.services.rbac_seed import seed_roles_and_permissions


async def bootstrap() -> None:
    async with AsyncSessionLocal() as db:
        role_map = await seed_roles_and_permissions(db)
        admin_for_audit: User | None = None

        admin_email = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
        admin_password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""
        admin_mobile = (os.environ.get("BOOTSTRAP_ADMIN_MOBILE") or "9000000001").strip()
        admin_name = (os.environ.get("BOOTSTRAP_ADMIN_NAME") or "Reisen Super Admin").strip()

        if admin_email or admin_password:
            if not admin_email or len(admin_password) < 12:
                raise RuntimeError(
                    "BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD (>= 12 chars) are required together."
                )

            existing = (
                await db.execute(
                    select(User).where(func.lower(User.email) == admin_email, User.deleted_at.is_(None))
                )
            ).scalar_one_or_none()
            if existing is None:
                user = User(
                    mobile_number=admin_mobile,
                    email=admin_email,
                    hashed_password=hash_password(admin_password),
                    user_type=UserType.admin,
                    is_active=True,
                    is_verified=True,
                )
                db.add(user)
                await db.flush()
                db.add(UserProfile(user_id=user.id, full_name=admin_name))
                db.add(
                    UserRole(
                        user_id=user.id,
                        role_id=role_map["Super Admin"].id,
                        city_id=None,
                    )
                )
                admin_for_audit = user
                print(f"Created initial Super Admin: {admin_email}")
            else:
                admin_for_audit = existing
                print(f"RBAC seeded; admin '{admin_email}' already exists.")

        seed_cities_flag = (os.environ.get("BOOTSTRAP_DEFAULT_CITIES") or "true").strip().lower()
        existing_cities = (
            await db.execute(select(func.count(City.id)).where(City.deleted_at.is_(None)))
        ).scalar() or 0
        if seed_cities_flag not in ("false", "0", "no") and existing_cities == 0:
            launched = await seed_default_launch_cities(db, admin_user=admin_for_audit)
            print(f"Seeded {len(launched)} default launch cities: {', '.join(c.name for c in launched)}")

        await db.commit()
        if not (admin_email or admin_password):
            print("RBAC roles and permissions seeded successfully.")


if __name__ == "__main__":
    asyncio.run(bootstrap())
