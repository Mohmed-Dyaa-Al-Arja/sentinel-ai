import httpx
import pytest

from app.api.v1.endpoints.assistant import _resolve_key
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import User
from app.services import model_catalog
from app.services.model_catalog import CATALOG, DEFAULT_MODELS, chain, with_fallback
from sqlalchemy import select

API = "/api/v1"


def _status_error(code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "https://x.test")
    return httpx.HTTPStatusError("e", request=req, response=httpx.Response(code, request=req))


def test_every_provider_has_a_default_inside_its_own_list_and_fallbacks():
    for provider, models in CATALOG.items():
        ids = [m["id"] for m in models]
        assert DEFAULT_MODELS[provider] in ids
        assert sum(m["tier"] == "recommended" for m in models) == 1
        assert chain(provider, None)[0] == DEFAULT_MODELS[provider]


def test_busy_model_falls_back_and_reports_the_model_that_answered():
    tried = []

    def call(m):
        tried.append(m)
        if len(tried) < 3:
            raise _status_error(503)
        return "ok"

    used, text = with_fallback("gemini", "gemini-3.8-flash", call)
    assert text == "ok" and used == tried[-1] and len(tried) == 3 and len(set(tried)) == 3


def test_bad_key_does_not_try_other_models():
    tried = []

    def call(m):
        tried.append(m)
        raise _status_error(401)

    with pytest.raises(httpx.HTTPStatusError):
        with_fallback("openai", None, call)
    assert len(tried) == 1


def test_all_models_busy_raises_last_error():
    with pytest.raises(httpx.HTTPStatusError):
        with_fallback("openai", "gpt-6-luna", lambda m: (_ for _ in ()).throw(_status_error(503)))


def test_merge_puts_recommended_first_and_keeps_new_live_models():
    out = model_catalog.merge("gemini", ["gemini-9-new", "gemini-3.6-flash", "gemini-3.8-flash"])
    ids = [m["id"] for m in out]
    assert ids[0] == "gemini-3.8-flash" and "gemini-9-new" in ids
    assert "gemini-4-argon" not in ids  # the key cannot use it
    assert [m["id"] for m in model_catalog.merge("gemini", None)] == [m["id"] for m in CATALOG["gemini"]]


def test_live_filter_drops_non_chat_models():
    assert not model_catalog._usable("gemini-3.8-live")
    assert not model_catalog._usable("gemini-embedding-001")
    assert model_catalog._usable("gemini-3.8-flash")


def test_models_endpoint_falls_back_to_builtin_list_when_provider_unreachable(client, auth, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(model_catalog, "fetch_live_models", boom)
    r = client.post(f"{API}/settings/llm-key/models", headers=auth,
                    json={"provider": "gemini", "api_key": "AQ.fake-gemini-key-value"})
    body = r.json()
    assert r.status_code == 200 and body["live"] is False and body["default"] == "gemini-3.8-flash"
    assert body["models"][0]["id"] == "gemini-3.8-flash" and body["message"]


def test_models_endpoint_uses_live_list(client, auth, monkeypatch):
    monkeypatch.setattr(model_catalog, "fetch_live_models", lambda p, k, b: ["gemini-3.6-flash", "gemini-9-new"])
    body = client.post(f"{API}/settings/llm-key/models", headers=auth,
                       json={"provider": "gemini", "api_key": "AQ.fake-gemini-key-value"}).json()
    assert body["live"] is True and [m["id"] for m in body["models"]] == ["gemini-3.6-flash", "gemini-9-new"]


def test_defaults_endpoint_carries_catalog(client, auth):
    body = client.get(f"{API}/settings/llm-key/defaults", headers=auth).json()
    assert set(body["providers"]) == set(CATALOG) and body["models"]["openai"][0]["tier"] == "recommended"


def test_gemini_key_in_openai_key_setting_follows_the_key(client, auth, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_provider", "openai")
    monkeypatch.setattr(s, "llm_api_key", "")
    monkeypatch.setattr(s, "openai_api_key", "AQ.fake-gemini-key-value")
    monkeypatch.setattr(s, "openai_model", "gpt-6.1-terra")
    with SessionLocal() as db:
        me = db.scalars(select(User)).first()
        provider, _, model, source = _resolve_key(db, me)
    assert (provider, model, source) == ("gemini", None, "server")
