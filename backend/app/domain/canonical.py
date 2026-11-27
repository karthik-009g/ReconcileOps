"""canon-v1 serialization. Semantic source hashes exclude database UUIDs."""
import hashlib
import json
import unicodedata
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

CANON_VERSION = "canon-v1"


def nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def utc_string(value: datetime) -> str:
    if value.utcoffset() is None:
        raise ValueError("naive timestamp")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def canonical_value(value: Any) -> Any:
    if value is None or type(value) in (bool, int):
        return value
    if isinstance(value, str):
        return nfc(value)
    if isinstance(value, datetime):
        return utc_string(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (tuple, list)):
        return [canonical_value(item) for item in value]
    if isinstance(value, Mapping):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("JSON object keys must be strings")
            key = nfc(key)
            if key in out:
                raise ValueError("duplicate key after NFC normalization")
            out[key] = canonical_value(item)
        return out
    raise ValueError("unsupported canonical value; floats and implicit money forbidden")


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(canonical_value(value), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_digest(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def source_set_digest(entries: list[dict]) -> str:
    ordered = sorted(entries, key=lambda entry: entry["key"])
    keys = [tuple(entry["key"]) for entry in ordered]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate semantic source key")
    return canonical_digest(ordered)
