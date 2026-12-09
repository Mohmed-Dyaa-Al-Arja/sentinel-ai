import shutil
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Project, ProjectSource
from app.utils.archive import UnsafeArchive, safe_extract
from app.utils.secrets import secret_entries


def project_dir(project_id) -> Path:
    return Path(get_settings().storage_dir).resolve() / "projects" / str(project_id)


def get_owned_project(db: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> Project:
    p = db.get(Project, project_id)
    if p is None or p.user_id != user_id:  # 404 on purpose: do not reveal other users' ids
        raise HTTPException(404, "Project not found")
    return p


def save_upload(db: Session, user_id: uuid.UUID, name: str, description: str | None, file: UploadFile):
    s = get_settings()
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Only .zip uploads are accepted")
    project = Project(user_id=user_id, name=name, description=description)
    db.add(project)
    db.flush()
    pdir = project_dir(project.id)
    pdir.mkdir(parents=True, exist_ok=True)
    zpath = pdir / "upload.zip"
    limit = s.max_upload_mb * 1024 * 1024
    size = 0
    with open(zpath, "wb") as out:
        while chunk := file.file.read(65536):
            size += len(chunk)
            if size > limit:
                out.close()
                shutil.rmtree(pdir, ignore_errors=True)
                db.rollback()
                raise HTTPException(413, f"The file is larger than the {s.max_upload_mb} MB upload limit. "
                                         "Zip the source without node_modules, .git or build output, or raise "
                                         "MAX_UPLOAD_MB on the server.")
            out.write(chunk)
    try:
        try:
            with zipfile.ZipFile(zpath) as zf:  # names only: contents are never read here
                secret_names = secret_entries(zf.namelist())
        except zipfile.BadZipFile as e:
            raise UnsafeArchive("File is not a valid ZIP archive") from e
        n, skipped = safe_extract(zpath, pdir / "source", s.max_zip_files,
                                  s.max_unzipped_mb * 1024 * 1024, skip=set(secret_names))
    except UnsafeArchive as e:
        shutil.rmtree(pdir, ignore_errors=True)
        db.rollback()
        raise HTTPException(400, str(e))
    zpath.unlink(missing_ok=True)  # the archive itself is not kept, so nothing secret survives in it
    project.skipped_secret_files = skipped or None
    db.add(ProjectSource(project_id=project.id, source_type="zip_upload", source_ref=file.filename or "upload.zip"))
    db.commit()
    db.refresh(project)
    return project, n
