import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.db import session as dbs
from app.core.crypto import decrypt_secret
from app.models import Finding, Project, Scan, ToolExecution, UserLLMKey
from app.services import agent_client, report_service
from app.services.project_service import project_dir

log = logging.getLogger(__name__)
VALID_SEV = {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}
FINISHED = {"completed", "failed", "cancelled"}


def _safe_reason(e: Exception, limit: int = 180) -> str:
    """Short, secret-free reason for a failed scan (shown in the UI)."""
    if isinstance(e, agent_client.AgentError):
        text = str(e) or "the agent service did not respond"
        kind = "agent error"
    elif isinstance(e, (ConnectionError, TimeoutError)):
        text, kind = str(e) or "connection failed", "connection error"
    else:
        text, kind = str(e) or type(e).__name__, type(e).__name__
    text = " ".join(text.split())[:limit]
    return f"{kind}: {text}" if text else kind


def _now():
    return datetime.now(timezone.utc)


def _persist(db, scan: Scan, findings, executions) -> int:
    """Store findings/executions that are not stored yet. Safe to call repeatedly (partial runs).

    Returns how many findings were added. Nothing is deleted, so a cancelled scan keeps
    every finding that had already landed.
    """
    have = {ext for ext in db.scalars(select(Finding.external_id).where(Finding.scan_id == scan.id))}
    added = 0
    for f in findings or []:
        ext = f.get("id")
        if ext and ext in have:
            continue
        sev = str(f.get("severity", "INFO")).upper()
        db.add(Finding(
            scan_id=scan.id, project_id=scan.project_id, external_id=ext,
            title=str(f.get("title", "Untitled"))[:300], severity=sev if sev in VALID_SEV else "INFO",
            source_tool=str(f.get("source_tool", "unknown"))[:50], category=str(f.get("category", "SAST"))[:20],
            cwe=(f.get("cwe") or None) and str(f["cwe"])[:30], cve=(f.get("cve") or None) and str(f["cve"])[:30],
            cvss=None if f.get("cvss") is None else str(f["cvss"])[:100],
            file_path=f.get("file_path"), line_start=f.get("line_start"), line_end=f.get("line_end"),
            description=f.get("description"), evidence=f.get("evidence"),
            recommendation=f.get("recommendation"), references=f.get("references") or []))
        if ext:
            have.add(ext)
        added += 1

    # Files that exist to hold credentials were dropped at upload, so no scanner ever sees them.
    # Report them as findings anyway: the risk is real and the user must rotate anything live.
    project = db.get(Project, scan.project_id)
    for path in (getattr(project, "skipped_secret_files", None) or []):
        ext = f"upload-guard:{path}"
        if ext in have:
            continue
        db.add(Finding(
            scan_id=scan.id, project_id=scan.project_id, external_id=ext,
            title=f"Secret file not stored: {path.rsplit('/', 1)[-1]}"[:300], severity="HIGH",
            source_tool="upload-guard", category="SECRETS", cwe="CWE-798", file_path=path,
            description="This file was in the uploaded archive and normally holds live credentials. "
                        "Sentinel did not extract or store it, so no value was scanned or shown.",
            evidence=f"{path} was skipped at upload; its contents were discarded on the server.",
            recommendation="Rotate anything real it contained, remove it from the repository and its git "
                           "history, and load secrets from environment variables at deploy time.",
            references=["https://cwe.mitre.org/data/definitions/798.html"]))
        have.add(ext)
        added += 1

    stored = {t.tool_name: t for t in db.scalars(select(ToolExecution).where(ToolExecution.scan_id == scan.id))}
    for t in executions or []:
        name = str(t.get("tool_name", "tool"))[:50]
        status = str(t.get("status") or "success")[:20]
        count = int(t.get("findings_count") or 0)
        err = (t.get("error_message") or None) and str(t["error_message"])[:500]
        row = stored.get(name)
        if row is None:
            row = ToolExecution(scan_id=scan.id, tool_name=name, status=status, reason=t.get("reason"),
                                findings_count=count, error_message=err,
                                started_at=t.get("started_at"), finished_at=t.get("finished_at"))
            db.add(row)
            stored[name] = row
        else:  # a later poll has the final state for this tool
            row.status, row.findings_count, row.error_message = status, count, err
            row.finished_at = t.get("finished_at") or row.finished_at
    db.flush()
    if added:
        db.expire(scan, ["findings"])
    return added


def run_scan_job(scan_id: uuid.UUID) -> None:
    """Background job. queued -> running -> completed | failed | cancelled."""
    db = dbs.SessionLocal()
    try:
        scan = db.get(Scan, scan_id)
        if scan is None:
            return
        if scan.cancel_requested:  # cancelled before the worker picked it up
            scan.status, scan.current_step, scan.completed_at = "cancelled", "cancelled", _now()
            db.commit()
            return
        scan.status, scan.current_step, scan.progress, scan.started_at = "running", "starting", 5, _now()
        db.commit()

        def progress(step: str, pct: int, tools: list[str]):
            scan.current_step, scan.progress = str(step)[:60], pct
            scan.selected_tools = ",".join(tools)[:500]
            db.commit()

        def should_cancel() -> bool:
            db.expire_all()  # the cancel request arrives on another session
            row = db.get(Scan, scan_id)
            return bool(row and row.cancel_requested)

        def on_partial(findings, executions):
            _persist(db, scan, findings, executions)
            db.commit()

        try:
            key_row = db.get(UserLLMKey, scan.project.user_id)
            provider = key_row.provider if key_row else None
            api_key = decrypt_secret(key_row.key_encrypted) if key_row else None
            model = key_row.model if key_row else None
            result = agent_client.run_scan(
                str(scan.id), str(scan.project_id), str(project_dir(scan.project_id) / "source"), scan.scan_type,
                progress, llm_provider=provider, llm_api_key=api_key, llm_model=model,
                should_cancel=should_cancel, on_partial=on_partial)
            if not isinstance(result, dict) or result.get("status") not in {"completed", "cancelled"}:
                raise agent_client.AgentError("Agent returned an invalid terminal scan status")
            _persist(db, scan, result.get("findings"), result.get("tool_executions"))
            cancelled = result["status"] == "cancelled"
            scan.status = "cancelled" if cancelled else "completed"
            scan.current_step = "cancelled" if cancelled else "done"
            if not cancelled:
                scan.progress = 100
            scan.completed_at = _now()
            if cancelled:
                scan.error_message = "Cancelled by the user. Findings found before cancelling were kept."
            db.commit()
            db.refresh(scan)
            if scan.findings and scan.report is None:  # partial report is still useful
                report_service.create_report(db, scan)
                db.commit()
        except Exception as e:
            db.rollback()
            log.warning("scan %s failed: %s: %s", scan_id, type(e).__name__, e)
            scan = db.get(Scan, scan_id)
            scan.status, scan.current_step, scan.completed_at = "failed", "failed", _now()
            reason = _safe_reason(e)
            scan.error_message = (
                f"Scan failed: {reason}. Check that the agent service is running "
                "(docker compose ps) and that the project files are still on disk."
            )
            db.commit()
            # A timeout must not discard the useful work collected before the failure.
            db.refresh(scan)
            if scan.findings and scan.report is None:
                report_service.create_report(db, scan)
                db.commit()
    finally:
        db.close()
