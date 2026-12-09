"""Google sign-in: OAuth 2.0 authorization-code flow with OpenID Connect userinfo.

Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env, and register
<GOOGLE_REDIRECT_URI> (default http://localhost:8000/api/v1/auth/google/callback)
as an authorized redirect URI in the Google Cloud console.

When the credentials are missing nothing is faked: /auth/google/status says so, the
login endpoint refuses with the exact missing variable names, and the UI keeps the
Google button disabled with that reason.
"""
import secrets
import urllib.parse
from datetime import datetime, timedelta, timezone

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.models import User
from app.services import audit

router = APIRouter(prefix="/auth/google", tags=["auth"])

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
STATE_TTL_MINUTES = 10


def configuration() -> tuple[bool, str]:
    s = get_settings()
    missing = [name for name, value in (("GOOGLE_CLIENT_ID", s.google_client_id),
                                        ("GOOGLE_CLIENT_SECRET", s.google_client_secret)) if not value]
    if missing:
        return False, "Google sign-in is not configured: set " + " and ".join(missing) + " in backend/.env"
    return True, ""


def _state() -> str:
    s = get_settings()
    return jwt.encode({"n": secrets.token_urlsafe(12), "exp": datetime.now(timezone.utc) + timedelta(minutes=STATE_TTL_MINUTES)},
                      s.jwt_secret, algorithm=s.jwt_algorithm)


def _check_state(state: str) -> None:
    s = get_settings()
    try:
        jwt.decode(state, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.PyJWTError:
        raise HTTPException(400, "The sign-in link expired or was tampered with. Start again.")


@router.get("/status")
def status():
    ok, reason = configuration()
    return {"enabled": ok, "reason": None if ok else reason,
            "redirect_uri": get_settings().google_redirect_uri}


@router.get("/login")
def login():
    ok, reason = configuration()
    if not ok:
        raise HTTPException(400, reason)
    s = get_settings()
    q = urllib.parse.urlencode({
        "client_id": s.google_client_id,
        "redirect_uri": s.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": _state(),
        "access_type": "online",
        "prompt": "select_account",
    })
    return RedirectResponse(f"{AUTH_URL}?{q}", status_code=307)


def _exchange(code: str) -> dict:
    s = get_settings()
    try:
        r = httpx.post(TOKEN_URL, timeout=20, data={
            "code": code, "client_id": s.google_client_id, "client_secret": s.google_client_secret,
            "redirect_uri": s.google_redirect_uri, "grant_type": "authorization_code"})
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        raise HTTPException(400, "Google rejected the sign-in code (check the redirect URI and client secret)") from e


def _userinfo(access_token: str) -> dict:
    try:
        r = httpx.get(USERINFO_URL, timeout=20, headers={"Authorization": f"Bearer {access_token}"})
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        raise HTTPException(400, "Could not read the Google account details") from e


def _find_or_create(db: Session, info: dict) -> User:
    sub, email = info.get("sub"), (info.get("email") or "").lower()
    if not sub or not email:
        raise HTTPException(400, "Google did not return an email address for this account")
    user = db.scalar(select(User).where(User.google_sub == sub))
    if user is None:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            user.google_sub = sub  # link an existing password account to this Google identity
            user.avatar_url = user.avatar_url or info.get("picture")
        else:
            first = db.scalar(select(func.count()).select_from(User)) == 0
            user = User(name=info.get("name") or email.split("@")[0], email=email,
                        password_hash=hash_password(secrets.token_urlsafe(32)),
                        role="owner" if first else "member", google_sub=sub, avatar_url=info.get("picture"))
            db.add(user)
    user.last_active_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return user


@router.get("/callback")
def callback(request: Request, code: str = Query(..., min_length=4), state: str = Query(..., min_length=4),
             db: Session = Depends(get_db)):
    ok, reason = configuration()
    if not ok:
        raise HTTPException(400, reason)
    _check_state(state)
    tokens = _exchange(code)
    if "access_token" not in tokens:
        raise HTTPException(400, "Google did not return an access token")
    user = _find_or_create(db, _userinfo(tokens["access_token"]))
    audit.record(db, "auth.google_login", request, user, "user", user.id, {"method": "google"})
    token = create_access_token(user.id)
    s = get_settings()
    if s.frontend_url:
        # hand the token to the app, which stores it exactly like a password login
        return RedirectResponse(f"{s.frontend_url.rstrip('/')}/auth/callback?token={token}", status_code=303)
    return {"access_token": token, "token_type": "bearer",
            "user": {"id": str(user.id), "name": user.name, "email": user.email, "role": user.role}}
