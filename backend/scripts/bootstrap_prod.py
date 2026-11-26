"""
Idempotent production bootstrap script for Reisen.

Unlike `scripts/seed_dev.py` (which is restricted to development and seeds mock
passwords/TOTP secrets), this script is safe for staging and production:
1. Seeds the canonical RBAC roles and permissions (`seed_roles_and_permissions`).
2. If `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are provided in the
   environment (with password length >= 12), creates an initial Super Admin user
   if one with that email does not already exist, generating a fresh random TOTP
   secret (unless `BOOTSTRAP_ADMIN_TOTP_SECRET` is supplied) and printing the
   authenticator provisioning URI once.

Usage:
    cd backend
    python -m scripts.bootstrap_prod
"""

import asyncio
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyotp
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import generate_totp_secret, hash_password
from app.models.user import User, UserProfile, UserRole, UserType
from app.services.rbac_seed import seed_roles_and_permissions


async def bootstrap() -> None:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        role_map = await seed_roles_and_permissions(db)

        admin_email = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
        admin_password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""
        admin_mobile = (os.environ.get("BOOTSTRAP_ADMIN_MOBILE") or "9000000001").strip()
        admin_name = (os.environ.get("BOOTSTRAP_ADMIN_NAME") or "Reisen Super Admin").strip()
        provided_totp = (os.environ.get("BOOTSTRAP_ADMIN_TOTP_SECRET") or "").strip()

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
                totp_secret = provided_totp or generate_totp_secret()
                user = User(
                    mobile_number=admin_mobile,
                    email=admin_email,
                    hashed_password=hash_password(admin_password),
                    totp_secret=totp_secret,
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
                await db.commit()
                uri = pyotp.TOTP(totp_secret).provisioning_uri(
                    name=admin_email, issuer_name=settings.TOTP_ISSUER
                )
                print(f"Created initial Super Admin: {admin_email}")
                if not provided_totp:
                    print(f"Authenticator TOTP Secret: {totp_secret}")
                    print(f"Provisioning URI: {uri}")
            else:
                await db.commit()
                print(f"RBAC seeded; admin '{admin_email}' already exists.")
        else:
            await db.commit()
            print("RBAC roles and permissions seeded successfully.")


if __name__ == "__main__":
    asyncio.run(bootstrap())
