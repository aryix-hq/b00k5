#!/usr/bin/env python3
"""
b00k5 Administrator Provisioning Engine
Initializes or resets a root administrator account with secure bcrypt password hashing.
Zero default passwords. Designed for first-boot production setups and automated CI drills.
"""

import os
import sys
import uuid
import getpass
import argparse
import asyncio
from datetime import datetime, timezone

# Add app directory to sys.path if not present
current_dir = os.path.dirname(os.path.abspath(__file__))
repo_root = os.path.dirname(current_dir)
api_dir = os.path.join(repo_root, "apps", "api")

for p in [repo_root, api_dir, "/app"]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

try:
    from sqlalchemy import select
    from app.core.database import AsyncSessionLocal
    from app.models.tenant import Tenant, User, TenantUser
    from app.core.security import get_password_hash
except ImportError as e:
    # Fallback to direct asyncpg if models cannot be imported directly
    print(f"[ERROR] Failed to import b00k5 core database models: {e}")
    sys.exit(1)


async def create_or_update_admin(
    email: str,
    password: str,
    first_name: str = "Administrator",
    last_name: str = "Root",
    phone: str = "+919999999999"
):
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        print("[ERROR] A valid email address is required.")
        sys.exit(1)

    if len(password) < 8:
        print("[ERROR] Password must be at least 8 characters long.")
        sys.exit(1)

    password_hash = get_password_hash(password)

    async with AsyncSessionLocal() as session:
        # 1. Check if user exists
        stmt = select(User).where(User.email == clean_email)
        res = await session.execute(stmt)
        user = res.scalar_one_or_none()

        if user:
            user.password_hash = password_hash
            user.first_name = first_name
            user.last_name = last_name
            user.phone = phone
            user.is_active = True
            action = "UPDATED"
        else:
            user = User(
                id=uuid.uuid4(),
                email=clean_email,
                password_hash=password_hash,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
                is_active=True
            )
            session.add(user)
            await session.flush()
            action = "CREATED"

        # 2. Check for active tenant and link as owner
        tenant_stmt = select(Tenant).order_by(Tenant.created_at.asc()).limit(1)
        tenant_res = await session.execute(tenant_stmt)
        tenant = tenant_res.scalar_one_or_none()

        if tenant:
            tu_stmt = select(TenantUser).where(
                TenantUser.tenant_id == tenant.id,
                TenantUser.user_id == user.id
            )
            tu_res = await session.execute(tu_stmt)
            tu = tu_res.scalar_one_or_none()
            if not tu:
                new_tu = TenantUser(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    role="owner",
                    is_primary=True
                )
                session.add(new_tu)

        await session.commit()
        print(f"\n[SUCCESS] Administrator account successfully {action}!")
        print(f"  • User ID:    {user.id}")
        print(f"  • Email:      {clean_email}")
        print(f"  • Role:       owner (Enterprise Tenant Admin)")
        if tenant:
            print(f"  • Tenant:     {tenant.legal_name} ({tenant.id})")
        print("\nYou can now sign in at http://localhost:3000\n")


def main():
    parser = argparse.ArgumentParser(description="Provision b00k5 initial root administrator.")
    parser.add_argument("--email", help="Administrator email address")
    parser.add_argument("--password", help="Administrator password (min 8 chars)")
    parser.add_argument("--first-name", default="Administrator", help="First name")
    parser.add_argument("--last-name", default="Root", help="Last name")
    parser.add_argument("--phone", default="+919999999999", help="Phone number")
    parser.add_argument("--non-interactive", action="store_true", help="Fail if arguments are missing instead of prompting")

    args = parser.parse_args()

    email = args.email or os.environ.get("B00K5_ADMIN_EMAIL")
    password = args.password or os.environ.get("B00K5_ADMIN_PASSWORD")
    first_name = args.first_name
    last_name = args.last_name
    phone = args.phone

    if not email:
        if args.non-interactive:
            print("[ERROR] Missing required --email in non-interactive mode.")
            sys.exit(1)
        email = input("Enter Administrator Email: ").strip()

    if not password:
        if args.non-interactive:
            print("[ERROR] Missing required --password in non-interactive mode.")
            sys.exit(1)
        password = getpass.getpass("Enter Administrator Password (min 8 characters): ")
        confirm = getpass.getpass("Confirm Administrator Password: ")
        if password != confirm:
            print("[ERROR] Passwords do not match.")
            sys.exit(1)

    asyncio.run(create_or_update_admin(email, password, first_name, last_name, phone))


if __name__ == "__main__":
    main()
