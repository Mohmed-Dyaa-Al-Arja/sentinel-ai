"""Single entry point for Person 3 (MCP) and the backend.

    from orchestrator import run_scan
    result = run_scan(project_path, scan_id, profile="quick"|"full"|"code_only", progress=cb)

Returns the backend-compatible dict: {status, selected_tools, tool_executions, findings, summary}.
One tool failing never fails the scan.
"""
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

from codeql import codeql_runner  # noqa: E402
from common.proc import ScanCancelled, register, unregister
from common.models import ScanResult, ToolExecution  # noqa: E402
from common.normalize import dedupe  # noqa: E402
from gitleaks import gitleaks_runner  # noqa: E402
from nvd import nvd_client  # noqa: E402
from osv import osv_client  # noqa: E402
from semgrep import semgrep_runner  # noqa: E402
from quality import quality_runner  # noqa: E402
from structure import structure_runner  # noqa: E402
from testing import testing_runner  # noqa: E402
from integration import integration_runner  # noqa: E402
from api_testing import api_testing_runner  # noqa: E402
from database import database_runner  # noqa: E402

PROFILES = {
    "quick": [semgrep_runner, osv_client, gitleaks_runner],   # MVP tools
    "full": [semgrep_runner, osv_client, gitleaks_runner, codeql_runner, quality_runner, structure_runner, testing_runner, integration_runner, api_testing_runner, database_runner],
    "quality": [quality_runner],
    "structure": [structure_runner],
    "testing": [testing_runner],
    "integration": [integration_runner],
    "e2e": [integration_runner],
    "api": [api_testing_runner],
    "api_testing": [api_testing_runner],
    "database": [database_runner],
    "db": [database_runner],
    "database_testing": [database_runner],
    "code_only": [semgrep_runner, gitleaks_runner],
}


def run_scan(project_path: str, scan_id: str, profile: str = "quick", project_id: str | None = None,
             progress: Callable[[str, int, list[str]], None] | None = None, enrich_nvd: bool = True,
             should_cancel: Callable[[], bool] | None = None) -> dict:
    """Run the profile. should_cancel() is checked before each tool: a cancelled run stops there,
    reports the remaining tools as skipped, and keeps everything found so far."""
    mods = PROFILES.get(profile, PROFILES["quick"])
    names = [m.TOOL for m in mods]
    total = ScanResult(scan_id=scan_id, project_id=project_id, selected_tools=names)
    cancelled = False
    register(scan_id, should_cancel)  # lets a running tool be killed the moment the user cancels
    try:
        for i, m in enumerate(mods):
            if should_cancel and should_cancel():
                cancelled = True
                total.tool_executions += [ToolExecution(t.TOOL, "skipped", "cancelled by the user", 0, None, None, None)
                                          for t in mods[i:]]
                break
            if progress:
                progress(f"running {m.TOOL}", 10 + int(80 * i / len(mods)), names)
            try:
                r = m.scan(project_path, scan_id)
            except ScanCancelled:
                cancelled = True
                total.tool_executions += [ToolExecution(t.TOOL, "skipped", "cancelled by the user", 0, None, None, None)
                                          for t in mods[i:]]
                break
            total.findings += r.findings
            total.tool_executions += r.tool_executions
    finally:
        unregister(scan_id)
    total.findings = dedupe(total.findings)
    if enrich_nvd:
        nvd_client.enrich(total.findings)
    d = total.to_dict()
    if cancelled:
        d["status"] = "cancelled"
    return d
