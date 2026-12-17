"""Environment-backed application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Environment-backed runtime settings; secrets use Pydantic SecretStr."""

    model_config = SettingsConfigDict(
        env_prefix="PINKANT_",
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PinkAnt API"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: SecretStr | None = None
    jwt_secret_key: SecretStr | None = None
    access_token_expire_minutes: int = Field(default=15, gt=0, le=1440)
    cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("cors_origins")
    @classmethod
    def require_explicit_cors_origins(cls, origins: list[str]) -> list[str]:
        """Reject a wildcard so an environment override cannot open CORS globally."""
        normalized_origins = [origin.strip() for origin in origins]
        if "*" in normalized_origins:
            raise ValueError("CORS origins must be explicit; '*' is not allowed.")
        return normalized_origins


@lru_cache
def get_settings() -> Settings:
    """Return one settings instance for the current process."""
    return Settings()
