"""Only place that talks to the AI Agent (Person 3). No LangGraph logic here.

Contract (agent-mcp/api/main.py):
  POST {AGENT_URL}/agent/run          multipart {project_id, scan_id, scan_profile, archive} -> {run_id}
  GET  {AGENT_URL}/agent/runs/{id}    -> {status, current_step, selected_tools, tool_executions, findings}

When AGENT_URL is empty a built-in lightweight analyzer is used so the backend
works stand-alone (dev/tests/demo). Its results are labelled source_tool=builtin-*.
"""
import os
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable

import httpx

from app.core.config import get_settings
from app.services import local_analyzer

ProgressCb = Callable[[str, int, list[str]], None]


class AgentError(Exception):
    pass


def _security_tools():
    """Load Person 1's orchestrator (security-tools/) if present; else None (built-in analyzer is used)."""
    import importlib
    import sys
    from pathlib import Path

    s = get_settings()
    d = Path(s.security_tools_dir) if s.security_tools_dir else Path(__file__).resolve().parents[3] / "security-tools"
    if not (d / "orchestrator.py").exists():
        return None
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    try:
        return importlib.import_module("orchestrator")
    except ImportError:
        return None


def _create_source_archive(project_path: str) -> str:
    """Package a project's extracted source for transfer to an independently deployed agent."""
    root = Path(project_path).resolve()
    if not root.is_dir():
        raise AgentError("Project source directory is missing on the backend")
    fd, archive_path = tempfile.mkstemp(prefix="sentinel-source-", suffix=".zip")
    os.close(fd)
    try:
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
            for item in sorted(root.rglob("*")):
                if item.is_symlink() or not item.is_file():
                    continue
                resolved = item.resolve()
                if root not in resolved.parents:
                    continue
                zf.write(item, item.relative_to(root).as_posix())
        return archive_path
    except Exception:
        Path(archive_path).unlink(missing_ok=True)
        raise


def run_scan(scan_id: str, project_id: str, project_path: str, scan_profile: str, progress: ProgressCb,
             llm_provider: str | None = None, llm_api_key: str | None = None, llm_model: str | None = None,
             should_cancel: Callable[[], bool] | None = None,
             on_partial: Callable[[list, list], None] | None = None) -> dict:
    """Run one scan. Returns the agent result; status may be completed, failed or cancelled.

    should_cancel() is polled while waiting: when it turns true the agent run is asked to stop
    and the partial findings collected so far are returned. on_partial(findings, executions) is
    called on every poll so the backend can keep what has already landed.
    """
    s = get_settings()
    if not s.agent_url:
        tools = _security_tools()
        if tools:
            return tools.run_scan(project_path, scan_id, scan_profile, project_id, progress,
                                  should_cancel=should_cancel)
        return local_analyzer.analyze(project_path, scan_profile, progress, should_cancel=should_cancel)
    base = s.agent_url.rstrip("/")
    headers = {"X-Agent-Key": s.agent_api_key} if s.agent_api_key else {}
    deadline = time.monotonic() + s.agent_timeout_seconds
    cancel_sent = False
    last: dict = {}
    archive_path = _create_source_archive(project_path)
    try:
        with httpx.Client(timeout=httpx.Timeout(connect=10, read=120, write=600, pool=10), headers=headers) as c:
            payload = {"project_id": project_id, "scan_id": scan_id, "scan_profile": scan_profile}
            if llm_provider and llm_api_key:  # the user's own key, used for this run only
                payload["llm_provider"] = llm_provider
                payload["llm_api_key"] = llm_api_key
                if llm_model:
                    payload["llm_model"] = llm_model
            with open(archive_path, "rb") as source_archive:
                r = c.post(f"{base}/agent/run", data=payload,
                           files={"archive": ("source.zip", source_archive, "application/zip")})
            r.raise_for_status()
            start_data = r.json()
            run_id = start_data.get("run_id") if isinstance(start_data, dict) else None
            if not isinstance(run_id, str) or not run_id.strip():
                raise AgentError("Agent returned an invalid run identifier")
            while time.monotonic() < deadline:
                d = c.get(f"{base}/agent/runs/{run_id}")
                d.raise_for_status()
                data = d.json()
                if not isinstance(data, dict):
                    raise AgentError("Agent returned an invalid run response")
                status = data.get("status")
                if status not in {"queued", "running", "completed", "cancelled", "failed"}:
                    raise AgentError("Agent returned an unknown run status")
                findings = data.get("findings", [])
                executions = data.get("tool_executions", [])
                selected = data.get("selected_tools", [])
                if not isinstance(findings, list) or not isinstance(executions, list) or not isinstance(selected, list):
                    raise AgentError("Agent returned invalid scan result collections")
                if not all(isinstance(item, dict) for item in executions):
                    raise AgentError("Agent returned an invalid tool execution")
                last = data
                if on_partial:
                    on_partial(findings, executions)
                progress(str(data.get("current_step", "running")), int(data.get("progress", 50)), selected)
                if status in ("completed", "cancelled"):
                    for t in executions:
                        for k in ("started_at", "finished_at"):
                            if isinstance(t.get(k), str):
                                t[k] = datetime.fromisoformat(t[k])
                    return data
                if status == "failed":
                    raise AgentError("Agent reported a failed run")
                if should_cancel and should_cancel() and not cancel_sent:
                    try:
                        c.post(f"{base}/agent/runs/{run_id}/cancel")
                    except httpx.HTTPError:
                        pass  # an agent without cancel support still returns its partial results
                    cancel_sent = True
                    deadline = min(deadline, time.monotonic() + 60)
                time.sleep(2)
    except httpx.HTTPStatusError as e:
        if cancel_sent:
            return _cancelled_result(last)
        detail = " ".join((e.response.text or "").split())[:180]
        raise AgentError(f"Agent rejected scan (HTTP {e.response.status_code}): {detail}") from e
    except (httpx.HTTPError, KeyError, ValueError) as e:
        if cancel_sent:  # the user cancelled: keep what landed instead of reporting a failure
            return _cancelled_result(last)
        raise AgentError("Agent service unavailable or returned an invalid response") from e
    finally:
        Path(archive_path).unlink(missing_ok=True)
    if cancel_sent:
        return _cancelled_result(last)
    raise AgentError("Agent run timed out")


def _cancelled_result(data: dict) -> dict:
    """Build a cancelled result from the last partial agent state (a killed tool reports nothing)."""
    executions = []
    for t in data.get("tool_executions") or []:
        row = dict(t)
        for k in ("started_at", "finished_at"):
            if isinstance(row.get(k), str):
                try:
                    row[k] = datetime.fromisoformat(row[k])
                except ValueError:
                    row[k] = None
        if row.get("status") in ("running", "queued"):
            row["status"] = "skipped"
            row["reason"] = "cancelled by the user"
        executions.append(row)
    return {"status": "cancelled", "findings": data.get("findings") or [], "tool_executions": executions,
            "current_step": "cancelled", "progress": int(data.get("progress") or 50),
            "selected_tools": data.get("selected_tools") or []}
