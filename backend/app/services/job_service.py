"""Durable offline investigations with DB-clock leases and fenced writes."""
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.agent.candidates import Candidate
from app.agent.evidence_verifier import full_candidates, verify_candidate
from app.agent.registry import Registry
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value
from app.domain.reconciler import RulesConfig
from app.domain.simulation import simulate_link
from app.domain.workflow import transition
from app.services.approval_service import (
    ResolutionError,
    current_context,
    lock_identity,
    locked,
    publish_verified,
)
from app.services.revision_service import load_snapshot
from app.services.workflow_state import POLICY, audit

ACTIVE=("QUEUED","RUNNING")
LIMITS={"models":6,"tools":12,"input_tokens":24000,"output_tokens":6000}
ZERO={k:0 for k in LIMITS}


@dataclass(frozen=True)
class Lease:
    merchant_id: UUID
    case_id: UUID
    job_id: UUID
    attempt: int
    token: UUID


def clock(conn):
    return conn.execute(select(func.clock_timestamp())).scalar_one()


def enqueue(engine,user,case_id,mode):
    if mode not in {"RULES","FIXTURE"}:
        raise ResolutionError("LIVE_DISABLED")
    with engine.begin() as conn:
        merchant=lock_identity(conn,user,"ANALYST")
        mid=merchant["id"]
        case=locked(conn,m.exception_cases,mid,case_id)
        run,obs=current_context(conn,merchant,case)
        prior=conn.execute(select(m.investigations).where(m.investigations.c.merchant_id==mid,
            m.investigations.c.case_id==case_id,m.investigations.c.status.in_(ACTIVE))).mappings().one_or_none()
        if prior:
            if prior["mode"]==mode and prior["initiator_id"]==user.user_id:
                return prior["id"]
            raise ResolutionError("ACTIVE_JOB_CONFLICT")
        try:
            state,version=transition(case["workflow_state"],"START","ANALYST",case["workflow_version"])
        except ValueError:
            raise ResolutionError("ILLEGAL_WORKFLOW") from None
        stamp=clock(conn)
        jid=conn.execute(m.investigations.insert().values(merchant_id=mid,case_id=case_id,initiator_id=user.user_id,
            revision_id=run["revision_id"],observation_hash=obs["relevant_hash"],
            case_evidence_version=case["evidence_version"],as_of=run["as_of"],rules_digest=run["rules_digest"],
            policy_version=POLICY,mode=mode,status="QUEUED",requested_at=stamp,
            queue_expires_at=stamp+timedelta(seconds=120),deadline_at=stamp+timedelta(seconds=210),
            counters_json=ZERO,limit_json=LIMITS|{"auth_version":user.auth_version})
            .returning(m.investigations.c.id)).scalar_one()
        conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==case_id).values(
            workflow_state=state,workflow_version=version,updated_at=stamp))
        audit(conn,mid,user.user_id,"INVESTIGATION",jid,"QUEUED",stamp)
        return jid


def terminate(conn,job,case,status,code,stamp,finding=None):
    mid=job["merchant_id"]
    conn.execute(m.investigations.update().where(m.investigations.c.id==job["id"]).values(
        status=status,lease_token=None,lease_until=None,finished_at=stamp,
        error_json={"code":code} if code else None,finding_json=canonical_value(finding) if finding else None))
    if case["workflow_state"]=="INVESTIGATING" and case["evidence_version"]==job["case_evidence_version"]:
        state,version=transition(case["workflow_state"],"ABSTAIN" if status=="NEEDS_EVIDENCE" else "FAIL",
                                 "SYSTEM",case["workflow_version"])
        conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==case["id"]).values(
            workflow_state=state,workflow_version=version,updated_at=stamp))
    audit(conn,mid,None,"INVESTIGATION",job["id"],status,stamp,payload={"code":code})


def claim_next(engine,merchant_id=None):
    # Candidate read is nonlocking. Lock merchant first, then case and job
    # in consistent order; competing workers skip locked merchant/job rows.
    with engine.begin() as conn:
        stamp=clock(conn)
        query=(select(m.investigations.c.id,m.investigations.c.merchant_id,m.investigations.c.case_id)
            .where((m.investigations.c.status=="QUEUED") |
                ((m.investigations.c.status=="RUNNING") & (m.investigations.c.lease_until<=stamp)))
            .order_by(m.investigations.c.requested_at,m.investigations.c.id).limit(64))
        if merchant_id is not None:
            query=query.where(m.investigations.c.merchant_id==merchant_id)
        candidates=conn.execute(query).all()
        for jid,mid,cid in candidates:
            merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==mid)
                .with_for_update(skip_locked=True)).mappings().one_or_none()
            if merchant is None:
                continue
            case=locked(conn,m.exception_cases,mid,cid)
            job=conn.execute(select(m.investigations).where(m.investigations.c.id==jid,
                m.investigations.c.merchant_id==mid).with_for_update(skip_locked=True)).mappings().one_or_none()
            if job is None or job["status"] not in ACTIVE:
                continue
            stamp=clock(conn)
            if job["status"]=="RUNNING" and job["lease_until"]>stamp:
                continue
            first=job["first_claim_at"] or stamp
            deadline=min(job["deadline_at"],first+timedelta(seconds=90))
            if stamp>=deadline or (job["first_claim_at"] is None and stamp>=job["queue_expires_at"]):
                terminate(conn,job,case,"EXPIRED","DEADLINE",stamp)
                continue
            if job["attempt_no"]>=2 or any(job["counters_json"][k]>=job["limit_json"][k] for k in ("tools","models")):
                terminate(conn,job,case,"FAILED","RETRY_OR_BUDGET_EXHAUSTED",stamp)
                continue
            if job["mode"] not in {"RULES","FIXTURE"}:
                terminate(conn,job,case,"FAILED","LIVE_DISABLED",stamp)
                continue
            token=uuid4()
            attempt=job["attempt_no"]+1
            conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
                status="RUNNING",attempt_no=attempt,lease_token=token,first_claim_at=first,
                deadline_at=deadline,queue_expires_at=min(job["queue_expires_at"],deadline),
                lease_until=min(deadline,stamp+timedelta(seconds=30))))
            audit(conn,mid,None,"INVESTIGATION",jid,"CLAIMED",stamp,payload={"attempt":attempt})
            return Lease(mid,cid,jid,attempt,token)
    return None


def fenced(conn,lease):
    merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==lease.merchant_id)
        .with_for_update()).mappings().one()
    case=locked(conn,m.exception_cases,lease.merchant_id,lease.case_id)
    job=locked(conn,m.investigations,lease.merchant_id,lease.job_id)
    stamp=clock(conn)
    if (job["case_id"]!=lease.case_id or job["status"]!="RUNNING" or job["attempt_no"]!=lease.attempt
            or job["lease_token"]!=lease.token or min(job["lease_until"],job["deadline_at"])<=stamp):
        raise ResolutionError("LEASE_LOST")
    return merchant,case,job,stamp


def heartbeat(engine,lease,reserve_tool=False):
    with engine.begin() as conn:
        _,_,job,stamp=fenced(conn,lease)
        counters=dict(job["counters_json"])
        if reserve_tool:
            if counters["tools"]>=job["limit_json"]["tools"]:
                raise ResolutionError("BUDGET_EXHAUSTED")
            counters["tools"]+=1
        conn.execute(m.investigations.update().where(m.investigations.c.id==lease.job_id).values(
            counters_json=counters,lease_until=min(job["deadline_at"],stamp+timedelta(seconds=30))))


def append_step(engine,lease,trace):
    with engine.begin() as conn:
        _,_,job,stamp=fenced(conn,lease)
        sequence=1+conn.execute(select(func.coalesce(func.max(m.investigation_steps.c.sequence_no),0)).where(
            m.investigation_steps.c.investigation_id==lease.job_id,
            m.investigation_steps.c.attempt_no==lease.attempt)).scalar_one()
        conn.execute(m.investigation_steps.insert().values(merchant_id=lease.merchant_id,
            investigation_id=lease.job_id,attempt_no=lease.attempt,sequence_no=sequence,kind="TOOL",
            request_digest=trace["request_digest"] or canonical_digest({"status":trace["status"]}),
            redacted_payload_json={"tool":trace["tool"],"ranking":trace.get("ranking")},
            result_digest=trace["result_digest"],evidence_keys_json=trace["evidence_keys"],
            elapsed_ms=trace["elapsed_ms"],reserved_tokens_json={},status=trace["status"]))
        conn.execute(m.investigations.update().where(m.investigations.c.id==lease.job_id).values(
            lease_until=min(job["deadline_at"],stamp+timedelta(seconds=30))))


def make_candidate(snapshot,scope):
    candidates=full_candidates(snapshot,scope.case_key,scope.as_of,RulesConfig())
    if candidates is None or len(candidates)!=1:
        return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[],"selected_id":None,
            "action":None,"abstain":True,"summary":"No unique independently supported association."})
    event=candidates[0]
    sim=simulate_link(snapshot,event,scope.case_key,scope.as_of)
    authority=sim["authority_keys"]
    evidence=[event,scope.case_key,*authority,*["BANK:"+key for key in scope.observation.eligible_bank_keys]]
    return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[{"id":"H1",
        "cause":"MISSING_ASSOCIATION","candidate_event_key":event,"evidence_keys":evidence,
        "claims":[{"predicate":"PROVIDER_MAP_SUPPORTS_LINK","keys":[authority[0],event,scope.case_key]}]}],
        "selected_id":"H1","action":{"type":"LINK_EXISTING_EVENT","event_key":event,"payout_key":scope.case_key},
        "abstain":False,"summary":"Deterministic candidate; independent verification required."})


def finish(engine,lease,candidate,manifest):
    with engine.begin() as conn:
        merchant,case,job,stamp=fenced(conn,lease)
        initiator=locked(conn,m.users,lease.merchant_id,job["initiator_id"])
        if (not initiator["active"] or initiator["role"]!="ANALYST"
                or initiator["auth_version"]!=job["limit_json"]["auth_version"]):
            terminate(conn,job,case,"FAILED","INITIATOR_REVOKED",stamp)
            return None
        try:
            run,obs=current_context(conn,merchant,case)
            if (run["revision_id"]!=job["revision_id"] or obs["relevant_hash"]!=job["observation_hash"]
                    or run["as_of"]!=job["as_of"] or case["evidence_version"]!=job["case_evidence_version"]):
                raise ResolutionError("STALE_CONTEXT")
        except ResolutionError:
            terminate(conn,job,case,"STALE","STALE_CONTEXT",stamp)
            return None
        if (manifest.scenario_or_job_id!=str(job["id"]) or manifest.attempt!=lease.attempt
                or manifest.arm!=job["mode"]):
            terminate(conn,job,case,"FAILED","MANIFEST_ATTEMPT_MISMATCH",stamp)
            return None
        snapshot=load_snapshot(conn,lease.merchant_id,job["revision_id"])
        scope=load_scope(conn,lease.merchant_id,job["revision_id"],
                         case["entity_type"]+":"+case["stable_entity_key"],job["as_of"])
        if job["mode"]=="FIXTURE":
            delivered=set()
            for keys in conn.execute(select(m.investigation_steps.c.evidence_keys_json).where(
                m.investigation_steps.c.investigation_id==job["id"],
                m.investigation_steps.c.attempt_no==lease.attempt,m.investigation_steps.c.status=="OK")).scalars():
                delivered.update(keys)
            if delivered!={entry.stable_key for entry in manifest.entries} or manifest.budget_consumed>job["counters_json"]["tools"]:
                terminate(conn,job,case,"FAILED","MANIFEST_TRACE_MISMATCH",stamp)
                return None
        result=verify_candidate(snapshot,scope,manifest,candidate)
        if result["action_status"]=="ELIGIBLE":
            return publish_verified(conn,merchant,case,job,candidate,manifest)
        terminate(conn,job,case,"NEEDS_EVIDENCE",None,stamp,finding=result|{"access_manifest":manifest.model_dump()})
        return None


def execute_one(engine,merchant_id=None):
    lease=claim_next(engine,merchant_id)
    if lease is None:
        return False
    try:
        with engine.connect() as conn:
            job=conn.execute(select(m.investigations).where(m.investigations.c.id==lease.job_id,
                m.investigations.c.merchant_id==lease.merchant_id)).mappings().one()
            case=conn.execute(select(m.exception_cases).where(m.exception_cases.c.id==lease.case_id,
                m.exception_cases.c.merchant_id==lease.merchant_id)).mappings().one()
            snapshot=load_snapshot(conn,lease.merchant_id,job["revision_id"])
            scope=load_scope(conn,lease.merchant_id,job["revision_id"],
                             case["entity_type"]+":"+case["stable_entity_key"],job["as_of"])
        heartbeat(engine,lease)
        candidate=make_candidate(snapshot,scope)
        registry=Registry(scope,str(lease.job_id),arm=job["mode"],attempt=lease.attempt)
        if job["mode"]=="RULES":
            registry.exhaustive_rules_read()
        else:
            # Scripted fixture drives actual tools, not external inference.
            calls=[("get_case_summary",{})]
            if candidate.action is not None:
                calls.extend(("get_source_evidence",{"stable_key":key}) for key in candidate.hypotheses[0].evidence_keys)
            for name,args in calls:
                heartbeat(engine,lease,reserve_tool=True)
                try:
                    registry.call(name,args)
                finally:
                    if registry.trace:
                        append_step(engine,lease,registry.trace[-1])
        heartbeat(engine,lease)
        finish(engine,lease,candidate,registry.manifest.seal())
    except Exception as exc:
        try:
            with engine.begin() as conn:
                _,case,job,stamp=fenced(conn,lease)
                code=exc.code if isinstance(exc,ResolutionError) else "OFFLINE_EXECUTION_FAILED"
                terminate(conn,job,case,"FAILED",code,stamp)
        except ResolutionError:
            # Delayed/stale attempt may not write any further rows.
            pass
    return True
