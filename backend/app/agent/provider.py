"""Unified typed LLM provider protocol and factory for live investigation modes."""
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

import httpx

from app.agent.pricing import resolve_model_pricing
from app.core.logging import redact_string, redact_value, register_redacted_secret
from app.domain.canonical import canonical_digest, canonical_value

if TYPE_CHECKING:
    from app.core.config import Settings

ErrorCode = Literal[
    "PROVIDER_AUTH_FAILED",
    "PROVIDER_RATE_LIMITED",
    "PROVIDER_TIMEOUT",
    "MALFORMED_PROVIDER_RESPONSE",
    "PROVIDER_ERROR",
]
TransportMode = Literal["LIVE_HTTP", "SIMULATED_MOCK_TRANSPORT"]

MAX_TIMEOUT_SECONDS = 10.0


def clamp_timeout(timeout_s: float) -> float:
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)):
        raise ValueError("timeout_s must be numeric")
    if timeout_s <= 0 or timeout_s > MAX_TIMEOUT_SECONDS:
        raise ValueError("timeout_s must be in (0, 10.0]")
    return float(timeout_s)


def timeout_ms(timeout_s: float) -> int:
    return int(round(clamp_timeout(timeout_s) * 1000))


def _sanitize_for_digest(value: Any, extra_secrets: tuple[str, ...] = ()) -> Any:
    redacted = redact_value(value, extra_secrets=extra_secrets)
    if isinstance(redacted, float):
        return format(redacted, ".6g")
    if isinstance(redacted, dict):
        return {str(k): _sanitize_for_digest(v, extra_secrets) for k, v in redacted.items()}
    if isinstance(redacted, list):
        return [_sanitize_for_digest(v, extra_secrets) for v in redacted]
    return canonical_value(redacted)


def build_redacted_request(
    *,
    provider: str,
    model: str,
    request: "ProviderRequest",
    extra_secrets: tuple[str, ...] = (),
) -> dict[str, Any]:
    raw = {
        "provider": provider,
        "model": model,
        "message_count": len(request.messages),
        "roles": [str(msg.get("role", "unknown")) for msg in request.messages],
        "tool_names": [str(t.get("name", "")) for t in request.tools],
        "has_response_schema": request.response_schema is not None,
        "max_output_tokens": request.max_output_tokens,
        "timeout_ms": timeout_ms(request.timeout_s),
    }
    return _sanitize_for_digest(raw, extra_secrets)


def build_redacted_response(
    *,
    provider: str,
    model: str,
    provider_request_id: str,
    http_status: int,
    tool_calls: list["ProviderToolCall"],
    usage: "ProviderUsage",
    has_candidate_dict: bool,
    transport_mode: TransportMode,
    extra_secrets: tuple[str, ...] = (),
) -> dict[str, Any]:
    raw = {
        "provider": provider,
        "model": model,
        "provider_request_id": redact_string(provider_request_id, extra_secrets=extra_secrets),
        "http_status": http_status,
        "tool_call_names": [tc.name for tc in tool_calls],
        "tool_call_count": len(tool_calls),
        "has_candidate_dict": has_candidate_dict,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "total_tokens": usage.total_tokens if usage.total_tokens is not None else usage.input_tokens + usage.output_tokens,
        "transport_mode": transport_mode,
    }
    return _sanitize_for_digest(raw, extra_secrets)


@dataclass(frozen=True)
class ProviderRequest:
    messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    max_output_tokens: int
    timeout_s: float = MAX_TIMEOUT_SECONDS
    response_schema: dict[str, Any] | None = None


@dataclass(frozen=True)
class ProviderToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ProviderUsage:
    input_tokens: int
    output_tokens: int
    total_tokens: int | None = None


@dataclass(frozen=True)
class ProviderResponse:
    provider: str
    model: str
    provider_request_id: str
    candidate_raw: dict[str, Any] | str | None
    tool_calls: list[ProviderToolCall]
    usage: ProviderUsage
    elapsed_ms: int
    request_digest: str
    result_digest: str
    redacted_request: dict[str, Any]
    redacted_response: dict[str, Any]
    transport_mode: TransportMode


class ProviderError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        *,
        retryable_lease_only: bool,
        http_status: int | None = None,
        provider_request_id: str | None = None,
        redacted_detail: str = "",
    ) -> None:
        self.code = code
        self.retryable_lease_only = retryable_lease_only
        self.http_status = http_status
        self.provider_request_id = provider_request_id
        self.redacted_detail = redact_string(redacted_detail)
        super().__init__(f"{code}: {self.redacted_detail}" if self.redacted_detail else code)


class Provider(Protocol):
    provider_name: str
    model: str
    transport_mode: TransportMode

    def generate(self, request: ProviderRequest) -> ProviderResponse: ...


def compute_digests(
    redacted_request: dict[str, Any],
    redacted_response: dict[str, Any],
) -> tuple[str, str]:
    return canonical_digest(redacted_request), canonical_digest(redacted_response)


def build_provider(
    provider_name: str,
    *,
    settings: "Settings",
    model: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Provider:
    from app.agent.gemini_provider import GeminiProvider
    from app.agent.groq_provider import GroqProvider

    if provider_name not in {"gemini", "groq"}:
        raise ValueError(f"Unsupported provider: {provider_name}")
    target_model = (model or settings.active_llm_model).strip()
    resolve_model_pricing(settings, provider_name, target_model)
    api_key = settings.provider_api_key(provider_name)
    register_redacted_secret(api_key)
    timeout_s = clamp_timeout(settings.provider_timeout_seconds)
    if provider_name == "gemini":
        return GeminiProvider(
            api_key=api_key,
            model=target_model,
            base_url=settings.gemini_base_url,
            timeout_s=timeout_s,
            transport=transport,
        )
    return GroqProvider(
        api_key=api_key,
        model=target_model,
        timeout_s=timeout_s,
        transport=transport,
    )
