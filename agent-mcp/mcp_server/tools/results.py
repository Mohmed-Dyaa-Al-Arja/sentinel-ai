from mcp_server.tools._common import stored
from nvd import nvd_client


def get_scan_results(scan_id: str) -> dict:
    """All tool outputs stored for a scan_id in this server process."""
    return {"scan_id": scan_id, "tools": stored(scan_id)}


def lookup_cve(cve_id: str) -> dict:
    """NVD details (description, CVSS score, references) for a CVE id, or {} if unavailable."""
    return nvd_client.lookup_cve(cve_id) or {}
