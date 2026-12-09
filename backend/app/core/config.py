from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./sentinel.db"
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    agent_url: str = ""
    agent_api_key: str = ""
    security_tools_dir: str = ""  # path to security-tools/ (default: ../security-tools next to backend/)
    agent_timeout_seconds: int = 300
    storage_dir: str = "./storage"
    max_upload_mb: int = 512
    max_unzipped_mb: int = 1024
    max_zip_files: int = 20000
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    # Google sign-in (SSO). Both id and secret must be set for the buttons to work.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    frontend_url: str = "http://localhost:5173"
    # optional server-wide LLM provider, used when a user has not saved a personal key
    llm_provider: str = ""  # openai | anthropic | deepseek | gemini
    llm_api_key: str = ""
    llm_model: str = ""
    # Provider-specific server key. Kept separate from the generic LLM_API_KEY
    # so existing deployments remain compatible while Docker can pass OPENAI_API_KEY.
    openai_api_key: str = ""
    openai_model: str = ""
    # optional seeded admin, created at startup when both are set (never stored in the repo)
    admin_email: str = ""
    admin_password: str = ""
    demo_email: str = ""
    demo_password: str = ""

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
