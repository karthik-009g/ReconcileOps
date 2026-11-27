"""Bootstrap settings. No external provider or financial operation is enabled."""
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[3]
TEST_DB = re.compile(r"reconcileops_test(?:_[a-z0-9]{1,24})?\Z",re.ASCII)


def database_allowed(app_env, name):
    return (name=="reconcileops_demo" if app_env=="development" else
            app_env=="test" and isinstance(name,str) and TEST_DB.fullmatch(name) is not None)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test"] = "development"
    database_url: SecretStr
    live_enabled: bool = False
    jwt_secret: SecretStr | None = None
    jwt_issuer: str = "reconcileops-local"
    jwt_audience: str = "reconcileops-api"
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=900)

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
        except Exception:
            raise ValueError("Invalid database configuration") from None
        if url.drivername != "postgresql+psycopg" or not url.database or not url.host:
            raise ValueError("Explicit PostgreSQL psycopg database required")
        return value

    @field_validator("live_enabled")
    @classmethod
    def prohibit_live_bootstrap(cls, value: bool) -> bool:
        if value:
            raise ValueError("LIVE unavailable in bootstrap")
        return value

    def validate_database_scope(self) -> None:
        url = make_url(self.database_url.get_secret_value())
        if not database_allowed(self.app_env,url.database):
            raise ValueError("Database name does not match application environment")
