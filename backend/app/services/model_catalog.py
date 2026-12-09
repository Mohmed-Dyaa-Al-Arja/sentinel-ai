"""Models offered per provider, the default for each, and the fallback order.

Model IDs follow each provider's own current list (checked December 2026):
  Gemini    https://ai.google.dev/gemini-api/docs/pricing
  OpenAI    https://developers.openai.com/api/docs/models
  Anthropic https://platform.claude.com/docs/en/about-claude/models/overview

The defaults are chosen for this product's job (short security explanations and chat answers):
cheap and fast enough to run on every finding, strong enough to write a correct explanation, and,
for Gemini, available on the free tier. They are not the most capable model of each provider.
The UI also asks the provider for the live list with the user's own key, so a model released after
this file was written still shows up.
"""
from __future__ import annotations

import httpx

# tier: "recommended" (the default), "fast" (cheapest), "best" (most capable, costs more)
CATALOG: dict[str, list[dict]] = {
    "gemini": [
        {"id": "gemini-3.8-flash", "label": "Gemini 3.8 Flash", "tier": "recommended",
         "note": "Free tier, fast, good for explanations"},
        {"id": "gemini-3.6-flash", "label": "Gemini 3.6 Flash", "tier": "fast", "note": "Free tier"},
        {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite", "tier": "fast",
         "note": "Free tier, lightest, highest limits"},
        {"id": "gemini-3.1-flash-lite", "label": "Gemini 3.1 Flash-Lite", "tier": "fast", "note": "Free tier"},
        {"id": "gemini-4-argon", "label": "Gemini 4 Argon", "tier": "best", "note": "Paid only"},
    ],
    "openai": [
        {"id": "gpt-6.1-terra", "label": "GPT-6.1 Terra", "tier": "recommended",
         "note": "Fast and efficient, balanced cost"},
        {"id": "gpt-6-luna", "label": "GPT-6 Luna", "tier": "fast", "note": "Cheapest, high volume"},
        {"id": "gpt-6.2-sol", "label": "GPT-6.2 Sol", "tier": "best", "note": "More capable, costs more"},
        {"id": "gpt-6.2-astra", "label": "GPT-6.2 Astra", "tier": "best", "note": "Most capable, highest cost"},
    ],
    "anthropic": [
        {"id": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "tier": "recommended",
         "note": "Fastest and cheapest, enough for this job"},
        {"id": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "tier": "best",
         "note": "Stronger reasoning, costs more"},
        {"id": "claude-opus-5-5", "label": "Claude Opus 5.5", "tier": "best", "note": "Most capable of the three"},
    ],
    "deepseek": [
        {"id": "deepseek-chat", "label": "DeepSeek Chat", "tier": "recommended", "note": "General chat, low cost"},
        {"id": "deepseek-reasoner", "label": "DeepSeek Reasoner", "tier": "best", "note": "Slower, reasons step by step"},
    ],
}

DEFAULT_MODELS: dict[str, str] = {
    p: next(m["id"] for m in models if m["tier"] == "recommended") for p, models in CATALOG.items()
}

# What to try, in order, when the chosen model is overloaded (503), rate limited (429) or gone (404).
# The chosen model always goes first.
FALLBACKS: dict[str, list[str]] = {
    "gemini": ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
    "openai": ["gpt-6.1-terra", "gpt-6-luna"],
    "anthropic": ["claude-haiku-5-5", "claude-sonnet-5-5"],
    "deepseek": ["deepseek-chat"],
}

RETRYABLE_STATUS = frozenset({404, 429, 500, 502, 503, 504})


def chain(provider: str, model: str | None) -> list[str]:
    """The model asked for (or the default), followed by the fallbacks that are not the same model."""
    first = (model or "").strip() or DEFAULT_MODELS[provider]
    out = [first]
    for m in FALLBACKS.get(provider, []):
        if m not in out:
            out.append(m)
    return out


def with_fallback(provider: str, model: str | None, call):
    """Run call(model_id) on each model in the chain until one answers.

    Only provider-side trouble moves on to the next model (see RETRYABLE_STATUS). A bad key (401/403)
    or a bad request (400) is raised straight away, because another model would fail the same way.
    Returns (model_id_that_answered, result)."""
    last: httpx.HTTPStatusError | None = None
    for m in chain(provider, model):
        try:
            return m, call(m)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in RETRYABLE_STATUS:
                raise
            last = exc
    assert last is not None
    raise last


# ---- live model list, fetched with the user's own key -------------------------------------------

_SKIP = ("embed", "tts", "image", "audio", "live", "transcribe", "realtime", "moderation", "whisper", "dall",
         "search", "robotics", "computer-use", "aqa", "imagen", "veo", "omni", "translate", "customtools")


def _usable(model_id: str) -> bool:
    low = model_id.lower()
    return not any(s in low for s in _SKIP)


def fetch_live_models(provider: str, api_key: str, base: str) -> list[str]:
    """Chat-capable model IDs the provider says this key can use. Raises httpx errors to the caller."""
    with httpx.Client(timeout=15) as c:
        if provider in ("openai", "deepseek"):
            r = c.get(f"{base}/models", headers={"Authorization": f"Bearer {api_key}"})
            r.raise_for_status()
            ids = [m["id"] for m in r.json().get("data", [])]
            if provider == "openai":
                ids = [i for i in ids if i.startswith("gpt-") or (i[:1] == "o" and i[1:2].isdigit())]
        elif provider == "anthropic":
            r = c.get(f"{base}/v1/models", params={"limit": 100},
                      headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"})
            r.raise_for_status()
            ids = [m["id"] for m in r.json().get("data", []) if str(m.get("id", "")).startswith("claude-")]
        else:
            r = c.get(f"{base}/v1beta/models", params={"pageSize": 200}, headers={"x-goog-api-key": api_key})
            r.raise_for_status()
            ids = [m["name"].split("/", 1)[-1] for m in r.json().get("models", [])
                   if "generateContent" in m.get("supportedGenerationMethods", [])]
            ids = [i for i in ids if i.startswith("gemini-")]
    return [i for i in ids if _usable(i)]


def merge(provider: str, live: list[str] | None) -> list[dict]:
    """Curated entries first (so the recommended model is on top), then any other model the key can use.

    With a live list, a curated model the key cannot use is dropped. Without one (offline, bad key)
    the curated list is returned as it is."""
    curated = CATALOG[provider]
    if live is None:
        return [dict(m) for m in curated]
    liveset = set(live)
    out = [dict(m) for m in curated if m["id"] in liveset]
    known = {m["id"] for m in out}
    out += [{"id": i, "label": i, "tier": "other", "note": ""} for i in sorted(liveset - known)]
    return out or [dict(m) for m in curated]
