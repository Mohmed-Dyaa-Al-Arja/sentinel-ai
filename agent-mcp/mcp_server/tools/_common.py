from collections import OrderedDict
from threading import RLock
from pathlib import Path

from mcp_server import _st  # noqa: F401
from common.models import ScanResult  # noqa: E402

# MCP result lookup is process-local diagnostics, not the system of record.
# Keep a bounded number of scan snapshots to avoid unbounded worker memory growth.
_MAX_STORED_SCANS = 256
_STORE: OrderedDict[str, dict] = OrderedDict()
_STORE_LOCK = RLock()


def to_output(tool: str, res: ScanResult) -> dict:
    ex = res.tool_executions[0] if res.tool_executions else None
    runs = res.tool_executions
    states = {e.status for e in runs}
    status = next((s for s in ("findings", "success", "failed", "timeout", "skipped") if s in states), "failed")
    if status == "success" and res.findings:
        status = "findings"
    reason = ex.reason if ex else ""
    if len(runs) > 1:
        reason = "; ".join(f"{e.tool_name}: {e.status}" for e in runs)
    error = next((e.error_message for e in runs if e.status == status and e.error_message), None)
    out = {"scan_id": res.scan_id, "tool": tool, "status": status,
           "reason": reason, "error_message": error if ex else "no execution",
           "findings": [f.to_dict() for f in res.findings]}
    with _STORE_LOCK:
        _STORE.setdefault(res.scan_id, {})[tool] = out
        _STORE.move_to_end(res.scan_id)
        while len(_STORE) > _MAX_STORED_SCANS:
            _STORE.popitem(last=False)
    return out


def stored(scan_id: str) -> dict:
    with _STORE_LOCK:
        # Return a snapshot so callers cannot mutate the shared cache.
        return dict(_STORE.get(scan_id, {}))


def check_path(project_path: str) -> str:
    p = Path(project_path).resolve()
    if not p.is_dir():
        raise ValueError("project_path is not a directory")
    return str(p)
