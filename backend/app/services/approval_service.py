"""Human-gated proposal publication, decisions and atomic whole-event apply.

No client-supplied manifest or candidate endpoint. Trusted worker publication
takes the pinned server-generated manifest and re-verifies inside the lock.
"""
import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select

from app.agent.candidates import Candidate
from app.agent.evidence_verifier import verify_candidate
from app.agent.models import EvidenceAccessManifest, ManifestBuilder
from app.agent.tools import build_scope
from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value
from app.domain.reconciler import RulesConfig, classify
from app.domain.workflow import transition
from app.services.reconcile_service import (
    key_index,
    persist_observations,
    update_allocations,
    update_cases,
)
from app.services.revision_service import load_snapshot, publish_revision
from app.services.workflow_state import POLICY, audit, invalidate_revision


class ResolutionError(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def now():
    return datetime.now(UTC)


def locked(conn,table,mid,key):
    row=conn.execute(select(table).where(table.c.merchant_id==mid,table.c.id==key).with_for_update()).mappings().one_or_none()
    if row is None:
        raise ResolutionError("NOT_FOUND")
    return row


def lock_identity(conn,user,role):
    merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==user.merchant_id)
        .with_for_update()).mappings().one_or_none()
    identity=conn.execute(select(m.users).where(m.users.c.id==user.user_id,
        m.users.c.merchant_id==user.merchant_id).with_for_update()).mappings().one_or_none()
    if (merchant is None or identity is None or not identity["active"] or
            identity["auth_version"]!=user.auth_version or identity["role"]!=user.role):
        raise ResolutionError("UNAUTHENTICATED")
    if user.role!=role:
        raise ResolutionError("FORBIDDEN")
    return merchant


def current_context(conn,merchant,case):
    mid=merchant["id"]
    if not case["current_visible"] or merchant["current_run_id"] is None:
        raise ResolutionError("STALE_CONTEXT")
    obs=locked(conn,m.reconciliation_observations,mid,case["latest_observation_id"])
    run=locked(conn,m.reconciliation_runs,mid,obs["run_id"])
    if (run["id"]!=merchant["current_run_id"] or run["revision_id"]!=merchant["current_revision_id"]
            or run["mode"]!="CURRENT" or obs["classification"]=="MATCHED"
            or run["rules_digest"]!=canonical_digest(RulesConfig().payload())):
        raise ResolutionError("STALE_CONTEXT")
    return run,obs


def content_digest(values):
    fields=("merchant_id","case_id","investigation_id","initiator_id","revision_id","observation_hash",
        "case_evidence_version","creation_workflow_version","policy_version","rules_digest","as_of",
        "action_args_json","claims_json","manifest_json","simulation_json","verifier_json")
    return canonical_digest({k:str(values[k]) if k.endswith("_id") else values[k] for k in fields})


def publish_verified(conn,merchant,case,job,candidate,manifest):
    """Internal transaction only; T23 worker must fence job before calling."""
    mid=merchant["id"]
    run,obs=current_context(conn,merchant,case)
    if (case["workflow_state"]!="INVESTIGATING" or job["status"]!="RUNNING"
            or job["case_id"]!=case["id"] or job["merchant_id"]!=mid
            or job["revision_id"]!=run["revision_id"] or job["observation_hash"]!=obs["relevant_hash"]
            or job["case_evidence_version"]!=case["evidence_version"] or job["as_of"]!=run["as_of"]
            or job["policy_version"]!=POLICY or job["rules_digest"]!=run["rules_digest"]
            or manifest.scenario_or_job_id!=str(job["id"]) or manifest.attempt!=job["attempt_no"]
            or manifest.arm!=job["mode"] or job["lease_until"] is None
            or min(job["lease_until"],job["deadline_at"])<=conn.execute(select(func.clock_timestamp())).scalar_one()):
        raise ResolutionError("STALE_CONTEXT")
    initiator=locked(conn,m.users,mid,job["initiator_id"])
    if (not initiator["active"] or initiator["role"]!="ANALYST"
            or initiator["auth_version"]!=job["limit_json"].get("auth_version",initiator["auth_version"])):
        raise ResolutionError("FORBIDDEN")
    snapshot=load_snapshot(conn,mid,run["revision_id"])
    scope=build_scope(snapshot,case["entity_type"]+":"+case["stable_entity_key"],run["as_of"])
    result=verify_candidate(snapshot,scope,manifest,candidate)
    if result["action_status"]!="ELIGIBLE":
        raise ResolutionError("INELIGIBLE_CANDIDATE")
    state,version=transition(case["workflow_state"],"PUBLISH_VERIFIED","SYSTEM",case["workflow_version"])
    values=dict(merchant_id=mid,case_id=case["id"],investigation_id=job["id"],initiator_id=job["initiator_id"],
        revision_id=run["revision_id"],observation_hash=obs["relevant_hash"],case_evidence_version=case["evidence_version"],
        creation_workflow_version=version,policy_version=POLICY,rules_digest=run["rules_digest"],as_of=run["as_of"],
        action_args_json={"action_type":"LINK_EXISTING_EVENT","event_key":candidate.action.event_key,
                          "payout_key":candidate.action.payout_key},
        claims_json=canonical_value(candidate.model_dump()),manifest_json=canonical_value(manifest.model_dump()),
        simulation_json=canonical_value(result["simulation"]),verifier_json=canonical_value(result))
    digest=content_digest(values)
    pid=conn.execute(m.resolution_proposals.insert().values(**values,proposal_digest=digest,state="PROPOSED")
        .returning(m.resolution_proposals.c.id)).scalar_one()
    stamp=now()
    conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==case["id"]).values(
        workflow_state=state,workflow_version=version,updated_at=stamp))
    conn.execute(m.investigations.update().where(m.investigations.c.id==job["id"]).values(
        status="COMPLETED",finished_at=stamp,lease_token=None,lease_until=None,finding_json=canonical_value(result)))
    audit(conn,mid,job["initiator_id"],"PROPOSAL",pid,"PROPOSED",stamp,after=digest)
    return pid,digest


def fresh(conn,merchant,case,proposal,expected_version):
    run,obs=current_context(conn,merchant,case)
    if (proposal["revision_id"]!=run["revision_id"] or proposal["observation_hash"]!=obs["relevant_hash"]
            or proposal["case_evidence_version"]!=case["evidence_version"] or expected_version!=case["workflow_version"]
            or proposal["rules_digest"]!=run["rules_digest"] or proposal["policy_version"]!=POLICY
            or content_digest(proposal)!=proposal["proposal_digest"] or run["as_of"]<proposal["as_of"]):
        raise ResolutionError("STALE_CONTEXT")
    snapshot=load_snapshot(conn,merchant["id"],run["revision_id"])
    key=case["entity_type"]+":"+case["stable_entity_key"]
    old_scope=build_scope(snapshot,key,proposal["as_of"])
    new_scope=build_scope(snapshot,key,run["as_of"])
    # A later as_of can preserve approval only if visible facts and the
    # independently calculated eligibility remain identical. Reuse no old
    # manifest as proof of a new attempt: revalidate original delivered facts.
    if ({k:r.payload_digest for k,r in old_scope.records.items()}!=
            {k:r.payload_digest for k,r in new_scope.records.items()}
            or old_scope.observation.relevant_digest!=new_scope.observation.relevant_digest):
        raise ResolutionError("STALE_CONTEXT")
    manifest=EvidenceAccessManifest.model_validate_json(json.dumps(proposal["manifest_json"]))
    candidate=Candidate.model_validate(proposal["claims_json"])
    original=verify_candidate(snapshot,old_scope,manifest,candidate)
    if canonical_value(original)!=proposal["verifier_json"] or original["action_status"]!="ELIGIBLE":
        raise ResolutionError("VERIFICATION_FAILED")
    # Rebind only already delivered identical facts to the later scope and
    # independently re-evaluate every predicate; not a new agent delivery.
    builder=ManifestBuilder(new_scope,manifest.scenario_or_job_id,manifest.arm,manifest.attempt)
    builder.budget_consumed=manifest.budget_consumed
    for entry in manifest.entries:
        builder.delivered([new_scope.records[entry.stable_key]],entry.source_call_id)
    result=verify_candidate(snapshot,new_scope,builder.seal(),candidate)
    if result["action_status"]!="ELIGIBLE":
        raise ResolutionError("VERIFICATION_FAILED")
    return run,result


def request_hash(user,operation,pid,digest,reason=None):
    return canonical_digest({"actor":str(user.user_id),"operation":operation,"proposal_id":str(pid),
                             "expected_proposal_digest":digest,"reason":reason})


def validate_key(key):
    if not isinstance(key,str) or not 1<=len(key)<=128 or any(ord(c)<33 or ord(c)>126 for c in key):
        raise ResolutionError("INVALID_IDEMPOTENCY_KEY")


def context_for(conn,user,pid):
    merchant=lock_identity(conn,user,"REVIEWER")
    mid=merchant["id"]
    found=conn.execute(select(m.resolution_proposals.c.case_id).where(m.resolution_proposals.c.id==pid,
        m.resolution_proposals.c.merchant_id==mid)).scalar_one_or_none()
    if found is None:
        raise ResolutionError("NOT_FOUND")
    case=locked(conn,m.exception_cases,mid,found)
    proposal=locked(conn,m.resolution_proposals,mid,pid)
    if proposal["initiator_id"]==user.user_id:
        raise ResolutionError("SELF_REVIEW")
    return merchant,case,proposal


def decision_result(row):
    return {"decision_id":str(row["id"]),"proposal_id":str(row["proposal_id"]),
            "decision":row["decision"],"workflow_version":row["workflow_version_after"],
            "approved_digest":row["approved_digest"]}


def _decide(engine,user,pid,digest,key,operation,reason):
    validate_key(key)
    if operation not in {"APPROVE","REJECT"} or not isinstance(reason,str) or not 1<=len(reason.strip())<=1024 or len(reason)>1024:
        raise ResolutionError("INVALID_DECISION")
    digest_request=request_hash(user,operation,pid,digest,reason)
    with engine.begin() as conn:
        merchant,case,proposal=context_for(conn,user,pid)
        mid=merchant["id"]
        stored=conn.execute(select(m.approval_decisions).where(m.approval_decisions.c.merchant_id==mid,
            m.approval_decisions.c.reviewer_id==user.user_id,m.approval_decisions.c.idempotency_key==key)).mappings().one_or_none()
        if stored:
            if stored["request_digest"]!=digest_request:
                raise ResolutionError("IDEMPOTENCY_CONFLICT")
            return decision_result(stored)
        if proposal["state"]=="STALE":
            raise ResolutionError("STALE_CONTEXT")
        if proposal["state"]!="PROPOSED" or case["workflow_state"]!="AWAITING_REVIEW":
            raise ResolutionError("TERMINAL_DECISION")
        if digest!=proposal["proposal_digest"]:
            raise ResolutionError("DIGEST_MISMATCH")
        fresh(conn,merchant,case,proposal,proposal["creation_workflow_version"])
        state,version=transition(case["workflow_state"],operation,"REVIEWER",case["workflow_version"])
        stamp=now()
        row=conn.execute(m.approval_decisions.insert().values(merchant_id=mid,proposal_id=pid,reviewer_id=user.user_id,
            decision=operation,reason=reason,approved_digest=digest,evidence_version=case["evidence_version"],
            workflow_version_after=version,idempotency_key=key,request_digest=digest_request,created_at=stamp)
            .returning(m.approval_decisions)).mappings().one()
        conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==pid).values(
            state="APPROVED" if operation=="APPROVE" else "REJECTED"))
        conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==case["id"]).values(
            workflow_state=state,workflow_version=version,updated_at=stamp))
        audit(conn,mid,user.user_id,"PROPOSAL",pid,operation,stamp,after=digest)
        return decision_result(row)


def _apply(engine,user,pid,digest,key):
    validate_key(key)
    request=request_hash(user,"APPLY",pid,digest)
    with engine.begin() as conn:
        merchant,case,proposal=context_for(conn,user,pid)
        mid=merchant["id"]
        stored=conn.execute(select(m.applied_actions).where(m.applied_actions.c.merchant_id==mid,
            m.applied_actions.c.applied_by==user.user_id,m.applied_actions.c.idempotency_key==key)).mappings().one_or_none()
        if stored:
            if stored["request_digest"]!=request:
                raise ResolutionError("IDEMPOTENCY_CONFLICT")
            return stored["result_json"]
        if proposal["state"]=="STALE":
            raise ResolutionError("STALE_CONTEXT")
        if proposal["state"]!="APPROVED" or case["workflow_state"]!="APPROVED":
            raise ResolutionError("NOT_APPROVED")
        if digest!=proposal["proposal_digest"]:
            raise ResolutionError("DIGEST_MISMATCH")
        decision=conn.execute(select(m.approval_decisions).where(m.approval_decisions.c.merchant_id==mid,
            m.approval_decisions.c.proposal_id==pid).with_for_update()).mappings().one_or_none()
        if (decision is None or decision["decision"]!="APPROVE" or decision["reviewer_id"]!=user.user_id
                or decision["approved_digest"]!=digest or decision["evidence_version"]!=case["evidence_version"]):
            raise ResolutionError("NOT_APPROVED_BY_REVIEWER")
        prior,result=fresh(conn,merchant,case,proposal,decision["workflow_version_after"])
        action=proposal["action_args_json"]
        event=action["event_key"].split(":",1)[1]
        payout=action["payout_key"].split(":",1)[1]
        event_ids=key_index(conn,mid,m.processor_events,"provider_event_id")
        payout_ids=key_index(conn,mid,m.processor_payouts,"provider_payout_id")
        bank_ids=key_index(conn,mid,m.bank_entries,"bank_entry_id")
        stamp=now()
        lid=uuid4()
        conn.execute(m.event_payout_links.insert().values(id=lid,merchant_id=mid,event_id=event_ids[event],
            payout_id=payout_ids[payout],basis="APPROVED_ACTION",proposal_id=pid,created_at=stamp))
        revision,changed=publish_revision(conn,merchant,"COVERAGE",stamp)
        if not changed:
            raise ResolutionError("REVISION_NOT_CHANGED")
        snapshot=load_snapshot(conn,mid,revision)
        config=RulesConfig()
        observations=classify(snapshot,prior["as_of"],config)
        target=next(o for o in observations if o.entity_type=="PAYOUT" and o.entity_key==payout)
        if target.financial_classification!="MATCHED" or target.payload()!=result["simulation"]["after"]:
            raise ResolutionError("COUNTERFACTUAL_DIVERGENCE")
        old=conn.execute(select(m.reconciliation_observations).where(m.reconciliation_observations.c.merchant_id==mid,
            m.reconciliation_observations.c.run_id==prior["id"],m.reconciliation_observations.c.classification=="MATCHED")).mappings().all()
        current={(o.entity_type,o.entity_key):o for o in observations}
        for row in old:
            matched=current.get((row["entity_type"],row["stable_entity_key"]))
            if (matched is None or matched.financial_classification!="MATCHED" or
                    matched.allocated_bank_key!=row["candidate_keys_json"]["allocated_bank_key"]):
                raise ResolutionError("OTHER_MATCH_INVALIDATED")
        rid=conn.execute(m.reconciliation_runs.insert().values(merchant_id=mid,revision_id=revision,
            initiated_by=user.user_id,as_of=prior["as_of"],mode="CURRENT",rules_version=config.version,
            rules_config_json=config.payload(),rules_digest=canonical_digest(config.payload()),
            input_digest=canonical_digest({"revision_digest":snapshot.revision_digest,"as_of":prior["as_of"],"rules":config.payload()}),
            output_digest=canonical_digest([o.payload() for o in observations]),started_at=stamp,ended_at=now())
            .returning(m.reconciliation_runs.c.id)).scalar_one()
        ids=persist_observations(conn,mid,rid,observations,payout_ids,bank_ids)
        aid=uuid4()
        response={"action_id":str(aid),"proposal_id":str(pid),"event_link_id":str(lid),
                  "revision_id":str(revision),"verification_run_id":str(rid),"financial_classification":"MATCHED",
                  "computed_minor":str(target.computed_minor)}
        conn.execute(m.applied_actions.insert().values(id=aid,merchant_id=mid,proposal_id=pid,event_link_id=lid,
            resulting_revision_id=revision,verification_run_id=rid,applied_by=user.user_id,
            idempotency_key=key,request_digest=request,result_json=response,applied_at=now()))
        invalidate_revision(conn,mid,stamp,except_case=case["id"])
        update_allocations(conn,mid,rid,observations,payout_ids,bank_ids)
        update_cases(conn,mid,observations,ids,stamp,applied_case_id=case["id"])
        conn.execute(m.merchants.update().where(m.merchants.c.id==mid).values(
            current_run_id=rid,latest_current_as_of=prior["as_of"]))
        conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==pid).values(state="APPLIED"))
        audit(conn,mid,user.user_id,"PROPOSAL",pid,"APPLIED",now(),after=digest,payload=response)
        return response



def failed_attempt(engine,user,pid,operation,code):
    """Record safe failed attempts separately, after rollback, never as success."""
    try:
        with engine.begin() as conn:
            merchant=lock_identity(conn,user,"REVIEWER")
            row=conn.execute(select(m.resolution_proposals.c.id).where(m.resolution_proposals.c.id==pid,
                m.resolution_proposals.c.merchant_id==merchant["id"])).scalar_one_or_none()
            if row is not None:
                audit(conn,merchant["id"],user.user_id,"PROPOSAL",pid,"RESOLUTION_REFUSED",now(),
                      payload={"operation":operation,"code":code})
    except Exception:
        # An unavailable audit DB cannot turn a rolled-back operation into a success.
        return


def decide(engine,user,pid,digest,key,operation,reason):
    try:
        return _decide(engine,user,pid,digest,key,operation,reason)
    except Exception as exc:
        failed_attempt(engine,user,pid,operation,exc.code if isinstance(exc,ResolutionError) else "TRANSACTION_FAILED")
        raise


def apply(engine,user,pid,digest,key):
    try:
        return _apply(engine,user,pid,digest,key)
    except Exception as exc:
        failed_attempt(engine,user,pid,"APPLY",exc.code if isinstance(exc,ResolutionError) else "TRANSACTION_FAILED")
        raise
