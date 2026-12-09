from app.api.v1.endpoints.assistant import _resolve_key
from app.core.config import get_settings
from app.core.crypto import encrypt_secret
from app.db.session import SessionLocal
from app.models import User, UserLLMKey
from sqlalchemy import select

API = "/api/v1"


def test_password_saved_as_key_is_rejected_and_ignored(client, auth, monkeypatch):
    r = client.put(f"{API}/settings/llm-key", headers=auth, json={"provider": "openai", "api_key": "a-pasted-password-4601"})
    assert r.status_code == 422
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-server-key-1234567890")
    with SessionLocal() as db:
        me = db.scalars(select(User)).first()
        db.add(UserLLMKey(user_id=me.id, provider="openai", key_encrypted=encrypt_secret("a-pasted-password-4601"),
                          key_hint="moh...4601", model=None))
        db.commit()
        provider, key, _, source = _resolve_key(db, me)
    assert source == "server" and key == "sk-server-key-1234567890"
