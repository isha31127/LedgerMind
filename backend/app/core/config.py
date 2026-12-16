
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[3]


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

    groq_api_key: SecretStr | None = None
    groq_model: str | None = None
    alpha_vantage_api_key: SecretStr | None = None

    statement_upload_dir: Path = Field(
        default=BACKEND_DIR / "storage" / "statements"
    )
    max_statement_file_size_bytes: int = Field(
        default=10 * 1024 * 1024,
        gt=0,
    )
    enable_metrics_endpoint: bool = True
    metrics_require_auth: bool = False
    metrics_auth_token: SecretStr | None = None

    @field_validator("statement_upload_dir")
    @classmethod
    def resolve_statement_upload_dir(cls, value: Path) -> Path:
        """Resolve relative upload directories against BACKEND_DIR."""
        if not str(value).strip():
            raise ValueError("STATEMENT_UPLOAD_DIR must not be empty.")
        if not value.is_absolute():
            return (BACKEND_DIR / value).resolve()
        return value.resolve()

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: SecretStr) -> SecretStr:
        """Ensure JWT_SECRET_KEY is not blank or whitespace-only."""
        if not value.get_secret_value().strip():
            raise ValueError("JWT_SECRET_KEY must not be empty.")
        return value

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
