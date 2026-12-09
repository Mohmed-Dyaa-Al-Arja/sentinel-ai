"""Unified team contract: Finding / ToolExecution / ScanResult (matches contracts/finding.schema.json)."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO")
CATEGORIES = ("SAST", "SCA", "SECRETS", "DAST")


def stable_id(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


@dataclass
class Finding:
    title: str
    severity: str
    source_tool: str
    category: str
    id: str = ""
    cwe: str | None = None
    cve: str | None = None
    cvss: str | None = None
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    description: str = ""
    evidence: str = ""
    recommendation: str = ""
    references: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.severity = self.severity.upper() if self.severity.upper() in SEVERITIES else "INFO"
        if self.category not in CATEGORIES:
            raise ValueError(f"bad category {self.category}")
        if not self.id:
            self.id = stable_id(self.source_tool, self.title, self.file_path, self.line_start, self.cve)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ToolExecution:
    tool_name: str
    status: str  # success | findings | failed | skipped | timeout
    reason: str = ""
    findings_count: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScanResult:
    scan_id: str
    project_id: str | None = None
    status: str = "completed"
    findings: list[Finding] = field(default_factory=list)
    tool_executions: list[ToolExecution] = field(default_factory=list)
    selected_tools: list[str] = field(default_factory=list)

    @property
    def summary(self) -> dict:
        s = {k.lower(): 0 for k in SEVERITIES}
        for f in self.findings:
            s[f.severity.lower()] += 1
        return s

    def to_dict(self) -> dict:
        return {"scan_id": self.scan_id, "project_id": self.project_id, "status": self.status,
                "summary": self.summary, "selected_tools": self.selected_tools,
                "tool_executions": [t.to_dict() for t in self.tool_executions],
                "findings": [f.to_dict() for f in self.findings]}


def now():
    return datetime.now(timezone.utc)
