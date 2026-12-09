import shutil
from pathlib import Path

import pytest

FIX = Path(__file__).parent / "fixtures" / "demo"

from common.masking import mask_secret
from common.models import Finding, ScanResult
from common.normalize import dedupe, normalize_severity
from gitleaks import gitleaks_runner
from osv import osv_client
from semgrep import semgrep_runner
from zap import zap_client
from nvd import nvd_client
from codeql import codeql_runner
from common.exceptions import UnauthorizedTarget

needs_semgrep = pytest.mark.skipif(not (shutil.which("semgrep") or Path(semgrep_runner.sys.executable).with_name("semgrep").exists()), reason="semgrep missing")


def test_models_and_dedupe():
    a = Finding("t", "high", "x", "SAST", file_path="a.py", line_start=1)
    b = Finding("t", "HIGH", "x", "SAST", file_path="a.py", line_start=1, references=["r"])
    assert a.severity == "HIGH" and len(dedupe([a, b])) == 1
    with pytest.raises(ValueError):
        Finding("t", "HIGH", "x", "NOPE")
    assert normalize_severity("ERROR") == "HIGH" and normalize_severity("moderate") == "MEDIUM"
    assert ScanResult("s", findings=[a]).summary["high"] == 1


def test_masking():
    assert mask_secret("ghp_supersecretvalue") == "gh******"
    assert "secret" not in mask_secret("secret")


@needs_semgrep
def test_semgrep_real(tmp_path):
    # Semgrep intentionally ignores test directories by default. Copy the
    # controlled fixture outside "tests/" so this integration test exercises
    # the real local rules without weakening the project's ignore policy.
    fixture = tmp_path / "semgrep-fixture"
    shutil.copytree(FIX, fixture)
    fs = semgrep_runner.run(str(fixture), "s")
    rules = " ".join(f.title for f in fs)
    assert "py-eval" in rules and "py-sql-fstring" in rules and "js-innerhtml" in rules
    f = next(x for x in fs if "py-eval" in x.title)
    assert f.evidence.startswith("r = eval") or "eval(" in f.evidence
    assert f.file_path == "app.py" and f.line_start == 5 and f.cwe == "CWE-95" and f.category == "SAST"


def test_semgrep_missing_binary_is_reported(monkeypatch):
    monkeypatch.setattr(semgrep_runner, "_binary", lambda: (_ for _ in ()).throw(semgrep_runner.ToolNotInstalled("x")))
    r = semgrep_runner.scan(str(FIX), "s")
    assert r.tool_executions[0].status == "failed" and r.findings == []


def test_semgrep_uses_subcommand_and_local_rules_only(monkeypatch, tmp_path):
    captured = {}
    class Result:
        returncode = 0
        stdout = '{"results": []}'
        stderr = ""
    monkeypatch.setattr(semgrep_runner, "_binary", lambda: "/usr/bin/semgrep")
    monkeypatch.setattr(semgrep_runner.proc, "run", lambda cmd, **kw: (captured.update(cmd=cmd) or Result()))
    semgrep_runner.run(str(tmp_path), "s")
    cmd = captured["cmd"]
    assert cmd[1] == "scan"
    assert "--x-ignore-semgrepignore-files" not in cmd
    assert str(semgrep_runner.RULES.resolve()) in cmd
    with pytest.raises(Exception, match="not a local file"):
        semgrep_runner.run(str(tmp_path), "s", configs=["p/default"])


def test_gitleaks_parser_masks_raw_secret():
    fs = gitleaks_runner.parse([{"File": str(FIX / "app.py"), "Description": "test token",
                                 "RuleID": "generic-api-key", "Secret": "k3J9xQ2mZp7",
                                 "StartLine": 1, "EndLine": 1}], FIX.resolve())
    assert len(fs) == 1 and fs[0].category == "SECRETS"
    assert "k3J9xQ2mZp7" not in str(fs[0].to_dict())
    assert "k3******" in fs[0].evidence


def test_gitleaks_real_and_masked():
    if not (gitleaks_runner.shutil.which("gitleaks") or __import__("os").environ.get("GITLEAKS_BIN")):
        pytest.skip("gitleaks missing")
    fs = gitleaks_runner.run(str(FIX), "s")
    assert len(fs) >= 1 and all(f.category == "SECRETS" for f in fs)
    blob = str([f.to_dict() for f in fs])
    assert "k3J9xQ2mZp7" not in blob and "Q3XK7M2PW9" not in blob


def test_osv_parse_manifests(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==0.12.2\n# c\nrequests>=2\n")
    (tmp_path / "package-lock.json").write_text('{"packages":{"":{},"node_modules/lodash":{"version":"4.17.15"}}}')
    deps = {(d["name"], d["version"], d["ecosystem"]) for m in osv_client.find_manifests(tmp_path) for d in osv_client.parse_manifest(m)}
    assert deps == {("flask", "0.12.2", "PyPI"), ("lodash", "4.17.15", "npm")}


def test_osv_no_manifests_is_not_reported_as_clean(tmp_path):
    result = osv_client.scan(str(tmp_path), "s")
    execution = result.tool_executions[0]
    assert execution.status == "skipped"
    assert "no supported dependency manifests" in execution.reason
    assert result.findings == []


def test_osv_manifest_without_supported_pins_is_not_reported_as_clean(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask>=2.0\nrequests\n")
    result = osv_client.scan(str(tmp_path), "s")
    execution = result.tool_executions[0]
    assert execution.status == "skipped"
    assert "no pinned dependencies" in execution.reason


def test_osv_checked_dependencies_with_no_hits(monkeypatch, tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==3.0.0\n")
    monkeypatch.setattr(osv_client, "_query", lambda client, deps: [[] for _ in deps])
    class FakeClient:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
    monkeypatch.setattr(osv_client.httpx, "Client", FakeClient)
    result = osv_client.scan(str(tmp_path), "s")
    execution = result.tool_executions[0]
    assert execution.status == "success"
    assert execution.findings_count == 0
    assert "no known vulnerabilities" in execution.reason


def test_osv_invalid_lockfile_is_reported(tmp_path):
    lock = tmp_path / "package-lock.json"
    lock.write_text("{not-json")
    with pytest.raises(osv_client.ToolError, match="invalid package-lock.json"):
        osv_client.parse_manifest(lock)


def test_osv_vulnerability_mapping_without_network(monkeypatch, tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==0.12.2\n")
    monkeypatch.setattr(osv_client, "_query", lambda client, deps: [["GHSA-test"]])
    vuln = {"id": "GHSA-test", "summary": "Test vulnerability", "details": "A test advisory",
            "aliases": ["CVE-2020-1234"], "database_specific": {"severity": "HIGH", "cwe_ids": ["CWE-79"]},
            "affected": [], "references": [{"url": "https://osv.dev/GHSA-test"}]}
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return vuln
    class FakeClient:
        def __init__(self, timeout): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, url): return FakeResponse()
    monkeypatch.setattr(osv_client.httpx, "Client", FakeClient)
    findings, manifests = osv_client.run(str(tmp_path), "s")
    assert manifests == 1 and len(findings) == 1
    assert findings[0].cve == "CVE-2020-1234" and findings[0].category == "SCA"


def test_osv_api_down_is_reported(monkeypatch, tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==0.12.2\n")
    monkeypatch.setattr(osv_client, "API", "http://127.0.0.1:1")
    assert osv_client.scan(str(tmp_path), "s").tool_executions[0].status == "failed"


def test_zap_target_allowlist(monkeypatch):
    zap_client.check_target("http://localhost:3000/app")
    with pytest.raises(UnauthorizedTarget):
        zap_client.check_target("https://example.com")
    r = zap_client.scan("https://example.com", "s")
    assert r.tool_executions[0].status == "skipped"
    monkeypatch.setenv("ZAP_ALLOWED_TARGETS", "my.test")
    zap_client.check_target("http://my.test")


def test_zap_alert_mapping():
    f = zap_client.ZapClient._alert({"alert": "X-Frame-Options Missing", "risk": "Medium", "cweid": "1021", "url": "http://localhost/"})
    assert f.severity == "MEDIUM" and f.category == "DAST" and f.cwe == "CWE-1021"


def test_nvd_lookup_validation_and_mapping(monkeypatch):
    assert nvd_client.lookup_cve("not-a-cve") is None
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self):
            return {"vulnerabilities": [{"cve": {"descriptions": [{"lang": "en", "value": "Example issue"}],
                    "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 8.1, "baseSeverity": "HIGH"}}]},
                    "references": [{"url": "https://example.test/advisory"}]}}]}
    monkeypatch.setattr(nvd_client.httpx, "get", lambda *a, **kw: FakeResponse())
    info = nvd_client.lookup_cve("CVE-2024-12345")
    assert info["cvss_score"] == 8.1 and info["description"] == "Example issue"
    assert info["references"] == ["https://example.test/advisory"]


def test_codeql_skipped_without_cli(monkeypatch):
    monkeypatch.setattr(codeql_runner.shutil, "which", lambda x: None)
    assert codeql_runner.scan(str(FIX), "s").tool_executions[0].status == "skipped"
    assert codeql_runner.detect_language(FIX) == "python"
    assert len(codeql_runner.parse_sarif({"runs": [{"results": [{"ruleId": "r", "level": "error", "message": {"text": "m"}}]}]})) == 1


def test_orchestrator_continues_when_one_tool_fails(monkeypatch):
    import orchestrator
    from common.models import ToolExecution, ScanResult, Finding
    def failed(path, scan_id):
        return ScanResult(scan_id, selected_tools=["semgrep"],
                          tool_executions=[ToolExecution("semgrep", "failed", "self-test failure")])
    def clean(path, scan_id):
        return ScanResult(scan_id, selected_tools=["osv"],
                          tool_executions=[ToolExecution("osv", "success", "checked 1 dependency; no known vulnerabilities")])
    def found(path, scan_id):
        finding = Finding("test finding", "HIGH", "gitleaks", "SECRETS")
        return ScanResult(scan_id, findings=[finding], selected_tools=["gitleaks"],
                          tool_executions=[ToolExecution("gitleaks", "success", "secret detected", 1)])
    monkeypatch.setattr(orchestrator.semgrep_runner, "scan", failed)
    monkeypatch.setattr(orchestrator.osv_client, "scan", clean)
    monkeypatch.setattr(orchestrator.gitleaks_runner, "scan", found)
    result = orchestrator.run_scan(str(FIX), "s", "quick", enrich_nvd=False)
    statuses = {item["tool_name"]: item["status"] for item in result["tool_executions"]}
    assert statuses == {"semgrep": "failed", "osv": "success", "gitleaks": "success"}
    assert result["status"] == "completed" and result["summary"]["high"] == 1
