from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    project_id: str
    scan_id: str
    repo_path: str
    scan_profile: str
    target_url: str | None
    project_profile: dict
    selected_tools: list[str]
    tool_plan: list[dict]          # [{tool, reason}]
    tool_results: dict[str, dict]  # tool -> MCP output
    tool_executions: list[dict]
    findings: list[dict]
    risk_summary: dict
    decision_log: list[dict]
    current_step: str
    progress_cb: Any
    should_cancel: Any          # Callable[[], bool] - checked between tools
    partial_cb: Any             # Callable[[list[dict], list[dict]], None] - after each tool
    cancelled: bool
