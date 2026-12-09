"""Run Semgrep (CLI) on a project and return unified findings. Never executes project code."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from common import proc
from common.exceptions import ToolError, ToolNotInstalled, ToolTimeout
from common.models import Finding, ScanResult, ToolExecution, now
from common.normalize import normalize_severity

TOOL = "semgrep"
RULES = Path(__file__).with_name("rules.yml")


def _binary() -> str:
    b = shutil.which("semgrep") or str(Path(sys.executable).with_name("semgrep"))
    if not Path(b).exists():
        raise ToolNotInstalled("semgrep is not installed (pip install semgrep)")
    return b


def run(project_path: str, scan_id: str, configs: list[str] | None = None, timeout: int = 180) -> list[Finding]:
    root = Path(project_path).resolve()
    if not root.is_dir():
        raise ToolError("project_path is not a directory")
    # The agent image ships this ruleset. Remote registry configs are deliberately
    # rejected so scans remain reproducible and do not fetch rules at runtime.
    selected_configs = configs if configs is not None else [str(RULES)]
    if not selected_configs:
        raise ToolError("no local Semgrep rules were configured")
    resolved_configs: list[str] = []
    for config in selected_configs:
        config_path = Path(config).resolve()
        if not config_path.is_file():
            raise ToolError(f"Semgrep config is not a local file: {config}")
        resolved_configs.append(str(config_path))

    cmd = [_binary(), "scan", "--json", "--quiet", "--metrics=off", "--disable-version-check", "--timeout", "30"]
    for config_path in resolved_configs:
        cmd += ["--config", config_path]
    cmd.append(str(root))
    try:
        p = proc.run(cmd, timeout=timeout, scan_id=scan_id)
    except subprocess.TimeoutExpired as e:
        raise ToolTimeout(f"semgrep timed out after {timeout}s") from e
    if p.returncode not in (0, 1):
        detail = (p.stderr or p.stdout or "").strip().replace("\n", " ")[:500]
        suffix = f": {detail}" if detail else ""
        raise ToolError(f"semgrep failed with exit code {p.returncode}{suffix}")
    try:
        data = json.loads(p.stdout or "{}")
    except json.JSONDecodeError as e:
        raise ToolError("semgrep returned invalid JSON") from e
    return parse(data, root)


def parse(data: dict, root: Path) -> list[Finding]:
    out = []
    for r in data.get("results", []):
        extra, meta = r.get("extra", {}), r.get("extra", {}).get("metadata", {})
        rule = r.get("check_id", "rule").split(".")[-1]
        cwe = meta.get("cwe")
        cwe = cwe[0] if isinstance(cwe, list) and cwe else cwe
        cwe = str(cwe).split(":")[0] if cwe else None
        try:
            rel = str(Path(r["path"]).resolve().relative_to(root))
        except ValueError:
            rel = r["path"]
        out.append(Finding(
            title=f"{extra.get('message', rule)} [{rule}]", severity=normalize_severity(extra.get("severity")),
            source_tool=TOOL, category="SAST", cwe=cwe, file_path=rel,
            line_start=r["start"]["line"], line_end=r["end"]["line"],
            description=f"Semgrep rule {rule} matched. Pattern match only: review whether it is reachable and exploitable.",
            evidence=_line(root / rel, r["start"]["line"]) if not Path(rel).is_absolute() else "",
            recommendation=meta.get("fix", "Review the flagged code."),
            references=[x for x in ([meta.get("source")] if meta.get("source") else [])]))
    return out


def _line(path: Path, n: int) -> str:
    """Semgrep OSS hides code lines ("requires login"), so read the flagged line ourselves."""
    try:
        return path.read_text(errors="ignore").splitlines()[n - 1].strip()[:300]
    except (OSError, IndexError):
        return ""


def scan(project_path: str, scan_id: str, **kw) -> ScanResult:
    t0 = now()
    res = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    try:
        res.findings = run(project_path, scan_id, **kw)
        count = len(res.findings)
        reason = f"SAST completed; {count} finding(s) detected" if count else "SAST completed; no findings detected by the configured local rules"
        res.tool_executions.append(ToolExecution(TOOL, "success", reason, count, None, t0, now()))
    except ToolError as e:
        res.tool_executions.append(ToolExecution(TOOL, "timeout" if isinstance(e, ToolTimeout) else "failed",
                                                 "SAST rules", 0, str(e), t0, now()))
    return res
