from mcp_server.tools._common import to_output
from zap import zap_client


def scan_web_app(target_url: str, scan_id: str) -> dict:
    """Passive web scan (OWASP ZAP). Only localhost or explicitly allow-listed targets; otherwise status=skipped."""
    return to_output("zap", zap_client.scan(target_url, scan_id))
