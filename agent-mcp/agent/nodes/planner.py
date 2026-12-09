"""Choose tools from the project profile and record a reason for each decision."""
from agent import llm
from mcp_server.registry import EXECUTES_CODE, RUNNERS, TOOL_NAME, code_execution_allowed

CODE_LANGS = {"Python", "JavaScript", "TypeScript"}


def plan_tools(profile: dict, scan_profile: str, target_url: str | None) -> list[dict]:
    plan = []
    if CODE_LANGS & set(profile["languages"]) and scan_profile in ("quick", "full", "code_only"):
        plan.append({"tool": "scan_code", "reason": f"Source in {', '.join(sorted(CODE_LANGS & set(profile['languages'])))} detected, so run SAST."})
    if profile["manifests"] and scan_profile in ("quick", "full"):
        plan.append({"tool": "scan_dependencies", "reason": f"Dependency manifests found ({', '.join(m['file'] for m in profile['manifests'][:3])}), so check them against OSV.dev."})
    if profile["file_count"]:
        plan.append({"tool": "scan_secrets", "reason": "Any project can leak credentials, so run secret detection."})
    if target_url and scan_profile == "full":
        plan.append({"tool": "scan_web_app", "reason": f"Target URL given ({target_url}); passive web scan, allowed only for localhost or allow-listed hosts."})
    if scan_profile == "full":
        for name, (_, label, _category, needs_code) in RUNNERS.items():
            if name in EXECUTES_CODE and not code_execution_allowed():
                continue
            if profile["file_count"] and (not needs_code or CODE_LANGS & set(profile["languages"])):
                plan.append({"tool": name, "reason": f"Full profile: run the {label} checks."})
    return plan


def excluded_tools(profile: dict, scan_profile: str, plan: list[dict]) -> list[dict]:
    chosen = {p["tool"] for p in plan}
    out = []
    for name in TOOL_NAME:
        if name in chosen:
            continue
        if name in EXECUTES_CODE and not code_execution_allowed():
            why = "disabled: it would execute code from the uploaded project"
        elif name == "scan_web_app":
            why = "needs a target URL and the full profile"
        elif name in RUNNERS and scan_profile != "full":
            why = "only part of the full profile"
        elif name == "scan_dependencies" and not profile["manifests"]:
            why = "no dependency manifest found"
        elif not profile["file_count"]:
            why = "no files found"
        else:
            why = "not applicable to the detected languages or this scan profile"
        out.append({"tool": name, "reason": why})
    return out


def planner(state):
    plan = plan_tools(state["project_profile"], state.get("scan_profile", "quick"), state.get("target_url"))
    note = llm.complete(llm.prompt("planner.md"), str({"profile": state["project_profile"], "tools": [p["tool"] for p in plan]}))
    if note:
        by = {ln.split(":", 1)[0].strip(): ln.split(":", 1)[1].strip() for ln in note.splitlines() if ":" in ln}
        for p in plan:
            if by.get(p["tool"]):
                p["reason"] = by[p["tool"]][:300]
    log = state.get("decision_log", []) + [{"step": "planner", "decision": f"selected {p['tool']}", "reason": p["reason"]} for p in plan]
    log += [{"step": "planner", "decision": f"excluded {x['tool']}", "reason": x["reason"]}
            for x in excluded_tools(state["project_profile"], state.get("scan_profile", "quick"), plan)]
    if not plan:
        log.append({"step": "planner", "decision": "no tools selected", "reason": "no files found in project"})
    return {"tool_plan": plan, "selected_tools": [p["tool"] for p in plan], "decision_log": log, "current_step": "planning"}
