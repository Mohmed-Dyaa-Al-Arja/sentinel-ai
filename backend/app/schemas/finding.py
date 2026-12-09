import uuid
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    scan_id: uuid.UUID
    project_id: uuid.UUID
    title: str
    severity: str
    status: str = "open"
    source_tool: str
    category: str
    cwe: str | None
    cve: str | None
    cvss: str | None
    file_path: str | None
    line_start: int | None
    line_end: int | None
    description: str | None
    evidence: str | None
    recommendation: str | None
    references: list | None


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
