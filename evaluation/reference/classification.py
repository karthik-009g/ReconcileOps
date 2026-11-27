"""Evaluation-only snapshot classification, separate from application code.

Supports materialized valid and deliberately incomplete source fixtures.
Import failures and chronological revision transitions are separate runtime tests.
The reference never interprets NOTE text as authoritative.
"""
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import json

from investigation import rows
from source_coverage import inspect

IST = ZoneInfo("Asia/Kolkata")
I64_MIN, I64_MAX = -(2**63), 2**63-1


def time(s):
    v = datetime.fromisoformat(s)
    if v.utcoffset() is None:
        raise ValueError("naive instant")
    return v


def ref(s):
    return s.strip().casefold()


def valid_event(e, p):
    a = int(e["signed_amount_minor"])
    k = e["event_type"]
    sign = (k == "PAYMENT" and a > 0) or (k in ("REFUND","FEE","RESERVE") and a < 0) or (k == "ADJUSTMENT" and a != 0)
    return (sign and I64_MIN <= a <= I64_MAX and e["status"] == "FINALIZED"
            and e["currency"] == p["currency"] == "INR"
            and e["settlement_batch_id"] == p["settlement_batch_id"]
            and bool(e["source_reference"]) and time(e["booked_at"]) <= time(p["cutoff_at"]))


def classify(directory: Path, as_of: str, omitted=()):
    instant = time(as_of)
    today = instant.astimezone(IST).date()
    coverage = json.loads((directory / "coverage.json").read_text())
    state = inspect(directory)
    for source in omitted:
        state[source] = "NOT_IMPORTED"
    p = [r for r in rows(directory / "processor_payouts.csv") if time(r["created_at"]) <= instant]
    e = [] if "EVENTS" in omitted else [r for r in rows(directory / "processor_events.csv") if time(r["booked_at"]) <= instant]
    b = [] if "BANK" in omitted else [r for r in rows(directory / "bank_entries.csv") if date.fromisoformat(r["value_date"]) <= today and int(r["signed_amount_minor"]) > 0]
    evidence = [] if "EVIDENCE" in omitted else [r for r in rows(directory / "operational_evidence.csv") if r["kind"] == "PROVIDER_MAP" and time(r["observed_at"]) <= instant]
    relations, eligible, windows = {}, {}, {}
    for payout in p:
        key = (payout["merchant_id"], payout["payout_id"])
        arrival = time(payout["expected_arrival_at"]).astimezone(IST).date()
        lo, hi = arrival-timedelta(days=2), arrival+timedelta(days=5)
        windows[key] = (lo, hi)
        related = [r for r in b if r["merchant_id"] == key[0] and r["currency"] == payout["currency"] and ref(r["bank_reference"]) == ref(key[1])]
        relations[key] = related
        eligible[key] = [r for r in related if lo <= date.fromisoformat(r["value_date"]) <= hi]
    counts = Counter((r["merchant_id"], r["bank_entry_id"]) for candidates in eligible.values() for r in candidates)
    related_ids = {(r["merchant_id"],r["bank_entry_id"]) for candidates in relations.values() for r in candidates}
    outcomes = {}
    for payout in p:
        key = (payout["merchant_id"], payout["payout_id"])
        linked = [r for r in e if r["merchant_id"] == key[0] and r["payout_id"] == key[1]]
        declared = int(payout["declared_amount_minor"])
        computed = sum(int(r["signed_amount_minor"]) for r in linked)
        candidates = eligible[key]
        unique = len(candidates) == 1 and counts[(key[0], candidates[0]["bank_entry_id"])] == 1
        observed = int(candidates[0]["signed_amount_minor"]) if unique else None
        differences = (declared-computed, None if observed is None else observed-computed)
        conflicting = any(len({m["payout_ref"] for m in evidence if m["merchant_id"] == key[0] and m["event_ref"] == r["event_id"]}) > 1 for r in e if r["merchant_id"] == key[0] and any(m["event_ref"] == r["event_id"] and m["payout_ref"] == key[1] and m["merchant_id"] == key[0] for m in evidence))
        integrity = (payout["currency"] != "INR" or payout["status"] != "FINALIZED"
                     or declared <= 0 or not all(valid_event(r, payout) for r in linked)
                     or len({r["event_id"] for r in linked}) != len(linked)
                     or conflicting or any(not I64_MIN <= v <= I64_MAX for v in (computed, declared, *differences) if v is not None))
        lo,hi = windows[key]
        scope_ok = date.fromisoformat(coverage["scope"]["start"]) <= min(lo,today) and date.fromisoformat(coverage["scope"]["end"]) >= min(hi,today)
        complete = scope_ok and all(state[t] == "CONSISTENT" for t in ("PAYOUTS","EVENTS","BANK"))
        if integrity:
            kind = "DATA_INTEGRITY_ERROR"
        elif not complete:
            kind = "INCOMPLETE_SOURCE"
        elif len(candidates)>1 or (candidates and not unique):
            kind = "AMBIGUOUS_MATCH"
        elif unique:
            kind = "MATCHED" if computed == declared == observed else "AMOUNT_MISMATCH"
        elif relations[key]:
            kind = "TIMING_DIFFERENCE"
        elif today <= hi:
            kind = "PENDING_NOT_DUE"
        else:
            kind = "MISSING_BANK_ENTRY"
        outcomes[payout["payout_id"]] = kind
    unclaimed = sorted(r["bank_entry_id"] for r in b if (r["merchant_id"],r["bank_entry_id"]) not in related_ids and state["PAYOUTS"] == "CONSISTENT" and state["BANK"] == "CONSISTENT")
    return {"payouts":outcomes,"unclaimed":unclaimed}
