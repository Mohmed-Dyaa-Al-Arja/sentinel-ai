from mcp_server.tools._common import check_path, to_output
from osv import osv_client


def scan_dependencies(project_path: str, scan_id: str) -> dict:
    """Dependency vulnerability check (SCA) against OSV.dev for requirements.txt / package-lock.json."""
    return to_output("osv", osv_client.scan(check_path(project_path), scan_id))
