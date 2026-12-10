import asyncio
import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client

from agent import llm
from agent.graph import run_agent
from agent.nodes.planner import plan_tools
from agent.nodes.profiler import profile_project
from agent.nodes.risk_analyzer import score
from mcp_server.server import mcp

FIX = str(Path(__file__).parent / "fixtures" / "demo")


def test_profiler_no_code_execution_and_hints(tmp_path):
    (tmp_path / "a.ts").write_text("x")
    (tmp_path / "package.json").write_text('{"dependencies": {"express": "4"}}')
    p = profile_project(str(tmp_path))
    assert p["languages"] == {"TypeScript": 1} and "express" in p["frameworks"] and p["app_type"] == "web_application"


def test_planner_depends_on_project_not_fixed():
    py = {"file_count": 2, "languages": {"Python": 2}, "manifests": [{"file": "requirements.txt"}], "frameworks": [], "app_type": "x"}
    md = {"file_count": 1, "languages": {}, "manifests": [], "frameworks": [], "app_type": "unknown"}
    assert [p["tool"] for p in plan_tools(py, "quick", None)] == ["scan_code", "scan_dependencies", "scan_secrets"]
    assert [p["tool"] for p in plan_tools(md, "quick", None)] == ["scan_secrets"]
    assert "scan_web_app" in [p["tool"] for p in plan_tools(py, "full", "http://localhost:3000")]
    assert "scan_web_app" not in [p["tool"] for p in plan_tools(py, "quick", "http://localhost:3000")]
    assert all(p["reason"] for p in plan_tools(py, "full", "http://localhost:3000"))


def test_mcp_discovers_and_calls_tools():
    async def go():
        async with Client(mcp) as c:
            names = {t.name for t in await c.list_tools()}
            r = await c.call_tool("scan_secrets", {"project_path": FIX, "scan_id": "m1"})
            g = await c.call_tool("get_scan_results", {"scan_id": "m1"})
            bad = await c.call_tool("scan_web_app", {"target_url": "https://example.com", "scan_id": "m1"})
            return names, r.data, g.data, bad.data
    names, r, g, bad = asyncio.run(go())
    assert {"scan_code", "scan_dependencies", "scan_secrets", "scan_web_app", "get_scan_results", "lookup_cve"} <= names
    assert r["status"] == "success" and r["findings"] and "k3J9xQ2mZp7" not in str(r)
    assert "gitleaks" in g["tools"]
    assert bad["status"] == "skipped"  # not localhost: refused


def test_agent_end_to_end_and_decision_log():
    steps = []
    r = run_agent(FIX, "t1", progress_cb=lambda s, p, t: steps.append(s))
    assert {e["tool_name"] for e in r["tool_executions"]} == {"semgrep", "osv", "gitleaks"}
    assert r["findings"] and r["risk_summary"]["top_risks"]
    assert r["findings"][0]["severity"] in ("CRITICAL", "HIGH")
    assert {"profiler", "planner", "executor", "normalizer", "risk_analyzer", "recommender"} <= {l["step"] for l in r["decision_log"]}
    assert all("Confidence:" in f["recommendation"] for f in r["findings"])
    assert not any("ghp_k3J9" in str(f) for f in r["findings"])
    assert "running semgrep" in steps


def test_one_tool_failure_does_not_stop_others(monkeypatch):
    from semgrep import semgrep_runner
    monkeypatch.setattr(semgrep_runner, "_binary", lambda: (_ for _ in ()).throw(semgrep_runner.ToolNotInstalled("missing")))
    r = run_agent(FIX, "t2")
    st = {e["tool_name"]: e["status"] for e in r["tool_executions"]}
    assert st["semgrep"] == "failed" and st["gitleaks"] == "success" and r["status"] == "completed"


def test_risk_no_invented_cvss():
    s1, _ = score({"severity": "HIGH", "category": "SAST", "cvss": None, "evidence": ""})
    s2, why = score({"severity": "HIGH", "category": "SCA", "cvss": "9.8", "evidence": "x"})
    assert s2 > s1 and "CVSS 9.8" in why
    s3, _ = score({"severity": "HIGH", "category": "SCA", "cvss": "CVSS:3.1/AV:N", "evidence": ""})
    assert s3 == s1  # a vector string is not treated as a score


def _source_archive(path=FIX):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        root = Path(path)
        for item in root.rglob("*"):
            if item.is_file() and not item.is_symlink():
                zf.write(item, item.relative_to(root).as_posix())
    return buf.getvalue()


def test_api_run_and_poll_and_key(monkeypatch):
    from api.main import app
    c = TestClient(app)
    monkeypatch.setenv("AGENT_API_KEY", "k")
    monkeypatch.delenv("AGENT_ALLOWED_ROOT", raising=False)
    data = {"project_id": "p", "scan_id": "s", "scan_profile": "quick"}
    files = {"archive": ("source.zip", _source_archive(), "application/zip")}
    assert c.post("/agent/run", data=data, files=files).status_code == 401
    h = {"X-Agent-Key": "k"}
    files = {"archive": ("source.zip", _source_archive(), "application/zip")}
    response = c.post("/agent/run", headers=h, data=data, files=files)
    assert response.status_code == 202, response.text
    rid = response.json()["run_id"]
    d = c.get(f"/agent/runs/{rid}", headers=h).json()
    assert d["status"] == "completed" and d["selected_tools"] and d["findings"]
    assert c.get("/agent/runs/zzz", headers=h).status_code == 404


def test_agent_archive_rejects_path_traversal(monkeypatch, tmp_path):
    from api.main import app
    monkeypatch.delenv("AGENT_API_KEY", raising=False)
    monkeypatch.setenv("AGENT_ALLOWED_ROOT", str(tmp_path))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../outside.txt", "must not escape")
    r = TestClient(app).post(
        "/agent/run",
        data={"project_id": "p", "scan_id": "s"},
        files={"archive": ("source.zip", buf.getvalue(), "application/zip")},
    )
    assert r.status_code == 400
    assert not (tmp_path.parent / "outside.txt").exists()


def test_llm_off_by_default_and_providers(monkeypatch):
    for k in list(__import__("os").environ):
        if k.endswith("_API_KEY") or k == "LLM_PROVIDER":
            monkeypatch.delenv(k)
    assert not llm.enabled() and llm.complete("s", "u") is None
    calls = {}

    class R:
        def __init__(self, j): self.j = j
        def raise_for_status(self): pass
        def json(self): return self.j

    def fake(url, **kw):
        calls["url"], calls["headers"] = url, kw.get("headers", {})
        if "anthropic" in url: return R({"content": [{"text": "A"}]})
        if "googleapis" in url: return R({"candidates": [{"content": {"parts": [{"text": "G"}]}}]})
        return R({"choices": [{"message": {"content": "O"}}]})
    monkeypatch.setattr(llm.httpx, "post", fake)
    for prov, key, expect, host in [("openai", "OPENAI_API_KEY", "O", "openai.com"), ("deepseek", "DEEPSEEK_API_KEY", "O", "deepseek.com"),
                                    ("anthropic", "ANTHROPIC_API_KEY", "A", "anthropic.com"), ("gemini", "GEMINI_API_KEY", "G", "googleapis.com")]:
        monkeypatch.setenv("LLM_PROVIDER", prov); monkeypatch.setenv(key, "secret-key")
        assert llm.complete("s", "u") == expect and host in calls["url"]
        monkeypatch.delenv(key)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert llm.provider() is None  # provider chosen but no key -> stays off


def test_run_credentials_work_without_env_key(monkeypatch):
    """The backend sends the user's key with the run; no OPENAI_API_KEY in the environment."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    seen = {}

    class R:
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": "ok"}}]}

    def fake(url, **kw):
        seen["auth"] = kw.get("headers", {}).get("Authorization")
        seen["url"] = url
        return R()
    monkeypatch.setattr(llm.httpx, "post", fake)
    llm.set_run_credentials("openai", "sk-run-only-key", "gpt-4o-mini")
    try:
        assert llm.enabled() and llm.complete("s", "u") == "ok"
        assert seen["auth"] == "Bearer sk-run-only-key"
    finally:
        llm.clear_run_credentials()
    assert not llm.enabled() and llm.complete("s", "u") is None  # key cleared after the run


def test_llm_failure_falls_back(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai"); monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: (_ for _ in ()).throw(llm.httpx.ConnectError("down")))
    r = run_agent(FIX, "t3")
    assert r["status"] == "completed" and r["findings"]


def test_recommender_batches_many_findings(monkeypatch):
    import json
    from agent.nodes import recommender as recommender_module

    calls = []
    def fake_complete(system, user, timeout=40):
        payload = json.loads(user)
        calls.append((len(payload), timeout))
        return json.dumps([{"id": row["id"], "explanation": "Review reachability and apply a verified fix."}
                           for row in payload])

    monkeypatch.setattr(recommender_module.llm, "enabled", lambda: True)
    monkeypatch.setattr(recommender_module.llm, "complete", fake_complete)
    findings = [{"id": str(i), "severity": "HIGH", "category": "SAST", "title": f"Issue {i}",
                 "source_tool": "test", "recommendation": "Scanner recommendation."} for i in range(100)]
    result = recommender_module.recommender({"findings": findings})
    assert len(calls) == 9
    assert max(size for size, _ in calls) <= recommender_module.BATCH_SIZE
    assert all(timeout == recommender_module.LLM_TIMEOUT_SECONDS for _, timeout in calls)
    assert all("Review reachability" in f["recommendation"] for f in result["findings"])


def test_recommender_uses_fallback_when_batch_response_is_invalid(monkeypatch):
    from agent.nodes import recommender as recommender_module
    monkeypatch.setattr(recommender_module.llm, "enabled", lambda: True)
    monkeypatch.setattr(recommender_module.llm, "complete", lambda *a, **k: "not-json")
    result = recommender_module.recommender({"findings": [{"id": "x", "severity": "CRITICAL",
        "category": "SCA", "source_tool": "osv", "title": "Dependency issue"}]})
    assert "Potential SCA issue" in result["findings"][0]["recommendation"]
    assert "Confidence:" in result["findings"][0]["recommendation"]
