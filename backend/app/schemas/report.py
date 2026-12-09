import uuid
from datetime import datetime

from pydantic import BaseModel


class ReportOut(BaseModel):
    id: uuid.UUID
    scan_id: uuid.UUID
    project_id: uuid.UUID
    generated_at: datetime
    executive_summary: str
    summary: dict
    tool_coverage: dict
    findings: list[dict]
    tool_executions: list[dict]
    limitations: str
