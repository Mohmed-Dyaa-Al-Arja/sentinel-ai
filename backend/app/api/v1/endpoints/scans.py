import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import Finding, Project, ProjectSource, Scan, User
from app.schemas.finding import FindingOut, Page
from app.schemas.scan import ScanCreate, ScanOut, ScanStarted
from app.services import audit, project_service, scan_service
from app.utils.pagination import PageParams

router = APIRouter(prefix="/scans", tags=["scans"])


def owned_scan(db: Session, scan_id: uuid.UUID, user: User) -> Scan:
    s = db.get(Scan, scan_id)
    if s is None or s.project.user_id != user.id:
        raise HTTPException(404, "Scan not found")
    return s


def to_out(s: Scan) -> ScanOut:
    return ScanOut(
        id=s.id, project_id=s.project_id, scan_type=s.scan_type, status=s.status,
        current_step=s.current_step, progress=s.progress,
        selected_tools=[t for t in s.selected_tools.split(",") if t],
        error_message=s.error_message, created_at=s.created_at, started_at=s.started_at,
        completed_at=s.completed_at, tool_executions=list(s.tool_executions),
        findings_count=sum(1 for finding in s.findings
                           if finding.scan_id == s.id and finding.project_id == s.project_id),
        report_id=s.report.id if s.report else None)


@router.post("", response_model=ScanStarted, status_code=202)
def start_scan(body: ScanCreate, bg: BackgroundTasks, request: Request,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = project_service.get_owned_project(db, body.project_id, user.id)
    if not (project_service.project_dir(p.id) / "source").is_dir():
        raise HTTPException(409, "Project has no uploaded files to scan")
    if body.source_id is not None:
        source = db.scalar(select(ProjectSource).where(
            ProjectSource.id == body.source_id,
            ProjectSource.project_id == p.id,
        ))
        if source is None:
            raise HTTPException(404, "Project source not found")
    scan = Scan(project_id=p.id, source_id=body.source_id, scan_type=body.scan_type)
    db.add(scan)
    db.commit()
    audit.record(db, "scan.start", request, user, "scan", scan.id,
                 {"project": str(p.id), "type": body.scan_type})
    bg.add_task(scan_service.run_scan_job, scan.id)  # returns scan_id immediately
    return ScanStarted(scan_id=scan.id, status="queued")


@router.get("", response_model=list[ScanOut])
def list_scans(project_id: uuid.UUID | None = None, limit: int = 20,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Newest scans for the signed-in user, optionally for one project."""
    q = select(Scan).join(Project).where(Project.user_id == user.id)
    if project_id:
        project_service.get_owned_project(db, project_id, user.id)
        q = q.where(Scan.project_id == project_id)
    scans = db.scalars(q.order_by(Scan.created_at.desc()).limit(max(1, min(limit, 100)))).all()
    return [to_out(s) for s in scans]


@router.post("/{scan_id}/cancel", status_code=202)
def cancel_scan(scan_id: uuid.UUID, request: Request, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Ask the running scan to stop. The worker stops at the next checkpoint and the scan is
    marked cancelled; findings that already landed are kept."""
    s = owned_scan(db, scan_id, user)
    if s.status in ("completed", "failed", "cancelled"):
        raise HTTPException(409, f"Scan is already {s.status}")
    if not s.cancel_requested:
        s.cancel_requested = True
        if s.status == "queued":
            s.current_step = "cancelling"
        db.commit()
    audit.record(db, "scan.cancel", request, user, "scan", s.id, {"status_at_cancel": s.status})
    return {"scan_id": s.id, "status": "cancelling", "message": "Cancelling: the scan stops at the next checkpoint."}


@router.get("/{scan_id}", response_model=ScanOut)
def scan_status(scan_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return to_out(owned_scan(db, scan_id, user))


@router.get("/{scan_id}/findings", response_model=Page[FindingOut])
def scan_findings(scan_id: uuid.UUID, severity: str | None = None, tool: str | None = None,
                  category: str | None = None, pp: PageParams = Depends(),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    scan = owned_scan(db, scan_id, user)
    q = select(Finding).where(
        Finding.scan_id == scan_id,
        Finding.project_id == scan.project_id,
    )
    if severity:
        q = q.where(Finding.severity == severity.upper())
    if tool:
        q = q.where(Finding.source_tool == tool)
    if category:
        q = q.where(Finding.category == category.upper())
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Finding.severity, Finding.file_path, Finding.line_start)
                       .offset(pp.offset).limit(pp.page_size)).all()
    return Page(items=items, total=total, page=pp.page, page_size=pp.page_size)


@router.delete("/{scan_id}", status_code=204)
def delete_scan(scan_id: uuid.UUID, request: Request, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Delete one scan and its dependent findings, tool results, and generated report.

    Only the owner of the containing project can delete it. Running scans must be
    cancelled and reach a terminal state first. Audit events are intentionally retained.
    """
    scan = owned_scan(db, scan_id, user)
    if scan.status in ("queued", "running", "cancelling"):
        raise HTTPException(409, "Cannot delete an active scan. Cancel it and wait until it stops.")

    project_id = scan.project_id
    scan_type = scan.scan_type
    db.delete(scan)
    db.commit()
    audit.record(db, "scan.delete", request, user, "scan", scan_id,
                 {"project": str(project_id), "type": scan_type})
    return None


@router.get("/{scan_id}/severity-counts")
def severity_counts(scan_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    scan = owned_scan(db, scan_id, user)
    rows = db.execute(select(Finding.severity, func.count()).where(
        Finding.scan_id == scan_id, Finding.project_id == scan.project_id).group_by(Finding.severity)).all()
    return {s: n for s, n in rows}
