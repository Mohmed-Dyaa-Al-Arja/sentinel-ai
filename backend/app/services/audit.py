"""Write one audit row. Never stores a secret, a password or an API key."""
import json
import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host[:64] if request.client else None


def record(db: Session, action: str, request: Request | None = None, actor: User | None = None,
           target_type: str | None = None, target_id: str | uuid.UUID | None = None,
           detail: dict | None = None, commit: bool = True) -> AuditEvent:
    ev = AuditEvent(
        action=action,
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        actor_role=(actor.role or "member") if actor else None,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        detail=json.dumps(detail, default=str)[:4000] if detail else None,
        ip=client_ip(request),
        user_agent=((request.headers.get("user-agent") if request else None) or "")[:300] or None,
    )
    db.add(ev)
    if commit:
        db.commit()
    return ev
