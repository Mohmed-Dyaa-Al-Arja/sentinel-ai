"""Admin area: every account with its activity, and the audit trail behind it.

Owner and admin only. Nobody can lock the workspace out: the last owner can never be
demoted or suspended, an admin cannot touch an owner, and nobody can suspend themselves.
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import hidden_account_ids, is_demo, staff_user
from app.db.session import get_db
from app.models import AuditEvent, Finding, Project, Scan, User
from app.services import audit

router = APIRouter(prefix="/admin", tags=["admin"])


def _counts(db: Session, user_id: uuid.UUID) -> dict:
    projects = db.scalar(select(func.count()).select_from(Project).where(Project.user_id == user_id)) or 0
    scans = db.scalar(select(func.count()).select_from(Scan).join(Project).where(Project.user_id == user_id)) or 0
    findings = (db.scalar(select(func.count()).select_from(Finding).join(Scan).join(Project)
                          .where(Project.user_id == user_id)) or 0)
    return {"projects": projects, "scans": scans, "findings": findings}


def _last_event(db: Session, user_id: uuid.UUID) -> AuditEvent | None:
    return db.scalars(select(AuditEvent).where(AuditEvent.actor_id == user_id)
                      .order_by(AuditEvent.created_at.desc()).limit(1)).first()


def _event_out(e: AuditEvent) -> dict:
    try:
        detail = json.loads(e.detail) if e.detail else {}
    except ValueError:
        detail = {"raw": e.detail}
    return {"id": str(e.id), "at": e.created_at, "action": e.action, "actor_email": e.actor_email,
            "actor_role": e.actor_role, "target_type": e.target_type, "target_id": e.target_id,
            "detail": detail, "ip": e.ip, "user_agent": e.user_agent}


def _row(db: Session, u: User, me: User) -> dict:
    last = _last_event(db, u.id)
    return {
        "id": str(u.id), "name": u.name, "email": u.email, "role": u.role or "member",
        "joined_at": u.created_at, "last_active_at": u.last_active_at,
        "suspended": u.suspended_at is not None, "suspended_at": u.suspended_at,
        "is_self": u.id == me.id, "counts": _counts(db, u.id),
        "last_action": last.action if last else None,
        "last_action_at": last.created_at if last else None,
        "events": db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.actor_id == u.id)) or 0,
    }


def _owner_count(db: Session, hidden: list | None = None) -> int:
    q = select(func.count()).select_from(User).where(User.role == "owner")
    if hidden:
        q = q.where(User.id.notin_(hidden))
    return db.scalar(q) or 0


def _unhidden(hidden: list):
    """Audit rows that do not involve a hidden account, as actor or as target."""
    if not hidden:
        return []
    ids = [str(h) for h in hidden]
    return [or_(AuditEvent.actor_id.is_(None), AuditEvent.actor_id.notin_(hidden)),
            or_(AuditEvent.target_id.is_(None), AuditEvent.target_id.notin_(ids))]


@router.get("/users")
def list_users(me: User = Depends(staff_user), db: Session = Depends(get_db)):
    hidden = hidden_account_ids(db, me)
    q = select(User).order_by(User.created_at)
    if hidden:
        q = q.where(User.id.notin_(hidden))
    users = [_row(db, u, me) for u in db.scalars(q).all()]
    return {"users": users, "total": len(users), "you": {"id": str(me.id), "role": me.role},
            "owner_count": _owner_count(db, hidden),
            "counts": {"users": len(users), "admins": sum(1 for u in users if u["role"] == "admin"),
                       "suspended": sum(1 for u in users if u["suspended"])}}


@router.get("/users/{user_id}")
def user_detail(user_id: uuid.UUID, me: User = Depends(staff_user), db: Session = Depends(get_db),
                limit: int = Query(200, ge=1, le=500)):
    """One account plus its own timeline: what it did, newest first."""
    u = db.get(User, user_id)
    if u is None or u.id in hidden_account_ids(db, me):
        raise HTTPException(404, "User not found")
    events = db.scalars(select(AuditEvent).where(AuditEvent.actor_id == u.id)
                        .order_by(AuditEvent.created_at.desc()).limit(limit)).all()
    scans = db.scalars(select(Scan).join(Project).where(Project.user_id == u.id)
                       .order_by(Scan.created_at.desc()).limit(20)).all()
    return {"user": _row(db, u, me), "timeline": [_event_out(e) for e in events],
            "recent_scans": [{"id": str(s.id), "status": s.status, "scan_type": s.scan_type,
                              "created_at": s.created_at, "findings_count": len(s.findings)} for s in scans]}


@router.get("/audit")
def audit_log(me: User = Depends(staff_user), db: Session = Depends(get_db),
              action: str | None = None, actor_id: uuid.UUID | None = None,
              target_id: str | None = None, days: int = Query(30, ge=1, le=365),
              limit: int = Query(200, ge=1, le=500)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    keep = _unhidden(hidden_account_ids(db, me))
    q = select(AuditEvent).where(AuditEvent.created_at >= since, *keep)
    if action:
        q = q.where(AuditEvent.action.like(f"{action}%"))
    if actor_id:
        q = q.where(AuditEvent.actor_id == actor_id)
    if target_id:
        q = q.where(AuditEvent.target_id == target_id)
    rows = db.scalars(q.order_by(AuditEvent.created_at.desc()).limit(limit)).all()
    by_action = db.execute(select(AuditEvent.action, func.count()).where(AuditEvent.created_at >= since, *keep)
                           .group_by(AuditEvent.action).order_by(func.count().desc())).all()
    return {"events": [_event_out(e) for e in rows], "total": len(rows), "days": days,
            "by_action": [{"action": a, "count": c} for a, c in by_action]}


def _target(db: Session, user_id: uuid.UUID, me: User) -> User:
    if is_demo(me):
        raise HTTPException(403, "The demo account can view but not change accounts")
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if (u.role or "member") == "owner" and (me.role or "member") != "owner":
        raise HTTPException(403, "Only an owner can change an owner")
    return u


@router.post("/users/{user_id}/role")
def set_role(user_id: uuid.UUID, body: dict, request: Request, me: User = Depends(staff_user),
             db: Session = Depends(get_db)):
    """Promote a member to admin, or demote an admin back to member."""
    role = str(body.get("role") or "").strip().lower()
    if role not in ("admin", "member"):
        raise HTTPException(400, "role must be 'admin' or 'member'")
    u = _target(db, user_id, me)
    if u.id == me.id:
        raise HTTPException(400, "You cannot change your own role")
    if (u.role or "member") == "owner":
        raise HTTPException(400, "The workspace owner's role cannot be changed here")
    if u.role == role:
        raise HTTPException(400, f"{u.email} is already {role}")
    before = u.role or "member"
    u.role = role
    audit.record(db, "admin.role_change", request, me, "user", u.id,
                 {"email": u.email, "from": before, "to": role})
    return _row(db, u, me)


@router.post("/users/{user_id}/suspend")
def suspend(user_id: uuid.UUID, request: Request, me: User = Depends(staff_user), db: Session = Depends(get_db)):
    u = _target(db, user_id, me)
    if u.id == me.id:
        raise HTTPException(400, "You cannot suspend your own account")
    if (u.role or "member") == "owner":
        raise HTTPException(400, "An owner cannot be suspended")
    if u.suspended_at is not None:
        raise HTTPException(400, f"{u.email} is already suspended")
    u.suspended_at = datetime.now(timezone.utc)
    audit.record(db, "admin.suspend", request, me, "user", u.id, {"email": u.email})
    return _row(db, u, me)


@router.post("/users/{user_id}/unsuspend")
def unsuspend(user_id: uuid.UUID, request: Request, me: User = Depends(staff_user), db: Session = Depends(get_db)):
    u = _target(db, user_id, me)
    if u.suspended_at is None:
        raise HTTPException(400, f"{u.email} is not suspended")
    u.suspended_at = None
    audit.record(db, "admin.unsuspend", request, me, "user", u.id, {"email": u.email})
    return _row(db, u, me)
