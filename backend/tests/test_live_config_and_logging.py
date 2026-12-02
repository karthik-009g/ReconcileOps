"""Fail-closed live config, editable pricing catalog, and structlog redaction tests."""
import io
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.agent.pricing import estimate_input_tokens_bound, resolve_model_pricing
from app.core.config import Settings
from app.core.logging import (
    clear_log_context,
    clear_registered_secrets,
    configure_logging,
    get_logger,
    register_redacted_secret,
)

DB_URL = "postgresql+psycopg://reconcileops:secretpass@localhost/reconcileops_test"
FAKE_GEMINI_KEY = "AIza" + "SyDummyConfigKey1234567890123456789012"
FAKE_GROQ_KEY = "g" + "sk_" + "DummyConfigKey1234567890123456789012345"
FAKE_OPENAI_KEY = "sk-" + "DummyOpenAIKey1234567890123456789012345"
FAKE_MODEL = "gemini-test-model-001"


def _valid_pricing(bounds_verified: bool = True) -> str:
    return json.dumps({
        "gemini": {
            FAKE_MODEL: {
                "input_per_million_usd": "0.15",
                "output_per_million_usd": "0.60",
                "context_tokens": 32768,
                "bounds_verified": bounds_verified,
            }
        }
    })


def _base_live_kwargs() -> dict:
    return dict(
        _env_file=None,
        app_env="test",
        database_url=DB_URL,
        live_enabled=True,
        llm_mode="agent_live",
        llm_provider="gemini",
        gemini_api_key=FAKE_GEMINI_KEY,
        gemini_model=FAKE_MODEL,
        gemini_model_allowlist=(FAKE_MODEL,),
        llm_pricing_json=_valid_pricing(True),
        provider_timeout_seconds=10.0,
        campaign_max_requests=5,
        campaign_max_input_tokens=10000,
        campaign_max_output_tokens=2000,
        campaign_max_cost_usd="0.50",
        synthetic_data_authorized=True,
    )


def test_default_settings_keep_live_disabled() -> None:
    s = Settings(_env_file=None, app_env="test", database_url=DB_URL)
    assert s.live_enabled is False
    assert s.llm_mode == "disabled"
    assert s.llm_provider is None
    assert s.synthetic_data_authorized is False
    assert s.campaign_max_requests == 0


@pytest.mark.parametrize("override", [
    {"llm_mode": "disabled"},
    {"llm_provider": None},
    {"gemini_model": "select-verified-tool-capable-model"},
    {"gemini_model_allowlist": ()},
    {"llm_pricing_json": _valid_pricing(False)},
    {"llm_pricing_json": ""},
    {"campaign_max_requests": 0},
    {"campaign_max_input_tokens": 0},
    {"campaign_max_output_tokens": 0},
    {"campaign_max_cost_usd": "0"},
    {"synthetic_data_authorized": False},
    {"provider_timeout_seconds": 10.5},
    {"provider_timeout_seconds": 0},
])
def test_live_config_fails_closed_on_missing_prerequisite(override: dict) -> None:
    kwargs = _base_live_kwargs() | override
    with pytest.raises(ValidationError):
        Settings(**kwargs)


def test_api_key_alone_does_not_authorize_live_and_worker_requires_key() -> None:
    # API key alone with live_enabled=False does not enable live mode.
    s_off = Settings(_env_file=None, app_env="test", database_url=DB_URL, gemini_api_key=FAKE_GEMINI_KEY)
    assert s_off.live_enabled is False
    assert s_off.llm_mode == "disabled"

    # Valid live config without provider key passes API startup (require_provider_key=False)
    # but fails closed on worker startup (require_provider_key=True).
    kwargs = _base_live_kwargs()
    kwargs["gemini_api_key"] = None
    s_no_key = Settings(**kwargs)
    s_no_key.validate_startup(require_provider_key=False)
    with pytest.raises(ValueError, match="API key"):
        s_no_key.validate_startup(require_provider_key=True)


def test_pricing_file_resolution_and_token_upper_bound(tmp_path: Path) -> None:
    pricing_file = tmp_path / "pricing.json"
    pricing_file.write_text(_valid_pricing(True), encoding="utf-8")
    kwargs = _base_live_kwargs()
    kwargs["llm_pricing_json"] = ""
    kwargs["llm_pricing_file"] = pricing_file
    s = Settings(**kwargs)
    spec = resolve_model_pricing(s, "gemini", FAKE_MODEL)
    assert spec.bounds_verified is True
    assert spec.context_tokens == 32768
    assert estimate_input_tokens_bound("hello") == len(b"hello") + 64


def test_structlog_redacts_secrets_and_raw_notes_while_preserving_token_counts() -> None:
    buf = io.StringIO()
    clear_registered_secrets()
    clear_log_context()
    register_redacted_secret("custom-secret-value-9999")
    configure_logging(stream=buf)
    log = get_logger("test.redaction")
    log.info(
        "model_request_done",
        correlation_id="corr-123",
        job_id="job-456",
        provider="gemini",
        model=FAKE_MODEL,
        input_tokens=321,
        output_tokens=64,
        elapsed_ms=140,
        status="OK",
        authorization=f"Bearer {FAKE_GROQ_KEY}",
        cookie="session=abc123",
        raw_evidence={"note_text": "Sensitive operational note RSV-1", "text": "raw note"},
        detail=f"leak {FAKE_GEMINI_KEY} and {FAKE_OPENAI_KEY} and {DB_URL} and ?key=secret123&x=1",
        custom="custom-secret-value-9999",
    )
    clear_registered_secrets()
    raw_line = buf.getvalue().strip()
    record = json.loads(raw_line)
    assert record["input_tokens"] == 321
    assert record["output_tokens"] == 64
    assert record["correlation_id"] == "corr-123"
    assert record["elapsed_ms"] == 140
    assert record["authorization"] == "[REDACTED]"
    assert record["cookie"] == "[REDACTED]"
    assert record["raw_evidence"] == "[REDACTED]"
    for forbidden in (
        FAKE_GEMINI_KEY,
        FAKE_GROQ_KEY,
        FAKE_OPENAI_KEY,
        "secretpass",
        "Sensitive operational note",
        "custom-secret-value-9999",
        "secret123",
    ):
        assert forbidden not in raw_line
