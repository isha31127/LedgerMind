from pathlib import Path
from typing import Literal

from pydantic import SecretStr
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

    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "ledgermind"
    database_user: str = ""
    database_password: SecretStr = SecretStr("")

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()