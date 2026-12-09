from langgraph.graph import END, START, StateGraph

from agent.nodes.executor import executor
from agent.nodes.normalizer import normalizer
from agent.nodes.planner import planner
from agent.nodes.profiler import profiler
from agent import llm
from agent.nodes.recommender import recommender
from agent.nodes.risk_analyzer import risk_analyzer
from agent.state import AgentState


def _wrap(name, fn):
    def run(state):
        cb = state.get("progress_cb")
        if cb:
            cb(name, {"profiler": 5, "planner": 15, "executor": 30, "normalizer": 75, "risk_analyzer": 85, "recommender": 92}[name],
               state.get("selected_tools", []))
        return fn(state)
    return run


def build_graph():
    g = StateGraph(AgentState)
    order = [("profiler", profiler), ("planner", planner), ("executor", executor),
             ("normalizer", normalizer), ("risk_analyzer", risk_analyzer), ("recommender", recommender)]
    for n, fn in order:
        g.add_node(n, _wrap(n, fn))
    g.add_edge(START, "profiler")
    for (a, _), (b, _) in zip(order, order[1:]):
        g.add_edge(a, b)
    g.add_edge("recommender", END)
    return g.compile()


def run_agent(repo_path: str, scan_id: str, project_id: str = "", scan_profile: str = "quick",
              target_url: str | None = None, progress_cb=None, tool_timeout: int = 300,
              should_cancel=None, partial_cb=None) -> dict:
    final = build_graph().invoke({"repo_path": repo_path, "scan_id": scan_id, "project_id": project_id,
                                  "scan_profile": scan_profile, "target_url": target_url, "decision_log": [],
                                  "progress_cb": progress_cb, "tool_timeout": tool_timeout,
                                  "should_cancel": should_cancel, "partial_cb": partial_cb})
    cancelled = bool(should_cancel and should_cancel())
    log = final.get("decision_log", [])
    err = llm.last_error()
    if err:
        log = log + [{"step": "recommender", "decision": "LLM call failed", "reason": err}]
    return {"status": "cancelled" if cancelled else "completed", "current_step": "done",
            "selected_tools": final.get("selected_tools", []),
            "project_profile": final["project_profile"], "tool_executions": final.get("tool_executions", []),
            "findings": final.get("findings", []), "risk_summary": final.get("risk_summary", {}),
            "decision_log": log, "llm_error": err}
