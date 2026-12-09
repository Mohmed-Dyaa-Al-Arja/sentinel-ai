"""End-to-end with the real Person 1 tools (Semgrep + Gitleaks + OSV.dev). Needs network; skipped if tools are missing."""
import shutil
from pathlib import Path

import pytest

from app.core.config import get_settings
from tests.conftest import make_zip

TOOLS = Path(__file__).resolve().parents[2] / "security-tools"
_FAKE_GH = "ghp_" + "k3J9xQ2mZp7LwR5tVb8NcY1dFhA4sGu6eXoT"  # runtime-built, not a credential

DEMO = {
    "app.py": 'import hashlib\nTOKEN = "' + _FAKE_GH + '"\ndef f(u, cur, i):\n    eval(u)\n    cur.execute(f"SELECT * FROM t WHERE id={i}")\n',
    "requirements.txt": "requests==2.19.0\n",
}

pytestmark = pytest.mark.skipif(not (TOOLS.exists() and shutil.which("semgrep")), reason="security tools not installed")


def test_real_tools_scan(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "security_tools_dir", str(TOOLS))
    pid = client.post("/api/v1/projects/upload", headers=auth, data={"name": "x"},
                      files={"file": ("x.zip", make_zip(DEMO))}).json()["project_id"]
    sid = client.post("/api/v1/scans", headers=auth, json={"project_id": pid, "scan_type": "quick"}).json()["scan_id"]
    s = client.get(f"/api/v1/scans/{sid}", headers=auth).json()
    assert s["status"] == "completed", s
    assert {"semgrep", "osv", "gitleaks"} <= set(s["selected_tools"])
    items = client.get(f"/api/v1/scans/{sid}/findings", headers=auth, params={"page_size": 100}).json()["items"]
    tools = {i["source_tool"] for i in items}
    assert "semgrep" in tools and "osv" in tools
    assert not any("ghp_k3J9" in str(i) for i in items)  # secret never stored in full
