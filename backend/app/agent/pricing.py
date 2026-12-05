"""Editable model pricing assumptions and fail-closed allowlist resolution.

No deprecated model IDs or verified live prices are hardcoded in source defaults.
Operators provide explicit allowlists and pricing assumptions at activation time.
"""
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RATE_PATTERN = re.compile(r"^(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,12})?$")
PLACEHOLDER_PREFIXES = ("replace-", "change-", "select-")
PLACEHOLDER_EXACT = frozenset({"", "disabled", "none", "null", "unset"})


def is_placeholder_model(model: str | None) -> bool:
    if not isinstance(model, str):
        return True
    cleaned = model.strip()
    lowered = cleaned.casefold()
    return lowered in PLACEHOLDER_EXACT or lowered.startswith(PLACEHOLDER_PREFIXES)


class ModelPricingSpec(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    provider: Literal["gemini", "groq"]
    model: str = Field(min_length=1, max_length=128)
    input_per_million_usd: str
    output_per_million_usd: str
    context_tokens: int = Field(ge=1, le=2_000_000)
    bounds_verified: bool = False

    @field_validator("model")
    @classmethod
    def check_model(cls, value: str) -> str:
        if is_placeholder_model(value):
            raise ValueError("Placeholder model name is forbidden")
        return value.strip()

    @field_validator("input_per_million_usd", "output_per_million_usd")
    @classmethod
    def check_rate(cls, value: str) -> str:
        if RATE_PATTERN.fullmatch(value) is None:
            raise ValueError("Invalid decimal USD rate")
        return value

    def as_price_assumptions(self) -> dict[str, Any]:
        return {
            "bounds_verified": self.bounds_verified,
            "context_tokens": self.context_tokens,
            "input_per_million_usd": self.input_per_million_usd,
            "output_per_million_usd": self.output_per_million_usd,
        }


class PricingCatalog:
    def __init__(self, entries: dict[tuple[str, str], ModelPricingSpec] | None = None) -> None:
        self._entries: dict[tuple[str, str], ModelPricingSpec] = dict(entries or {})

    @classmethod
    def from_raw(cls, raw: Any) -> "PricingCatalog":
        if raw is None or raw == "":
            return cls()
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("Invalid LLM pricing JSON") from exc
        else:
            parsed = raw
        items: list[dict[str, Any]] = []
        if isinstance(parsed, list):
            for entry in parsed:
                if not isinstance(entry, dict):
                    raise ValueError("Pricing list entries must be JSON objects")
                items.append(entry)
        elif isinstance(parsed, dict):
            if "models" in parsed and isinstance(parsed["models"], list):
                for entry in parsed["models"]:
                    if not isinstance(entry, dict):
                        raise ValueError("Pricing models entries must be JSON objects")
                    items.append(entry)
            else:
                for key, value in parsed.items():
                    if not isinstance(key, str) or not isinstance(value, dict):
                        raise ValueError("Invalid pricing catalog structure")
                    if ":" in key:
                        prov, mod = key.split(":", 1)
                        items.append({"provider": prov, "model": mod, **value})
                    elif key in {"gemini", "groq"}:
                        for mod, spec in value.items():
                            if not isinstance(mod, str) or not isinstance(spec, dict):
                                raise ValueError("Invalid nested pricing catalog entry")
                            items.append({"provider": key, "model": mod, **spec})
                    else:
                        raise ValueError("Pricing catalog key must be 'provider:model' or provider name")
        else:
            raise ValueError("Pricing catalog must be a JSON object or list")

        entries: dict[tuple[str, str], ModelPricingSpec] = {}
        for item in items:
            spec = ModelPricingSpec.model_validate(item)
            pair = (spec.provider, spec.model)
            if pair in entries:
                raise ValueError(f"Duplicate pricing entry for {spec.provider}:{spec.model}")
            entries[pair] = spec
        return cls(entries)

    @classmethod
    def from_settings(cls, settings: Any) -> "PricingCatalog":
        combined: dict[tuple[str, str], ModelPricingSpec] = {}
        pricing_file = getattr(settings, "llm_pricing_file", None)
        if pricing_file is not None:
            path = Path(pricing_file)
            if not path.is_file():
                raise ValueError("Configured LLM pricing file does not exist")
            loaded = cls.from_raw(path.read_text(encoding="utf-8"))
            combined.update(loaded._entries)
        pricing_json = getattr(settings, "llm_pricing_json", "") or ""
        if isinstance(pricing_json, str) and pricing_json.strip():
            loaded = cls.from_raw(pricing_json)
            combined.update(loaded._entries)
        return cls(combined)

    def get(self, provider: str, model: str) -> ModelPricingSpec | None:
        return self._entries.get((provider, model))


def resolve_model_pricing(settings: Any, provider: str, model: str) -> ModelPricingSpec:
    if provider not in {"gemini", "groq"}:
        raise ValueError("Unsupported LLM provider")
    if is_placeholder_model(model):
        raise ValueError("Model must be an explicit non-placeholder model identifier")
    clean_model = model.strip()
    allowlist = (
        getattr(settings, "gemini_model_allowlist", ())
        if provider == "gemini"
        else getattr(settings, "groq_model_allowlist", ())
    )
    if clean_model not in allowlist:
        raise ValueError("Model is not in configured provider allowlist")
    catalog = PricingCatalog.from_settings(settings)
    spec = catalog.get(provider, clean_model)
    if spec is None:
        raise ValueError("Missing pricing specification for model")
    if spec.bounds_verified is not True:
        raise ValueError("Model pricing bounds_verified must be true")
    if Decimal(spec.input_per_million_usd) < 0 or Decimal(spec.output_per_million_usd) < 0:
        raise ValueError("Negative pricing rates are invalid")
    return spec


def estimate_input_tokens_bound(payload_text: str) -> int:
    """Conservative UTF-8 byte upper bound so unknown tokenizers never under-reserve."""
    if not isinstance(payload_text, str):
        raise TypeError("payload_text must be a string")
    return max(1, len(payload_text.encode("utf-8")) + 64)
