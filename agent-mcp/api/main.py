"""Internal Agent API for the backend.
POST /agent/run  {project_id, scan_id, project_path, scan_profile, target_url?} -> {run_id}
GET  /agent/runs/{id} -> {status, current_step, selected_tools, tool_executions, findings, decision_log, ...}
Run: uvicorn api.main:app --port 9000
"""
import os
import threading
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from agent import llm
from agent.graph import run_agent

app = FastAPI(title="Sentinel AI Agent", version="0.1.0")
RUNS: dict[str, dict] = {}
_lock = threading.Lock()


class RunIn(BaseModel):
    project_id: str
    scan_id: str
    project_path: str
    scan_profile: str = "quick"
    target_url: str | None = None
    llm_provider: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None


def auth(x_agent_key: str | None = Header(None)):
    key = os.environ.get("AGENT_API_KEY")
    if key and x_agent_key != key:
        raise HTTPException(401, "Invalid agent key")


def _job(run_id: str, body: RunIn):
    def cb(step, pct, tools):
        RUNS[run_id].update(current_step=step, progress=pct, selected_tools=tools)

    def partial(findings, executions):
        # keep what has landed so a cancelled scan still has its findings
        RUNS[run_id].update(findings=findings, tool_executions=executions)

    def should_cancel():
        return bool(RUNS[run_id].get("cancel_requested"))

    llm.set_run_credentials(body.llm_provider, body.llm_api_key, body.llm_model)
    try:
        RUNS[run_id].update(status="running")
        RUNS[run_id].update(run_agent(body.project_path, body.scan_id, body.project_id, body.scan_profile,
                                      body.target_url, cb, should_cancel=should_cancel, partial_cb=partial))
    except Exception as e:  # keep the reason: "failed" alone hides a broken tool from the user
        import logging
        logging.getLogger("agent").exception("run %s failed", run_id)
        RUNS[run_id].update(status="failed", current_step="failed",
                            error_message=f"Agent run failed: {type(e).__name__}: {str(e)[:300]}")
    finally:
        llm.clear_run_credentials()  # the key lives only as long as this run
        try:  # drop the cancel flag so a reused scan id never inherits it
            from common import proc

            proc.clear_cancel(body.scan_id)
        except Exception:
            pass


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/agent/tools", dependencies=[Depends(auth)])
def tools(format: str = "json"):
    """What this container can actually run. A scan that finds nothing must be distinguishable
    from a tool that never ran, so this reports each tool's presence and version."""
    import shutil
    import subprocess

    def version(cmd: list[str]) -> str | None:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            return (p.stdout or p.stderr or "").strip().splitlines()[0][:80] or None
        except Exception:
            return None

    out = []
    semgrep = shutil.which("semgrep")
    out.append({"tool": "semgrep", "required": True, "installed": bool(semgrep), "path": semgrep,
                "version": version([semgrep, "--version"]) if semgrep else None,
                "detail": "static analysis (bundled rules)"})
    gl = os.environ.get("GITLEAKS_BIN") or shutil.which("gitleaks")
    out.append({"tool": "gitleaks", "required": True, "installed": bool(gl and Path(gl).exists()), "path": gl,
                "version": version([gl, "version"]) if gl and Path(gl).exists() else None,
                "detail": "secret detection"})
    reachable = None
    try:
        import httpx
        with httpx.Client(timeout=5) as c:
            reachable = c.get("https://api.osv.dev/v1/vulns/GHSA-XXXX").status_code < 500
    except Exception:
        reachable = False
    out.append({"tool": "osv", "required": True, "installed": True, "path": None, "version": None,
                "detail": "dependency advisories over the OSV.dev API", "network": reachable})
    codeql = shutil.which("codeql")
    out.append({"tool": "codeql", "required": False, "installed": bool(codeql), "path": codeql,
                "version": version([codeql, "version"]) if codeql else None, "detail": "deep SAST (optional)"})
    zap = shutil.which("zap.sh") or shutil.which("zap")
    out.append({"tool": "zap", "required": False, "installed": bool(zap), "path": zap, "version": None,
                "detail": "web app scanner (optional, needs a target URL)"})
    if format == "text":  # plain lines for shell scripts, no JSON parsing needed
        lines = []
        for t in out:
            state = "ok" if t["installed"] else ("missing (optional)" if not t["required"] else "MISSING")
            extra = t.get("version") or ("network unreachable" if t.get("network") is False else t.get("detail") or "")
            lines.append(f"{t['tool']}: {state}{(' · ' + str(extra)) if extra else ''}")
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("\n".join(lines))
    return {"tools": out,
            "ready": all(t["installed"] for t in out if t["required"])}


@app.post("/agent/run", status_code=202, dependencies=[Depends(auth)])
def start(body: RunIn, bg: BackgroundTasks):
    root = os.environ.get("AGENT_ALLOWED_ROOT")
    p = Path(body.project_path).resolve()
    if not p.is_dir() or (root and Path(root).resolve() not in (p, *p.parents)):
        raise HTTPException(400, "project_path is not an allowed directory")
    run_id = str(uuid.uuid4())
    RUNS[run_id] = {"run_id": run_id, "scan_id": body.scan_id, "status": "queued", "current_step": "queued",
                    "progress": 0, "selected_tools": [],
                    "findings": [], "tool_executions": [], "decision_log": [], "cancel_requested": False}
    bg.add_task(_job, run_id, body)
    return {"run_id": run_id}


@app.post("/agent/runs/{run_id}/cancel", dependencies=[Depends(auth)])
def cancel_run(run_id: str):
    """Ask a running agent run to stop. The executor stops between tools and keeps its findings."""
    if run_id not in RUNS:
        raise HTTPException(404, "Run not found")
    RUNS[run_id]["cancel_requested"] = True
    try:  # kill the tool that is running right now, not only the next one
        from common import proc

        proc.request_cancel(RUNS[run_id].get("scan_id") or "")
    except Exception:
        pass
    return {"run_id": run_id, "cancel_requested": True}


@app.get("/agent/runs/{run_id}", dependencies=[Depends(auth)])
def get_run(run_id: str):
    if run_id not in RUNS:
        raise HTTPException(404, "Run not found")
    return RUNS[run_id]
