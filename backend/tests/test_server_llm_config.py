from types import SimpleNamespace

from app.api.v1.endpoints import assistant, settings


def test_openai_environment_key_is_used_when_generic_key_is_empty(client, auth, monkeypatch):
    class Config:
        llm_provider = ""
        llm_api_key = ""
        llm_model = ""
        openai_api_key = "server-openai-test-key"
        openai_model = "gpt-4o-mini"

    monkeypatch.setattr(assistant, "get_settings", lambda: Config())
    class EmptyDB:
        @staticmethod
        def get(*args):
            return None

    resolved = assistant._resolve_key(EmptyDB(), SimpleNamespace(id="no-user-key"))

    assert resolved == ("openai", "server-openai-test-key", "gpt-4o-mini", "server")


def test_generic_server_key_keeps_precedence(client, auth, monkeypatch):
    class Config:
        llm_provider = "openai"
        llm_api_key = "generic-server-key"
        llm_model = "custom-model"
        openai_api_key = "dedicated-openai-key"
        openai_model = "gpt-4o-mini"

    monkeypatch.setattr(assistant, "get_settings", lambda: Config())
    class EmptyDB:
        @staticmethod
        def get(*args):
            return None

    resolved = assistant._resolve_key(EmptyDB(), SimpleNamespace(id="no-user-key"))

    assert resolved == ("openai", "generic-server-key", "custom-model", "server")


def test_server_test_endpoint_probes_configured_openai_without_exposing_key(client, auth, monkeypatch):
    class Config:
        llm_provider = "openai"
        llm_api_key = ""
        llm_model = ""
        openai_api_key = "server-openai-test-key"
        openai_model = "gpt-4o-mini"

    captured = {}

    def fake_probe(provider, key, model):
        captured.update(provider=provider, key=key, model=model)
        return settings.LlmKeyTestOut(ok=True, message="Key and model accepted")

    monkeypatch.setattr(settings, "get_settings", lambda: Config())
    monkeypatch.setattr(settings, "_probe", fake_probe)

    response = client.post("/api/v1/settings/llm-key/server-test", headers=auth)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "message": "Key and model accepted", "latency_ms": None}
    assert captured == {
        "provider": "openai",
        "key": "server-openai-test-key",
        "model": "gpt-4o-mini",
    }
    assert "server-openai-test-key" not in response.text


def test_server_test_endpoint_reports_missing_key_without_network(client, auth, monkeypatch):
    class Config:
        llm_provider = "openai"
        llm_api_key = ""
        llm_model = ""
        openai_api_key = ""
        openai_model = ""

    def unexpected_probe(*args, **kwargs):
        raise AssertionError("probe must not run without a key")

    monkeypatch.setattr(settings, "get_settings", lambda: Config())
    monkeypatch.setattr(settings, "_probe", unexpected_probe)

    response = client.post("/api/v1/settings/llm-key/server-test", headers=auth)

    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert "not configured" in response.json()["message"]
