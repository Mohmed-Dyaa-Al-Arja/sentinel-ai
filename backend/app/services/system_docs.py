"""Loads docs/SYSTEM-DOCS.md: the grounding text for the in-app assistant.

The file is the single source of truth for what the assistant may claim about the product.
It lives at the repo root (copied to /app/docs in the backend image) and can be overridden
with SYSTEM_DOCS_PATH.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

MAX_CHARS = 24_000  # keeps the prompt inside every provider's context window


def _candidates() -> list[Path]:
    root = Path(__file__).resolve().parents[3]  # repo root locally, /app in the image
    out = []
    env = os.environ.get("SYSTEM_DOCS_PATH", "").strip()
    if env:
        out.append(Path(env))
    out += [root / "docs" / "SYSTEM-DOCS.md", root / "SYSTEM-DOCS.md"]
    return out


@lru_cache(maxsize=1)
def load() -> str:
    for path in _candidates():
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if text:
            return text[:MAX_CHARS]
    return ""


def available() -> bool:
    return bool(load())


def clear_cache() -> None:
    load.cache_clear()
