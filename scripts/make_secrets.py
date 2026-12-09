"""Print fresh secrets to paste into .env on the server. Nothing is written to disk."""
import secrets

for name in ("JWT_SECRET", "AGENT_API_KEY", "POSTGRES_PASSWORD", "ADMIN_PASSWORD"):
    print(f"{name}={secrets.token_urlsafe(32)}")
