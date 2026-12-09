from app.api.v1.endpoints.assistant import _kind, _resolve_key
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import User
from sqlalchemy import select


def test_server_key_decides_provider_when_env_disagrees(client, auth, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_provider", "openai")
    monkeypatch.setattr(s, "llm_api_key", "AQ.fake-gemini-key-value")
    monkeypatch.setattr(s, "llm_model", "gpt-4o-mini")
    with SessionLocal() as db:
        me = db.scalars(select(User)).first()
        provider, _, model, source = _resolve_key(db, me)
    assert (provider, model, source) == ("gemini", None, "server")
    assert _kind("sk-ant-abc") == "anthropic" and _kind("sk-" + "a" * 60) is None
