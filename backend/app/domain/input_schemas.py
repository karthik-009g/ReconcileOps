"""Strict typed normalized synthetic input. API money remains decimal strings."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

SourceType = Literal["PAYOUTS", "EVENTS", "BANK", "EVIDENCE"]


class SourceModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


class PayoutInput(SourceModel):
    payout_id: str
    merchant_id: str
    settlement_batch_id: str
    currency: Literal["INR"]
    declared_amount_minor: int
    status: Literal["FINALIZED"]
    created_at: datetime
    cutoff_at: datetime
    expected_arrival_at: datetime


class EventInput(SourceModel):
    event_id: str
    merchant_id: str
    settlement_batch_id: str
    payout_id: str | None
    event_type: Literal["PAYMENT", "FEE", "REFUND", "RESERVE", "ADJUSTMENT"]
    signed_amount_minor: int
    currency: Literal["INR"]
    status: Literal["FINALIZED"]
    booked_at: datetime
    source_reference: str


class BankInput(SourceModel):
    bank_entry_id: str
    merchant_id: str
    bank_reference: str
    currency: Literal["INR"]
    signed_amount_minor: int
    value_date: date
    description: str


class EvidenceInput(SourceModel):
    record_id: str
    merchant_id: str
    kind: Literal["PROVIDER_MAP", "NOTE"]
    lookup_key: str
    event_ref: str | None
    payout_ref: str | None
    observed_at: datetime
    source_reference: str
    text: str


class CoverageScope(SourceModel):
    start: date
    end: date
    timezone: Literal["Asia/Kolkata"]


class CoverageSource(SourceModel):
    complete: bool
    expected_ids: tuple[str, ...]
    payload_sha256: str


class CoverageInput(SourceModel):
    schema_version: Literal[1]
    merchant_id: str
    coverage_id: str
    supersedes_id: str | None
    scope: CoverageScope
    sources: dict[str, CoverageSource]


type NormalizedInput = PayoutInput | EventInput | BankInput | EvidenceInput
