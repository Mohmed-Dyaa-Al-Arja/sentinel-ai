"""Input/output schemas of the MCP tools (also used by the agent executor)."""
from pydantic import BaseModel, Field


class ScanInput(BaseModel):
    project_path: str = Field(description="Absolute path of the project working copy")
    scan_id: str = Field(description="Scan UUID")


class WebScanInput(BaseModel):
    target_url: str = Field(description="http(s) URL. Only localhost or ZAP_ALLOWED_TARGETS are allowed")
    scan_id: str


class ToolOutput(BaseModel):
    scan_id: str
    tool: str
    status: str  # success | failed | skipped | timeout
    reason: str = ""
    error_message: str | None = None
    findings: list[dict] = []
