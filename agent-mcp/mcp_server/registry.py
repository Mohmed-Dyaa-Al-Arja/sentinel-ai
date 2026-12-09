"""Single catalogue of the security tools: MCP name -> runner, category and requirement."""
import os

from mcp_server import _st  # noqa: F401
from mcp_server.tools._common import check_path, to_output

from api_testing import api_testing_runner
from codeql import codeql_runner
from database import database_runner
from integration import integration_runner
from quality import quality_runner
from structure import structure_runner
from testing import testing_runner

# name: (runner, display tool name, category, needs source code in a supported language)
RUNNERS = {
    "run_codeql": (codeql_runner, "codeql", "security", True),
    "run_quality": (quality_runner, "code-quality", "quality", True),
    "run_structure": (structure_runner, "project-structure", "structure", False),
    "run_unit_tests": (testing_runner, "unit-testing", "testing", True),
    "run_integration_tests": (integration_runner, "integration-e2e-testing", "integration", True),
    "run_api_tests": (api_testing_runner, "api-testing", "api", True),
    "run_database_tests": (database_runner, "database-testing", "database", False),
}
# These execute the uploaded project's own tests, so any upload could run code inside the agent.
EXECUTES_CODE = {"run_unit_tests", "run_integration_tests", "run_database_tests"}


def code_execution_allowed() -> bool:
    return os.getenv("ALLOW_PROJECT_CODE_EXECUTION", "").lower() == "true"


BASE = {"scan_code": ("semgrep", "security"), "scan_dependencies": ("osv", "security"),
        "scan_secrets": ("gitleaks", "security"), "scan_web_app": ("zap", "web")}
TOOL_NAME = {**{k: v[0] for k, v in BASE.items()}, **{k: v[1] for k, v in RUNNERS.items()}}


def _make(name, runner, label):
    def tool(project_path: str, scan_id: str, project_id: str = "") -> dict:
        if name in EXECUTES_CODE and not code_execution_allowed():
            return {"scan_id": scan_id, "tool": label, "status": "skipped", "findings": [], "error_message": None,
                    "reason": "Disabled: it would execute code from the uploaded project."}
        return to_output(label, runner.scan(check_path(project_path), scan_id))
    tool.__name__ = name
    tool.__doc__ = f"Run the {label} checks on one project."
    return tool


RUNNER_TOOLS = [_make(name, spec[0], spec[1]) for name, spec in RUNNERS.items()]


def list_security_tools() -> list[dict]:
    """List every registered tool with its category."""
    rows = [{"name": k, "tool": v[0], "category": v[1]} for k, v in BASE.items()]
    return rows + [{"name": k, "tool": v[1], "category": v[2]} for k, v in RUNNERS.items()]
