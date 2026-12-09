"""Run Gitleaks and return MASKED secret findings. The raw secret is never stored or printed."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import proc
from common.exceptions import ToolError, ToolNotInstalled, ToolTimeout
from common.masking import mask_secret
from common.models import Finding, ScanResult, ToolExecution, now

TOOL = "gitleaks"


def _binary() -> str:
    for c in (os.environ.get("GITLEAKS_BIN"), shutil.which("gitleaks")):
        if c and Path(c).exists():
            return c
    raise ToolNotInstalled("gitleaks is not installed (see README)")


def run(project_path: str, scan_id: str, timeout: int = 120) -> list[Finding]:
    root = Path(project_path).resolve()
    if not root.is_dir():
        raise ToolError("project_path is not a directory")
    has_git = (root / ".git").exists()
    with tempfile.TemporaryDirectory() as td:
        report = Path(td) / "r.json"
        cmd = [_binary(), "detect", "--source", str(root), "--report-format", "json", "--report-path", str(report),
               "--redact", "--no-banner", "--exit-code", "0"]
        if not has_git:
            cmd.append("--no-git")
        try:
            p = proc.run(cmd, timeout=timeout, scan_id=scan_id)
        except subprocess.TimeoutExpired as e:
            raise ToolTimeout(f"gitleaks timed out after {timeout}s") from e
        if p.returncode != 0:
            raise ToolError("gitleaks failed with exit code %d" % p.returncode)
        data = json.loads(report.read_text() or "[]") if report.exists() else []
    return parse(data, root)


def parse(data: list[dict], root: Path) -> list[Finding]:
    out = []
    for r in data:
        try:
            rel = str(Path(r["File"]).resolve().relative_to(root))
        except (ValueError, KeyError):
            rel = r.get("File")
        secret = r.get("Secret", "")
        out.append(Finding(
            title=f"Potential secret: {r.get('Description', r.get('RuleID', 'secret'))}",
            severity="HIGH", source_tool=TOOL, category="SECRETS", cwe="CWE-798", file_path=rel,
            line_start=r.get("StartLine"), line_end=r.get("EndLine"),
            description=f"Gitleaks rule {r.get('RuleID')} matched. Needs manual confirmation that it is a live credential.",
            evidence=f"secret (masked): {mask_secret(secret)}",
            recommendation="Remove it from the repo and git history, rotate the credential, load it from environment variables.",
            references=["https://cwe.mitre.org/data/definitions/798.html"]))
    return out


def scan(project_path: str, scan_id: str, **kw) -> ScanResult:
    t0 = now()
    res = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    try:
        res.findings = run(project_path, scan_id, **kw)
        count = len(res.findings)
        reason = f"Secret detection completed; {count} potential secret(s) detected" if count else "Secret detection completed; no secrets detected"
        res.tool_executions.append(ToolExecution(TOOL, "success", reason, count, None, t0, now()))
    except ToolError as e:
        res.tool_executions.append(ToolExecution(TOOL, "timeout" if isinstance(e, ToolTimeout) else "failed",
                                                 "Secret detection", 0, str(e), t0, now()))
    return res
