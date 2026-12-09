from agent.graph import run_agent
from agent.nodes.planner import excluded_tools, plan_tools
from mcp_server.registry import RUNNERS, TOOL_NAME, list_security_tools


def test_full_plan_uses_registry_and_explains_exclusions(monkeypatch):
    monkeypatch.setenv("ALLOW_PROJECT_CODE_EXECUTION", "true")
    profile = {"file_count": 1, "languages": {"Python": 1}, "manifests": [], "frameworks": []}
    plan = plan_tools(profile, "full", None)
    assert set(RUNNERS) <= {p["tool"] for p in plan}
    out = excluded_tools(profile, "full", plan)
    assert {x["tool"] for x in out} == set(TOOL_NAME) - {p["tool"] for p in plan}
    assert len(list_security_tools()) == len(TOOL_NAME)


def test_full_scan_runs_every_planned_tool_through_mcp(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOW_PROJECT_CODE_EXECUTION", "true")
    (tmp_path / "a.py").write_text("x = 1\n")
    result = run_agent(str(tmp_path), "full-1", "p1", "full")
    assert result["status"] == "completed"
    ran = {t["tool_name"] for t in result["tool_executions"]}
    assert {v[1] for v in RUNNERS.values()} <= ran
    assert not [t for t in result["tool_executions"] if (t["error_message"] or "").endswith("call failed")]
