"""Validated environment configuration."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    environment: str = "dev"
    debug: bool = False
    database_url: str = "sqlite+aiosqlite:///./triager.sqlite3"
    default_provider: str = "openrouter"
    default_model: str = "openrouter/free"
    groq_model: str = "openai/gpt-oss-20b"
    llm_timeout_seconds: float = Field(default=60, gt=0, le=300)
    max_cost_per_case_usd: float = Field(default=0.05, ge=0)
    encryption_key: str = ""
    vault_ttl_hours: int = Field(default=72, ge=1)
    max_case_chars: int = Field(default=8000, ge=100, le=100_000)
    prompt_version: str = "v3"
    policy_packs: str = "global,us,uk,eu"
    bootstrap_api_key: str = ""
    rate_limit_per_minute: int = Field(default=120, ge=1)
    cors_origins: str = "http://localhost:8001,http://127.0.0.1:8001"

    @property
    def configured_policy_packs(self) -> list[str]:
        return [pack.strip().lower() for pack in self.policy_packs.split(",") if pack.strip()]

    @property
    def configured_cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
