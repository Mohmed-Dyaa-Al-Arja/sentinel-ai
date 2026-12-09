import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import Project, Report, Scan, User
from app.schemas.report import ReportOut
from app.services import audit, report_service
from app.api.v1.endpoints.assistant import _resolve_key
from app.services.report_ai import build_content
from app.services.report_render import to_docx, to_html, to_pdf

router = APIRouter(prefix="/reports", tags=["reports"])


def _owned(db: Session, report_id: uuid.UUID, user: User) -> Report:
    r = db.get(Report, report_id)
    if r is None or r.scan.project.user_id != user.id:
        raise HTTPException(404, "Report not found")
    return r


@router.get("/by-scan/{scan_id}", response_model=ReportOut)
def report_by_scan(scan_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Resolve ownership through the requested scan before looking up its report.
    scan = db.scalar(
        select(Scan).join(Project, Scan.project_id == Project.id)
        .where(Scan.id == scan_id, Project.user_id == user.id)
    )
    if scan is None:
        raise HTTPException(404, "Report not found")
    report = db.scalar(select(Report).where(Report.scan_id == scan.id))
    if report is None:
        raise HTTPException(404, "Report not found")
    return report_service.build_report_dict(scan, report)


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, report_id, user)
    return report_service.build_report_dict(r.scan, r)


@router.get("/{report_id}/export")
def export_report(report_id: uuid.UUID, request: Request, format: str = "json",
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _owned(db, report_id, user)
    lang = request.query_params.get("lang", "en").lower()
    if lang not in ("ar", "en"):
        raise HTTPException(400, "lang must be ar or en")
    audit.record(db, "report.export", request, user, "report", r.id, {"format": format, "lang": lang})
    d = report_service.build_report_dict(r.scan, r)
    content = None
    if format in ("html", "pdf", "docx"):
        resolved = _resolve_key(db, user)
        content = build_content(d, lang, resolved[:3] if resolved else None)
    if format == "html":
        return Response(to_html(content), media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="report-{r.id}-{lang}.html"'})
    if format == "pdf":
        name = f"report-{r.id}-{lang}.pdf"
        return Response(to_pdf(content),
                        media_type="application/pdf; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    if format == "docx":
        name = f"report-{r.id}-{lang}.docx"
        return Response(
            to_docx(content),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{name}"'})
    if format == "csv":
        return Response(report_service.render_csv(d), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="report-{r.id}.csv"'})
    if format != "json":
        raise HTTPException(400, "format must be json, html, pdf, docx or csv")
    return ReportOut(**d)
