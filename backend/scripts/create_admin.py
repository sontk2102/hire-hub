"""Create (or promote, explicitly) an admin account from the CLI.

Usage from the backend directory, after ``alembic upgrade head``:

    python -m scripts.create_admin admin@example.com "Your Name"

The password is read with getpass (never from argv, so it does not
land in shell history or process listings) and must be at least 12
characters. If the email already belongs to a candidate/company,
promotion requires typing the email again to confirm — this script
is the deliberate, operator-run path, unlike env bootstrap which
never promotes existing accounts.
"""

import getpass
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.user import User, UserRole


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    email = argv[1].strip().lower()
    full_name = argv[2].strip() if len(argv) > 2 else "HireHub Admin"

    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None and existing.role == UserRole.ADMIN:
            print(f"{email} is already an admin; nothing to do.")
            return 0
        if existing is not None:
            print(
                f"{email} exists as role={existing.role.value}. "
                "Promoting it to admin removes its candidate/company "
                "access."
            )
            confirm = input("Type the email again to confirm: ").strip()
            if confirm.lower() != email:
                print("Aborted.")
                return 1
            existing.role = UserRole.ADMIN
            existing.is_active = True
            from app.services.rbac_service import ensure_super_admin

            db.flush()
            ensure_super_admin(db)
            db.commit()
            print(f"Promoted {email} to admin.")
            return 0

        password = getpass.getpass("Admin password (min 12 chars): ")
        if len(password) < 12:
            print("Password must be at least 12 characters.")
            return 1
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            return 1
        db.add(
            User(
                email=email,
                password_hash=hash_password(password),
                full_name=full_name,
                role=UserRole.ADMIN,
                is_active=True,
            )
        )
        db.flush()
        # Becomes super admin only if none exists yet.
        from app.services.rbac_service import ensure_super_admin

        ensure_super_admin(db)
        db.commit()
        print(f"Created admin {email}.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
