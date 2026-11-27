"""Evaluation-only exact arithmetic reference for narrow valid source snapshots.

No production imports, coverage verdict, financial classification or authorization.
Compare against written source-derived expectations, never generate expected labels.
"""
from csv import DictReader
from decimal import Decimal, localcontext
from datetime import datetime, date, timedelta
from pathlib import Path

MIN_I64 = -(2**63)
MAX_I64 = 2**63 - 1


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(DictReader(stream))


def minor(value: str) -> Decimal:
    result = Decimal(value)
    if not result.is_finite() or result != result.to_integral_value():
        raise ValueError("noninteger amount")
    if not MIN_I64 <= result <= MAX_I64:
        raise OverflowError("source amount outside int64")
    return result


def check_range(value: Decimal) -> int:
    if not MIN_I64 <= value <= MAX_I64:
        raise OverflowError("aggregate outside int64")
    return int(value)


def calculate(directory: Path, as_of: str) -> dict:
    payouts = read_rows(directory / "processor_payouts.csv")
    events = read_rows(directory / "processor_events.csv")
    bank = read_rows(directory / "bank_entries.csv")
    if len(payouts) != 1:
        raise ValueError("reference slice supports one payout only")
    payout = payouts[0]
    instant = datetime.fromisoformat(as_of)
    if instant.utcoffset() is None:
        raise ValueError("as_of requires offset")
    cutoff = datetime.fromisoformat(payout["cutoff_at"])
    arrival = datetime.fromisoformat(payout["expected_arrival_at"]).date()
    scoped = [e for e in events if e["merchant_id"] == payout["merchant_id"]
              and e["payout_id"] == payout["payout_id"]]
    if len({e["event_id"] for e in scoped}) != len(scoped):
        raise ValueError("duplicate scoped event")
    if payout["status"] != "FINALIZED" or payout["currency"] != "INR":
        raise ValueError("unsupported payout")
    with localcontext() as context:
        context.prec = 80
        total = Decimal(0)
        for event in scoped:
            if (event["settlement_batch_id"] != payout["settlement_batch_id"]
                    or event["status"] != "FINALIZED" or event["currency"] != "INR"
                    or datetime.fromisoformat(event["booked_at"]) > min(cutoff, instant)):
                raise ValueError("ineligible explicit association")
            amount = minor(event["signed_amount_minor"])
            kind = event["event_type"]
            if not ((kind == "PAYMENT" and amount > 0)
                    or (kind in {"FEE", "REFUND", "RESERVE"} and amount < 0)
                    or (kind == "ADJUSTMENT" and amount != 0 and event["source_reference"])):
                raise ValueError("invalid event sign/type")
            total += amount
        declared = minor(payout["declared_amount_minor"])
        if declared <= 0:
            raise ValueError("nonpositive payout")
        candidates = [b for b in bank if b["merchant_id"] == payout["merchant_id"]
                      and b["currency"] == "INR"
                      and b["bank_reference"].strip().casefold() == payout["payout_id"].strip().casefold()
                      and arrival - timedelta(days=2) <= date.fromisoformat(b["value_date"])
                      <= min(arrival + timedelta(days=5), instant.date())
                      and minor(b["signed_amount_minor"]) > 0]
        observed = minor(candidates[0]["signed_amount_minor"]) if len(candidates) == 1 else None
        return {
            "computed_minor": check_range(total),
            "declared_minor": check_range(declared),
            "bank_minor": check_range(observed) if observed is not None else None,
            "declared_difference_minor": check_range(declared - total),
            "difference_minor": check_range(observed - total) if observed is not None else None,
            "linked_event_count": len(scoped),
            "eligible_bank_count": len(candidates),
        }
