"""Server-generated evidence access manifest, never model-supplied."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.canonical import canonical_digest

Arm=Literal["RULES","FIXTURE","FIXED_LIVE","AGENT_LIVE"]
AccessKind=Literal["RULES_READ","FIXTURE_TOOL","FIXED_CONTEXT","AGENT_TOOL"]


class StrictModel(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid",frozen=True)


class EvidenceEntry(StrictModel):
    stable_key: str=Field(min_length=1,max_length=2058)
    payload_digest: str=Field(pattern=r"^[0-9a-f]{64}$")
    access_kind: AccessKind
    source_call_id: str=Field(min_length=1,max_length=128)


class EvidenceAccessManifest(StrictModel):
    schema_version: Literal[1]=1
    scenario_or_job_id: str
    arm: Arm
    attempt: int=Field(ge=1)
    revision_digest: str=Field(pattern=r"^[0-9a-f]{64}$")
    as_of: datetime
    scope_digest: str=Field(pattern=r"^[0-9a-f]{64}$")
    entries: tuple[EvidenceEntry,...]
    budget_consumed: int=Field(ge=0)
    manifest_digest: str=Field(pattern=r"^[0-9a-f]{64}$")

    def verify(self,scope):
        payload=self.model_dump(exclude={"manifest_digest"})
        if canonical_digest(payload)!=self.manifest_digest:
            raise ValueError("manifest digest mismatch")
        if (self.scope_digest!=scope.scope_digest or self.revision_digest!=scope.revision_digest
                or self.as_of!=scope.as_of):
            raise ValueError("manifest scope mismatch")
        keys=[entry.stable_key for entry in self.entries]
        if keys!=sorted(set(keys)):
            raise ValueError("manifest key order or duplicate")
        expected_kind={"RULES":"RULES_READ","FIXTURE":"FIXTURE_TOOL",
                       "FIXED_LIVE":"FIXED_CONTEXT","AGENT_LIVE":"AGENT_TOOL"}[self.arm]
        for entry in self.entries:
            record=scope.records.get(entry.stable_key)
            if (record is None or entry.payload_digest!=record.payload_digest
                    or entry.access_kind!=expected_kind):
                raise ValueError("manifest entry not supported by pinned scope")
        if self.arm in {"FIXTURE","AGENT_LIVE"} and self.budget_consumed>12:
            raise ValueError("manifest call budget exceeded")
        return True


class ManifestBuilder:
    def __init__(self,scope,scenario_or_job_id,arm: Arm,attempt=1):
        self.scope=scope
        self.job_id=scenario_or_job_id
        self.arm=arm
        self.attempt=attempt
        self.entries={}
        self.budget_consumed=0
        self.access_order=[]

    def delivered(self,records,source_call_id):
        kind={"RULES":"RULES_READ","FIXTURE":"FIXTURE_TOOL",
              "FIXED_LIVE":"FIXED_CONTEXT","AGENT_LIVE":"AGENT_TOOL"}[self.arm]
        for record in records:
            if self.scope.records.get(record.stable_key)!=record:
                raise ValueError("unscoped delivered record")
            entry=EvidenceEntry(stable_key=record.stable_key,payload_digest=record.payload_digest,
                                access_kind=kind,source_call_id=source_call_id)
            self.entries.setdefault(record.stable_key,entry)
            self.access_order.append((record.stable_key,source_call_id))

    def seal(self):
        payload={"schema_version":1,"scenario_or_job_id":self.job_id,"arm":self.arm,
                 "attempt":self.attempt,"revision_digest":self.scope.revision_digest,
                 "as_of":self.scope.as_of,"scope_digest":self.scope.scope_digest,
                 "entries":tuple(self.entries[k] for k in sorted(self.entries)),
                 "budget_consumed":self.budget_consumed}
        serial={**payload,"entries":[e.model_dump() for e in payload["entries"]]}
        result=EvidenceAccessManifest(**payload,manifest_digest=canonical_digest(serial))
        result.verify(self.scope)
        return result
