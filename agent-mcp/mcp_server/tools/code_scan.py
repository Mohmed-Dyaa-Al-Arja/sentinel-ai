from mcp_server.tools._common import check_path, to_output
from semgrep import semgrep_runner


def scan_code(project_path: str, scan_id: str) -> dict:
    """Static analysis (SAST) with Semgrep. Does not execute project code."""
    return to_output("semgrep", semgrep_runner.scan(check_path(project_path), scan_id))
