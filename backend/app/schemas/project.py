import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SourceIn(BaseModel):
    source_type: Literal["github", "local_folder", "website", "zip_upload"]
    source_ref: str = Field(max_length=1000)
    branch: str | None = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    source: SourceIn | None = None


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    source_type: str
    source_ref: str
    branch: str | None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    sources: list[SourceOut] = []
    # names only: these files were in the archive and were deliberately not stored
    skipped_secret_files: list[str] | None = None


class UploadOut(BaseModel):
    project_id: uuid.UUID
    files_extracted: int
    skipped_secret_files: list[str] = []
