import shutil
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models import Project, ProjectSource, User
from app.schemas.project import ProjectCreate, ProjectOut, UploadOut
from app.services import audit, project_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = Project(user_id=user.id, name=body.name, description=body.description)
    db.add(p)
    db.flush()
    if body.source:
        db.add(ProjectSource(project_id=p.id, **body.source.model_dump()))
    db.commit()
    db.refresh(p)
    return p


@router.post("/upload", response_model=UploadOut, status_code=201)
def upload_project(request: Request, name: str = Form(..., max_length=200), description: str | None = Form(None),
                   file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    p, n = project_service.save_upload(db, user.id, name, description, file)
    audit.record(db, "project.upload", request, user, "project", p.id,
                 {"name": name, "files": n, "skipped_secret_files": len(p.skipped_secret_files or [])})
    return UploadOut(project_id=p.id, files_extracted=n, skipped_secret_files=p.skipped_secret_files or [])


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())).all()


@router.get("/{project_id}", response_model=ProjectOut)
def project_detail(project_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return project_service.get_owned_project(db, project_id, user.id)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: uuid.UUID, request: Request, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Delete an owned project with its scans, findings, reports and uploaded files."""
    p = project_service.get_owned_project(db, project_id, user.id)
    if any(s.status in ("queued", "running", "cancelling") for s in p.scans):
        raise HTTPException(409, "Cancel the running scan first.")
    name = p.name
    db.delete(p)
    db.commit()
    shutil.rmtree(project_service.project_dir(project_id), ignore_errors=True)
    audit.record(db, "project.delete", request, user, "project", project_id, {"name": name})
