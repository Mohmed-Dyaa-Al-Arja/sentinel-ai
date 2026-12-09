from pathlib import Path
from types import SimpleNamespace

from testing import testing_runner as tr


def test_invalid_project_path_is_failed(tmp_path):
    result = tr.scan(str(tmp_path / "missing"), "scan")
    assert result.tool_executions[0].status == "failed"


def test_python_project_runs_pytest_and_coverage_when_available(tmp_path, monkeypatch):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_demo.py").write_text("def test_ok():\n    assert 2 + 2 == 4\n")
    calls = []
    def fake_run(cmd, timeout, scan_id=None, cwd=None):
        calls.append((cmd, cwd))
        if "coverage" in cmd and "json" in cmd:
            out = Path(cmd[cmd.index("-o") + 1])
            out.write_text('{"totals":{"percent_covered":75.0},"files":{}}')
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout="1 passed", stderr="")
    monkeypatch.setattr(tr.proc, "run", fake_run)
    monkeypatch.setattr(tr.importlib.util, "find_spec", lambda name: object() if name in {"pytest", "coverage"} else None)
    monkeypatch.setattr(tr, "_tool", lambda name: None)
    result = tr.scan(str(tmp_path), "scan")
    statuses = {x.tool_name: x.status for x in result.tool_executions}
    assert statuses["pytest"] == "success"
    assert statuses["coverage.py"] == "success"
    assert any("75.0%" in f.title for f in result.findings)
    assert all(cwd == str(tmp_path) for _, cwd in calls)


def test_python_tests_failure_becomes_finding(tmp_path, monkeypatch):
    (tmp_path / "test_demo.py").write_text("def test_fail(): assert False\n")
    monkeypatch.setattr(tr.importlib.util, "find_spec", lambda name: object() if name == "pytest" else None)
    monkeypatch.setattr(tr.proc, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="1 failed", stderr=""))
    monkeypatch.setattr(tr, "_tool", lambda name: None)
    result = tr.scan(str(tmp_path), "scan")
    pytest_execution = next(x for x in result.tool_executions if x.tool_name == "pytest")
    assert pytest_execution.status == "findings"
    assert any("failing tests" in f.title for f in result.findings)


def test_hypothesis_only_reported_when_tests_use_it(tmp_path, monkeypatch):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_prop.py").write_text("from hypothesis import given\n")
    monkeypatch.setattr(tr.importlib.util, "find_spec", lambda name: object() if name in {"pytest", "hypothesis"} else None)
    monkeypatch.setattr(tr.proc, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="ok", stderr=""))
    monkeypatch.setattr(tr, "_tool", lambda name: None)
    result = tr.scan(str(tmp_path), "scan")
    status = next(x.status for x in result.tool_executions if x.tool_name == "hypothesis")
    assert status == "success"


def test_jest_is_skipped_without_project_configuration(tmp_path):
    (tmp_path / "app.js").write_text("export const x = 1;")
    result = tr.scan(str(tmp_path), "scan")
    statuses = {x.tool_name: x.status for x in result.tool_executions}
    assert statuses["jest"] == "skipped"
    assert statuses["vitest"] == "skipped"
    assert statuses["stryker"] == "skipped"


def test_jest_runs_when_declared_and_binary_available(tmp_path, monkeypatch):
    (tmp_path / "package.json").write_text('{"devDependencies":{"jest":"^30.0.0"}}')
    monkeypatch.setattr(tr, "_tool", lambda name: "/usr/bin/jest" if name == "jest" else None)
    monkeypatch.setattr(tr.proc, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout="PASS", stderr=""))
    result = tr.scan(str(tmp_path), "scan")
    jest = next(x for x in result.tool_executions if x.tool_name == "jest")
    assert jest.status == "success"


def test_orchestrator_has_testing_profile_and_full_integration():
    import orchestrator
    assert orchestrator.PROFILES["testing"] == [orchestrator.testing_runner]
    assert orchestrator.testing_runner in orchestrator.PROFILES["full"]
