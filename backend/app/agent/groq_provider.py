"""Groq Chat Completions adapter using groq SDK with max_retries=0 and injectable httpx client."""
import json
from time import perf_counter
from typing import Any

import groq
import httpx

from app.agent.provider import (
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderToolCall,
    ProviderUsage,
    TransportMode,
    build_redacted_request,
    build_redacted_response,
    clamp_timeout,
    compute_digests,
)
from app.core.logging import redact_string


def _to_groq_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role")
        if role == "tool":
            out.append({
                "role": "tool",
                "tool_call_id": str(msg.get("call_id") or ""),
                "content": str(msg.get("content") or ""),
            })
        elif role == "assistant" and msg.get("tool_calls"):
            out.append({
                "role": "assistant",
                "content": msg.get("content") or None,
                "tool_calls": [
                    {
                        "id": str(tc["call_id"]),
                        "type": "function",
                        "function": {
                            "name": str(tc["name"]),
                            "arguments": json.dumps(tc.get("arguments") or {}),
                        },
                    }
                    for tc in msg["tool_calls"]
                ],
            })
        else:
            out.append({
                "role": str(role),
                "content": str(msg.get("content") or ""),
            })
    return out


class GroqProvider:
    provider_name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_s: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("Groq API key is required")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("Groq model is required")
        self._api_key = api_key.strip()
        self.model = model.strip()
        self.default_timeout_s = clamp_timeout(timeout_s)
        self._transport = transport
        self.transport_mode: TransportMode = (
            "SIMULATED_MOCK_TRANSPORT" if transport is not None else "LIVE_HTTP"
        )

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        timeout_s = clamp_timeout(request.timeout_s if request.timeout_s is not None else self.default_timeout_s)
        extra_secrets = (self._api_key,)
        redacted_request = build_redacted_request(
            provider=self.provider_name,
            model=self.model,
            request=request,
            extra_secrets=extra_secrets,
        )
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": _to_groq_messages(request.messages),
            "temperature": 0,
            "max_completion_tokens": request.max_output_tokens,
        }
        if request.tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": str(t["name"]),
                        "description": str(t.get("description") or ""),
                        "parameters": dict(t.get("parameters") or {}),
                    },
                }
                for t in request.tools
            ]
            kwargs["tool_choice"] = "auto"
        elif request.response_schema is not None:
            kwargs["response_format"] = {"type": "json_object"}

        transport = self._transport if self._transport is not None else httpx.HTTPTransport(retries=0)
        http_client = httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(timeout_s),
            follow_redirects=False,
        )
        started = perf_counter()
        try:
            client = groq.Groq(
                api_key=self._api_key,
                timeout=httpx.Timeout(timeout_s),
                max_retries=0,
                http_client=http_client,
            )
            raw = client.chat.completions.with_raw_response.create(**kwargs)
            completion = raw.parse()
        except (groq.APITimeoutError, httpx.TimeoutException):
            raise ProviderError(
                "PROVIDER_TIMEOUT",
                retryable_lease_only=True,
                redacted_detail="Groq request timed out",
            ) from None
        except (groq.AuthenticationError, groq.PermissionDeniedError) as exc:
            raise ProviderError(
                "PROVIDER_AUTH_FAILED",
                retryable_lease_only=False,
                http_status=getattr(exc, "status_code", None),
                redacted_detail="Groq authentication or authorization failed",
            ) from None
        except groq.RateLimitError as exc:
            raise ProviderError(
                "PROVIDER_RATE_LIMITED",
                retryable_lease_only=False,
                http_status=getattr(exc, "status_code", 429),
                redacted_detail="Groq rate limit exceeded",
            ) from None
        except (groq.InternalServerError, groq.APIConnectionError) as exc:
            raise ProviderError(
                "PROVIDER_ERROR",
                retryable_lease_only=True,
                http_status=getattr(exc, "status_code", None),
                redacted_detail=redact_string(f"Groq transient error: {type(exc).__name__}", extra_secrets),
            ) from None
        except groq.APIResponseValidationError:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=200,
                redacted_detail="Groq response failed SDK schema validation",
            ) from None
        except groq.APIStatusError as exc:
            raise ProviderError(
                "PROVIDER_ERROR",
                retryable_lease_only=False,
                http_status=exc.status_code,
                redacted_detail=redact_string(f"Groq rejected request HTTP {exc.status_code}", extra_secrets),
            ) from None
        except (ValueError, json.JSONDecodeError):
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=200,
                redacted_detail="Groq response body was malformed",
            ) from None
        finally:
            http_client.close()

        elapsed_ms = max(0, round((perf_counter() - started) * 1000))
        req_id = (
            raw.headers.get("x-request-id")
            or raw.headers.get("groq-request-id")
            or getattr(completion, "id", None)
            or "groq-unknown"
        )
        choices = getattr(completion, "choices", None)
        usage_obj = getattr(completion, "usage", None)
        if not choices or usage_obj is None:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=200,
                provider_request_id=req_id,
                redacted_detail="Groq completion missing choices or usage",
            )
        in_tok = getattr(usage_obj, "prompt_tokens", None)
        out_tok = getattr(usage_obj, "completion_tokens", None)
        tot_tok = getattr(usage_obj, "total_tokens", None)
        if type(in_tok) is not int or in_tok < 0 or type(out_tok) is not int or out_tok < 0:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=200,
                provider_request_id=req_id,
                redacted_detail="Groq usage counts invalid",
            )
        usage = ProviderUsage(
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=tot_tok if type(tot_tok) is int and tot_tok >= 0 else (in_tok + out_tok),
        )

        msg = choices[0].message
        tool_calls: list[ProviderToolCall] = []
        raw_tcs = getattr(msg, "tool_calls", None) or []
        for tc in raw_tcs:
            fn = getattr(tc, "function", None)
            name = getattr(fn, "name", None) if fn else None
            raw_args = getattr(fn, "arguments", None) if fn else None
            tc_id = getattr(tc, "id", None)
            if not isinstance(name, str) or not name.strip() or not isinstance(tc_id, str) or not tc_id.strip():
                raise ProviderError(
                    "MALFORMED_PROVIDER_RESPONSE",
                    retryable_lease_only=False,
                    http_status=200,
                    provider_request_id=req_id,
                    redacted_detail="Malformed Groq tool call metadata",
                )
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except ValueError:
                raise ProviderError(
                    "MALFORMED_PROVIDER_RESPONSE",
                    retryable_lease_only=False,
                    http_status=200,
                    provider_request_id=req_id,
                    redacted_detail="Groq tool call arguments were not valid JSON",
                ) from None
            if not isinstance(parsed_args, dict):
                raise ProviderError(
                    "MALFORMED_PROVIDER_RESPONSE",
                    retryable_lease_only=False,
                    http_status=200,
                    provider_request_id=req_id,
                    redacted_detail="Groq tool call arguments must be a JSON object",
                )
            tool_calls.append(ProviderToolCall(call_id=tc_id, name=name.strip(), arguments=parsed_args))

        candidate_raw: dict[str, Any] | str | None = None
        if not tool_calls:
            text_content = getattr(msg, "content", None)
            if not isinstance(text_content, str) or not text_content.strip():
                raise ProviderError(
                    "MALFORMED_PROVIDER_RESPONSE",
                    retryable_lease_only=False,
                    http_status=200,
                    provider_request_id=req_id,
                    redacted_detail="Groq completion contained neither tool calls nor text",
                )
            stripped = text_content.strip()
            try:
                parsed = json.loads(stripped)
                candidate_raw = parsed if isinstance(parsed, dict) else stripped
            except ValueError:
                candidate_raw = stripped

        redacted_response = build_redacted_response(
            provider=self.provider_name,
            model=self.model,
            provider_request_id=str(req_id),
            http_status=200,
            tool_calls=tool_calls,
            usage=usage,
            has_candidate_dict=isinstance(candidate_raw, dict),
            transport_mode=self.transport_mode,
            extra_secrets=extra_secrets,
        )
        req_digest, res_digest = compute_digests(redacted_request, redacted_response)
        return ProviderResponse(
            provider=self.provider_name,
            model=self.model,
            provider_request_id=str(req_id),
            candidate_raw=candidate_raw,
            tool_calls=tool_calls,
            usage=usage,
            elapsed_ms=elapsed_ms,
            request_digest=req_digest,
            result_digest=res_digest,
            redacted_request=redacted_request,
            redacted_response=redacted_response,
            transport_mode=self.transport_mode,
        )
