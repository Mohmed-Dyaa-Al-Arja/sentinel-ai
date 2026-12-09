from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

LLMProvider = Literal["openai", "anthropic", "deepseek", "gemini"]
PROVIDERS: list[str] = ["openai", "anthropic", "deepseek", "gemini"]


class LlmKeyIn(BaseModel):
    provider: LLMProvider
    api_key: str = Field(min_length=8, max_length=400)
    model: str | None = Field(default=None, max_length=80)


class LlmKeyOut(BaseModel):
    configured: bool
    provider: str | None = None
    masked: str | None = None
    model: str | None = None
    updated_at: datetime | None = None
    available_providers: list[str] = PROVIDERS


class LlmKeyTestOut(BaseModel):
    ok: bool
    message: str
    latency_ms: int | None = None


class LlmKeyModelsIn(BaseModel):
    provider: LLMProvider
    api_key: str = Field(min_length=8, max_length=400)


class LlmModelOut(BaseModel):
    id: str
    label: str
    tier: str  # recommended | fast | best | other
    note: str = ""


class LlmKeyModelsOut(BaseModel):
    models: list[LlmModelOut]
    default: str
    live: bool  # true when the list came from the provider with this key
    message: str | None = None
