from mcp_server.tools._common import check_path, to_output
from gitleaks import gitleaks_runner


def scan_secrets(project_path: str, scan_id: str) -> dict:
    """Secret detection with Gitleaks. Values are always masked in the output."""
    return to_output("gitleaks", gitleaks_runner.scan(check_path(project_path), scan_id))
