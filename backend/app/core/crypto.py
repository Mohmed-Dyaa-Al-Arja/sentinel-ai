"""Symmetric encryption for user-supplied LLM API keys.

Keys are encrypted at rest with Fernet, using a key derived from JWT_SECRET so
no extra secret has to be configured. A key is never logged, never returned in
full, and only decrypted at the moment a scan is handed to the agent.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _fernet() -> Fernet:
    digest = hashlib.sha256(("sentinel-llm-key:" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(token: str) -> str | None:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def mask_secret(value: str) -> str:
    """Safe display form: provider prefix plus last four characters."""
    v = (value or "").strip()
    if len(v) <= 10:
        return "••••••••"
    return f"{v[:3]}…{v[-4:]}"
