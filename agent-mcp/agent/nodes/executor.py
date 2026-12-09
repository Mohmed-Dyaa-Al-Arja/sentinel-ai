"""Call the tools through the MCP protocol (FastMCP client against the project MCP server).
One tool failing, timing out or being skipped never stops the others."""
import asyncio
from datetime import datetime, timezone

from fastmcp import Client

from mcp_server.registry import RUNNERS, TOOL_NAME
from mcp_server.server import mcp
from common.proc import register, unregister

def _collected(results: dict) -> list[dict]:
    out, seen = [], set()
    for payload in results.values():
        for f in payload.get("findings", []):
            key = f.get("id") or (f.get("title"), f.get("file_path"), f.get("line_start"))
            if key not in seen:
                seen.add(key)
                out.append(f)
    return out


async def _run(plan, state, timeout):
    results, execs, log = {}, [], []
    async with Client(mcp) as client:
        for index, item in enumerate(plan):
            tool = item["tool"]
            should_cancel = state.get("should_cancel")
            if should_cancel and should_cancel():
                for rest in plan[index:]:
                    execs.append({"tool_name": TOOL_NAME[rest["tool"]], "status": "skipped",
                                  "reason": "cancelled by the user", "findings_count": 0,
                                  "error_message": None, "started_at": None, "finished_at": None})
                    log.append({"step": "executor", "decision": f"{rest['tool']} -> skipped",
                                "reason": "the user cancelled the scan"})
                return results, execs, log
            args = {"target_url": state.get("target_url"), "scan_id": state["scan_id"]} if tool == "scan_web_app" \
                else {"project_path": state["repo_path"], "scan_id": state["scan_id"]}
            if tool in RUNNERS:
                args["project_id"] = state.get("project_id") or ""
            cb = state.get("progress_cb")
            if cb:
                cb(f"running {TOOL_NAME[tool]}", 30, state.get("selected_tools", []))
            t0 = datetime.now(timezone.utc)
            try:
                res = await asyncio.wait_for(client.call_tool(tool, args), timeout)
                out = res.data if isinstance(res.data, dict) else res.structured_content
                status, err = out["status"], out.get("error_message")
            except asyncio.TimeoutError:
                out, status, err = {"findings": []}, "timeout", f"{tool} exceeded {timeout}s"
            except Exception:  # MCP/tool error: record safely, keep going
                out, status, err = {"findings": []}, "failed", f"{tool} call failed"
            results[tool] = out
            reason = "cancelled by the user" if status == "skipped" and err == "cancelled by the user" else item["reason"]
            execs.append({"tool_name": TOOL_NAME[tool], "status": status, "reason": reason,
                          "findings_count": len(out.get("findings", [])), "error_message": err,
                          "started_at": t0.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat()})
            log.append({"step": "executor", "decision": f"{tool} -> {status}",
                        "reason": f"{len(out.get('findings', []))} finding(s)" + (f", error: {err}" if err else "")})
            if state.get("partial_cb"):  # let the caller keep what has already landed
                state["partial_cb"](_collected(results), execs)
    return results, execs, log


def executor(state):
    register(state["scan_id"], state.get("should_cancel"))  # lets a running tool be killed on cancel
    try:
        results, execs, log = asyncio.run(_run(state["tool_plan"], state, state.get("tool_timeout", 300)))
    finally:
        unregister(state["scan_id"])
    cancelled = bool(state.get("should_cancel") and state["should_cancel"]())
    return {"tool_results": results, "tool_executions": execs, "cancelled": cancelled,
            "decision_log": state.get("decision_log", []) + log, "current_step": "executing"}
