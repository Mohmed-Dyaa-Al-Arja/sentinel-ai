"""MCP server exposing the security tools. Run standalone:  python -m mcp_server.server   (stdio)
Inspect:  npx @modelcontextprotocol/inspector python -m mcp_server.server
"""
from fastmcp import FastMCP

from mcp_server.registry import RUNNER_TOOLS, list_security_tools
from mcp_server.tools.code_scan import scan_code
from mcp_server.tools.dependency_scan import scan_dependencies
from mcp_server.tools.results import get_scan_results, lookup_cve
from mcp_server.tools.secrets_scan import scan_secrets
from mcp_server.tools.web_scan import scan_web_app

mcp = FastMCP("sentinel-security-tools")


def _cancel_safe(fn):
    """A tool killed by a cancel request reports itself as skipped, so the run ends as cancelled."""
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as e:  # matched by name: security-tools is imported lazily, after sys.path setup
            if type(e).__name__ == "ScanCancelled":
                return {"status": "skipped", "error_message": "cancelled by the user", "findings": [],
                        "tool_executions": []}
            raise
    return wrapper


for fn in (scan_code, scan_dependencies, scan_secrets, scan_web_app, get_scan_results, lookup_cve,
           list_security_tools, *RUNNER_TOOLS):
    mcp.tool()(_cancel_safe(fn))

if __name__ == "__main__":
    mcp.run()
