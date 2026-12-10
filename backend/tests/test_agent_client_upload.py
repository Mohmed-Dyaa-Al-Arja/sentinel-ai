import io
import zipfile
from types import SimpleNamespace

from app.services import agent_client


def test_remote_agent_receives_project_source_archive(monkeypatch, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "main.py").write_text("print('sentinel')", encoding="utf-8")
    (source / "nested").mkdir()
    (source / "nested" / "requirements.txt").write_text("fastapi", encoding="utf-8")

    monkeypatch.setattr(agent_client, "get_settings", lambda: SimpleNamespace(
        agent_url="http://agent-mcp:9000",
        agent_api_key="internal-key",
        agent_timeout_seconds=60,
        security_tools_dir="",
    ))

    class Response:
        def __init__(self, data):
            self.data = data
        def raise_for_status(self):
            return None
        def json(self):
            return self.data

    class FakeClient:
        def __init__(self, timeout, headers):
            assert headers["X-Agent-Key"] == "internal-key"
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, data=None, files=None):
            assert url == "http://agent-mcp:9000/agent/run"
            assert data == {"project_id": "project-1", "scan_id": "scan-1", "scan_profile": "quick"}
            filename, archive_file, content_type = files["archive"]
            assert filename == "source.zip" and content_type == "application/zip"
            with zipfile.ZipFile(io.BytesIO(archive_file.read())) as archive:
                assert set(archive.namelist()) == {"main.py", "nested/requirements.txt"}
                assert archive.read("main.py") == b"print('sentinel')"
            return Response({"run_id": "run-1"})
        def get(self, url):
            assert url == "http://agent-mcp:9000/agent/runs/run-1"
            return Response({
                "status": "completed",
                "current_step": "done",
                "progress": 100,
                "selected_tools": ["semgrep"],
                "findings": [],
                "tool_executions": [],
            })

    monkeypatch.setattr(agent_client.httpx, "Client", FakeClient)
    progress = []
    result = agent_client.run_scan(
        "scan-1", "project-1", str(source), "quick",
        lambda step, pct, tools: progress.append((step, pct, tools)),
    )

    assert result["status"] == "completed"
    assert progress == [("done", 100, ["semgrep"])]


def test_remote_agent_rejects_missing_project_source(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_client, "get_settings", lambda: SimpleNamespace(
        agent_url="http://agent-mcp:9000",
        agent_api_key="",
        agent_timeout_seconds=60,
        security_tools_dir="",
    ))
    try:
        agent_client.run_scan("s", "p", str(tmp_path / "missing"), "quick", lambda *args: None)
    except agent_client.AgentError as exc:
        assert "source directory is missing" in str(exc)
    else:
        raise AssertionError("missing source directory should fail before contacting the agent")
