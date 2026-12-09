"""A cancel request must kill a tool that is already running."""
import time

import pytest

from common import proc


def test_running_tool_is_killed_on_cancel():
    flag = {"cancel": False}
    proc.register("scan-1", lambda: flag["cancel"])
    t0 = time.monotonic()
    import threading
    threading.Timer(0.6, lambda: flag.__setitem__("cancel", True)).start()
    with pytest.raises(proc.ScanCancelled):
        proc.run(["/bin/sh", "-c", "sleep 30"], timeout=60, scan_id="scan-1")
    assert time.monotonic() - t0 < 5  # killed, not waited out
    proc.unregister("scan-1")


def test_uncancelled_tool_returns_output():
    out = proc.run(["/bin/sh", "-c", "echo hi"], timeout=10, scan_id="scan-2")
    assert out.returncode == 0 and out.stdout.strip() == "hi"
