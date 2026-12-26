"""Application settings, read from environment variables or a local .env file."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    mongodb_url: SecretStr = SecretStr("mongodb://localhost:27017")
    database_name: str = "image_moderation"

    # The first admin token. The API stores only its hash and never logs it.
    admin_token: SecretStr | None = None

    # Comma-separated list of browser origins that may call the API.
    cors_origins: str = "http://localhost:3000"

    max_image_size_mb: int = Field(default=10, gt=0)
    max_image_pixels: int = Field(default=40_000_000, gt=0)
    risk_threshold: float = Field(default=0.6, ge=0, le=1)

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
