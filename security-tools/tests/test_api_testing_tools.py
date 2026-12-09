import json
from types import SimpleNamespace

from api_testing import api_testing_runner as ar


def statuses(result):
    return {item.tool_name: item.status for item in result.tool_executions}


def test_invalid_project_path_is_failed(tmp_path):
    result = ar.scan(str(tmp_path / "missing"), "scan")
    assert result.tool_executions[0].status == "failed"


def test_no_api_assets_are_explicitly_skipped(tmp_path):
    (tmp_path / "app.py").write_text("print('hello')", encoding="utf-8")
    result = ar.scan(str(tmp_path), "scan")
    state = statuses(result)
    assert state["postman-newman"] == "skipped"
    assert state["bruno-cli"] == "skipped"
    assert state["dredd"] == "skipped"
    assert state["schemathesis"] == "skipped"
    assert state["rest-assured"] == "skipped"
    assert state["zap-api-passive"] == "skipped"


def test_postman_and_schemathesis_require_allowlisted_target(tmp_path, monkeypatch):
    (tmp_path / "collection.json").write_text(json.dumps({"info": {"name": "API"}, "item": []}), encoding="utf-8")
    (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0\ninfo:\n  title: API\n  version: 1.0.0\npaths: {}\n", encoding="utf-8")
    monkeypatch.setattr(ar.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.delenv("API_BASE_URL", raising=False)
    result = ar.scan(str(tmp_path), "scan")
    state = statuses(result)
    assert state["postman-newman"] == "skipped"
    assert state["schemathesis"] == "skipped"
    assert not result.findings


def test_postman_bruno_dredd_and_schemathesis_execute_when_configured(tmp_path, monkeypatch):
    (tmp_path / "collection.json").write_text(json.dumps({"info": {"name": "API"}, "item": []}), encoding="utf-8")
    bruno = tmp_path / "bruno"; bruno.mkdir(); (bruno / "bruno.json").write_text('{"version":"1"}', encoding="utf-8")
    (tmp_path / "api.apib").write_text("FORMAT: 1A\n# API", encoding="utf-8")
    (tmp_path / "openapi.yaml").write_text("openapi: 3.0.0\ninfo:\n  title: API\n  version: 1.0.0\npaths: {}\n", encoding="utf-8")
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:8000")
    monkeypatch.setattr(ar.shutil, "which", lambda name: "/usr/bin/" + name)
    calls = []
    monkeypatch.setattr(ar.proc, "run", lambda cmd, **kw: (calls.append(cmd) or SimpleNamespace(returncode=0, stdout="ok", stderr="")))
    result = ar.scan(str(tmp_path), "scan")
    state = statuses(result)
    assert state["postman-newman"] == "success"
    assert state["bruno-cli"] == "success"
    assert state["dredd"] == "success"
    assert state["schemathesis"] == "success"
    assert len(calls) == 4


def test_failed_api_command_becomes_finding(tmp_path, monkeypatch):
    (tmp_path / "collection.json").write_text(json.dumps({"info": {"name": "API"}, "item": []}), encoding="utf-8")
    monkeypatch.setenv("API_BASE_URL", "http://localhost:5000")
    monkeypatch.setattr(ar.shutil, "which", lambda name: "/usr/bin/newman" if name == "newman" else None)
    monkeypatch.setattr(ar.proc, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout="assertion failed", stderr=""))
    result = ar.scan(str(tmp_path), "scan")
    assert statuses(result)["postman-newman"] == "findings"
    assert result.findings[0].category == "DAST"


def test_untrusted_api_target_is_not_executed(tmp_path, monkeypatch):
    (tmp_path / "openapi.json").write_text('{"openapi":"3.0.0","info":{"title":"x","version":"1"},"paths":{}}', encoding="utf-8")
    monkeypatch.setenv("API_BASE_URL", "https://example.com")
    monkeypatch.setattr(ar.shutil, "which", lambda name: "/usr/bin/st")
    monkeypatch.setattr(ar.proc, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not execute")))
    result = ar.scan(str(tmp_path), "scan")
    assert statuses(result)["schemathesis"] == "skipped"


def test_rest_assured_is_library_and_requires_java_tests(tmp_path, monkeypatch):
    (tmp_path / "pom.xml").write_text('<project><dependencies><dependency><artifactId>rest-assured</artifactId></dependency></dependencies></project>', encoding="utf-8")
    test_dir = tmp_path / "src" / "test" / "java"; test_dir.mkdir(parents=True)
    (test_dir / "ApiTest.java").write_text("class ApiTest {}", encoding="utf-8")
    monkeypatch.setattr(ar.shutil, "which", lambda name: "/usr/bin/mvn" if name == "mvn" else None)
    calls = []
    monkeypatch.setattr(ar.proc, "run", lambda cmd, **kw: (calls.append(cmd) or SimpleNamespace(returncode=0, stdout="ok", stderr="")))
    result = ar.scan(str(tmp_path), "scan")
    assert statuses(result)["rest-assured"] == "success"
    assert calls and calls[0][0] == "/usr/bin/mvn"


def test_orchestrator_has_api_profiles_and_full_integration():
    import orchestrator
    assert orchestrator.PROFILES["api"] == [orchestrator.api_testing_runner]
    assert orchestrator.api_testing_runner in orchestrator.PROFILES["full"]
