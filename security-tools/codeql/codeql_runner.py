"""CodeQL (phase 2). Two modes:
1) Local CLI: needs the `codeql` binary + query packs. Supported languages: python, javascript-typescript, java-kotlin, go, csharp, cpp, ruby.
2) GitHub Code Scanning API: fetch alerts of a repo that has code scanning enabled (needs a token with security_events read, env GITHUB_TOKEN).
If neither is available the tool is reported as `skipped` with the reason (never a fake result).
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from common.exceptions import ToolError, ToolNotInstalled
from common.models import Finding, ScanResult, ToolExecution, now
from common.normalize import normalize_severity

TOOL = "codeql"
LANGS = {".py": "python", ".js": "javascript-typescript", ".ts": "javascript-typescript", ".java": "java-kotlin", ".go": "go"}


# Stable tie-break order: prefer Python, then JavaScript/TypeScript,
# Java/Kotlin, and Go when the project has equal source-file counts.
LANGUAGE_PRIORITY = ("python", "javascript-typescript", "java-kotlin", "go")


def detect_language(root: Path) -> str | None:
    counts: dict[str, int] = {}
    for p in root.rglob("*"):
        if p.suffix in LANGS and "node_modules" not in p.parts:
            language = LANGS[p.suffix]
            counts[language] = counts.get(language, 0) + 1
    if not counts:
        return None
    priority = {language: index for index, language in enumerate(LANGUAGE_PRIORITY)}
    return max(counts, key=lambda language: (counts[language], -priority.get(language, len(priority))))


def run_cli(project_path: str, timeout: int = 900) -> list[Finding]:
    cq = shutil.which("codeql")
    if not cq:
        raise ToolNotInstalled("codeql CLI not installed")
    root = Path(project_path).resolve()
    lang = detect_language(root)
    if not lang:
        raise ToolError("no CodeQL-supported language detected")
    with tempfile.TemporaryDirectory() as td:
        db, sarif = Path(td) / "db", Path(td) / "out.sarif"
        try:
            subprocess.run([cq, "database", "create", str(db), f"--language={lang}", f"--source-root={root}",
                            "--build-mode=none"], check=True, capture_output=True, timeout=timeout)
            subprocess.run([cq, "database", "analyze", str(db), "--format=sarifv2.1.0", f"--output={sarif}"],
                           check=True, capture_output=True, timeout=timeout)
        except (subprocess.SubprocessError, OSError) as e:
            raise ToolError("codeql run failed") from e
        return parse_sarif(json.loads(sarif.read_text()))


def parse_sarif(sarif: dict) -> list[Finding]:
    out = []
    for run in sarif.get("runs", []):
        for r in run.get("results", []):
            loc = (r.get("locations") or [{}])[0].get("physicalLocation", {})
            out.append(Finding(
                title=r.get("message", {}).get("text", r.get("ruleId", "CodeQL result"))[:200],
                severity=normalize_severity(r.get("level"), "MEDIUM"), source_tool=TOOL, category="SAST",
                file_path=loc.get("artifactLocation", {}).get("uri"), line_start=loc.get("region", {}).get("startLine"),
                description=f"CodeQL rule {r.get('ruleId')}", recommendation="See the CodeQL rule documentation."))
    return out


def fetch_github_alerts(owner: str, repo: str, token: str | None = None) -> list[Finding]:
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise ToolNotInstalled("no GITHUB_TOKEN for the Code Scanning API")
    try:
        r = httpx.get(f"https://api.github.com/repos/{owner}/{repo}/code-scanning/alerts",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                      params={"state": "open", "per_page": 100}, timeout=30)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise ToolError("GitHub Code Scanning API error") from e
    out = []
    for a in r.json():
        rule, loc = a.get("rule", {}), a.get("most_recent_instance", {}).get("location", {})
        out.append(Finding(title=rule.get("description", "Code scanning alert"),
                           severity=normalize_severity(rule.get("security_severity_level") or rule.get("severity"), "MEDIUM"),
                           source_tool=TOOL, category="SAST", file_path=loc.get("path"), line_start=loc.get("start_line"),
                           description=rule.get("name", ""), references=[a.get("html_url", "")]))
    return out


def scan(project_path: str, scan_id: str, **kw) -> ScanResult:
    t0 = now()
    res = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    try:
        res.findings = run_cli(project_path, **kw)
        count = len(res.findings)
        reason = f"CodeQL completed; {count} finding(s) detected" if count else "CodeQL completed; no findings detected"
        res.tool_executions.append(ToolExecution(TOOL, "success", reason, count, None, t0, now()))
    except ToolNotInstalled as e:
        res.tool_executions.append(ToolExecution(TOOL, "skipped", "Phase 2, optional", 0, str(e), t0, now()))
    except ToolError as e:
        res.tool_executions.append(ToolExecution(TOOL, "failed", "CodeQL CLI", 0, str(e), t0, now()))
    return res
