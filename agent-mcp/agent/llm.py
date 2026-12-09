"""Optional LLM, OFF by default (the rule-based agent is the default). Select with LLM_PROVIDER:
openai | anthropic | deepseek | gemini, plus that provider's API key.
Only sanitized metadata is sent (never source code or secret values).
The LLM may only rewrite explanations; it never supplies severities, CVEs or CVSS."""
import contextvars
import os
from pathlib import Path

import httpx

# Per-run credentials supplied by the backend for the user who started the scan.
# Held in memory for the duration of that run only: never written to disk, never logged.
_RUN = contextvars.ContextVar("sentinel_llm_run", default=None)
# Last provider error, worded by the provider itself (e.g. Google's "model not found"),
# so a wrong model name is visible instead of a generic failure. Never holds the key.
_ERROR = contextvars.ContextVar("sentinel_llm_error", default=None)


def set_run_credentials(provider, api_key, model=None):
    if provider in PROVIDERS and api_key:
        _RUN.set({"provider": provider, "api_key": api_key, "model": model or None})
    else:
        _RUN.set(None)


def clear_run_credentials():
    _RUN.set(None)

# provider -> (key env, model env, default model, base url env, default base url)
PROVIDERS = {
    "openai": ("OPENAI_API_KEY", "OPENAI_MODEL", "gpt-6.1-terra", "OPENAI_BASE_URL", "https://api.openai.com/v1"),
    "deepseek": ("DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "deepseek-chat", "DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    "anthropic": ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "claude-haiku-5-5", "ANTHROPIC_BASE_URL", "https://api.anthropic.com"),
    # Model names follow each provider's current list. Keep in step with backend/app/services/model_catalog.py.
    "gemini": ("GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.8-flash", "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com"),
}


# Tried in order after the chosen model when it is overloaded (503), rate limited (429) or gone (404).
FALLBACKS = {
    "openai": ["gpt-6.1-terra", "gpt-6-luna"],
    "deepseek": ["deepseek-chat"],
    "anthropic": ["claude-haiku-5-5", "claude-sonnet-5-5"],
    "gemini": ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
}
_RETRYABLE = {404, 429, 500, 502, 503, 504}


def last_error() -> str | None:
    return _ERROR.get()


def clear_error() -> None:
    _ERROR.set(None)


def _provider_message(r) -> str:
    try:
        body = r.json()
    except ValueError:
        return f"HTTP {r.status_code}: {(r.text or '')[:200]}"
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        return f"HTTP {r.status_code}: {str(err.get('message') or err.get('status') or '')[:280]}"
    if isinstance(err, str):
        return f"HTTP {r.status_code}: {err[:280]}"
    return f"HTTP {r.status_code}: {str(body)[:200]}"


def provider() -> str | None:
    run = _RUN.get()
    if run:
        return run["provider"]
    p = os.environ.get("LLM_PROVIDER", "").strip().lower()
    return p if p in PROVIDERS and os.environ.get(PROVIDERS[p][0]) else None


def enabled() -> bool:
    return provider() is not None


def complete(system: str, user: str, timeout: int = 40) -> str | None:
    """Return text, or None (caller falls back to deterministic output). Errors never leak keys."""
    p = provider()
    if not p:
        return None
    clear_error()
    key_env, model_env, model, base_env, base = PROVIDERS[p]
    # env is optional: a per-run key supplied by the backend needs no env var at all
    key, model = os.environ.get(key_env, ""), os.environ.get(model_env, model)
    base = os.environ.get(base_env, base).rstrip("/")
    run = _RUN.get()
    if run and run["provider"] == p:
        key, model = run["api_key"] or key, (run.get("model") or model)
    models = [model] + [m for m in FALLBACKS.get(p, []) if m != model]

    def call(m: str) -> str:
        if p in ("openai", "deepseek"):
            r = httpx.post(f"{base}/chat/completions", timeout=timeout, headers={"Authorization": f"Bearer {key}"},
                           json={"model": m, "temperature": 0.2,
                                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        if p == "anthropic":
            r = httpx.post(f"{base}/v1/messages", timeout=timeout,
                           headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                           json={"model": m, "max_tokens": 600, "system": system,
                                 "messages": [{"role": "user", "content": user}]})
            r.raise_for_status()
            return "".join(x.get("text", "") for x in r.json()["content"]).strip()
        r = httpx.post(f"{base}/v1beta/models/{m}:generateContent", timeout=timeout, headers={"x-goog-api-key": key},
                       json={"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"parts": [{"text": user}]}]})
        r.raise_for_status()
        return "".join(x.get("text", "") for x in r.json()["candidates"][0]["content"]["parts"]).strip()

    try:
        for i, m in enumerate(models):
            try:
                return call(m)
            except httpx.HTTPStatusError as e:
                if e.response.status_code not in _RETRYABLE or i == len(models) - 1:
                    raise
    except httpx.HTTPStatusError as e:
        _ERROR.set(f"{p}: " + _provider_message(e.response))
        return None
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        _ERROR.set(f"{p}: {type(e).__name__}")
        return None


def prompt(name: str) -> str:
    return (Path(__file__).parent / "prompts" / name).read_text()
