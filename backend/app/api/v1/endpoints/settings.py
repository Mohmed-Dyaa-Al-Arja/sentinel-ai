"""Per-user LLM provider key. Set once after login; the agent uses it for that user's scans.

The raw key is encrypted at rest, never logged, and never returned: responses carry
only a masked hint (first three and last four characters).
"""
import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import current_user, is_demo
from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.db.session import get_db
from app.models import User, UserLLMKey
from app.core.config import get_settings
from app.schemas.llm_key import LlmKeyIn, LlmKeyModelsIn, LlmKeyModelsOut, LlmKeyOut, LlmKeyTestOut
from app.services import model_catalog
from app.services.model_catalog import CATALOG, DEFAULT_MODELS

router = APIRouter(prefix="/settings", tags=["settings"])

# Models offered per provider, the default and the fallback order live in model_catalog.
BASES = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com",
    "anthropic": "https://api.anthropic.com",
    "gemini": "https://generativelanguage.googleapis.com",
}


def _out(row: UserLLMKey | None) -> LlmKeyOut:
    if row is None:
        return LlmKeyOut(configured=False)
    return LlmKeyOut(configured=True, provider=row.provider, masked=row.key_hint, model=row.model,
                     updated_at=row.updated_at)


def _provider_message(r: httpx.Response) -> str:
    """The provider's own error text, so a bad model name is visible instead of a generic failure."""
    try:
        body = r.json()
    except ValueError:
        return f"HTTP {r.status_code}: {(r.text or '')[:200]}"
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        msg = err.get("message") or err.get("status") or ""
        return f"HTTP {r.status_code}: {str(msg)[:280]}"
    if isinstance(err, str):
        return f"HTTP {r.status_code}: {err[:280]}"
    return f"HTTP {r.status_code}: {str(body)[:200]}"


def _probe(provider: str, key: str, model: str | None = None) -> LlmKeyTestOut:
    """Send one tiny real request with the chosen model: a wrong key and a wrong model name
    both come back with the provider's own wording."""
    model = (model or "").strip()
    model = DEFAULT_MODELS[provider] if not model or "@" in model else model
    base = BASES[provider]
    t0 = time.monotonic()
    try:
        with httpx.Client(timeout=20) as c:
            if provider in ("openai", "deepseek"):
                r = c.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                           json={"model": model, "max_tokens": 1,
                                 "messages": [{"role": "user", "content": "ping"}]})
            elif provider == "anthropic":
                r = c.post(f"{base}/v1/messages",
                           headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                           json={"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "ping"}]})
            else:
                r = c.post(f"{base}/v1beta/models/{model}:generateContent", headers={"x-goog-api-key": key},
                           json={"contents": [{"parts": [{"text": "ping"}]}],
                                 "generationConfig": {"maxOutputTokens": 1}})
    except httpx.HTTPError:
        return LlmKeyTestOut(ok=False, message="Could not reach the provider from the server")
    ms = int((time.monotonic() - t0) * 1000)
    if r.status_code in (401, 403):
        return LlmKeyTestOut(ok=False, message="The provider rejected this key: " + _provider_message(r), latency_ms=ms)
    if r.status_code in (429, 503):
        # the key was accepted; this model is just busy. Saving is fine: requests fall back to other models.
        return LlmKeyTestOut(ok=False, latency_ms=ms, message=(
            f"{model} is busy right now ({_provider_message(r)}). The key itself was not rejected. "
            "You can save it: the app switches to another model automatically when this one is overloaded."))
    if r.status_code >= 400:
        return LlmKeyTestOut(ok=False, message=f"{model} failed. " + _provider_message(r), latency_ms=ms)
    return LlmKeyTestOut(ok=True, message=f"Key and model {model} accepted by the provider", latency_ms=ms)


@router.get("/llm-key", response_model=LlmKeyOut)
def get_llm_key(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(db.get(UserLLMKey, user.id))


@router.put("/llm-key", response_model=LlmKeyOut)
def set_llm_key(body: LlmKeyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if is_demo(user):
        raise HTTPException(403, "The shared demo account cannot change keys")
    key = body.api_key.strip()
    if len(key) < 8:
        raise HTTPException(422, "API key looks too short")
    if (body.provider != "gemini" and not key.startswith("sk-")) or "@" in (body.model or ""):
        raise HTTPException(422, "This does not look like an API key or model name")
    row = db.get(UserLLMKey, user.id)
    now = datetime.now(timezone.utc)
    if row is None:
        row = UserLLMKey(user_id=user.id, provider=body.provider, key_encrypted=encrypt_secret(key),
                         key_hint=mask_secret(key), model=body.model, created_at=now, updated_at=now)
        db.add(row)
    else:
        row.provider, row.key_encrypted, row.key_hint = body.provider, encrypt_secret(key), mask_secret(key)
        row.model, row.updated_at = body.model, now
    db.commit()
    db.refresh(row)
    return _out(row)


@router.delete("/llm-key", response_model=LlmKeyOut)
def delete_llm_key(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if is_demo(user):
        raise HTTPException(403, "The shared demo account cannot change keys")
    row = db.get(UserLLMKey, user.id)
    if row is not None:
        db.delete(row)
        db.commit()
    return LlmKeyOut(configured=False)


@router.post("/llm-key/test", response_model=LlmKeyTestOut)
def test_llm_key(body: LlmKeyIn, user: User = Depends(current_user)):
    return _probe(body.provider, body.api_key.strip(), body.model)


@router.post("/llm-key/server-test", response_model=LlmKeyTestOut)
def test_server_llm_key(user: User = Depends(current_user)):
    """Test the server-configured OpenAI credential without returning or logging it."""
    settings = get_settings()
    provider = (settings.llm_provider or "").strip().lower() or "openai"
    if provider != "openai":
        return LlmKeyTestOut(ok=False, message="Server-side provider is not configured for OpenAI")
    key = (settings.llm_api_key or "").strip() or (settings.openai_api_key or "").strip()
    if not key:
        return LlmKeyTestOut(ok=False, message="Server-side OpenAI API key is not configured")
    model = (settings.llm_model or "").strip() or (settings.openai_model or "").strip() or None
    return _probe("openai", key, model)


@router.get("/llm-key/defaults")
def llm_key_defaults():
    """Model names the UI offers per provider (server-side defaults, not a guess in the browser)."""
    return {"default_models": DEFAULT_MODELS, "models": CATALOG, "providers": list(CATALOG)}


@router.post("/llm-key/models", response_model=LlmKeyModelsOut)
def list_llm_models(body: LlmKeyModelsIn, user: User = Depends(current_user)):
    """The models this key can use, asked from the provider itself, so the dropdown is never stale.
    If the provider cannot be reached or rejects the key, the built-in list is returned with the reason."""
    provider, key = body.provider, body.api_key.strip()
    default = DEFAULT_MODELS[provider]
    try:
        live = model_catalog.fetch_live_models(provider, key, BASES[provider])
    except httpx.HTTPStatusError as exc:
        return LlmKeyModelsOut(models=model_catalog.merge(provider, None), default=default, live=False,
                               message="The provider rejected this key: " + _provider_message(exc.response))
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return LlmKeyModelsOut(models=model_catalog.merge(provider, None), default=default, live=False,
                               message="Could not reach the provider; showing the built-in list")
    return LlmKeyModelsOut(models=model_catalog.merge(provider, live), default=default, live=True)


@router.get("/llm-key/reveal", include_in_schema=False)
def reveal_llm_key(user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Deliberately not exposed: a stored key can never be read back, only replaced or removed.
    raise HTTPException(405, "Stored keys cannot be read back")
