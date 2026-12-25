from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite+aiosqlite:///{(PROJECT_ROOT / 'twiggy_genie.db').as_posix()}"
    jwt_secret: str = "twiggy-genie-dev-secret-change-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # LLM settings: "groq", "openrouter", "gemini_api" (AI Studio API key), or "vertex_ai" (GCP Service Account)
    llm_provider: str = "groq"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct"
    llm_base_url: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gcp_project_id: str = ""
    gcp_location: str = "us-central1"
    google_application_credentials_json: str = ""
    llm_fallback_provider: str = ""
    llm_fallback_model: str = ""
    chat_turn_timeout_seconds: float = 60.0

    # Runtime & guardrails
    cors_origins: str = "*"
    order_sim_step_seconds: int = 15
    eval_rate_limit_per_minute: int = 600
    auth_rate_limit_per_minute: int = 120
    chat_rate_limit_per_minute: int = 120
    enable_rate_limit: bool = True
    dataset_dir: str = str(PROJECT_ROOT / "dataset")

    @property
    def dataset_path(self) -> Path:
        p = Path(self.dataset_dir)
        return p if p.is_absolute() else (PROJECT_ROOT / p)


@lru_cache
def get_settings() -> Settings:
    return Settings()
