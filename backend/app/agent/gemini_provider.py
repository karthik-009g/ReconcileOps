"""Gemini REST generateContent adapter using httpx with retries=0 and header auth."""
import json
from time import perf_counter
from typing import Any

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
from app.domain.canonical import canonical_digest

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
BLOCKED_FINISH_REASONS = frozenset({
    "SAFETY",
    "RECITATION",
    "PROHIBITED_CONTENT",
    "SPII",
    "BLOCKLIST",
    "MALFORMED_FUNCTION_CALL",
})
UNSUPPORTED_SCHEMA_KEYS = frozenset({
    "$defs",
    "$schema",
    "additionalProperties",
    "default",
    "title",
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "minItems",
    "maxItems",
    "pattern",
})


def _json_type_for_const(val: Any) -> str:
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, int):
        return "integer"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return "string"


def _to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    defs = schema.get("$defs")
    root_defs = defs if isinstance(defs, dict) else {}

    def convert(node: Any, seen: frozenset[str]) -> Any:
        if not isinstance(node, dict):
            return node
        if "$ref" in node and isinstance(node["$ref"], str):
            ref = node["$ref"]
            prefix = "#/$defs/"
            if ref.startswith(prefix):
                name = ref[len(prefix):]
                if name in root_defs and name not in seen:
                    merged = dict(root_defs[name])
                    for k, v in node.items():
                        if k != "$ref":
                            merged[k] = v
                    return convert(merged, seen | {name})
        if "anyOf" in node and isinstance(node["anyOf"], list):
            branches = node["anyOf"]
            non_null = [b for b in branches if not (isinstance(b, dict) and b.get("type") == "null")]
            has_null = any(isinstance(b, dict) and b.get("type") == "null" for b in branches)
            if len(non_null) == 1:
                resolved = convert(non_null[0], seen)
                if isinstance(resolved, dict):
                    out = dict(resolved)
                    if has_null:
                        out["nullable"] = True
                    if "description" in node and "description" not in out:
                        out["description"] = node["description"]
                    return out
        out: dict[str, Any] = {}
        if "const" in node:
            const_val = node["const"]
            out["type"] = node.get("type") or _json_type_for_const(const_val)
            out["enum"] = [const_val]
        for key, value in node.items():
            if key in UNSUPPORTED_SCHEMA_KEYS or key in ("$ref", "anyOf", "const"):
                continue
            if key == "properties" and isinstance(value, dict):
                out["properties"] = {str(pk): convert(pv, seen) for pk, pv in value.items()}
            elif key == "items" and isinstance(value, dict):
                out["items"] = convert(value, seen)
            else:
                out[key] = value
        return out

    converted = convert(schema, frozenset())
    return converted if isinstance(converted, dict) else {}


def _to_gemini_payload(request: ProviderRequest) -> dict[str, Any]:
    system_parts: list[dict[str, str]] = []
    contents: list[dict[str, Any]] = []
    for msg in request.messages:
        role = msg.get("role")
        content = msg.get("content")
        if role == "system":
            if isinstance(content, str) and content:
                system_parts.append({"text": content})
        elif role == "user":
            contents.append({"role": "user", "parts": [{"text": str(content or "")}]})
        elif role == "assistant":
            parts: list[dict[str, Any]] = []
            if isinstance(content, str) and content:
                parts.append({"text": content})
            for tc in msg.get("tool_calls") or ():
                parts.append({
                    "functionCall": {
                        "name": str(tc["name"]),
                        "args": dict(tc.get("arguments") or {}),
                    }
                })
            if parts:
                contents.append({"role": "model", "parts": parts})
        elif role == "tool":
            parsed_result: Any = content
            if isinstance(content, str):
                try:
                    parsed_result = json.loads(content)
                except json.JSONDecodeError:
                    parsed_result = content
            contents.append({
                "role": "user",
                "parts": [{
                    "functionResponse": {
                        "name": str(msg.get("name") or ""),
                        "response": {"result": parsed_result},
                    }
                }],
            })
        else:
            raise ValueError(f"Unsupported message role: {role}")

    generation_config: dict[str, Any] = {
        "temperature": 0,
        "maxOutputTokens": request.max_output_tokens,
    }
    payload: dict[str, Any] = {
        "contents": contents,
        "generationConfig": generation_config,
    }
    if system_parts:
        payload["systemInstruction"] = {"parts": system_parts}
    if request.tools:
        payload["tools"] = [{
            "functionDeclarations": [
                {
                    "name": str(t["name"]),
                    "description": str(t.get("description") or ""),
                    "parameters": _to_gemini_schema(dict(t.get("parameters") or {})),
                }
                for t in request.tools
            ]
        }]
        payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
    elif request.response_schema is not None:
        generation_config["responseMimeType"] = "application/json"
        generation_config["responseSchema"] = _to_gemini_schema(request.response_schema)
    return payload


def _parse_usage(data: dict[str, Any]) -> ProviderUsage:
    usage = data.get("usageMetadata")
    if not isinstance(usage, dict):
        raise ProviderError(
            "MALFORMED_PROVIDER_RESPONSE",
            retryable_lease_only=False,
            http_status=200,
            redacted_detail="Missing usageMetadata",
        )
    prompt_tokens = usage.get("promptTokenCount")
    cand_tokens = usage.get("candidatesTokenCount")
    total_tokens = usage.get("totalTokenCount")
    if type(prompt_tokens) is not int or prompt_tokens < 0:
        raise ProviderError(
            "MALFORMED_PROVIDER_RESPONSE",
            retryable_lease_only=False,
            http_status=200,
            redacted_detail="Invalid promptTokenCount",
        )
    if cand_tokens is None:
        if type(total_tokens) is int and total_tokens >= prompt_tokens:
            cand_tokens = total_tokens - prompt_tokens
        else:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=200,
                redacted_detail="Missing candidatesTokenCount",
            )
    if type(cand_tokens) is not int or cand_tokens < 0:
        raise ProviderError(
            "MALFORMED_PROVIDER_RESPONSE",
            retryable_lease_only=False,
            http_status=200,
            redacted_detail="Invalid candidatesTokenCount",
        )
    resolved_total = total_tokens if type(total_tokens) is int and total_tokens >= 0 else (prompt_tokens + cand_tokens)
    return ProviderUsage(
        input_tokens=prompt_tokens,
        output_tokens=cand_tokens,
        total_tokens=resolved_total,
    )


class GeminiProvider:
    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = DEFAULT_GEMINI_BASE_URL,
        timeout_s: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("Gemini API key is required")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("Gemini model is required")
        self._api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.strip().rstrip("/")
        self.default_timeout_s = clamp_timeout(timeout_s)
        self._transport = transport
        self._call_seq = 0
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
        request_digest = canonical_digest(redacted_request)
        url = f"{self.base_url}/models/{self.model}:generateContent"
        headers = {
            "x-goog-api-key": self._api_key,
            "content-type": "application/json",
        }
        payload = _to_gemini_payload(request)
        started = perf_counter()
        transport = self._transport if self._transport is not None else httpx.HTTPTransport(retries=0)
        try:
            with httpx.Client(
                transport=transport,
                timeout=httpx.Timeout(timeout_s),
                follow_redirects=False,
            ) as client:
                resp = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException:
            raise ProviderError(
                "PROVIDER_TIMEOUT",
                retryable_lease_only=True,
                redacted_detail="Gemini request timed out",
            ) from None
        except httpx.HTTPError as exc:
            raise ProviderError(
                "PROVIDER_ERROR",
                retryable_lease_only=True,
                redacted_detail=redact_string(f"Gemini transport error: {type(exc).__name__}", extra_secrets),
            ) from None
        elapsed_ms = max(0, round((perf_counter() - started) * 1000))
        req_id_header = resp.headers.get("x-goog-request-id") or resp.headers.get("x-request-id")

        if resp.status_code in (401, 403):
            raise ProviderError(
                "PROVIDER_AUTH_FAILED",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail="Gemini authentication or authorization failed",
            )
        if resp.status_code == 429:
            raise ProviderError(
                "PROVIDER_RATE_LIMITED",
                retryable_lease_only=False,
                http_status=429,
                provider_request_id=req_id_header,
                redacted_detail="Gemini rate limit exceeded",
            )
        if resp.status_code >= 500:
            raise ProviderError(
                "PROVIDER_ERROR",
                retryable_lease_only=True,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail=f"Gemini server error HTTP {resp.status_code}",
            )
        if resp.status_code >= 400:
            raise ProviderError(
                "PROVIDER_ERROR",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail=f"Gemini rejected request HTTP {resp.status_code}",
            )

        try:
            data = resp.json()
        except ValueError:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail="Gemini response body is not valid JSON",
            ) from None
        if not isinstance(data, dict):
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail="Gemini response JSON is not an object",
            )

        prompt_feedback = data.get("promptFeedback")
        if isinstance(prompt_feedback, dict) and prompt_feedback.get("blockReason"):
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail=f"Gemini blocked prompt: {prompt_feedback.get('blockReason')}",
            )

        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail="Gemini response missing candidates",
            )
        cand = candidates[0]
        finish_reason = cand.get("finishReason")
        if isinstance(finish_reason, str) and finish_reason in BLOCKED_FINISH_REASONS:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail=f"Gemini finishReason blocked: {finish_reason}",
            )

        usage = _parse_usage(data)
        content = cand.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list) or not parts:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail="Gemini candidate missing content parts",
            )

        tool_calls: list[ProviderToolCall] = []
        text_chunks: list[str] = []
        for part in parts:
            if not isinstance(part, dict):
                raise ProviderError(
                    "MALFORMED_PROVIDER_RESPONSE",
                    retryable_lease_only=False,
                    http_status=resp.status_code,
                    provider_request_id=req_id_header,
                    redacted_detail="Gemini part must be an object",
                )
            if "functionCall" in part:
                fc = part["functionCall"]
                if not isinstance(fc, dict) or not isinstance(fc.get("name"), str) or not fc["name"].strip():
                    raise ProviderError(
                        "MALFORMED_PROVIDER_RESPONSE",
                        retryable_lease_only=False,
                        http_status=resp.status_code,
                        provider_request_id=req_id_header,
                        redacted_detail="Malformed Gemini functionCall",
                    )
                args = fc.get("args", {})
                if not isinstance(args, dict):
                    raise ProviderError(
                        "MALFORMED_PROVIDER_RESPONSE",
                        retryable_lease_only=False,
                        http_status=resp.status_code,
                        provider_request_id=req_id_header,
                        redacted_detail="Gemini functionCall.args must be a JSON object",
                    )
                call_id = fc.get("id")
                if not isinstance(call_id, str) or not call_id.strip():
                    self._call_seq += 1
                    call_id = f"gemini-call-{self._call_seq}"
                tool_calls.append(ProviderToolCall(call_id=call_id, name=fc["name"].strip(), arguments=args))
            elif "text" in part and isinstance(part["text"], str):
                text_chunks.append(part["text"])

        if not tool_calls and not text_chunks:
            raise ProviderError(
                "MALFORMED_PROVIDER_RESPONSE",
                retryable_lease_only=False,
                http_status=resp.status_code,
                provider_request_id=req_id_header,
                redacted_detail="Gemini candidate contained neither tool calls nor text",
            )

        candidate_raw: dict[str, Any] | str | None = None
        if not tool_calls:
            joined = "".join(text_chunks).strip()
            try:
                parsed = json.loads(joined)
                candidate_raw = parsed if isinstance(parsed, dict) else joined
            except ValueError:
                candidate_raw = joined

        raw_req_id = req_id_header or (data.get("responseId") if isinstance(data.get("responseId"), str) else None)
        provisional_id = raw_req_id or f"gemini-{request_digest[:12]}"
        redacted_response = build_redacted_response(
            provider=self.provider_name,
            model=self.model,
            provider_request_id=provisional_id,
            http_status=resp.status_code,
            tool_calls=tool_calls,
            usage=usage,
            has_candidate_dict=isinstance(candidate_raw, dict),
            transport_mode=self.transport_mode,
            extra_secrets=extra_secrets,
        )
        req_digest, res_digest = compute_digests(redacted_request, redacted_response)
        final_req_id = raw_req_id or f"gemini-{res_digest[:12]}"
        if final_req_id != provisional_id:
            redacted_response = build_redacted_response(
                provider=self.provider_name,
                model=self.model,
                provider_request_id=final_req_id,
                http_status=resp.status_code,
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
            provider_request_id=final_req_id,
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
