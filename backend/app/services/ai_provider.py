"""Provider adapter layer. Provider credentials are passed per request and never logged."""
from dataclasses import dataclass

import httpx

from app.api.v1.endpoints.settings import BASES
from app.services.model_catalog import RETRYABLE_STATUS, chain, with_fallback


@dataclass(frozen=True)
class ProviderResult:
    text: str
    provider: str
    model: str


class LLMProviderError(RuntimeError):
    pass


class LLMProvider:
    supported = ("gemini", "openai", "anthropic", "deepseek")

    def complete(self, provider: str, api_key: str, model: str | None, system: str, messages: list[dict],
                 max_tokens: int = 4096) -> ProviderResult:
        provider = provider.strip().lower()
        if provider not in self.supported:
            raise LLMProviderError(f"Unsupported LLM provider: {provider}")
        base = BASES[provider]

        def call(model_id: str) -> str:
            with httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
                if provider in ("openai", "deepseek"):
                    payload = [{"role": "system", "content": system}, *messages]
                    response = client.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {api_key}"},
                                           json={"model": model_id, "max_tokens": max_tokens, "messages": payload})
                    response.raise_for_status()
                    return response.json()["choices"][0]["message"]["content"]
                if provider == "anthropic":
                    response = client.post(f"{base}/v1/messages", headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                                           json={"model": model_id, "max_tokens": max_tokens, "system": system, "messages": messages})
                    response.raise_for_status()
                    return "".join(x.get("text", "") for x in response.json().get("content", []) if x.get("type") == "text")
                contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in messages]
                response = client.post(f"{base}/v1beta/models/{model_id}:generateContent", headers={"x-goog-api-key": api_key},
                                       json={"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                                             "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.2}})
                response.raise_for_status()
                return "".join(p.get("text", "") for p in response.json()["candidates"][0]["content"]["parts"])

        try:
            # an overloaded (503), rate-limited (429) or retired (404) model moves on to the next one
            model, text = with_fallback(provider, model, call)
        except httpx.HTTPStatusError as exc:
            # Avoid exposing provider response bodies that could contain request metadata or secrets.
            raise LLMProviderError(f"{provider} returned HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMProviderError(f"Could not complete the request with {provider}") from exc
        text = str(text or "").strip()
        if not text:
            raise LLMProviderError(f"{provider} returned an empty response")
        return ProviderResult(text=text, provider=provider, model=model)


    def stream(self, provider: str, api_key: str, model: str | None, system: str, messages: list[dict]):
        """Yield provider-generated text deltas. Uses native streaming APIs, not simulated chunks."""
        import json
        provider = provider.strip().lower()
        if provider not in self.supported:
            raise LLMProviderError(f"Unsupported LLM provider: {provider}")
        base = BASES[provider]

        def run(model: str):
            with httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
                if provider in ("openai", "deepseek"):
                    payload = [{"role": "system", "content": system}, *messages]
                    with client.stream("POST", f"{base}/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        json={"model": model, "stream": True, "max_tokens": 4096, "messages": payload}) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if data == "[DONE]":
                                break
                            try:
                                delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
                            except (ValueError, KeyError, IndexError, TypeError):
                                continue
                            if delta:
                                yield str(delta)
                elif provider == "anthropic":
                    with client.stream("POST", f"{base}/v1/messages",
                        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                        json={"model": model, "max_tokens": 4096, "stream": True,
                              "system": system, "messages": messages}) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if not line.startswith("data:"):
                                continue
                            try:
                                event = json.loads(line[5:].strip())
                                if event.get("type") == "content_block_delta":
                                    delta = event.get("delta", {}).get("text")
                                    if delta:
                                        yield str(delta)
                            except (ValueError, TypeError):
                                continue
                else:
                    url = f"{base}/v1beta/models/{model}:streamGenerateContent?alt=sse"
                    contents = [{"role": "user" if m["role"] == "user" else "model",
                                 "parts": [{"text": m["content"]}]} for m in messages]
                    with client.stream("POST", url, headers={"x-goog-api-key": api_key},
                        json={"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                              "generationConfig": {"maxOutputTokens": 4096, "temperature": 0.2}}) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if not line.startswith("data:"):
                                continue
                            try:
                                payload = json.loads(line[5:].strip())
                                parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                                for part in parts:
                                    if part.get("text"):
                                        yield str(part["text"])
                            except (ValueError, KeyError, IndexError, TypeError):
                                continue

        started = False
        models = chain(provider, model)
        for position, candidate in enumerate(models):
            try:
                for piece in run(candidate):
                    started = True
                    yield piece
                return
            except httpx.HTTPStatusError as exc:
                # fall back only if nothing was sent to the user yet and the failure is the provider's busy/gone kind
                if started or exc.response.status_code not in RETRYABLE_STATUS or position == len(models) - 1:
                    raise LLMProviderError(f"{provider} returned HTTP {exc.response.status_code}") from exc
            except httpx.HTTPError as exc:
                raise LLMProviderError(f"Could not stream from {provider}") from exc


llm_provider = LLMProvider()
