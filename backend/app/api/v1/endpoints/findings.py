import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import Finding, Project, Scan, User
from app.schemas.finding import FindingOut, Page
from app.utils.pagination import PageParams

router = APIRouter(prefix="/findings", tags=["findings"])

class FindingPatch(BaseModel):
    status: str = Field(pattern="^(open|triaged|fixed|accepted)$")


@router.get("", response_model=Page[FindingOut])
def list_findings(project_id: uuid.UUID | None = None, scan_id: uuid.UUID | None = None,
                  severity: str | None = None, tool: str | None = None, status: str | None = None,
                  q: str | None = None, pp: PageParams = Depends(),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Findings across the user's projects, newest scan first."""
    sel = select(Finding).join(Scan, Finding.scan_id == Scan.id).join(Project, Scan.project_id == Project.id)
    sel = sel.where(
        Project.user_id == user.id,
        Finding.project_id == Scan.project_id,
    )
    if project_id:
        from app.services.project_service import get_owned_project
        get_owned_project(db, project_id, user.id)
        sel = sel.where(Finding.project_id == project_id)
    if scan_id:
        sel = sel.where(Finding.scan_id == scan_id)
    if severity:
        sel = sel.where(Finding.severity == severity.upper())
    if tool:
        sel = sel.where(Finding.source_tool == tool)
    if status:
        sel = sel.where(Finding.status == status)
    if q:
        like = f"%{q}%"
        sel = sel.where(or_(Finding.title.ilike(like), Finding.file_path.ilike(like),
                            Finding.cwe.ilike(like), Finding.cve.ilike(like)))
    total = db.scalar(select(func.count()).select_from(sel.subquery()))
    items = db.scalars(sel.order_by(Finding.severity, Finding.file_path, Finding.line_start)
                       .offset(pp.offset).limit(pp.page_size)).all()
    return Page(items=items, total=total, page=pp.page, page_size=pp.page_size)


@router.patch("/{finding_id}", response_model=FindingOut)
def update_finding(finding_id: uuid.UUID, body: FindingPatch, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    f = db.get(Finding, finding_id)
    if (f is None or f.scan.project.user_id != user.id
            or f.project_id != f.scan.project_id):
        raise HTTPException(404, "Finding not found")
    f.status = body.status
    db.commit()
    db.refresh(f)
    return f


@router.get("/summary")
def findings_summary(project_id: uuid.UUID | None = None, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Open findings aggregated by severity and by project, for the dashboard tiles."""
    sel = (select(Finding.severity, Finding.project_id, func.count())
           .join(Scan, Finding.scan_id == Scan.id).join(Project, Scan.project_id == Project.id)
           .where(
               Project.user_id == user.id,
               Finding.status != "fixed",
               Finding.project_id == Scan.project_id,
           ))
    if project_id:
        from app.services.project_service import get_owned_project
        get_owned_project(db, project_id, user.id)
        sel = sel.where(Finding.project_id == project_id)
    rows = db.execute(sel.group_by(Finding.severity, Finding.project_id)).all()
    by_sev: dict[str, int] = {s: 0 for s in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")}
    by_project: dict[str, dict[str, int]] = {}
    total = 0
    for severity, pid, count in rows:
        by_sev[severity] = by_sev.get(severity, 0) + count
        by_project.setdefault(str(pid), {})[severity] = count
        total += count
    return {"total": total, "by_severity": by_sev, "by_project": by_project}


@router.get("/{finding_id}", response_model=FindingOut)
def finding_detail(finding_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = db.get(Finding, finding_id)
    if (f is None or f.scan.project.user_id != user.id
            or f.project_id != f.scan.project_id):
        raise HTTPException(404, "Finding not found")
    return f
