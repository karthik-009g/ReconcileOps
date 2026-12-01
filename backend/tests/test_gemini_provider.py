"""Mock-HTTP tests for Gemini REST provider adapter (zero external network calls)."""
import json

import httpx
import pytest

from app.agent.candidates import Candidate
from app.agent.gemini_provider import GeminiProvider, _to_gemini_schema
from app.agent.provider import ProviderError, ProviderRequest, build_provider
from app.agent.registry import schemas as registry_schemas
from app.core.config import Settings
from app.domain.canonical import canonical_digest

FAKE_GEMINI_KEY = "AIza" + "SyDummyGeminiTestKey1234567890123456789"
FAKE_MODEL = "gemini-test-model-001"


def _pricing_json(model: str = FAKE_MODEL) -> str:
    return json.dumps({
        "gemini": {
            model: {
                "input_per_million_usd": "0.15",
                "output_per_million_usd": "0.60",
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
        llm_provider="gemini",
        gemini_api_key=FAKE_GEMINI_KEY,
        gemini_model=FAKE_MODEL,
        gemini_model_allowlist=(FAKE_MODEL,),
        llm_pricing_json=_pricing_json(),
        campaign_max_requests=10,
        campaign_max_input_tokens=20000,
        campaign_max_output_tokens=4000,
        campaign_max_cost_usd="1.00",
        synthetic_data_authorized=True,
    )


def test_to_gemini_schema_inlines_refs_and_strips_unsupported_keys() -> None:
    converted = _to_gemini_schema(Candidate.model_json_schema())
    raw = json.dumps(converted)
    for forbidden in ("$defs", "$ref", "additionalProperties", "anyOf", "\"const\"", "\"default\""):
        assert forbidden not in raw
    assert converted["properties"]["selected_id"]["nullable"] is True
    assert converted["properties"]["action"]["properties"]["type"]["enum"] == ["LINK_EXISTING_EVENT"]

    for tool_schema in registry_schemas():
        tool_conv = _to_gemini_schema(tool_schema["parameters"])
        tool_raw = json.dumps(tool_conv)
        assert "additionalProperties" not in tool_raw
        assert "anyOf" not in tool_raw


def test_gemini_fixed_live_request_header_auth_and_response() -> None:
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
        assert "key=" not in str(request.url)
        assert request.headers["x-goog-api-key"] == FAKE_GEMINI_KEY
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        assert "responseSchema" in body["generationConfig"]
        assert "tools" not in body
        return httpx.Response(
            200,
            headers={"x-goog-request-id": "req-gemini-fixed-1"},
            json={
                "candidates": [{
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": json.dumps(candidate_dict)}]},
                }],
                "usageMetadata": {
                    "promptTokenCount": 412,
                    "candidatesTokenCount": 58,
                    "totalTokenCount": 470,
                },
            },
        )

    transport = httpx.MockTransport(handler)
    provider = build_provider("gemini", settings=_live_settings(), transport=transport)
    resp = provider.generate(
        ProviderRequest(
            messages=[
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "usr"},
            ],
            tools=[],
            max_output_tokens=1024,
            timeout_s=5.0,
            response_schema=Candidate.model_json_schema(),
        )
    )
    assert len(seen) == 1
    assert resp.provider == "gemini"
    assert resp.model == FAKE_MODEL
    assert resp.provider_request_id == "req-gemini-fixed-1"
    assert resp.transport_mode == "SIMULATED_MOCK_TRANSPORT"
    assert resp.candidate_raw == candidate_dict
    assert resp.tool_calls == []
    assert resp.usage.input_tokens == 412
    assert resp.usage.output_tokens == 58
    assert canonical_digest(resp.redacted_request) == resp.request_digest
    assert canonical_digest(resp.redacted_response) == resp.result_digest
    assert FAKE_GEMINI_KEY not in json.dumps(resp.redacted_request)
    assert FAKE_GEMINI_KEY not in json.dumps(resp.redacted_response)


def test_gemini_agent_live_tool_calling_omits_response_mime_type() -> None:
    seen_bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_bodies.append(body)
        assert "responseMimeType" not in body["generationConfig"]
        assert "responseSchema" not in body["generationConfig"]
        assert len(body["tools"][0]["functionDeclarations"]) == 6
        return httpx.Response(
            200,
            json={
                "responseId": "resp-tool-1",
                "candidates": [{
                    "finishReason": "STOP",
                    "content": {
                        "parts": [{
                            "functionCall": {
                                "name": "get_source_evidence",
                                "args": {"stable_key": "EVIDENCE:MAP-1"},
                            }
                        }]
                    },
                }],
                "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 25},
            },
        )

    provider = GeminiProvider(
        api_key=FAKE_GEMINI_KEY,
        model=FAKE_MODEL,
        transport=httpx.MockTransport(handler),
    )
    tools = [
        {"name": item["name"], "description": item["name"], "parameters": item["parameters"]}
        for item in registry_schemas()
    ]
    resp = provider.generate(
        ProviderRequest(
            messages=[
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "investigate"},
                {"role": "assistant", "content": None, "tool_calls": [{"name": "get_case_summary", "arguments": {}}]},
                {"role": "tool", "name": "get_case_summary", "content": json.dumps({"case_key": "PAYOUT:PO-1001"})},
            ],
            tools=tools,
            max_output_tokens=1024,
            response_schema=Candidate.model_json_schema(),
        )
    )
    assert len(seen_bodies) == 1
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "get_source_evidence"
    assert resp.tool_calls[0].arguments == {"stable_key": "EVIDENCE:MAP-1"}
    assert resp.candidate_raw is None
    assert seen_bodies[0]["contents"][-1]["parts"][0]["functionResponse"]["response"] == {
        "result": {"case_key": "PAYOUT:PO-1001"}
    }


@pytest.mark.parametrize("status", [401, 403])
def test_gemini_auth_failure_not_retryable_and_redacts_key(status: int) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"error": {"message": f"bad key {FAKE_GEMINI_KEY}"}})

    provider = GeminiProvider(api_key=FAKE_GEMINI_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert calls == 1
    assert exc_info.value.code == "PROVIDER_AUTH_FAILED"
    assert exc_info.value.retryable_lease_only is False
    assert exc_info.value.http_status == status
    assert FAKE_GEMINI_KEY not in str(exc_info.value)


def test_gemini_rate_limit_no_retries() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"x-goog-request-id": "req-429"}, json={"error": {"message": "quota"}})

    provider = GeminiProvider(api_key=FAKE_GEMINI_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert calls == 1
    assert exc_info.value.code == "PROVIDER_RATE_LIMITED"
    assert exc_info.value.retryable_lease_only is False


def test_gemini_timeout_mapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    provider = GeminiProvider(api_key=FAKE_GEMINI_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert exc_info.value.code == "PROVIDER_TIMEOUT"
    assert exc_info.value.retryable_lease_only is True


@pytest.mark.parametrize(
    "payload",
    [
        "not-json",
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [], "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1}},
        {
            "candidates": [{"finishReason": "SAFETY", "content": {"parts": [{"text": "{}"}]}}],
            "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1},
        },
        {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "{}"}]}}],
        },
        {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"functionCall": {"name": "get_case_summary", "args": ["bad"]}}]}}],
            "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1},
        },
    ],
)
def test_gemini_malformed_or_blocked_responses(payload: dict | str) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        if isinstance(payload, str):
            return httpx.Response(200, text=payload)
        return httpx.Response(200, json=payload)

    provider = GeminiProvider(api_key=FAKE_GEMINI_KEY, model=FAKE_MODEL, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(ProviderRequest(messages=[{"role": "user", "content": "hi"}], tools=[], max_output_tokens=256))
    assert exc_info.value.code == "MALFORMED_PROVIDER_RESPONSE"
    assert exc_info.value.retryable_lease_only is False
