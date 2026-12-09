import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ScanCreate(BaseModel):
    project_id: uuid.UUID
    scan_type: Literal["quick", "full", "code_only"] = "quick"
    source_id: uuid.UUID | None = None


class ToolExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    tool_name: str
    status: str
    reason: str | None
    findings_count: int
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None


class ScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    scan_type: str
    status: str
    current_step: str
    progress: int
    selected_tools: list[str] = []
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    tool_executions: list[ToolExecutionOut] = []
    findings_count: int = 0
    report_id: uuid.UUID | None = None


class ScanStarted(BaseModel):
    scan_id: uuid.UUID
    status: str
