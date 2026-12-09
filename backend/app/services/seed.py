"""Optional seeded admin, from ADMIN_EMAIL and ADMIN_PASSWORD in the environment.

Nothing is hardcoded: the password comes from the environment at startup, is hashed
immediately, and is never logged or stored anywhere else. The seeded account is an owner so
whoever runs the deployment can promote others. With either variable empty the seed is skipped
silently, and an existing account with that email is never touched or reset.
"""
import logging

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import User
from app.services import audit

log = logging.getLogger(__name__)


def seed_demo() -> None:
    """Shared tester account. It is an owner, may set its own LLM key, and cannot see the ADMIN_EMAIL
    account anywhere. It still cannot change or remove other accounts (see admin._target)."""
    s = get_settings()
    email = (s.demo_email or "").strip().lower()
    if not email or not s.demo_password:
        return
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is None:
            db.add(User(name="Demo tester", email=email, password_hash=hash_password(s.demo_password), role="owner"))
            db.commit()
        elif existing.role != "owner":
            existing.role = "owner"
            db.commit()


def seed_admin() -> str | None:
    s = get_settings()
    email = (s.admin_email or "").strip().lower()
    password = s.admin_password or ""
    if not email or not password:
        return None
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            if existing.role != "owner":  # the configured email owns the deployment; password untouched
                existing.role = "owner"
                db.commit()
            return None
        first = (db.scalar(select(func.count()).select_from(User)) or 0) == 0
        user = User(name="Administrator", email=email, password_hash=hash_password(password), role="owner")
        db.add(user)
        db.commit()
        audit.record(db, "admin.seed", None, user, "user", user.id, {"email": email, "first_account": first})
        log.warning("seeded owner account %s from ADMIN_EMAIL", email)
        return email
