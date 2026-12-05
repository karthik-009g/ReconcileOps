"""Mock-HTTP tests for Groq SDK provider adapter (zero external network calls)."""
import json

import httpx
import pytest

from app.agent.candidates import Candidate
from app.agent.groq_provider import GroqProvider
from app.agent.provider import ProviderError, ProviderRequest, build_provider
from app.agent.registry import schemas as registry_schemas
from app.core.config import Settings
from app.domain.canonical import canonical_digest

FAKE_GROQ_KEY = "g" + "sk_" + "DummyGroqTestKey123456789012345678901234"
FAKE_MODEL = "groq-test-model-001"


def _pricing_json(model: str = FAKE_MODEL) -> str:
    return json.dumps({
        "groq": {
            model: {
                "input_per_million_usd": "0.10",
                "output_per_million_usd": "0.30",
                "context_tokens": 32768,
                "bounds_verified": True,
            }
        }
    })


def _live_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+psycopg://u:p@localhost/reconcileops_test",
        live_enabled=True,
        llm_mode="agent_live",
        llm_provider="groq",
        groq_api_key=FAKE_GROQ_KEY,
        groq_model=FAKE_MODEL,
        groq_model_allowlist=(FAKE_MODEL,),
        llm_pricing_json=_pricing_json(),
        campaign_max_requests=10,
        campaign_max_input_tokens=20000,
        campaign_max_output_tokens=4000,
        campaign_max_cost_usd="1.00",
        synthetic_data_authorized=True,
    )


def test_groq_fixed_live_response_and_canonical_digests() -> None:
    seen: list[httpx.Request] = []
    candidate_dict = {
        "case_key": "PAYOUT:PO-1001",
        "hypotheses": [],
        "selected_id": None,
        "action": None,
        "abstain": True,
        "summary": "Insufficient evidence.",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = json.loads(request.content.decode("utf-8"))
        assert body["response_format"] == {"type": "json_object"}
        assert "tools" not in body
        return httpx.Response(
            200,
            headers={"x-request-id": "req-groq-fixed-1"},
            json={
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "created": 1732500000,
                "model": FAKE_MODEL,
                "choices": [{
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": json.dumps(candidate_dict)},
                }],
                "usage": {"prompt_tokens": 250, "completion_tokens": 45, "total_tokens": 295},
            },
        )

    provider = build_provider("groq", settings=_live_settings(), transport=httpx.MockTransport(handler))
    resp = provider.generate(
        ProviderRequest(
            messages=[{"role": "system", "content": "sys"}, {"role": "user", "content": "usr"}],
            tools=[],
            max_output_tokens=1024,
            response_schema=Candidate.model_json_schema(),
        )
    )
    assert len(seen) == 1
    assert resp.provider == "groq"
    assert resp.provider_request_id == "req-groq-fixed-1"
    assert resp.transport_mode == "SIMULATED_MOCK_TRANSPORT"
    assert resp.candidate_raw == candidate_dict
    assert resp.usage.input_tokens == 250
    assert resp.usage.output_tokens == 45
    assert canonical_digest(resp.redacted_request) == resp.request_digest
    assert canonical_digest(resp.redacted_response) == resp.result_digest
    assert FAKE_GROQ_KEY not in json.dumps(resp.redacted_request)
    assert FAKE_GROQ_KEY not in json.dumps(resp.redacted_response)


def test_groq_agent_live_tool_calls() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert "response_format" not in body
        assert len(body["tools"]) == 6
        return httpx.Response(
            200,
            headers={"x-request-id": "req-groq-tool-1"},
            json={
                "id": "chatcmpl-2",
                "object": "chat.completion",
                "created": 1732500001,
                "model": FAKE_MODEL,
                "choices": [{
                    "index": 0,
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_abc_1",
                            "type": "function",
                            "function": {
                                "name": "simulate_candidate_link",
                                "arguments": json.dumps({"event_key": "EVENT:EV-4"}),
                            },
                        }],
                    },
                }],
                "usage": {"prompt_tokens": 180, "completion_tokens": 20, "total_tokens": 200},
            },
        )

    provider = GroqProvider(api_key=FAKE_GROQ_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(handler))
    tools = [
        {"name": item["name"], "description": item["name"], "parameters": item["parameters"]}
        for item in registry_schemas()
    ]
    resp = provider.generate(
        ProviderRequest(
            messages=[{"role": "user", "content": "check"}],
            tools=tools,
            max_output_tokens=1024,
            response_schema=Candidate.model_json_schema(),
        )
    )
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].call_id == "call_abc_1"
    assert resp.tool_calls[0].name == "simulate_candidate_link"
    assert resp.tool_calls[0].arguments == {"event_key": "EVENT:EV-4"}


@pytest.mark.parametrize("status,expected_code", [
    (401, "PROVIDER_AUTH_FAILED"),
    (403, "PROVIDER_AUTH_FAILED"),
    (429, "PROVIDER_RATE_LIMITED"),
])
def test_groq_auth_and_rate_limit_no_retries(status: int, expected_code: str) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"error": {"message": f"error {FAKE_GROQ_KEY}"}})

    provider = GroqProvider(api_key=FAKE_GROQ_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert calls == 1
    assert exc_info.value.code == expected_code
    assert exc_info.value.retryable_lease_only is False
    assert FAKE_GROQ_KEY not in str(exc_info.value)


def test_groq_timeout_and_invalid_tool_args() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    p1 = GroqProvider(api_key=FAKE_GROQ_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(timeout_handler))
    with pytest.raises(ProviderError) as exc_info:
        p1.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert exc_info.value.code == "PROVIDER_TIMEOUT"
    assert exc_info.value.retryable_lease_only is True

    def bad_args_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-bad",
                "object": "chat.completion",
                "created": 1732500002,
                "model": FAKE_MODEL,
                "choices": [{
                    "index": 0,
                    "finish_reason": "tool_calls",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_bad",
                            "type": "function",
                            "function": {"name": "get_case_summary", "arguments": "{not-json"},
                        }],
                    },
                }],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    p2 = GroqProvider(api_key=FAKE_GROQ_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(bad_args_handler))
    with pytest.raises(ProviderError) as exc_info2:
        p2.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert exc_info2.value.code == "MALFORMED_PROVIDER_RESPONSE"
