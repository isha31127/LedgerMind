from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "LedgerMind"
    app_env: Literal[
        "development",
        "testing",
        "staging",
        "production",
    ] = "development"

    database_url: SecretStr
    test_database_url: SecretStr | None = None

    jwt_secret_key: SecretStr
    jwt_algorithm: str = Field(default="HS256", min_length=1)
    access_token_expire_minutes: int = Field(default=30, gt=0)

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: SecretStr) -> SecretStr:
        """Ensure JWT_SECRET_KEY is not blank or whitespace-only."""
        if not value.get_secret_value().strip():
            raise ValueError("JWT_SECRET_KEY must not be empty.")
        return value

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
