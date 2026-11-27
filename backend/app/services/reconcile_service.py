"""Persist only complete runs. REPLAY is operationally read-only."""
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Engine, select

from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value
from app.domain.case_state import project_case
from app.domain.reconciler import RulesConfig, classify
from app.services.import_service import ActorContext, ImportRejected, lock_actor
from app.services.revision_service import load_snapshot, scoped_rows
from app.services.workflow_state import audit, supersede


@dataclass(frozen=True)
class RunResult:
    run_id: UUID
    revision_id: UUID
    output_digest: str
    observation_count: int


def key_index(conn,mid,table,column):
    return {r[column]:r["id"] for r in scoped_rows(conn,table,mid)}


def persist_observations(conn,mid,rid,observations,payout_ids,bank_ids):
    result={}
    for o in observations:
        key=(o.entity_type,o.entity_key)
        oid=conn.execute(m.reconciliation_observations.insert().values(
            merchant_id=mid,run_id=rid,entity_type=o.entity_type,stable_entity_key=o.entity_key,
            payout_id=payout_ids[o.entity_key] if o.entity_type=="PAYOUT" else None,
            bank_entry_id=bank_ids[o.entity_key] if o.entity_type=="BANK" else None,
            classification=o.financial_classification,expected_minor=o.computed_minor,
            declared_minor=o.declared_minor,actual_minor=o.actual_minor,difference_minor=o.difference_minor,
            declared_difference_minor=o.declared_difference_minor,relevant_hash=o.relevant_digest,
            evidence_json=canonical_value({"linked_event_keys":o.linked_event_keys,"reasons":o.reasons}),
            candidate_keys_json=canonical_value({"eligible":o.eligible_bank_keys,
                                                 "related":o.related_bank_keys,
                                                 "allocated_bank_key":o.allocated_bank_key})
        ).returning(m.reconciliation_observations.c.id)).scalar_one()
        result[key]=oid
    return result


def update_allocations(conn,mid,rid,observations,payout_ids,bank_ids):
    desired={payout_ids[o.entity_key]:(bank_ids[o.allocated_bank_key],o.actual_minor)
             for o in observations if o.entity_type=="PAYOUT" and o.allocated_bank_key is not None}
    prior=conn.execute(select(m.match_allocations).where(m.match_allocations.c.merchant_id==mid,
        m.match_allocations.c.invalidated_run_id.is_(None)).order_by(m.match_allocations.c.id).with_for_update()).mappings()
    retained=set()
    for row in prior:
        pid=row["payout_id"]
        if desired.get(pid)==(row["bank_entry_id"],row["amount_minor"]):
            retained.add(pid)
        else:
            conn.execute(m.match_allocations.update().where(m.match_allocations.c.id==row["id"]).values(
                invalidated_run_id=rid,invalidation_reason="CURRENT_MATCH_NO_LONGER_VALID"))
    for pid,(bid,amount) in desired.items():
        if pid not in retained:
            conn.execute(m.match_allocations.insert().values(merchant_id=mid,payout_id=pid,
                bank_entry_id=bid,amount_minor=amount,created_run_id=rid))


def update_cases(conn,mid,observations,observation_ids,now,applied_case_id=None):
    cases={(r["entity_type"],r["stable_entity_key"]):r for r in conn.execute(select(m.exception_cases)
        .where(m.exception_cases.c.merchant_id==mid).order_by(m.exception_cases.c.id).with_for_update()).mappings()}
    for o in observations:
        key=(o.entity_type,o.entity_key)
        old=cases.get(key)
        prior_hash=None
        if old is not None:
            prior_hash=conn.execute(select(m.reconciliation_observations.c.relevant_hash).where(
                m.reconciliation_observations.c.merchant_id==mid,
                m.reconciliation_observations.c.id==old["latest_observation_id"])).scalar_one()
        values=project_case(old,prior_hash,o,observation_ids[key],now)
        if values is None:
            continue
        if old is None:
            conn.execute(m.exception_cases.insert().values(merchant_id=mid,entity_type=key[0],
                stable_entity_key=key[1],**values))
        else:
            if old["id"]==applied_case_id:
                if old["workflow_state"]!="APPROVED" or o.financial_classification!="MATCHED":
                    raise ValueError("apply case not matched")
                values.update(workflow_state="RESOLVED_BY_ACTION",
                    evidence_version=old["evidence_version"]+1,workflow_version=old["workflow_version"]+1,
                    updated_at=now)
            elif "workflow_state" in values:
                supersede(conn,mid,old["id"],now,"OBSERVATION_CHANGED")
                audit(conn,mid,None,"CASE",old["id"],"OBSERVATION_CHANGED",now,
                      before=prior_hash,after=o.relevant_digest)
            conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==old["id"]).values(**values))
    # Bank-only observations cease to exist when a credit becomes related or
    # coverage is lost. Hide the old observation from current counts, keep its
    # historical case, and mark resolved only when a valid allocation exists.
    allocated={o.allocated_bank_key for o in observations if o.allocated_bank_key is not None}
    for key,old in cases.items():
        if key in observation_ids or key[0]!="BANK":
            continue
        state="RESOLVED_BY_DATA" if key[1] in allocated else "OPEN"
        if old["current_visible"] or old["workflow_state"]!=state:
            supersede(conn,mid,old["id"],now,"OBSERVATION_HIDDEN")
            conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==old["id"]).values(
                current_visible=False,workflow_state=state,updated_at=now,
                evidence_version=old["evidence_version"]+1,workflow_version=old["workflow_version"]+1))


def run_reconciliation(engine: Engine,actor: ActorContext,as_of: datetime | None=None,
                       mode="CURRENT",prior_run_id: UUID | None=None) -> RunResult:
    started=datetime.now(UTC)
    with engine.begin() as conn:
        merchant=lock_actor(conn,actor)
        mid=merchant["id"]
        config=RulesConfig()
        if mode=="CURRENT":
            if prior_run_id is not None or as_of is None or as_of.utcoffset() is None or as_of>started:
                raise ImportRejected("INVALID_RUN_CONTEXT")
            if merchant["latest_current_as_of"] is not None and as_of<merchant["latest_current_as_of"]:
                raise ImportRejected("STALE_AS_OF")
            revision_id=merchant["current_revision_id"]
            if revision_id is None:
                raise ImportRejected("NO_DATASET_REVISION")
        elif mode=="REPLAY":
            if prior_run_id is None or as_of is not None:
                raise ImportRejected("PINNED_RUN_REQUIRED")
            prior=conn.execute(select(m.reconciliation_runs).where(m.reconciliation_runs.c.merchant_id==mid,
                m.reconciliation_runs.c.id==prior_run_id)).mappings().one_or_none()
            if prior is None:
                raise ImportRejected("RUN_NOT_FOUND")
            if (prior["rules_config_json"]!=config.payload()
                    or prior["rules_digest"]!=canonical_digest(config.payload())):
                raise ImportRejected("RULES_VERSION_UNAVAILABLE")
            revision_id,as_of=prior["revision_id"],prior["as_of"]
        else:
            raise ImportRejected("INVALID_RUN_MODE")
        snapshot=load_snapshot(conn,mid,revision_id)
        observations=classify(snapshot,as_of,config)
        rules=config.payload()
        input_digest=canonical_digest({"revision_digest":snapshot.revision_digest,
                                       "as_of":as_of,"rules":rules})
        output_digest=canonical_digest([o.payload() for o in observations])
        if mode=="REPLAY" and (input_digest!=prior["input_digest"] or output_digest!=prior["output_digest"]):
            raise ImportRejected("REPLAY_DIVERGENCE")
        run_id=conn.execute(m.reconciliation_runs.insert().values(merchant_id=mid,
            revision_id=revision_id,initiated_by=actor.user_id,as_of=as_of,mode=mode,
            rules_version=config.version,rules_config_json=rules,rules_digest=canonical_digest(rules),
            input_digest=input_digest,output_digest=output_digest,started_at=started,
            ended_at=datetime.now(UTC)).returning(m.reconciliation_runs.c.id)).scalar_one()
        payout_ids=key_index(conn,mid,m.processor_payouts,"provider_payout_id")
        bank_ids=key_index(conn,mid,m.bank_entries,"bank_entry_id")
        observation_ids=persist_observations(conn,mid,run_id,observations,payout_ids,bank_ids)
        if mode=="CURRENT":
            update_allocations(conn,mid,run_id,observations,payout_ids,bank_ids)
            update_cases(conn,mid,observations,observation_ids,datetime.now(UTC))
            conn.execute(m.merchants.update().where(m.merchants.c.id==mid).values(
                current_run_id=run_id,latest_current_as_of=as_of))
        return RunResult(run_id,revision_id,output_digest,len(observations))
