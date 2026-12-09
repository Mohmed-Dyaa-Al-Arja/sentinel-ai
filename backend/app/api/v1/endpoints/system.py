"""Live health of the four parts, for the System & API status screen."""
import os
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import Finding, Project, Scan, User, UserLLMKey

router = APIRouter(prefix="/system", tags=["system"])


def _which(*names: str) -> str | None:
    for n in names:
        env = os.environ.get(f"{n.upper().replace('-', '_')}_BIN")
        if env and Path(env).exists():
            return env
        p = shutil.which(n)
        if p:
            return p
        local = Path(sys.executable).with_name(n)
        if local.exists():
            return str(local)
    return None


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    components: list[dict] = []

    t0 = time.monotonic()
    db_ok, db_ms = True, None
    try:
        db.execute(text("SELECT 1"))
        db_ms = int((time.monotonic() - t0) * 1000)
    except Exception:
        db_ok = False

    agent = {"url": s.agent_url or None, "reachable": False, "latency_ms": None, "detail": "not configured"}
    if s.agent_url:
        t1 = time.monotonic()
        try:
            with httpx.Client(timeout=5) as c:
                r = c.get(f"{s.agent_url.rstrip('/')}/health")
            agent.update(reachable=r.status_code == 200, latency_ms=int((time.monotonic() - t1) * 1000),
                         detail="agent runtime responding" if r.status_code == 200 else f"HTTP {r.status_code}")
        except httpx.HTTPError:
            agent["detail"] = "agent unreachable"

    components.append({"key": "api", "label": "API", "detail": "FastAPI · uvicorn", "status": "operational",
                       "optional": False, "latency_ms": None})
    components.append({"key": "database", "label": "Database", "detail": "PostgreSQL · SQLAlchemy",
                       "status": "operational" if db_ok else "down", "optional": False, "latency_ms": db_ms})
    components.append({"key": "agent", "label": "Agent runtime", "detail": agent["detail"],
                       "status": "operational" if agent["reachable"] else "down",
                       "optional": False, "latency_ms": agent["latency_ms"]})

    # semgrep / gitleaks / codeql / zap are local binaries; osv is an HTTP client (no binary needed).
    # Optional tools are not part of the default setup: they are reported, but never counted in the
    # health score, so a healthy default stack reads 100%.
    tools = [("semgrep", "code analysis", ("semgrep",), False, False),
             ("osv", "dependencies (OSV.dev API)", (), True, False),
             ("gitleaks", "secrets", ("gitleaks",), False, False),
             ("codeql", "deep SAST", ("codeql",), False, True),
             ("zap", "web app (localhost)", ("zap.sh", "zap"), False, True)]
    # The scanners run inside the agent container, so ask it; the backend image does not carry them.
    remote: dict = {}
    if agent["reachable"]:
        try:
            headers = {"X-Agent-Key": s.agent_api_key} if s.agent_api_key else {}
            with httpx.Client(timeout=15, headers=headers) as c:
                remote = {t["tool"]: t for t in c.get(f"{s.agent_url.rstrip('/')}/agent/tools").json()["tools"]}
        except Exception:
            remote = {}
    for key, label, bins, network, optional in tools:
        if key in remote:
            found = bool(remote[key]["installed"]) and remote[key].get("network") is not False
        else:
            found = True if network else bool(_which(*bins))
        if found:
            status, detail = "operational", f"{label} · available"
        elif optional:
            status, detail = "optional", f"{label} · optional, not enabled"
        else:
            status, detail = "unavailable", f"{label} · not installed"
        components.append({"key": key, "label": key, "detail": detail, "status": status,
                           "optional": optional, "latency_ms": None})

    row = db.get(UserLLMKey, user.id)
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=30)
    scans_total = db.scalar(select(func.count()).select_from(Scan).join(Project).where(Project.user_id == user.id)) or 0
    scans_30d = db.scalar(select(func.count()).select_from(Scan).join(Project)
                          .where(Project.user_id == user.id, Scan.created_at >= since)) or 0
    open_findings = db.scalar(select(func.count()).select_from(Finding).join(Scan).join(Project)
                              .where(Project.user_id == user.id, Finding.status != "fixed")) or 0
    projects = db.scalar(select(func.count()).select_from(Project).where(Project.user_id == user.id)) or 0
    last_scan = db.scalar(select(func.max(Scan.created_at)).select_from(Scan).join(Project)
                          .where(Project.user_id == user.id))
    counted = [c for c in components if not c.get("optional")]
    operational = [c for c in counted if c["status"] == "operational"]
    degraded = [c for c in counted if c["status"] != "operational"]
    percent = round(len(operational) / len(counted) * 100) if counted else 100
    return {
        "status": "operational" if not degraded else "degraded",
        "health": {"percent": percent, "operational": len(operational), "total": len(counted),
                   "optional": [c["key"] for c in components if c.get("optional")]},
        "checked_at": now.isoformat(),
        "components": components,
        "agent": agent,
        "llm": {"configured": row is not None, "provider": row.provider if row else None,
                "masked": row.key_hint if row else None},
        "stats": {"projects": projects, "scans_total": scans_total, "scans_30d": scans_30d,
                  "findings_open": open_findings,
                  "last_scan_at": last_scan.isoformat() if last_scan else None},
    }
