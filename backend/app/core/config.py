"""Environment-backed application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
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
    cors_origins: list[str] = ["http://localhost:5173"]
    database_url: SecretStr | None = None
    jwt_secret_key: SecretStr | None = None
    access_token_expire_minutes: int = Field(default=15, gt=0, le=1440)
    reservation_ttl_minutes: int = Field(default=20, gt=0, le=1440)
    product_asset_base_url: str | None = None

    @field_validator("cors_origins")
    @classmethod
    def require_explicit_cors_origins(cls, origins: list[str]) -> list[str]:
        """Reject a wildcard so an environment override cannot open CORS globally."""
        normalized_origins = [origin.strip() for origin in origins]
        if "*" in normalized_origins:
            raise ValueError("CORS origins must be explicit; '*' is not allowed.")
        return normalized_origins

    @field_validator("product_asset_base_url")
    @classmethod
    def validate_product_asset_base_url(cls, value: str | None) -> str | None:
        """Accept only a trusted absolute HTTP(S) base URL without credentials/query."""
        if value is None or not value.strip():
            return None
        normalized = value.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "PINKANT_PRODUCT_ASSET_BASE_URL must be an absolute HTTP(S) URL "
                "without credentials, query, or fragment."
            )
        return normalized

    @model_validator(mode="after")
    def require_https_asset_base_in_production(self) -> "Settings":
        if (
            self.environment == "production"
            and self.product_asset_base_url is not None
            and not self.product_asset_base_url.startswith("https://")
        ):
            raise ValueError("PINKANT_PRODUCT_ASSET_BASE_URL must use HTTPS in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return one settings instance for the current process."""
    return Settings()
