"""Strict bounded source parsing, before any normalized database publication.

Syntactic canonicalization is separate from semantic validation so T09 can
detect changed stable-ID payloads before rejecting a changed semantic status.
Never publish a syntactic-only row.
"""
import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from pydantic import ValidationError

from app.domain.canonical import (
    canonical_digest,
    nfc,
    sha256_bytes,
    source_set_digest,
    utc_string,
)
from app.domain.event_rules import normalized_bank_reference, validate_event_amount
from app.domain.input_schemas import (
    BankInput,
    CoverageInput,
    CoverageScope,
    CoverageSource,
    EventInput,
    EvidenceInput,
    NormalizedInput,
    PayoutInput,
)
from app.domain.money import minor_string, parse_minor

MAX_UPLOAD = 5 * 1024 * 1024
MAX_ROWS = 10_000
MAX_CELL = 2048
MAX_TEXT = 1024
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
STAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", re.ASCII,
)
SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
HEADERS = {
    "PAYOUTS": ("payout_id", "merchant_id", "settlement_batch_id", "currency",
                "declared_amount_minor", "status", "created_at", "cutoff_at", "expected_arrival_at"),
    "EVENTS": ("event_id", "merchant_id", "settlement_batch_id", "payout_id", "event_type",
               "signed_amount_minor", "currency", "status", "booked_at", "source_reference"),
    "BANK": ("bank_entry_id", "merchant_id", "bank_reference", "currency", "signed_amount_minor",
             "value_date", "description"),
    "EVIDENCE": ("record_id", "merchant_id", "kind", "lookup_key", "event_ref", "payout_ref",
                 "observed_at", "source_reference", "text"),
}
MODELS = {"PAYOUTS": PayoutInput, "EVENTS": EventInput, "BANK": BankInput, "EVIDENCE": EvidenceInput}
MONEY_FIELDS = {"signed_amount_minor", "declared_amount_minor"}
NULLABLE = {"payout_id", "event_ref", "payout_ref"}
IDENTIFIER_FIELDS = {"merchant_id", "payout_id", "event_id", "bank_entry_id", "record_id",
                     "settlement_batch_id", "bank_reference", "lookup_key", "event_ref",
                     "payout_ref", "source_reference"}
ASCII_COMPARISON_FIELDS = {"payout_id", "bank_reference", "payout_ref"}


class SourceValidationError(ValueError):
    def __init__(self, message: str, row_number: int | None = None):
        self.row_number = row_number
        super().__init__(f"row {row_number}: {message}" if row_number is not None else message)


def identifier(value: str) -> str:
    if (not isinstance(value, str) or not value.strip() or len(value) > MAX_CELL
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
        raise ValueError("invalid or empty identifier")
    return nfc(value)


def parse_date(value: str) -> date:
    if not isinstance(value, str) or DATE.fullmatch(value) is None:
        raise ValueError("date requires YYYY-MM-DD")
    return date.fromisoformat(value)


def parse_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or STAMP.fullmatch(value) is None:
        raise ValueError("timestamp requires an explicit ISO offset and at most six decimals")
    # datetime.fromisoformat accepts out-of-range offset minutes (e.g. +01:99).
    if value[-1] != "Z":
        if int(value[-5:-3]) > 23 or int(value[-2:]) > 59:
            raise ValueError("invalid timestamp offset")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def decode_source(raw: bytes) -> str:
    if not isinstance(raw, bytes) or len(raw) > MAX_UPLOAD:
        raise SourceValidationError("upload exceeds limit or is not bytes")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise SourceValidationError("invalid UTF-8") from None
    if "\x00" in text or text.startswith("\ufeff"):
        raise SourceValidationError("NUL and UTF-8 BOM are not accepted")
    return text


@dataclass(frozen=True)
class ParsedRow:
    row_number: int
    source_type: str
    raw_payload: dict[str, str]
    payload: dict[str, str | None]

    @property
    def key(self) -> tuple[str, str, str]:
        key = HEADERS[self.source_type][0]
        return (str(self.payload["merchant_id"]), self.source_type, str(self.payload[key]))

    @property
    def payload_sha256(self) -> str:
        return canonical_digest(self.payload)


@dataclass(frozen=True)
class ParsedSource:
    source_type: str
    content_sha256: str
    rows: tuple[ParsedRow, ...]

    @property
    def payload_sha256(self) -> str:
        return source_set_digest([{"key": list(row.key), "payload_sha256": row.payload_sha256}
                                  for row in self.rows])


def syntax_payload(source: str, raw: dict[str, str]) -> dict[str, str | None]:
    result = {}
    for name, raw_value in raw.items():
        if len(raw_value) > MAX_CELL or (name in {"text", "description"} and len(raw_value) > MAX_TEXT):
            raise ValueError("cell length exceeds limit")
        value = nfc(raw_value)
        if len(value) > MAX_CELL or (name in {"text", "description"} and len(value) > MAX_TEXT):
            raise ValueError("normalized cell length exceeds limit")
        if name in NULLABLE and not value and not (source == "PAYOUTS" and name == "payout_id"):
            result[name] = None
        elif name in MONEY_FIELDS:
            result[name] = minor_string(parse_minor(value))
        elif name.endswith("_at"):
            result[name] = utc_string(parse_timestamp(value))
        elif name == "value_date":
            result[name] = parse_date(value).isoformat()
        elif name in IDENTIFIER_FIELDS:
            result[name] = identifier(value)
            if name in ASCII_COMPARISON_FIELDS:
                normalized_bank_reference(value)
        else:
            result[name] = value
    return result


def validate_row(row: ParsedRow) -> NormalizedInput:
    payload: dict[str, Any] = {}
    for field, value in row.payload.items():
        if field in MONEY_FIELDS:
            payload[field] = parse_minor(value)
        elif field.endswith("_at"):
            payload[field] = parse_timestamp(value)
        elif field == "value_date":
            payload[field] = parse_date(value)
        else:
            payload[field] = value
    try:
        typed = MODELS[row.source_type].model_validate(payload)
        if isinstance(typed, PayoutInput):
            if typed.declared_amount_minor <= 0:
                raise ValueError("payout must be positive")
            if not typed.cutoff_at <= typed.created_at <= typed.expected_arrival_at:
                raise ValueError("invalid payout time order")
        elif isinstance(typed, EventInput):
            validate_event_amount(typed.event_type, typed.signed_amount_minor)
        elif isinstance(typed, BankInput) and typed.signed_amount_minor == 0:
            raise ValueError("zero bank amount")
        elif isinstance(typed, EvidenceInput):
            if typed.kind == "NOTE" and (typed.event_ref is not None or typed.payout_ref is not None):
                raise ValueError("NOTE cannot assert authority")
            if typed.kind == "PROVIDER_MAP" and (typed.event_ref is None or typed.payout_ref is None):
                raise ValueError("typed map requires event and payout references")
        return typed
    except ValidationError:
        raise SourceValidationError("unsupported source enum, currency, status or field type",
                                    row.row_number) from None
    except ValueError as exc:
        raise SourceValidationError(str(exc), row.row_number) from None


def parse_csv(raw: bytes, source_type: str, *, semantic: bool = True) -> ParsedSource:
    if source_type not in HEADERS:
        raise SourceValidationError("unsupported CSV source type")
    text = decode_source(raw)
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    result = []
    seen = set()
    try:
        header = next(reader, None)
        if header is None or tuple(header) != HEADERS[source_type]:
            raise SourceValidationError("CSV header must exactly match the source contract")
        for row_number, values in enumerate(reader, start=1):
            if row_number > MAX_ROWS:
                raise SourceValidationError("row count exceeds limit")
            if len(values) != len(header):
                raise SourceValidationError("CSV row width mismatch", row_number)
            raw_payload = dict(zip(header, values, strict=True))
            try:
                row = ParsedRow(row_number, source_type, raw_payload,
                                syntax_payload(source_type, raw_payload))
            except (ValueError, OverflowError):
                raise SourceValidationError("invalid syntax, identifier, timestamp, date, or money",
                                            row_number) from None
            if row.key in seen:
                raise SourceValidationError("duplicate stable source ID in batch", row_number)
            seen.add(row.key)
            if semantic:
                validate_row(row)
            result.append(row)
    except csv.Error:
        raise SourceValidationError("malformed CSV") from None
    return ParsedSource(source_type, sha256_bytes(raw), tuple(result))


def unique_json_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for name, value in pairs:
        name = nfc(name)
        if name in result:
            raise ValueError("duplicate JSON object key")
        result[name] = value
    return result


def reject_noninteger_json(value: str) -> Any:
    raise ValueError("noninteger JSON numeric values prohibited")


def exact_keys(value: Any, names: set[str]) -> dict:
    if not isinstance(value, dict) or set(value) != names:
        raise ValueError("coverage keys do not match contract")
    return value


def parse_coverage(raw: bytes) -> tuple[CoverageInput, str, str]:
    """Return typed manifest, raw byte digest, canonical semantic digest."""
    text = decode_source(raw)
    try:
        data = json.loads(text, object_pairs_hook=unique_json_pairs, parse_float=reject_noninteger_json,
                          parse_constant=reject_noninteger_json)
        if isinstance(data, dict) and "supersedes_id" not in data:
            data["supersedes_id"] = None
        data = exact_keys(data, {"schema_version", "merchant_id", "coverage_id", "supersedes_id",
                                 "scope", "sources"})
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("coverage schema version")
        merchant = identifier(data["merchant_id"])
        cid = identifier(data["coverage_id"])
        parent = None if data["supersedes_id"] is None else identifier(data["supersedes_id"])
        if parent == cid:
            raise ValueError("coverage cannot supersede itself")
        scope_data = exact_keys(data["scope"], {"start", "end", "timezone"})
        scope = CoverageScope(start=parse_date(scope_data["start"]), end=parse_date(scope_data["end"]),
                              timezone=scope_data["timezone"])
        if scope.start > scope.end:
            raise ValueError("coverage scope start after end")
        source_data = exact_keys(data["sources"], set(HEADERS))
        sources = {}
        for kind, declaration in source_data.items():
            declaration = exact_keys(declaration, {"complete", "expected_ids", "payload_sha256"})
            ids = declaration["expected_ids"]
            digest = declaration["payload_sha256"]
            if type(declaration["complete"]) is not bool or not isinstance(ids, list) or len(ids) > MAX_ROWS:
                raise ValueError("invalid coverage declaration")
            ids = tuple(sorted(identifier(i) for i in ids))
            if len(set(ids)) != len(ids) or not isinstance(digest, str) or SHA.fullmatch(digest) is None:
                raise ValueError("invalid coverage IDs or hash")
            sources[kind] = CoverageSource(complete=declaration["complete"], expected_ids=ids,
                                           payload_sha256=digest)
        model = CoverageInput(schema_version=1, merchant_id=merchant, coverage_id=cid,
                              supersedes_id=parent, scope=scope, sources=sources)
        return model, sha256_bytes(raw), canonical_digest(model.model_dump())
    except (ValueError, TypeError, OverflowError):
        raise SourceValidationError("invalid coverage JSON or source declaration") from None
