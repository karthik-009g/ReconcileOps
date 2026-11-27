"""Read-only fixture-level coverage checks; not a production importer."""
import csv
import hashlib
import json
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

SOURCES = {
    "PAYOUTS": ("processor_payouts.csv", "payout_id"),
    "EVENTS": ("processor_events.csv", "event_id"),
    "BANK": ("bank_entries.csv", "bank_entry_id"),
    "EVIDENCE": ("operational_evidence.csv", "record_id"),
}


def digest(value):
    wire = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(wire).hexdigest()


def normalize(row):
    output = {}
    for field, raw in row.items():
        value = unicodedata.normalize("NFC", raw)
        if field.endswith("_at") and value:
            instant = datetime.fromisoformat(value)
            if instant.utcoffset() is None:
                raise ValueError("timestamp requires offset")
            value = instant.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        output[field] = None if field in {"payout_id", "event_ref", "payout_ref"} and not value else value
    return output


def inspect(directory: Path):
    manifest = json.loads((directory / "coverage.json").read_text(encoding="utf-8"))
    results = {}
    for source, (name, key) in SOURCES.items():
        declaration = manifest["sources"][source]
        try:
            with (directory / name).open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream, strict=True))
            actual_ids = sorted(row[key] for row in rows)
            expected_ids = sorted(declaration["expected_ids"])
            if len(actual_ids) != len(set(actual_ids)):
                results[source] = "DUPLICATE_IDS"
                continue
            if any(row["merchant_id"] != manifest["merchant_id"] for row in rows):
                results[source] = "WRONG_SCOPE"
                continue
            entries = [
                {"key": [row["merchant_id"], source, row[key]],
                 "payload_sha256": digest(normalize(row))}
                for row in rows
            ]
            if not declaration["complete"]:
                results[source] = "DECLARED_INCOMPLETE"
            elif actual_ids != expected_ids:
                results[source] = "ID_SET_MISMATCH"
            elif digest(sorted(entries, key=lambda x: x["key"])) != declaration["payload_sha256"]:
                results[source] = "PAYLOAD_MISMATCH"
            else:
                results[source] = "CONSISTENT"
        except UnicodeDecodeError:
            results[source] = "INVALID_UTF8"
    return results
