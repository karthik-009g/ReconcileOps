"""Typed model output is a hypothesis, never authorization."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CandidateModel(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")


Cause=Literal["MISSING_ASSOCIATION","WRONG_BATCH","AFTER_CUTOFF","TIMING_DIFFERENCE","MISSING_BANK_ENTRY",
              "AMBIGUOUS_CANDIDATES","INSUFFICIENT_EVIDENCE","UNEXPLAINED"]
Predicate=Literal["PROVIDER_MAP_SUPPORTS_LINK","EVENT_WRONG_BATCH","EVENT_AFTER_CUTOFF",
                  "OBSERVATION_TIMING_DIFFERENCE","OBSERVATION_MISSING_BANK_ENTRY","AMBIGUOUS_ASSOCIATION"]


class Claim(CandidateModel):
    predicate: Predicate
    keys: list[str]=Field(min_length=1,max_length=3)


class Hypothesis(CandidateModel):
    id: str=Field(min_length=1,max_length=32)
    cause: Cause
    candidate_event_key: str | None=None
    evidence_keys: list[str]=Field(default_factory=list,max_length=12)
    contradictory_keys: list[str]=Field(default_factory=list,max_length=12)
    claims: list[Claim]=Field(default_factory=list,max_length=12)
    next_evidence_needed: list[str]=Field(default_factory=list,max_length=12)


class LinkAction(CandidateModel):
    type: Literal["LINK_EXISTING_EVENT"]
    event_key: str=Field(min_length=7,max_length=2058,pattern=r"^EVENT:.+$")
    payout_key: str=Field(min_length=8,max_length=2058,pattern=r"^PAYOUT:.+$")


class Candidate(CandidateModel):
    case_key: str=Field(min_length=1,max_length=2058)
    hypotheses: list[Hypothesis]=Field(max_length=6)
    selected_id: str | None
    action: LinkAction | None
    abstain: bool
    summary: str=Field(max_length=1024)

    @model_validator(mode="after")
    def bounded(self):
        ids=[h.id for h in self.hypotheses]
        if len(ids)!=len(set(ids)) or (self.selected_id is not None and self.selected_id not in ids):
            raise ValueError("invalid hypothesis selection")
        if self.abstain and self.action is not None:
            raise ValueError("abstention cannot request action")
        if self.action is not None and self.selected_id is None:
            raise ValueError("action requires selected hypothesis")
        for h in self.hypotheses:
            for values in (h.evidence_keys,h.contradictory_keys,h.next_evidence_needed):
                if any(not v or len(v)>2058 for v in values) or len(values)!=len(set(values)):
                    raise ValueError("invalid bounded list")
            if h.candidate_event_key is not None and (not h.candidate_event_key.startswith("EVENT:") or not 6<len(h.candidate_event_key)<=2058):
                raise ValueError("invalid candidate event")
            if any(any(not k or len(k)>2058 for k in c.keys) for c in h.claims):
                raise ValueError("invalid claim keys")
        return self
