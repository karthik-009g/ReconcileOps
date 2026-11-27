"""Pure source fact and link rules; association never follows arithmetic alone."""
from datetime import datetime
from typing import Any

from app.domain.money import checked_minor

DEBIT_TYPES = frozenset({"FEE", "REFUND", "RESERVE"})
EVENT_TYPES = DEBIT_TYPES | {"PAYMENT", "ADJUSTMENT"}


def validate_event_amount(kind: str, amount: int) -> None:
    checked_minor(amount)
    if ((kind == "PAYMENT" and amount > 0)
            or (kind in DEBIT_TYPES and amount < 0)
            or (kind == "ADJUSTMENT" and amount != 0)):
        return
    raise ValueError("invalid event type or amount sign")


def normalized_bank_reference(value: str) -> str:
    if not value.isascii() or not value.strip():
        raise ValueError("bank comparison requires a nonempty ASCII reference")
    return value.strip().casefold()


def source_link_violations(event: Any, payout: Any) -> tuple[str, ...]:
    """Same pure predicate for immediate or delayed explicit source links.

    This does not decide existing-link state; the transaction must lock and
    enforce whole-event uniqueness and conflict with any previous association.
    """
    violations = []
    for field, code in (("merchant_id", "WRONG_MERCHANT"), ("currency", "WRONG_CURRENCY"),
                        ("settlement_batch_id", "WRONG_BATCH")):
        if getattr(event, field) != getattr(payout, field):
            violations.append(code)
    if event.payout_id != payout.payout_id:
        violations.append("WRONG_EXPLICIT_REFERENCE")
    if event.currency != "INR" or event.status != "FINALIZED" or payout.status != "FINALIZED":
        violations.append("NOT_FINALIZED_INR")
    if not event.source_reference.strip():
        violations.append("MISSING_SOURCE_REFERENCE")
    if not isinstance(event.booked_at, datetime) or not isinstance(payout.cutoff_at, datetime):
        violations.append("INVALID_TIMESTAMP")
    elif event.booked_at > payout.cutoff_at:
        violations.append("AFTER_CUTOFF")
    try:
        validate_event_amount(event.event_type, event.signed_amount_minor)
    except ValueError:
        violations.append("INVALID_EVENT_AMOUNT")
    return tuple(violations)
