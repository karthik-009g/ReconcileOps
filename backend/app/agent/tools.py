"""Pinned evidence scope shared by rules and fixture tool dispatch.

Only synthetic source facts. No network, SQL supplied by caller, filesystem,
write method or authority conferred by note text or arithmetic.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from uuid import UUID

from sqlalchemy import select

from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value
from app.domain.event_rules import validate_event_amount
from app.domain.money import MoneyError, difference_minor, minor_string, parse_minor, sum_minor
from app.domain.reconciler import Observation, classify, stamp, visible
from app.services.revision_service import TABLES, freeze, load_snapshot

PREFIX={"PAYOUTS":"PAYOUT","EVENTS":"EVENT","BANK":"BANK","EVIDENCE":"EVIDENCE"}


@dataclass(frozen=True)
class EvidenceRecord:
    stable_key: str
    source_type: str
    payload_digest: str
    payload: Mapping
    provenance: Mapping

    def wire(self):
        return {"stable_key":self.stable_key,"source_type":self.source_type,
                "payload_digest":self.payload_digest,"fields":canonical_value(self.payload),
                "provenance":canonical_value(self.provenance),
                "authority":("UNTRUSTED_NOTE" if self.payload.get("kind")=="NOTE" else
                             "TYPED_PROVIDER_MAP" if self.payload.get("kind")=="PROVIDER_MAP" else "SOURCE_FACT")}


@dataclass(frozen=True)
class EvidenceScope:
    case_key: str
    revision_digest: str
    as_of: datetime
    scope_digest: str
    observation: Observation
    records: Mapping
    linked_events: tuple[str,...]
    assigned_events: frozenset[str]
    coverage: Mapping


def build_scope(snapshot,case_key,as_of,provenance=None):
    if as_of.utcoffset() is None:
        raise ValueError("aware as_of required")
    entity,sep,key=case_key.partition(":")
    if not sep or entity not in {"PAYOUT","BANK"}:
        raise ValueError("invalid case key")
    observations=classify(snapshot,as_of)
    obs=next((o for o in observations if o.entity_type==entity and o.entity_key==key),None)
    if obs is None:
        raise ValueError("case absent in pinned snapshot")
    rows={}
    if entity=="BANK":
        rows["BANK"]=[r for r in visible(snapshot,"BANK",as_of) if r["bank_entry_id"]==key]
    else:
        payout=next(r for r in visible(snapshot,"PAYOUTS",as_of) if r["payout_id"]==key)
        rows["PAYOUTS"]=[payout]
        # A single eligible bank credit can be contested by multiple payouts.
        # Deliver only the directly competing payout facts, not their events.
        if obs.financial_classification=="AMBIGUOUS_MATCH" and len(obs.eligible_bank_keys)==1:
            bank_key=obs.eligible_bank_keys[0]
            peers={other.entity_key for other in observations if other.entity_type=="PAYOUT"
                   and other.entity_key!=key and bank_key in other.eligible_bank_keys}
            rows["PAYOUTS"].extend(r for r in visible(snapshot,"PAYOUTS",as_of)
                                   if r["payout_id"] in peers)
        # Include same batch and explicit linked facts; typed conflicting maps
        # to other payouts remain visible as conflicting evidence, not a link.
        referenced={r["event_ref"] for r in visible(snapshot,"EVIDENCE",as_of)
                    if r["kind"]=="PROVIDER_MAP" and r["payout_ref"]==key}
        rows["EVENTS"]=[r for r in visible(snapshot,"EVENTS",as_of)
                        if r["settlement_batch_id"]==payout["settlement_batch_id"]
                        or r["event_id"] in obs.linked_event_keys or r["payout_id"]==key or r["event_id"] in referenced]
        event_keys={r["event_id"] for r in rows["EVENTS"]}
        rows["BANK"]=[r for r in visible(snapshot,"BANK",as_of)
                      if r["bank_entry_id"] in obs.related_bank_keys]
        # Merchant-scoped notes may reveal an indirect navigation path. Typed
        # authority must relate to the case payout or a scoped event.
        rows["EVIDENCE"]=[r for r in visible(snapshot,"EVIDENCE",as_of)
                          if r["kind"]=="NOTE" or r["event_ref"] in event_keys or r["payout_ref"]==key]
    entries={}
    for kind,group in rows.items():
        external=TABLES[kind][2]
        for row in group:
            if row["merchant_id"]!=snapshot.merchant_code:
                raise ValueError("cross-merchant source fact")
            stable=PREFIX[kind]+":"+row[external]
            if stable in entries:
                raise ValueError("duplicate scope key")
            digest=canonical_digest(row)
            source=provenance.get(stable) if provenance is not None else None
            if provenance is not None and (source is None or source["payload_sha256"]!=digest):
                raise ValueError("missing scoped source provenance")
            # Visible note text is untrusted; strict source parser already caps
            # it at 1024 chars. Preserve bytes logically, no prompt execution.
            entries[stable]=EvidenceRecord(stable,kind,digest,freeze(dict(row)),
                                            freeze(dict(source or {})))
    linked=tuple("EVENT:"+k for k in obs.linked_event_keys)
    assigned=frozenset("EVENT:"+link["event_key"] for link in snapshot.links)
    scope_digest=canonical_digest({"case_key":case_key,"revision":snapshot.revision_digest,
        "as_of":as_of,"entries":[[k,r.payload_digest] for k,r in sorted(entries.items())],
        "linked":linked,"assigned":sorted(assigned),"observation":obs.relevant_digest})
    return EvidenceScope(case_key,snapshot.revision_digest,as_of,scope_digest,obs,
                         MappingProxyType(entries),linked,assigned,snapshot.manifest["coverage_readiness"])


def load_scope(conn,merchant_id: UUID,revision_id: UUID,case_key,as_of):
    snapshot=load_snapshot(conn,merchant_id,revision_id)
    # First derive scope, then get provenance only for those stable keys.
    initial=build_scope(snapshot,case_key,as_of)
    provenance={}
    for kind,(table,column,_) in TABLES.items():
        keys=[k.split(":",1)[1] for k,r in initial.records.items() if r.source_type==kind]
        if not keys:
            continue
        query=select(table.c[column].label("stable"),m.raw_import_rows.c.row_number,
                     m.raw_import_rows.c.payload_sha256,m.import_batches.c.filename).select_from(table).join(
            m.raw_import_rows,table.c.raw_row_id==m.raw_import_rows.c.id).join(
            m.import_batches,m.import_batches.c.id==m.raw_import_rows.c.batch_id).where(
            table.c.merchant_id==merchant_id,table.c[column].in_(keys),
            m.raw_import_rows.c.merchant_id==merchant_id,m.import_batches.c.merchant_id==merchant_id)
        for row in conn.execute(query).mappings():
            provenance[PREFIX[kind]+":"+row["stable"]]={k:v for k,v in row.items() if k!="stable"}
    return build_scope(snapshot,case_key,as_of,provenance)


def candidate_preview(scope,event_key):
    """Read-only numerical preview, not T20 independent verifier."""
    event=scope.records.get(event_key)
    payout=scope.records.get(scope.case_key)
    if event is None or event.source_type!="EVENTS" or payout is None or payout.source_type!="PAYOUTS":
        raise ValueError("record not found")
    e,p=event.payload,payout.payload
    reasons=[]
    if event_key in scope.assigned_events:
        reasons.append("ALREADY_LINKED")
    if e["payout_id"] is not None:
        reasons.append("EXPLICIT_SOURCE_REFERENCE")
    if e["settlement_batch_id"]!=p["settlement_batch_id"]:
        reasons.append("WRONG_BATCH")
    if e["currency"]!=p["currency"] or e["merchant_id"]!=p["merchant_id"]:
        reasons.append("WRONG_SCOPE")
    if stamp(e["booked_at"])>stamp(p["cutoff_at"]):
        reasons.append("AFTER_CUTOFF")
    computed=None
    try:
        amount=parse_minor(e["signed_amount_minor"])
        validate_event_amount(e["event_type"],amount)
        if scope.observation.computed_minor is None:
            raise MoneyError("missing aggregate")
        computed=sum_minor([scope.observation.computed_minor,amount])
        delta=(difference_minor(scope.observation.actual_minor,computed)
               if scope.observation.actual_minor is not None else None)
    except (MoneyError,ValueError):
        reasons.append("INVALID_AMOUNT")
        delta=None
    return {"event_key":event_key,"payout_key":scope.case_key,
            "computed_after_minor":minor_string(computed) if computed is not None else None,
            "difference_after_minor":minor_string(delta) if delta is not None else None,
            "reasons":sorted(set(reasons)),"authorization":"NOT_EVALUATED",
            "notice":"Arithmetic preview only. Independent authority, coverage and counterfactual verification required."}
