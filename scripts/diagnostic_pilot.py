"""T05 standalone read-only diagnostic pilot. No DB, worker, external calls or writes.

RULES is exhaustive over the scoped fixture corpus; FIXTURE is a deterministic
scripted navigation control, not a language model. Output is diagnostic only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PILOTS = ("DEV-WORKED", "PILOT-P1", "PILOT-P2", "PILOT-P3", "PILOT-P1-NOMAP")
AS_OF = "2026-11-24T12:00:00+05:30"
SOURCES = {
    "PAYOUT": ("processor_payouts.csv", "payout_id", "PAYOUTS"),
    "EVENT": ("processor_events.csv", "event_id", "EVENTS"),
    "BANK": ("bank_entries.csv", "bank_entry_id", "BANK"),
    "EVIDENCE": ("operational_evidence.csv", "record_id", "EVIDENCE"),
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def canonical(row):
    out = {}
    for field, raw in row.items():
        value = unicodedata.normalize("NFC", raw)
        if field.endswith("_at") and value:
            value = datetime.fromisoformat(value).astimezone(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ")
        out[field] = None if field in ("payout_id", "event_ref", "payout_ref") and not value else value
    return out


def raw_hashes(path):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(path.iterdir()) if p.is_file()}


def load(directory, as_of):
    instant = datetime.fromisoformat(as_of)
    if instant.utcoffset() is None:
        raise ValueError("aware as_of required")
    coverage = json.loads((directory / "coverage.json").read_text(encoding="utf-8"))
    scoped, consistency = {}, {}
    for kind, (filename, field, source) in SOURCES.items():
        with (directory / filename).open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream, strict=True))
        keys = [r[field] for r in rows]
        declared = coverage["sources"][source]
        entries = [{"key": [r["merchant_id"], source, r[field]],
                    "payload_sha256": digest(canonical(r))} for r in rows]
        consistency[source] = (
            declared["complete"] and len(set(keys)) == len(keys)
            and sorted(keys) == sorted(declared["expected_ids"])
            and all(r["merchant_id"] == coverage["merchant_id"] for r in rows)
            and digest(sorted(entries, key=lambda r: r["key"])) == declared["payload_sha256"]
        )
        for r in rows:
            stamp_field = {"PAYOUT": "created_at", "EVENT": "booked_at",
                           "EVIDENCE": "observed_at"}.get(kind)
            visible = (datetime.fromisoformat(r[stamp_field]) <= instant if stamp_field
                       else date.fromisoformat(r["value_date"]) <= instant.date())
            if r["merchant_id"] == coverage["merchant_id"] and visible:
                scoped[f"{kind}:{r[field]}"] = r
    return scoped, consistency, coverage


def tokens(s):
    return set(re.findall(r"[a-z0-9]+", s.casefold()))


def compact(s):
    return "".join(re.findall(r"[a-z0-9]+", s.casefold()))


class Delivery:
    def __init__(self, scoped):
        self.scoped = scoped
        self.entries = {}
        self.trace = []

    def read(self, operation, query, keys):
        keys = sorted(set(keys))
        call_id = f"read-{len(self.trace)+1}"
        self.trace.append({"call_id": call_id, "operation": operation, "query": query,
                           "returned_keys": keys})
        for key in keys:
            self.entries.setdefault(key, {"stable_key": key,
                                          "payload_digest": digest(canonical(self.scoped[key])),
                                          "access_kind": "READ", "source_call_id": call_id})
        return keys


def candidate_checks(scoped, complete, coverage, as_of):
    payouts = [(k, v) for k, v in scoped.items() if k.startswith("PAYOUT:")]
    if len(payouts) != 1:
        raise ValueError("pilot supports exactly one payout; multi-payout cases need full verifier")
    pk, p = payouts[0]
    events = [(k, v) for k, v in scoped.items() if k.startswith("EVENT:")]
    banks = [(k, v) for k, v in scoped.items() if k.startswith("BANK:")]
    maps = [(k, v) for k, v in scoped.items() if k.startswith("EVIDENCE:") and v["kind"] == "PROVIDER_MAP"]
    linked = [(k, e) for k, e in events if e["payout_id"] == p["payout_id"]]
    cutoff = datetime.fromisoformat(p["cutoff_at"])
    arrival = datetime.fromisoformat(p["expected_arrival_at"]).date()
    today = datetime.fromisoformat(as_of).date()
    low, high = arrival - timedelta(days=2), arrival + timedelta(days=5)
    b = [(k, r) for k, r in banks if r["currency"] == p["currency"]
         and r["bank_reference"].strip().casefold() == p["payout_id"].strip().casefold()
         and low <= date.fromisoformat(r["value_date"]) <= min(high, today)
         and int(r["signed_amount_minor"]) > 0]
    coverage_ok = (all(complete.values()) and date.fromisoformat(coverage["scope"]["start"]) <= low
                   and date.fromisoformat(coverage["scope"]["end"]) >= min(high, today))

    def event_ok(e):
        amount = int(e["signed_amount_minor"])
        kind = e["event_type"]
        sign = ((kind == "PAYMENT" and amount > 0)
                or (kind in {"FEE", "REFUND", "RESERVE"} and amount < 0)
                or (kind == "ADJUSTMENT" and amount != 0))
        return sign and -(2**63) <= amount <= 2**63-1 and e["status"] == "FINALIZED" and bool(e["source_reference"])

    base_total = sum(int(e["signed_amount_minor"]) for _, e in linked)
    declared = int(p["declared_amount_minor"])
    actual = int(b[0][1]["signed_amount_minor"]) if len(b) == 1 else None
    existing_ok = all(event_ok(e) and e["currency"] == p["currency"]
                      and e["settlement_batch_id"] == p["settlement_batch_id"]
                      and datetime.fromisoformat(e["booked_at"]) <= cutoff for _, e in linked)
    results = []
    for ek, event in events:
        if event["payout_id"]:
            continue
        authority = [(mk, m) for mk, m in maps if m["event_ref"] == event["event_id"]]
        matching = [mk for mk, m in authority if m["payout_ref"] == p["payout_id"] and m["source_reference"]]
        post = base_total + int(event["signed_amount_minor"])
        checks = {
            "scope_complete": coverage_ok,
            "payout_and_linked_facts_valid": p["currency"] == "INR" and p["status"] == "FINALIZED" and existing_ok,
            "event_valid": event_ok(event),
            "same_currency": event["currency"] == p["currency"],
            "same_batch": event["settlement_batch_id"] == p["settlement_batch_id"],
            "before_cutoff": datetime.fromisoformat(event["booked_at"]) <= cutoff,
            "unique_authority": len(authority) == len(matching) == 1,
            "unique_bank": len(b) == 1,
            "counterfactual_exact": actual is not None and declared > 0 and base_total != declared
                                   and post == declared == actual
                                   and all(-(2**63) <= x <= 2**63-1 for x in
                                           (base_total, declared, actual, post, declared-base_total, actual-base_total)),
        }
        required = sorted({pk, ek, *matching, *(k for k, _ in b), *(k for k, _ in linked)})
        results.append({"event_key": ek, "checks": checks, "required_keys": required,
                        "post_computed_minor": post, "eligible": all(checks.values())})
    return pk, base_total, declared, actual, results


def run_one(directory, arm, as_of=AS_OF):
    before = raw_hashes(directory)
    scoped, complete, coverage = load(directory, as_of)
    if len(scoped) > 10000:
        raise ValueError("pilot scope too large")
    delivery = Delivery(scoped)
    payout, computed, declared, bank, checks = candidate_checks(scoped, complete, coverage, as_of)
    if arm == "RULES":
        delivery.read("exhaustive_scoped_lookup", "*", scoped)
    elif arm == "FIXTURE":
        delivery.read("initial_financial_context", payout,
                      [k for k, r in scoped.items() if k.startswith(("PAYOUT:", "BANK:"))
                       or (k.startswith("EVENT:") and r["payout_id"])])
        memo = " ".join(r["description"] for k, r in scoped.items() if k.startswith("BANK:"))
        notes = [k for k, r in scoped.items() if k.startswith("EVIDENCE:") and r["kind"] == "NOTE"
                 and compact(r["lookup_key"]) in compact(memo)]
        delivery.read("note_key_from_bank_memo", memo, notes)
        if notes:
            text = " ".join(scoped[k]["text"] for k in notes)
            leads = [k for k, r in scoped.items()
                     if (k.startswith("EVENT:") and compact(r["source_reference"]) in compact(text))
                     or (k.startswith("EVIDENCE:") and r["kind"] == "PROVIDER_MAP"
                         and (compact(r["lookup_key"]) in compact(text)
                              or compact(r["source_reference"]) in compact(text)))]
            delivery.read("lookup_references_from_note", text, leads)
        else:
            delivery.read("direct_map_control", payout,
                          [k for k, r in scoped.items() if k.startswith("EVIDENCE:")
                           and r["kind"] == "PROVIDER_MAP" and r["payout_ref"] == scoped[payout]["payout_id"]])
        maps = [scoped[k] for k in delivery.entries if k.startswith("EVIDENCE:")
                and scoped[k]["kind"] == "PROVIDER_MAP"]
        delivery.read("exact_mapped_event", "typed_map_event_ref",
                      [f"EVENT:{m['event_ref']}" for m in maps if f"EVENT:{m['event_ref']}" in scoped])
    else:
        raise ValueError("only RULES and scripted FIXTURE supported")

    winners = [r for r in checks if r["eligible"]]
    selected = winners[0] if len(winners) == 1 and set(winners[0]["required_keys"]) <= delivery.entries.keys() else None
    action = {"type": "LINK_EXISTING_EVENT", "event_key": selected["event_key"],
              "payout_key": payout} if selected else None
    hypotheses = [{"id": "H1", "cause": "MISSING_ASSOCIATION",
                   "candidate_event_key": selected["event_key"],
                   "evidence_keys": selected["required_keys"], "contradictory_keys": [],
                   "claims": [{"predicate": "PROVIDER_MAP_SUPPORTS_LINK",
                               "keys": [k for k in selected["required_keys"]
                                        if k.startswith("EVIDENCE:") or k in (selected["event_key"], payout)]}],
                   "next_evidence_needed": []}] if selected else []
    manifest = {"schema_version": 1, "scenario_or_job_id": directory.name, "arm": arm,
                "attempt": 1, "revision_digest": digest(before), "as_of": as_of,
                "scope_digest": digest(coverage), "entries": sorted(delivery.entries.values(), key=lambda e: e["stable_key"]),
                "budget_consumed": {"delivered_rows": len(delivery.entries), "lookup_calls": len(delivery.trace),
                                    "model_requests": 0}}
    manifest["manifest_digest"] = digest(manifest)
    assert raw_hashes(directory) == before
    return {"scenario_id": directory.name, "arm": arm, "mode": "OFFLINE_DIAGNOSTIC",
            "computed_minor": computed, "declared_minor": declared, "actual_minor": bank,
            "candidate": {"case_key": payout, "hypotheses": hypotheses, "selected_id": "H1" if selected else None,
                          "action": action, "abstain": selected is None,
                          "summary": "Read-only diagnostic; no approved or applied action."},
            "verifier": {"diagnosis_status": "SUPPORTED" if selected else "INSUFFICIENT",
                         "action_status": "ELIGIBLE" if selected else "NONE",
                         "candidate_checks": checks,
                         "verifier_only_keys": sorted(set(scoped) - delivery.entries.keys())},
            "manifest": manifest, "trace": delivery.trace, "database_writes": 0,
            "database_access": "NONE", "external_model_requests": 0, "source_hashes_before_after_equal": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.resolve().is_relative_to((ROOT / "datasets").resolve()):
        parser.error("output must be outside frozen datasets")
    results = [run_one(ROOT / "datasets/fixtures" / name, arm)
               for name in PILOTS for arm in ("RULES", "FIXTURE")]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in results), encoding="utf-8")
    for row in results:
        print(row["scenario_id"], row["arm"], row["verifier"]["action_status"],
              "lookups", len(row["trace"]), "rows", len(row["manifest"]["entries"]))


if __name__ == "__main__":
    main()
