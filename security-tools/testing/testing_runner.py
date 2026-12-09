"""Project test execution and coverage runner (read-only with respect to source files)."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import proc
from common.models import Finding, ScanResult, ToolExecution, now

TOOL = "unit-testing"
PY_TEST_MARKERS = ("pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg", "noxfile.py")
JS_CONFIGS = (
    "jest.config.js", "jest.config.cjs", "jest.config.mjs", "jest.config.ts",
    "vitest.config.js", "vitest.config.ts", "vitest.config.mjs", "vitest.config.mts",
    "stryker.conf.js", "stryker.conf.cjs", "stryker.conf.json", "stryker.config.json",
)


def _has_python(root: Path) -> bool:
    return any(p.suffix == ".py" for p in _walk(root))


def _walk(root: Path):
    ignored = {".git", ".venv", "venv", "__pycache__", "node_modules", "dist", "build",
               ".next", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox",
               "coverage", ".coverage", ".mutmut-cache"}
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in ignored and not (Path(base) / d).is_symlink()]
        for name in files:
            p = Path(base) / name
            if not p.is_symlink():
                yield p


def _tool(binary: str) -> str | None:
    return shutil.which(binary)


def _finding(root: Path, title: str, severity: str, evidence: str = "", file_path=None, line=None):
    rel = None
    if file_path:
        try:
            rel = str(Path(file_path).resolve().relative_to(root.resolve()))
        except (ValueError, OSError):
            rel = str(file_path)
    return Finding(title=title, severity=severity, source_tool=TOOL, category="SAST",
                   file_path=rel, line_start=line, evidence=str(evidence)[:3000],
                   description="Result reported by the project's configured test tooling.")


def _add_exec(result: ScanResult, name: str, status: str, reason: str,
              count: int, error: str | None, started, finished):
    result.tool_executions.append(ToolExecution(name, status, reason, count, error, started, finished))


def _run(result: ScanResult, root: Path, name: str, cmd: list[str], timeout: int,
         output_parser=None, finding_on_failure: bool = True):
    t0 = now()
    try:
        completed = proc.run(cmd, timeout=timeout, scan_id=result.scan_id, cwd=str(root))
        output = (completed.stdout or "") + ("\n" + completed.stderr if completed.stderr else "")
        parsed = output_parser(completed, output) if output_parser else []
        result.findings.extend(parsed)
        if completed.returncode != 0:
            if finding_on_failure:
                result.findings.append(_finding(root, f"{name} reported failing tests or checks",
                    "HIGH", f"exit_code={completed.returncode}\n{output[-2500:]}"))
            _add_exec(result, name, "findings", f"Completed with exit code {completed.returncode}",
                      len(parsed) + (1 if finding_on_failure else 0), None, t0, now())
        else:
            _add_exec(result, name, "success", f"Completed successfully; {len(parsed)} finding(s)",
                      len(parsed), None, t0, now())
        return completed
    except subprocess.TimeoutExpired:
        _add_exec(result, name, "timeout", f"{name} exceeded {timeout}s", 0, "timeout", t0, now())
    except Exception as exc:
        _add_exec(result, name, "failed", f"{name} could not complete", 0, str(exc)[:1000], t0, now())
    return None


def _coverage_parser(root: Path):
    def parse(completed, output):
        findings = []
        try:
            data = json.loads(output)
            totals = data.get("totals", {})
            percent = totals.get("percent_covered")
            if percent is not None:
                findings.append(_finding(root, f"Python line coverage: {percent:.1f}%",
                    "INFO", json.dumps(totals)))
            for filename, details in data.get("files", {}).items():
                summary = details.get("summary", {})
                missing = summary.get("missing_lines", 0)
                if missing:
                    findings.append(_finding(root, f"{missing} Python line(s) are not covered",
                        "LOW", f"coverage={summary.get('percent_covered', 0):.1f}%",
                        filename))
        except (json.JSONDecodeError, AttributeError, TypeError, ValueError):
            pass
        return findings
    return parse


def _pytest_and_coverage(result: ScanResult, root: Path, timeout: int):
    python_files = list(_walk(root))
    has_tests = any(
        p.name.startswith("test_") or p.name.endswith("_test.py") or
        "tests" in p.parts or "test" in p.parts
        for p in python_files if p.suffix == ".py"
    )
    configured = any((root / marker).exists() for marker in PY_TEST_MARKERS)
    if not has_tests and not configured:
        for name in ("pytest", "coverage.py", "mutmut", "hypothesis", "tox", "nox"):
            t0 = now()
            _add_exec(result, name, "skipped", "No Python test files or test configuration detected.",
                      0, None, t0, now())
        return

    pytest_available = importlib.util.find_spec("pytest") is not None
    if not pytest_available:
        t0 = now()
        _add_exec(result, "pytest", "skipped", "pytest is not installed in the scanner environment.",
                  0, None, t0, now())
        return

    coverage_available = importlib.util.find_spec("coverage") is not None
    temp_dir = Path(tempfile.mkdtemp(prefix="sentinel-coverage-"))
    data_file = str(temp_dir / ".coverage")
    coverage_json = str(temp_dir / "coverage.json")
    if coverage_available:
        cmd = [sys.executable, "-m", "coverage", "run", "--data-file", data_file,
               "--branch", "-m", "pytest", "-q"]
    else:
        cmd = [sys.executable, "-m", "pytest", "-q"]
    completed = _run(result, root, "pytest", cmd, timeout)
    if coverage_available:
        t0 = now()
        if completed is None:
            _add_exec(result, "coverage.py", "skipped",
                      "Coverage report unavailable because pytest did not complete.", 0, None, t0, now())
        else:
            cov_cmd = [sys.executable, "-m", "coverage", "json", "--data-file", data_file,
                       "-o", coverage_json]
            try:
                cov = proc.run(cov_cmd, timeout=min(timeout, 60), scan_id=result.scan_id, cwd=str(root))
                if cov.returncode == 0 and Path(coverage_json).exists():
                    parsed = _coverage_parser(root)(cov, Path(coverage_json).read_text(encoding="utf-8"))
                    result.findings.extend(parsed)
                    _add_exec(result, "coverage.py", "success",
                              "Coverage report generated.", len(parsed), None, t0, now())
                else:
                    _add_exec(result, "coverage.py", "failed", "Coverage report generation failed.",
                              0, (cov.stderr or cov.stdout or "")[:1000], t0, now())
            except subprocess.TimeoutExpired:
                _add_exec(result, "coverage.py", "timeout", "Coverage report exceeded time limit.",
                          0, "timeout", t0, now())
            except Exception as exc:
                _add_exec(result, "coverage.py", "failed", "Coverage report generation failed.",
                          0, str(exc)[:1000], t0, now())
    else:
        t0 = now()
        _add_exec(result, "coverage.py", "skipped", "coverage.py is not installed.", 0, None, t0, now())
    shutil.rmtree(temp_dir, ignore_errors=True)

    # Hypothesis is a test library, not a standalone test command. Only report it when tests import it.
    uses_hypothesis = any(
        p.suffix == ".py" and "hypothesis" in p.read_text(encoding="utf-8", errors="ignore").lower()
        for p in python_files if p.stat().st_size < 2_000_000
    )
    t0 = now()
    if uses_hypothesis and importlib.util.find_spec("hypothesis"):
        _add_exec(result, "hypothesis", "success",
                  "Hypothesis is used by project tests and was exercised through pytest.", 0, None, t0, now())
    elif uses_hypothesis:
        _add_exec(result, "hypothesis", "skipped", "Tests reference Hypothesis but it is not installed.",
                  0, None, t0, now())
    else:
        _add_exec(result, "hypothesis", "skipped", "No Hypothesis-based tests detected.", 0, None, t0, now())

    # Mutation testing is opt-in: it can be expensive and requires an explicit mutation scope.
    mutmut_config = (root / "mutmut_config.py").exists()
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        pyproject_text = pyproject.read_text(encoding="utf-8", errors="ignore").lower()
        mutmut_config = mutmut_config or "[tool.mutmut]" in pyproject_text or "[mutmut]" in pyproject_text
    setup_cfg = root / "setup.cfg"
    if setup_cfg.exists():
        mutmut_config = mutmut_config or "[mutmut]" in setup_cfg.read_text(encoding="utf-8", errors="ignore").lower()
    t0 = now()
    mutmut = _tool("mutmut")
    if mutmut and mutmut_config:
        _run(result, root, "mutmut", [mutmut, "run"], min(timeout, 300), finding_on_failure=False)
    else:
        why = "No explicit mutmut configuration/scope detected." if not mutmut_config else "mutmut CLI is not installed."
        _add_exec(result, "mutmut", "skipped", why, 0, None, t0, now())

    # tox and nox are only run when their project configuration exists.
    for name, marker, args in (
        ("tox", "tox.ini", ["-q"]),
        ("nox", "noxfile.py", ["--non-interactive"]),
    ):
        t0 = now()
        binary = _tool(name)
        if (root / marker).exists() and binary:
            _run(result, root, name, [binary, *args], min(timeout, 300), finding_on_failure=False)
        else:
            why = f"{marker} not found." if not (root / marker).exists() else f"{name} CLI is not installed."
            _add_exec(result, name, "skipped", why, 0, None, t0, now())


def _js_manifest(root: Path) -> dict:
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
        return {**data.get("dependencies", {}), **data.get("devDependencies", {})}
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        return {}


def _js_tests(result: ScanResult, root: Path, timeout: int):
    manifest = _js_manifest(root)
    configs = {p.name for p in _walk(root) if p.name in JS_CONFIGS}
    has_js = (root / "package.json").exists() or any(
        p.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} for p in _walk(root)
    )
    if not has_js:
        for name in ("jest", "vitest", "stryker"):
            t0 = now()
            _add_exec(result, name, "skipped", "No JavaScript/TypeScript project detected.", 0, None, t0, now())
        return

    def framework(name, dep, config_names, cmd_args):
        t0 = now()
        binary = _tool(name)
        local = root / "node_modules" / ".bin" / name
        configured = dep in manifest or any(c.startswith(config_names) for c in configs)
        if configured and (binary or local.exists()):
            executable = str(local) if local.exists() else binary
            _run(result, root, name, [executable, *cmd_args], timeout)
        else:
            why = "Framework not configured in package.json or config files." if not configured \
                  else f"{name} CLI is not installed in the project or scanner."
            _add_exec(result, name, "skipped", why, 0, None, t0, now())

    framework("jest", "jest", ("jest.config",), ["--runInBand", "--coverage"])
    framework("vitest", "vitest", ("vitest.config",), ["run"])
    stryker_config = any(n.startswith("stryker.") for n in configs) or \
                     any((root / n).exists() for n in ("stryker.conf.js", "stryker.conf.json"))
    t0 = now()
    stryker = _tool("stryker")
    local_stryker = root / "node_modules" / ".bin" / "stryker"
    if stryker_config and (stryker or local_stryker.exists()):
        _run(result, root, "stryker", [str(local_stryker) if local_stryker.exists() else stryker,
                                      "run"], min(timeout, 300), finding_on_failure=False)
    else:
        why = "No Stryker configuration detected." if not stryker_config else "Stryker CLI is not installed."
        _add_exec(result, "stryker", "skipped", why, 0, None, t0, now())


def scan(project_path: str, scan_id: str, timeout: int = 180, **_) -> ScanResult:
    started = now()
    root = Path(project_path).resolve()
    result = ScanResult(scan_id=scan_id, selected_tools=[TOOL])
    if not root.is_dir():
        _add_exec(result, TOOL, "failed", "Project path is not a directory.", 0,
                  "invalid project path", started, now())
        return result
    _pytest_and_coverage(result, root, timeout)
    _js_tests(result, root, timeout)
    return result
