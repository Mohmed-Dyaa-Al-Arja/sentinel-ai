"""Tenant-scoped retrieval over uploaded project source and scan findings.

This first-party retriever deliberately uses bounded lexical relevance (no external embedding
service or shared vector index), so project context remains local and is filtered by user_id
before any text is read.
"""
from __future__ import annotations

import re
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Finding, Project, Scan

TEXT_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".cs", ".php",
                 ".rb", ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".toml", ".md",
                 ".txt", ".sql", ".sh", ".dockerfile"}
SKIP_PARTS = {".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv"}
TOKEN_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}|[\u0600-\u06ff]{3,}")


def _tokens(value: str) -> set[str]:
    return {x.lower() for x in TOKEN_RE.findall(value or "")}


def retrieve_user_context(db: Session, user_id, query: str, limit: int = 10, project_id=None) -> str:
    stmt = select(Project).where(Project.user_id == user_id)
    if project_id is not None:
        stmt = stmt.where(Project.id == project_id)
    projects = db.scalars(stmt).all()
    if not projects:
        return "No projects are available in this user's workspace."
    project_ids = [p.id for p in projects]
    candidates: list[tuple[int, str]] = []
    qtokens = _tokens(query)
    for project in projects:
        candidates.append((sum(1 for t in qtokens if t in _tokens(project.name + " " + (project.description or ""))),
                           f"PROJECT {project.name}: {project.description or 'No description'}"))
        source = Path(get_settings().storage_dir).resolve() / "projects" / str(project.id) / "source"
        if source.is_dir():
            seen = 0
            for path in source.rglob("*"):
                if seen >= 300 or not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                    continue
                if any(part in SKIP_PARTS or part.startswith(".") for part in path.relative_to(source).parts):
                    continue
                try:
                    if path.stat().st_size > 160_000:
                        continue
                    content = path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                seen += 1
                # Score small chunks independently; never send an entire repository.
                lines = content.splitlines()
                for start in range(0, min(len(lines), 2000), 35):
                    chunk = "\n".join(lines[start:start + 35]).strip()
                    if not chunk:
                        continue
                    score = len(qtokens & _tokens(chunk))
                    if score:
                        candidates.append((score, f"PROJECT FILE {path.relative_to(source)} (lines {start+1}-{min(start+35,len(lines))}):\n{chunk[:2400]}"))
    findings_stmt = (
        select(Finding).join(Scan, Finding.scan_id == Scan.id)
        .join(Project, Scan.project_id == Project.id)
        .where(Project.user_id == user_id, Finding.project_id == Scan.project_id)
    )
    if project_id is not None:
        findings_stmt = findings_stmt.where(Scan.project_id == project_id)
    findings = db.scalars(findings_stmt.order_by(Finding.id.desc()).limit(250)).all()
    for finding in findings:
        text = " ".join(str(x or "") for x in (finding.title, finding.description, finding.evidence,
                                                finding.recommendation, finding.file_path, finding.source_tool))
        score = len(qtokens & _tokens(text))
        if score:
            candidates.append((score + 2, f"SCAN FINDING [{finding.severity}] {finding.title}; "
                              f"tool={finding.source_tool}; file={finding.file_path}; "
                              f"evidence={finding.evidence}; recommendation={finding.recommendation}"))
    selected = [item for score, item in sorted(candidates, key=lambda x: x[0], reverse=True) if score > 0][:limit]
    if not selected:
        # A small inventory is useful when the user's question is broad.
        selected = [f"PROJECT {p.name}: {p.description or 'No description'}" for p in projects[:8]]
    return "\n\n".join(selected)[:18000]
