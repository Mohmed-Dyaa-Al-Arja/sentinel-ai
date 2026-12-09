from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    uid = decode_token(cred.credentials) if cred else None
    user = db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if user.suspended_at is not None:
        raise HTTPException(403, "This account is suspended. Ask the workspace owner to restore it.")
    # last activity for the Members page, throttled so it is not a write per request
    now = datetime.now(timezone.utc)
    last = user.last_active_at
    if last is None or (now - last.replace(tzinfo=last.tzinfo or timezone.utc)) > timedelta(minutes=5):
        user.last_active_at = now
        db.commit()
    return user


def staff_user(user: User = Depends(current_user)) -> User:
    """Owner or admin: the roles allowed into the admin area."""
    if (user.role or "member") not in ("owner", "admin"):
        raise HTTPException(403, "Only an owner or an admin can do that")
    return user


def owner_user(user: User = Depends(current_user)) -> User:
    if (user.role or "member") != "owner":
        raise HTTPException(403, "Only the workspace owner can do that")
    return user


def is_demo(user) -> bool:
    from app.core.config import get_settings
    email = (get_settings().demo_email or "").strip().lower()
    return bool(email) and user.email == email


def hidden_account_ids(db, me) -> list:
    """Accounts the shared demo login must never see: the deployment's own admin (ADMIN_EMAIL).
    Everyone else sees every account, as before."""
    from sqlalchemy import select
    from app.core.config import get_settings
    from app.models import User
    admin = (get_settings().admin_email or "").strip().lower()
    if not admin or not is_demo(me):
        return []
    return list(db.scalars(select(User.id).where(User.email == admin)).all())
