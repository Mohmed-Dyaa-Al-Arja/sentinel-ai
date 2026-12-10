"""Workspace members: every account on this deployment, with role, joined date and last activity.

The workspace is the deployment (one database). The first account created owns it and is the
only role allowed to remove someone. Real rows only, straight from the users table.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, hidden_account_ids, is_demo
from app.db.session import get_db
from app.models import Project, Scan, User
from app.services import audit

router = APIRouter(prefix="/members", tags=["members"])


def _row(db: Session, user: User, me: User) -> dict:
    projects = db.scalar(select(func.count()).select_from(Project).where(Project.user_id == user.id)) or 0
    scans = db.scalar(select(func.count()).select_from(Scan).join(Project).where(Project.user_id == user.id)) or 0
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
        "role": user.role or "member",
        "joined_at": user.created_at,
        "last_active_at": user.last_active_at,
        "projects_count": projects,
        "scans_count": scans,
        "is_self": user.id == me.id,
        "has_avatar": bool(user.avatar_url),
    }


@router.get("")
def list_members(user: User = Depends(current_user), db: Session = Depends(get_db)):
    hidden = hidden_account_ids(db, user)
    q = select(User).order_by(User.created_at)
    if hidden:
        q = q.where(User.id.notin_(hidden))
    members = [_row(db, u, user) for u in db.scalars(q).all()]
    owners = [m for m in members if m["role"] == "owner"]
    return {
        "members": members,
        "total": len(members),
        "you": {"id": str(user.id), "role": user.role or "member"},
        "can_manage": (user.role or "member") == "owner",
        "owner_count": len(owners),
    }


@router.delete("/{member_id}", status_code=204)
def remove_member(member_id: uuid.UUID, request: Request, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    if (user.role or "member") != "owner":
        raise HTTPException(403, "Only the workspace owner can remove members")
    if is_demo(user):
        raise HTTPException(403, "The demo account can view but not remove members")
    if member_id == user.id:
        raise HTTPException(400, "You cannot remove your own account")
    target = db.get(User, member_id)
    if target is None:
        raise HTTPException(404, "Member not found")
    if (target.role or "member") == "owner":
        raise HTTPException(400, "An owner cannot be removed")
    email = target.email
    db.delete(target)  # projects, scans, findings and reports cascade
    db.commit()
    audit.record(db, "member.remove", request, user, "user", member_id, {"email": email})
    return None
