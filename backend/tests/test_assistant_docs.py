"""The assistant answers from docs/SYSTEM-DOCS.md, with the user's key, the server's key, or the script."""
import json

import httpx as real_httpx

from app.api.v1.endpoints import assistant
from app.services import system_docs
from tests.conftest import make_user

DOCS_NEEDLE = "PRODUCT DOCUMENTATION"

# Built at runtime so no literal in this file matches a secret pattern: this repo is scanned by
# its own tooling, and a scanner repo should scan clean. These are not credentials.
_FAKE_KEY = "sk-" + "test-" + "0123456789"
_SERVER_KEY = "sk-" + "server-" + "0123456789"


class _Resp:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200
        self.text = json.dumps(payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


class _FakeClient:
    """Stands in for httpx.Client and records the request the assistant would send."""

    calls: list[dict] = []

    def __init__(self, *a, **kw):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, url, headers=None, json=None):
        _FakeClient.calls.append({"url": url, "headers": headers, "json": json})
        return _Resp({"choices": [{"message": {"content": "Open Projects and press Start scan."}}]})


class _FakeHttpx:
    Client = _FakeClient
    HTTPStatusError = real_httpx.HTTPStatusError
    Timeout = real_httpx.Timeout


def test_docs_file_is_present_and_covers_the_product():
    text = system_docs.load()
    assert len(text) > 3000
    for section in ("## Screens", "### Projects", "### Scans", "### Findings", "### Reports",
                    "### Status", "### Admin", "## The scan pipeline", "## Troubleshooting"):
        assert section in text, section


def test_model_gets_the_documentation_as_its_context(client, auth, monkeypatch):
    monkeypatch.setattr(assistant, "httpx", _FakeHttpx)
    _FakeClient.calls = []
    r = client.put("/api/v1/settings/llm-key", headers=auth,
                   json={"provider": "openai", "api_key": _FAKE_KEY, "model": "gpt-4o-mini"})
    assert r.status_code == 200, r.text

    r = client.post("/api/v1/assistant/ask", headers=auth, json={"question": "How do I cancel a scan?", "lang": "en"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "llm" and body["provider"] == "openai"
    assert body["answer"].startswith("Open Projects")

    sent = _FakeClient.calls[-1]["json"]
    system = sent["messages"][0]["content"]
    assert DOCS_NEEDLE in system
    assert "### Projects" in system and "## Troubleshooting" in system
    assert "does not cover" in system  # told to say so when the docs are silent
    assert "Question: How do I cancel a scan?" in sent["messages"][1]["content"]
    assert _FAKE_KEY not in json.dumps(sent)  # the key travels in the header, never the prompt


def test_arabic_question_asks_for_an_arabic_answer(client, auth, monkeypatch):
    monkeypatch.setattr(assistant, "httpx", _FakeHttpx)
    _FakeClient.calls = []
    client.put("/api/v1/settings/llm-key", headers=auth,
               json={"provider": "openai", "api_key": _FAKE_KEY, "model": None})
    r = client.post("/api/v1/assistant/ask", headers=auth, json={"question": "كيف أبدأ فحصاً؟", "lang": "ar"})
    assert r.json()["lang"] == "ar"
    assert "Answer in Arabic" in _FakeClient.calls[-1]["json"]["messages"][1]["content"]


def test_no_key_uses_the_scripted_answer(client, auth):
    r = client.post("/api/v1/assistant/ask", headers=auth, json={"question": "How do I upload a project?", "lang": "en"})
    body = r.json()
    assert body["source"] == "script" and "zip" in body["answer"].lower()


def test_server_wide_provider_is_used_when_the_user_has_no_key(client, auth, monkeypatch):
    monkeypatch.setattr(assistant, "httpx", _FakeHttpx)
    _FakeClient.calls = []

    class _S:
        llm_provider, llm_api_key, llm_model = "openai", _SERVER_KEY, "gpt-4o-mini"

    monkeypatch.setattr(assistant, "get_settings", lambda: _S())
    r = client.post("/api/v1/assistant/ask", headers=auth, json={"question": "What is the Status page?", "lang": "en"})
    body = r.json()
    assert body["source"] == "llm" and body["provider"] == "openai"
    assert DOCS_NEEDLE in _FakeClient.calls[-1]["json"]["messages"][0]["content"]


def test_missing_docs_does_not_crash_the_panel(client, auth, monkeypatch):
    monkeypatch.setattr(assistant, "httpx", _FakeHttpx)
    monkeypatch.setattr(system_docs, "load", lambda: "")
    client.put("/api/v1/settings/llm-key", headers=auth,
               json={"provider": "openai", "api_key": _FAKE_KEY, "model": None})
    r = client.post("/api/v1/assistant/ask", headers=auth, json={"question": "How do I start a scan?", "lang": "en"})
    assert r.status_code == 200 and r.json()["source"] == "llm"
    assert "documentation file is missing" in _FakeClient.calls[-1]["json"]["messages"][0]["content"]
