"""Run an external tool so a cancel request actually kills it.

subprocess.run cannot be interrupted, and a real tool run can take minutes (semgrep on a
large tree). Tools therefore go through run(), which polls the cancel check registered for
the scan and kills the whole process group as soon as the user cancels.
"""
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable


class ScanCancelled(Exception):
    """The user cancelled the scan while this tool was running."""


_CHECKS: dict[str, Callable[[], bool]] = {}
_CANCELLED: set[str] = set()
_LOCK = threading.Lock()


def request_cancel(scan_id: str) -> None:
    """Mark a scan cancelled. Works across the MCP tool boundary, where no callable can travel."""
    if scan_id:
        with _LOCK:
            _CANCELLED.add(scan_id)


def clear_cancel(scan_id: str) -> None:
    with _LOCK:
        _CANCELLED.discard(scan_id)


def register(scan_id: str, check: Callable[[], bool] | None) -> None:
    if scan_id and check:
        with _LOCK:
            _CHECKS[scan_id] = check


def unregister(scan_id: str) -> None:
    with _LOCK:
        _CHECKS.pop(scan_id, None)


def _cancelled(scan_id: str | None) -> bool:
    if not scan_id:
        return False
    with _LOCK:
        if scan_id in _CANCELLED:
            return True
        fn = _CHECKS.get(scan_id)
    try:
        return bool(fn and fn())
    except Exception:  # a broken check must never hang a scan
        return False


@dataclass
class Completed:
    returncode: int
    stdout: str
    stderr: str


def _kill(p: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(p.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            p.kill()
        except OSError:
            pass


def run(cmd: list[str], timeout: int, scan_id: str | None = None, cwd: str | None = None) -> Completed:
    """Like subprocess.run(capture_output=True, text=True, timeout=timeout), but cancellable."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         shell=False, start_new_session=True, cwd=cwd)
    deadline = time.monotonic() + timeout
    while True:
        try:
            out, err = p.communicate(timeout=0.5)
            return Completed(p.returncode, out or "", err or "")
        except subprocess.TimeoutExpired:
            pass
        if _cancelled(scan_id):
            _kill(p)
            p.communicate()
            raise ScanCancelled("cancelled by the user")
        if time.monotonic() > deadline:
            _kill(p)
            p.communicate()
            raise subprocess.TimeoutExpired(cmd, timeout)
