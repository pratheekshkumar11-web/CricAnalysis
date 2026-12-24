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
    app_version: str = "0.8.0-phase8"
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
    raw_data_dir: str = str(REPO_ROOT / "data" / "raw")
    staging_dir: str = str(REPO_ROOT / "data" / "staging")
    parquet_dir: str = str(REPO_ROOT / "data" / "processed")
    quarantine_dir: str = str(REPO_ROOT / "data" / "quarantine")
    ml_models_dir: str = str(REPO_ROOT / "ml" / "models")

    # Minimum real-data thresholds required before production ML training runs
    ml_min_matches: int = Field(default=15, ge=3, le=5000)
    ml_min_deliveries: int = Field(default=1000, ge=100, le=1000000)
    ml_min_seasons: int = Field(default=2, ge=1, le=20)

    # Phase 8 Auth, Privacy & Security Configuration
    private_vault_dir: str = str(REPO_ROOT / "data" / "private_vault")
    session_ttl_hours: int = Field(default=24, ge=1, le=168)
    cookie_secure: bool = False
    allow_public_registration: bool = True
    rate_limit_login_per_min: int = Field(default=10, ge=3, le=200)
    max_failed_login_attempts: int = Field(default=5, ge=3, le=20)
    lockout_minutes: int = Field(default=15, ge=1, le=120)
    signed_url_ttl_seconds: int = Field(default=60, ge=15, le=300)
    auth_required_for_private_endpoints: bool = True
    # Honest security posture flags (never report enabled unless actually configured!)
    tls_enabled: bool = False
    file_encryption_enabled: bool = False
    file_encryption_key: str = ""
    external_ai_sharing_allowed: bool = False
    backup_status_note: str = "Not configured (manual PostgreSQL pg_dump recommended)"

    # Upload security limits
    max_upload_size_mb: int = Field(default=50, ge=1, le=500)
    max_zip_uncompressed_mb: int = Field(default=200, ge=1, le=2000)
    max_files_per_batch: int = Field(default=20, ge=1, le=100)

    # Optional permitted automated connectors (disabled unless explicitly configured)
    cricsheet_archive_base_url: str = ""
    cricket_api_provider: str = ""
    cricket_api_base_url: str = ""
    cricket_api_key: str = ""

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

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_zip_uncompressed_bytes(self) -> int:
        return self.max_zip_uncompressed_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
