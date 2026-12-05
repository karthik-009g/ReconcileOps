"""Application settings with fail-closed live provider and budget gates."""
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url

from app.agent.pricing import is_placeholder_model, resolve_model_pricing
from app.core.logging import register_redacted_secret

ROOT = Path(__file__).resolve().parents[3]
TEST_DB = re.compile(r"reconcileops_test(?:_[a-z0-9]{1,24})?\Z", re.ASCII)
COST_PATTERN = re.compile(r"^(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,18})?$")


def database_allowed(app_env, name):
    return (name == "reconcileops_demo" if app_env == "development" else
            app_env == "test" and isinstance(name, str) and TEST_DB.fullmatch(name) is not None)


def _is_placeholder_secret(value: SecretStr | None) -> bool:
    if value is None:
        return True
    raw = value.get_secret_value().strip()
    if not raw:
        return True
    lowered = raw.casefold()
    return lowered.startswith(("replace-", "change-", "select-")) or lowered in {"disabled", "none", "null"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test"] = "development"
    database_url: SecretStr
    live_enabled: bool = False
    llm_mode: Literal["disabled", "fixed_live", "agent_live"] = "disabled"
    llm_provider: Literal["gemini", "groq"] | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: str = ""
    gemini_model_allowlist: Annotated[tuple[str, ...], NoDecode] = ()
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    groq_api_key: SecretStr | None = None
    groq_model: str = ""
    groq_model_allowlist: Annotated[tuple[str, ...], NoDecode] = ()
    llm_pricing_json: str = ""
    llm_pricing_file: Path | None = None
    provider_timeout_seconds: float = Field(default=10.0, gt=0, le=10.0)
    campaign_max_requests: int = Field(default=0, ge=0)
    campaign_max_input_tokens: int = Field(default=0, ge=0)
    campaign_max_output_tokens: int = Field(default=0, ge=0)
    campaign_max_cost_usd: str = "0"
    synthetic_data_authorized: bool = False
    prompt_version: str = "reconcileops-live-v1"
    jwt_secret: SecretStr | None = None
    jwt_issuer: str = "reconcileops-local"
    jwt_audience: str = "reconcileops-api"
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=900)

    @field_validator("llm_provider", mode="before")
    @classmethod
    def blank_provider_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("llm_pricing_file", mode="before")
    @classmethod
    def blank_path_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("gemini_api_key", "groq_api_key", mode="before")
    @classmethod
    def blank_secret_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("gemini_model_allowlist", "groq_model_allowlist", mode="before")
    @classmethod
    def parse_allowlist(cls, value: Any) -> tuple[str, ...]:
        if value is None:
            return ()
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return ()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("Model allowlist JSON must be a list")
                items = [str(item).strip() for item in parsed]
            else:
                items = [part.strip() for part in stripped.split(",")]
            return tuple(item for item in items if item)
        if isinstance(value, (list, tuple, set)):
            return tuple(str(item).strip() for item in value if str(item).strip())
        raise ValueError("Invalid model allowlist format")

    @field_validator("campaign_max_cost_usd")
    @classmethod
    def valid_cost_cap(cls, value: str) -> str:
        if COST_PATTERN.fullmatch(value) is None:
            raise ValueError("Invalid campaign_max_cost_usd format")
        return value

    @field_validator("gemini_base_url")
    @classmethod
    def valid_gemini_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not (
            cleaned.startswith("https://")
            or cleaned.startswith("http://127.0.0.1")
            or cleaned.startswith("http://localhost")
        ):
            raise ValueError("gemini_base_url must use https:// or local loopback")
        return cleaned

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

    @property
    def active_llm_model(self) -> str:
        if self.llm_provider == "gemini":
            return self.gemini_model.strip()
        if self.llm_provider == "groq":
            return self.groq_model.strip()
        return ""

    def has_provider_key(self, provider: str | None = None) -> bool:
        target = provider or self.llm_provider
        if target == "gemini":
            return not _is_placeholder_secret(self.gemini_api_key)
        if target == "groq":
            return not _is_placeholder_secret(self.groq_api_key)
        return False

    def provider_api_key(self, provider: str | None = None) -> str:
        target = provider or self.llm_provider
        secret = self.gemini_api_key if target == "gemini" else self.groq_api_key if target == "groq" else None
        if _is_placeholder_secret(secret):
            raise ValueError("Missing or placeholder provider API key")
        assert secret is not None
        return secret.get_secret_value().strip()

    @model_validator(mode="after")
    def validate_live_configuration(self) -> "Settings":
        if not self.live_enabled:
            if self.llm_mode != "disabled":
                raise ValueError("LLM_MODE must be 'disabled' when LIVE_ENABLED is false")
            return self
        if self.llm_mode not in {"fixed_live", "agent_live"}:
            raise ValueError("LLM_MODE must be 'fixed_live' or 'agent_live' when LIVE_ENABLED is true")
        if self.llm_provider not in {"gemini", "groq"}:
            raise ValueError("LLM_PROVIDER must be 'gemini' or 'groq' when LIVE_ENABLED is true")
        model = self.active_llm_model
        if is_placeholder_model(model):
            raise ValueError("Explicit non-placeholder provider model is required when LIVE_ENABLED is true")
        resolve_model_pricing(self, self.llm_provider, model)
        if (
            self.campaign_max_requests <= 0
            or self.campaign_max_input_tokens <= 0
            or self.campaign_max_output_tokens <= 0
            or Decimal(self.campaign_max_cost_usd) <= 0
        ):
            raise ValueError("Positive campaign request, token, and USD caps are required when LIVE_ENABLED is true")
        if self.synthetic_data_authorized is not True:
            raise ValueError("SYNTHETIC_DATA_AUTHORIZED must be true when LIVE_ENABLED is true")
        if not (0 < self.provider_timeout_seconds <= 10.0):
            raise ValueError("PROVIDER_TIMEOUT_SECONDS must be in (0, 10.0]")
        return self

    def validate_database_scope(self) -> None:
        url = make_url(self.database_url.get_secret_value())
        if not database_allowed(self.app_env, url.database):
            raise ValueError("Database name does not match application environment")

    def validate_startup(self, *, require_provider_key: bool = True) -> None:
        self.validate_live_configuration()
        for secret in (self.jwt_secret, self.gemini_api_key, self.groq_api_key):
            register_redacted_secret(secret)
        if self.live_enabled and require_provider_key and not self.has_provider_key(self.llm_provider):
            raise ValueError("Provider API key is required for live execution")
