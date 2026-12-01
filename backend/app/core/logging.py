"""Structured JSON operational logging with strict secret and payload redaction."""
import logging
import re
import sys
from collections.abc import Mapping
from threading import Lock
from typing import Any, TextIO

import structlog
from pydantic import SecretStr

SAFE_ALLOWLIST_KEYS = frozenset({
    "action",
    "app_env",
    "attempt",
    "budget_consumed",
    "case_id",
    "context_tokens",
    "correlation_id",
    "elapsed_ms",
    "error_code",
    "event",
    "http_status",
    "input_tokens",
    "job_id",
    "level",
    "live_enabled",
    "llm_mode",
    "logger",
    "max_output_tokens",
    "method",
    "mode",
    "model",
    "output_tokens",
    "path",
    "provider",
    "provider_request_id",
    "repairs_used",
    "status",
    "swept_count",
    "timestamp",
    "total_tokens",
    "transport_mode",
})

SENSITIVE_KEY_SUBSTRINGS = (
    "authorization",
    "cookie",
    "set-cookie",
    "x-goog-api-key",
    "x-api-key",
    "api_key",
    "apikey",
    "gemini_api_key",
    "groq_api_key",
    "jwt_secret",
    "csrf_secret",
    "database_url",
    "password",
    "secret",
    "token",
    "raw_payload",
    "raw_evidence",
    "note_text",
    "messages",
    "prompt",
    "response_body",
    "raw_request",
    "raw_response",
    "text",
    "description",
)

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED]"),
    (re.compile(r"gsk_[A-Za-z0-9]{20,}"), "[REDACTED]"),
    (re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{20,}"), "[REDACTED]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "[REDACTED]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED]"),
    (re.compile(r"-----BEGIN [^-]+ PRIVATE KEY-----"), "[REDACTED]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+=*"), "Bearer [REDACTED]"),
    (re.compile(r"postgresql(?:\+[a-z0-9_]+)?://[^:@\s]+:[^@\s]+@[^\s\"']+"), "[REDACTED_DB_URL]"),
    (re.compile(r"([?&](?:key|api_key|token)=)[^&\s\"']+"), r"\1[REDACTED]"),
)

_RUNTIME_SECRETS_LOCK = Lock()
_RUNTIME_SECRETS: set[str] = set()


def register_redacted_secret(secret: str | SecretStr | None) -> None:
    if secret is None:
        return
    raw = secret.get_secret_value() if isinstance(secret, SecretStr) else secret
    if not isinstance(raw, str):
        return
    cleaned = raw.strip()
    if len(cleaned) >= 8:
        with _RUNTIME_SECRETS_LOCK:
            _RUNTIME_SECRETS.add(cleaned)


def clear_registered_secrets() -> None:
    with _RUNTIME_SECRETS_LOCK:
        _RUNTIME_SECRETS.clear()


def _is_sensitive_key(key: str) -> bool:
    lowered = key.casefold()
    if lowered in SAFE_ALLOWLIST_KEYS:
        return False
    return any(sub in lowered for sub in SENSITIVE_KEY_SUBSTRINGS)


def redact_string(value: str, extra_secrets: tuple[str, ...] = ()) -> str:
    out = value
    with _RUNTIME_SECRETS_LOCK:
        known = tuple(sorted(_RUNTIME_SECRETS | {s for s in extra_secrets if s and len(s) >= 8}, key=len, reverse=True))
    for secret in known:
        if secret in out:
            out = out.replace(secret, "[REDACTED]")
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def redact_value(value: Any, *, key_name: str | None = None, extra_secrets: tuple[str, ...] = ()) -> Any:
    if key_name is not None and _is_sensitive_key(key_name):
        return "[REDACTED]"
    if isinstance(value, SecretStr):
        return "[REDACTED]"
    if value is None or type(value) in (bool, int):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, str):
        return redact_string(value, extra_secrets=extra_secrets)
    if isinstance(value, Mapping):
        return {
            str(k): redact_value(v, key_name=str(k), extra_secrets=extra_secrets)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_value(item, extra_secrets=extra_secrets) for item in value]
    return redact_string(str(value), extra_secrets=extra_secrets)


def redact_event_dict(
    _logger: Any,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    return {
        str(k): redact_value(v, key_name=str(k))
        for k, v in event_dict.items()
    }


def configure_logging(*, level: int = logging.INFO, stream: TextIO | None = None) -> None:
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_event_dict,
        structlog.processors.JSONRenderer(sort_keys=True),
    ]
    target = stream if stream is not None else sys.stderr
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=target),
        cache_logger_on_first_use=False,
    )
    for noisy in ("httpx", "httpcore", "groq", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str = "reconcileops") -> Any:
    return structlog.get_logger(name)


def bind_log_context(**kwargs: Any) -> None:
    safe = {str(k): redact_value(v, key_name=str(k)) for k, v in kwargs.items()}
    structlog.contextvars.bind_contextvars(**safe)


def clear_log_context() -> None:
    structlog.contextvars.clear_contextvars()
