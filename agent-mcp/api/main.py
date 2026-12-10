"""Internal Agent API for the backend.
POST /agent/run  multipart {project_id, scan_id, scan_profile, archive, target_url?} -> {run_id}
GET  /agent/runs/{id} -> {status, current_step, selected_tools, tool_executions, findings, decision_log, ...}
Run: uvicorn api.main:app --port 9000
"""
import os
import shutil
import threading
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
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


def _job(run_id: str, body: RunIn, project_path: str):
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
        RUNS[run_id].update(run_agent(project_path, body.scan_id, body.project_id, body.scan_profile,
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
        shutil.rmtree(Path(project_path).parent, ignore_errors=True)


def _stage_archive(archive: UploadFile, run_id: str) -> str:
    """Extract a backend-uploaded source archive into an isolated, validated run directory."""
    root = Path(os.environ.get("AGENT_ALLOWED_ROOT") or "/tmp/sentinel-agent-runs").resolve()
    run_dir = (root / run_id).resolve()
    if root not in run_dir.parents:
        raise HTTPException(400, "Invalid scan staging directory")
    max_files = int(os.environ.get("AGENT_MAX_FILES", "20000"))
    max_bytes = int(os.environ.get("AGENT_MAX_UNZIPPED_MB", "1024")) * 1024 * 1024
    max_archive = int(os.environ.get("AGENT_MAX_ARCHIVE_MB", "1024")) * 1024 * 1024
    archive_path = run_dir / "source.zip"
    source_dir = run_dir / "source"
    run_dir.mkdir(parents=True, exist_ok=False)
    total_archive = 0
    try:
        with archive_path.open("wb") as out:
            while chunk := archive.file.read(1024 * 1024):
                total_archive += len(chunk)
                if total_archive > max_archive:
                    raise HTTPException(413, "Source archive exceeds the agent upload limit")
                out.write(chunk)
        try:
            with zipfile.ZipFile(archive_path) as zf:
                entries = zf.infolist()
                if len(entries) > max_files:
                    raise HTTPException(413, "Source archive contains too many files")
                total_uncompressed = 0
                for info in entries:
                    name = info.filename.replace("\\", "/")
                    rel = PurePosixPath(name)
                    mode = (info.external_attr >> 16) & 0o170000
                    if (not name or rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts)
                            or (rel.parts and ":" in rel.parts[0]) or (mode and mode not in (0o100000, 0o040000))):
                        raise HTTPException(400, "Unsafe path or symlink in source archive")
                    total_uncompressed += info.file_size
                    if total_uncompressed > max_bytes:
                        raise HTTPException(413, "Extracted source exceeds the agent size limit")
                source_dir.mkdir(parents=True, exist_ok=True)
                for info in entries:
                    rel = PurePosixPath(info.filename.replace("\\", "/"))
                    target = (source_dir / Path(*rel.parts)).resolve()
                    if source_dir.resolve() not in target.parents and target != source_dir.resolve():
                        raise HTTPException(400, "Unsafe source archive path")
                    if info.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
        except zipfile.BadZipFile as exc:
            raise HTTPException(400, "Invalid source ZIP archive") from exc
        archive_path.unlink(missing_ok=True)
        return str(source_dir)
    except Exception:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise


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
def start(
    bg: BackgroundTasks,
    project_id: str = Form(...),
    scan_id: str = Form(...),
    scan_profile: str = Form("quick"),
    archive: UploadFile = File(...),
    target_url: str | None = Form(None),
    llm_provider: str | None = Form(None),
    llm_api_key: str | None = Form(None),
    llm_model: str | None = Form(None),
):
    run_id = str(uuid.uuid4())
    project_path = _stage_archive(archive, run_id)
    body = RunIn(project_id=project_id, scan_id=scan_id, project_path=project_path,
                 scan_profile=scan_profile, target_url=target_url, llm_provider=llm_provider,
                 llm_api_key=llm_api_key, llm_model=llm_model)
    RUNS[run_id] = {"run_id": run_id, "scan_id": body.scan_id, "status": "queued", "current_step": "queued",
                    "progress": 0, "selected_tools": [],
                    "findings": [], "tool_executions": [], "decision_log": [], "cancel_requested": False}
    bg.add_task(_job, run_id, body, project_path)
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
