import json
from pathlib import Path
from types import SimpleNamespace

from integration import integration_runner as ir


def _statuses(result):
    return {x.tool_name: x.status for x in result.tool_executions}


def test_invalid_project_path_is_failed(tmp_path):
    result = ir.scan(str(tmp_path / "missing"), "scan")
    assert result.tool_executions[0].status == "failed"


def test_no_frameworks_are_skipped_without_project_configuration(tmp_path):
    (tmp_path / "app.js").write_text("export const app = true;", encoding="utf-8")
    result = ir.scan(str(tmp_path), "scan")
    statuses = _statuses(result)
    assert statuses["playwright"] == "skipped"
    assert statuses["cypress"] == "skipped"
    assert statuses["supertest"] == "skipped"
    assert statuses["pact"] == "skipped"
    assert statuses["testcontainers"] == "skipped"


def test_playwright_and_cypress_run_only_when_declared_and_locally_installed(tmp_path, monkeypatch):
    (tmp_path / "package.json").write_text(json.dumps({
        "devDependencies": {"@playwright/test": "^1.50.0", "cypress": "^14.0.0"}
    }))
    bins = tmp_path / "node_modules" / ".bin"
    bins.mkdir(parents=True)
    for name in ("playwright", "cypress"):
        (bins / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(ir.proc, "run", lambda cmd, **kw: (calls.append(cmd) or SimpleNamespace(returncode=0, stdout="ok", stderr="")))
    monkeypatch.setattr(ir.shutil, "which", lambda name: "/usr/bin/npm" if name == "npm" else None)
    result = ir.scan(str(tmp_path), "scan")
    statuses = _statuses(result)
    assert statuses["playwright"] == "success"
    assert statuses["cypress"] == "success"
    assert any("playwright" in " ".join(c) for c in calls)
    assert any("cypress" in " ".join(c) for c in calls)


def test_integration_and_contract_scripts_exercise_libraries(tmp_path, monkeypatch):
    (tmp_path / "package.json").write_text(json.dumps({
        "dependencies": {"supertest": "^7", "@pact-foundation/pact": "^13", "testcontainers": "^10"},
        "scripts": {"test:integration": "jest tests/integration", "test:contract": "jest tests/pact"}
    }))
    calls = []
    monkeypatch.setattr(ir.proc, "run", lambda cmd, **kw: (calls.append(cmd) or SimpleNamespace(returncode=0, stdout="passed", stderr="")))
    monkeypatch.setattr(ir.shutil, "which", lambda name: "/usr/bin/npm" if name == "npm" else None)
    result = ir.scan(str(tmp_path), "scan")
    statuses = _statuses(result)
    assert statuses["integration-suite"] == "success"
    assert statuses["contract-suite"] == "success"
    assert statuses["supertest"] == "success"
    assert statuses["pact"] == "success"
    assert statuses["testcontainers"] == "success"
    assert len(calls) == 2


def test_failed_e2e_command_becomes_finding(tmp_path, monkeypatch):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"test:e2e": "playwright test"}}))
    monkeypatch.setattr(ir.proc, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="2 failed", stderr="browser error"))
    monkeypatch.setattr(ir.shutil, "which", lambda name: "/usr/bin/npm" if name == "npm" else None)
    result = ir.scan(str(tmp_path), "scan")
    assert _statuses(result)["e2e-suite"] == "findings"
    assert any("failing integration tests" in f.title for f in result.findings)


def test_orchestrator_has_integration_profile_and_full_integration():
    import orchestrator
    assert orchestrator.PROFILES["integration"] == [orchestrator.integration_runner]
    assert orchestrator.integration_runner in orchestrator.PROFILES["full"]
