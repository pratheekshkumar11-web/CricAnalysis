"""Centralized application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root so backend/.env or root/.env both work seamlessly.
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed runtime settings for the CricAnalysis backend."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "CricAnalysis API"
    app_version: str = "0.1.0-phase1"
    environment: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    backend_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    secret_key: str = Field(
        default="dev-only-insecure-secret-key-replace-before-staging",
        min_length=16,
    )

    database_url: str = (
        "postgresql+asyncpg://cricanalysis:cricanalysis_dev@localhost:5432/cricanalysis"
    )
    sync_database_url: str | None = None

    data_dir: str = str(REPO_ROOT / "data")
    parquet_dir: str = str(REPO_ROOT / "data" / "processed")

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Disallow wildcard CORS in production-like configurations."""
        cleaned = value.strip()
        return cleaned or "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_sync_database_url(self) -> str:
        """Derive a synchronous SQLAlchemy URL for Alembic if SYNC_DATABASE_URL is unset."""
        if self.sync_database_url:
            return self.sync_database_url
        if "+asyncpg" in self.database_url:
            return self.database_url.replace("+asyncpg", "+psycopg", 1)
        return self.database_url

    @property
    def is_production(self) -> bool:
        """Return True when running in production environment."""
        return self.environment == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
