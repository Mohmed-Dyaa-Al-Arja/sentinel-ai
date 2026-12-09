"""Configured integration, E2E, contract and service-backed test runner.

The runner is read-only with respect to project source. It only executes explicitly
configured project test commands and locally installed test CLIs. Libraries such as
Supertest, Pact and Testcontainers are exercised by the project's test suite; they are
not incorrectly treated as standalone executables.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from common import proc
from common.models import Finding, ScanResult, ToolExecution, now

TOOL = "integration-e2e-testing"
IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build",
           ".next", ".pytest_cache", ".tox", ".nox", "coverage", ".coverage"}
PLAYWRIGHT_CONFIGS = ("playwright.config.ts", "playwright.config.js", "playwright.config.mjs",
                      "playwright.config.cjs")
CYPRESS_CONFIGS = ("cypress.config.ts", "cypress.config.js", "cypress.config.mjs", "cypress.config.cjs")
PY_CONFIGS = ("pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")


def _walk(root: Path):
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in IGNORED and not (Path(base) / d).is_symlink()]
        for name in files:
            p = Path(base) / name
            if not p.is_symlink():
                yield p


def _manifest(root: Path) -> dict:
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
        return {**data.get("dependencies", {}), **data.get("devDependencies", {})}, data.get("scripts", {})
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        return {}, {}


def _execution(result: ScanResult, name: str, status: str, reason: str, count: int = 0,
               error: str | None = None, started=None):
    result.tool_executions.append(ToolExecution(name, status, reason, count, error,
                                                started or now(), now()))


def _finding(root: Path, name: str, output: str, severity: str = "HIGH") -> Finding:
    return Finding(title=f"{name} reported failing integration tests", severity=severity,
                   source_tool=TOOL, category="SAST",
                   description="A configured integration, E2E, or contract test command failed.",
                   evidence=output[-3000:])


def _run(result: ScanResult, root: Path, name: str, cmd: list[str], timeout: int):
    started = now()
    try:
        completed = proc.run(cmd, timeout=timeout, scan_id=result.scan_id, cwd=str(root))
        output = (completed.stdout or "") + ("\n" + completed.stderr if completed.stderr else "")
        if completed.returncode:
            result.findings.append(_finding(root, name, f"exit_code={completed.returncode}\n{output}"))
            _execution(result, name, "findings", f"Command exited with code {completed.returncode}.",
                       1, None, started)
        else:
            _execution(result, name, "success", "Configured test command completed successfully.",
                       0, None, started)
        return completed
    except subprocess.TimeoutExpired:
        _execution(result, name, "timeout", f"Command exceeded {timeout}s.", 0, "timeout", started)
    except Exception as exc:
        _execution(result, name, "failed", "Configured test command could not run.",
                   0, str(exc)[:1000], started)
    return None


def _local_bin(root: Path, name: str) -> str | None:
    candidates = [root / "node_modules" / ".bin" / name,
                  root / "node_modules" / ".bin" / f"{name}.cmd"]
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return str(candidate)
    return shutil.which(name)


def _has_py_integration(root: Path) -> bool:
    for p in _walk(root):
        if p.suffix != ".py" or p.stat().st_size > 1_000_000:
            continue
        content = p.read_text(encoding="utf-8", errors="ignore").lower()
        if any(token in content for token in ("testcontainers", "pact", "httpx", "requests")) and \
                ("test" in p.parts or p.name.startswith("test_") or p.name.endswith("_test.py")):
            return True
    return False


def scan(project_path: str, scan_id: str, timeout: int = 300, **_) -> ScanResult:
    root = Path(project_path).resolve()
    result = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    if not root.is_dir():
        _execution(result, TOOL, "failed", "Project path is not a directory.", error="invalid project path")
        return result

    manifest, scripts = _manifest(root)
    files = list(_walk(root))
    names = {p.name for p in files}
    is_js = (root / "package.json").exists() or bool(manifest) or any(p.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} for p in files)
    is_py = any(p.suffix == ".py" for p in files)
    if not is_js and not is_py:
        for name in ("playwright", "cypress", "supertest", "pact", "testcontainers"):
            _execution(result, name, "skipped", "No supported application/test project detected.")
        return result

    # Playwright and Cypress are executable test runners; only invoke project-local CLIs.
    for name, deps, configs, args in (
        ("playwright", {"playwright", "@playwright/test"}, PLAYWRIGHT_CONFIGS, ["test"]),
        ("cypress", {"cypress"}, CYPRESS_CONFIGS, ["run"]),
    ):
        started = now()
        configured = bool(deps.intersection(manifest)) or any(c in names for c in configs)
        binary = _local_bin(root, name)
        if configured and binary:
            _run(result, root, name, [binary, *args], min(timeout, 600))
        elif configured:
            _execution(result, name, "skipped", f"{name} is declared/configured but its local CLI is not installed.", started=started)
        else:
            _execution(result, name, "skipped", f"No {name} dependency or config detected.", started=started)

    # Integration suite script is explicit to avoid accidentally running a generic unit suite twice.
    integration_script = next((key for key in ("test:integration", "test:integ", "integration") if key in scripts), None)
    e2e_script = next((key for key in ("test:e2e", "e2e") if key in scripts), None)
    contract_script = next((key for key in ("test:contract", "test:pact", "contract") if key in scripts), None)
    npm = shutil.which("npm") if is_js else None

    for name, script in (("integration-suite", integration_script), ("e2e-suite", e2e_script),
                         ("contract-suite", contract_script)):
        started = now()
        if script and npm:
            _run(result, root, name, [npm, "run", script], timeout)
        elif script:
            _execution(result, name, "skipped", "npm is not installed in the scanner environment.", started=started)
        else:
            _execution(result, name, "skipped", "No explicit project script configured; generic test scripts are not run automatically.", started=started)

    # Supertest, Pact and Testcontainers are libraries, not standalone CLIs. Attribute
    # their execution only when the corresponding project integration/contract suite ran.
    suite_ran = any(x.tool_name == "integration-suite" and x.status in {"success", "findings", "timeout"}
                    for x in result.tool_executions)
    contract_ran = any(x.tool_name == "contract-suite" and x.status in {"success", "findings", "timeout"}
                       for x in result.tool_executions)
    py_test_files = [p for p in files if p.suffix == ".py" and
                     (p.name.startswith("test_") or p.name.endswith("_test.py") or "tests" in p.parts)]
    py_integration = _has_py_integration(root)
    pytest_configured = any(c in names for c in PY_CONFIGS) or bool(py_test_files)
    pytest = shutil.which("pytest")
    if is_py and pytest_configured and pytest and py_integration:
        _run(result, root, "python-integration-suite", [pytest, "-q", "-m", "integration"], timeout)
        suite_ran = True
    elif is_py and py_integration:
        _execution(result, "python-integration-suite", "skipped", "Integration libraries detected, but pytest is unavailable or no test configuration exists.")

    for name, dependency, ran in (("supertest", "supertest", suite_ran),
                                  ("pact", "@pact-foundation/pact", contract_ran),
                                  ("testcontainers", "testcontainers", suite_ran)):
        started = now()
        python_dep = name == "testcontainers" and py_integration
        if dependency in manifest or python_dep or (name == "pact" and "pact-python" in manifest):
            if ran:
                _execution(result, name, "success", "Dependency detected and exercised by the configured project test suite.", started=started)
            else:
                _execution(result, name, "skipped", "Library detected; configure test:integration or test:contract to execute its tests.", started=started)
        else:
            _execution(result, name, "skipped", "Library not detected in project dependencies or test sources.", started=started)

    return result
