"""Real PostgreSQL review/apply, idempotency, freshness, rollback and concurrency."""
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_independent_verifier import AS_OF, candidate
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.registry import Registry
from app.agent.tools import build_scope
from app.core.config import Settings
from app.core.security import Identity, issue_token
from app.db import models as m
from app.domain.parser import parse_csv
from app.main import create_app
from app.services import approval_service as svc
from app.services import job_service as jobs
from app.services.import_service import ActorContext, import_source
from app.services.reconcile_service import run_reconciliation
from app.services.revision_service import load_snapshot
from app.services.workflow_state import POLICY


@pytest.fixture
def ready(engine):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1/F02")
    with engine.begin() as conn:
        row=conn.execute(select(m.users).where(m.users.c.merchant_id==mid)).mappings().one()
        analyst=Identity(row["id"],mid,row["email"],"ANALYST",1)
        reviewers=[]
        for _ in range(2):
            email=f"{uuid4()}@test.invalid"
            uid=conn.execute(m.users.insert().values(merchant_id=mid,email=email,role="REVIEWER",
                password_hash="test-only").returning(m.users.c.id)).scalar_one()
            reviewers.append(Identity(uid,mid,email,"REVIEWER",1))
    actor=ActorContext(analyst.user_id,1,mid)
    run=run_reconciliation(engine,actor,AS_OF)
    stamp=datetime.now(UTC)
    with engine.begin() as conn:
        merchant=svc.lock_identity(conn,analyst,"ANALYST")
        case=conn.execute(select(m.exception_cases).where(m.exception_cases.c.merchant_id==mid)
                          .with_for_update()).mappings().one()
        runrow,obs=svc.current_context(conn,merchant,case)
        conn.execute(m.exception_cases.update().where(m.exception_cases.c.id==case["id"]).values(
            workflow_state="INVESTIGATING",workflow_version=2))
        case=svc.locked(conn,m.exception_cases,mid,case["id"])
        jid=conn.execute(m.investigations.insert().values(merchant_id=mid,case_id=case["id"],
            initiator_id=analyst.user_id,revision_id=snapshot.revision_id,observation_hash=obs["relevant_hash"],
            case_evidence_version=case["evidence_version"],as_of=AS_OF,rules_digest=runrow["rules_digest"],
            policy_version=POLICY,mode="RULES",status="RUNNING",requested_at=stamp,
            queue_expires_at=stamp+timedelta(seconds=120),deadline_at=stamp+timedelta(seconds=210),
            attempt_no=1,lease_token=uuid4(),lease_until=stamp+timedelta(seconds=30),
            first_claim_at=stamp,counters_json={},limit_json={}).returning(m.investigations.c.id)).scalar_one()
        job=svc.locked(conn,m.investigations,mid,jid)
        scope=build_scope(snapshot,"PAYOUT:PO-1001",AS_OF)
        registry=Registry(scope,str(jid),arm="RULES")
        registry.exhaustive_rules_read()
        pid,digest=svc.publish_verified(conn,merchant,case,job,candidate(),registry.manifest.seal())
    return mid,analyst,reviewers,pid,digest,case["id"],run,snapshot


def counts(engine,mid):
    with engine.connect() as conn:
        return {table.name:conn.execute(select(func.count()).select_from(table).where(
            table.c.merchant_id==mid)).scalar_one() for table in (
                m.event_payout_links,m.dataset_revisions,m.reconciliation_runs,m.applied_actions,
                m.approval_decisions,m.match_allocations)}


def get_state(engine,ready):
    mid,_,_,pid,_,cid,*_=ready
    with engine.connect() as conn:
        return (conn.execute(select(m.resolution_proposals.c.state).where(m.resolution_proposals.c.id==pid)).scalar_one(),
                conn.execute(select(m.exception_cases.c.workflow_state).where(m.exception_cases.c.id==cid)).scalar_one(),
                conn.execute(select(m.merchants.c.current_revision_id,m.merchants.c.current_run_id)
                    .where(m.merchants.c.id==mid)).one())


def test_review_and_apply_real_api(engine,ready):
    mid,analyst,reviewers,pid,digest,cid,prior,snapshot=ready
    settings=Settings(jwt_secret=token_hex(32))
    with TestClient(create_app(settings)) as client:
        def post(operation,user,key,body):
            return client.post(f"/api/v1/proposals/{pid}/{operation}",json=body,
                headers={"Authorization":"Bearer "+issue_token(user,settings),"Idempotency-Key":key})
        body={"expected_proposal_digest":digest}
        decision=body|{"reason":"Reviewed typed provider mapping and bank credit"}
        assert post("approve",analyst,"wrong-role",decision).status_code==403
        assert post("apply",reviewers[0],"premature",body).status_code==409
        first=post("approve",reviewers[0],"approve-1",decision)
        assert first.status_code==200,first.text
        assert first.json()["workflow_version"]==4
        assert post("approve",reviewers[0],"approve-1",decision).json()==first.json()
        assert post("reject",reviewers[0],"approve-1",decision).status_code==409
        assert post("approve",reviewers[1],"second-reviewer",decision).status_code==409
        assert post("apply",reviewers[1],"other-reviewer",body).status_code==409
        applied=post("apply",reviewers[0],"apply-1",body)
        assert applied.status_code==200,applied.text
        assert applied.json()["computed_minor"]=="1565000"
        assert post("apply",reviewers[0],"apply-1",body).json()==applied.json()
        assert post("apply",reviewers[0],"apply-1",{"expected_proposal_digest":"0"*64}).status_code==409
        assert post("apply",reviewers[0],"different-key",body).status_code==409
        assert post("approve",reviewers[0],"approve-1",decision).json()==first.json()
        case=client.get(f"/api/v1/cases/{cid}",headers={"Authorization":"Bearer "+issue_token(analyst,settings)})
        assert case.status_code==200,case.text
        assert case.json()["workflow_state"]=="RESOLVED_BY_ACTION"
        assert case.json()["observation"]["financial_classification"]=="MATCHED"
    with engine.connect() as conn:
        old=load_snapshot(conn,mid,prior.revision_id)
        assert old==snapshot and len(old.links)==3
        assert conn.execute(select(func.sum(m.processor_events.c.signed_amount_minor))
            .join(m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id)
            .where(m.event_payout_links.c.merchant_id==mid)).scalar_one()==1565000
        assert conn.execute(select(func.count()).select_from(m.audit_events).where(
            m.audit_events.c.merchant_id==mid,m.audit_events.c.action=="APPLIED")).scalar_one()==1
    replay=run_reconciliation(engine,ActorContext(analyst.user_id,1,mid),mode="REPLAY",prior_run_id=prior.run_id)
    assert replay.output_digest==prior.output_digest
    assert counts(engine,mid)["applied_actions"]==1
    assert get_state(engine,ready)[:2]==("APPLIED","RESOLVED_BY_ACTION")


def test_same_revision_later_time_preserves_approval(engine,ready):
    mid,analyst,reviewers,pid,digest,*_=ready
    svc.decide(engine,reviewers[0],pid,digest,"review","APPROVE","checked")
    run_reconciliation(engine,ActorContext(analyst.user_id,1,mid),AS_OF+timedelta(minutes=1))
    assert get_state(engine,ready)[:2]==("APPROVED","APPROVED")
    assert svc.apply(engine,reviewers[0],pid,digest,"apply")["computed_minor"]=="1565000"


def test_new_revision_stales_and_revoked_identity(engine,ready):
    mid,analyst,reviewers,pid,digest,*_=ready
    svc.decide(engine,reviewers[0],pid,digest,"review","APPROVE","checked")
    with engine.begin() as conn:
        code=conn.execute(select(m.merchants.c.code).where(m.merchants.c.id==mid)).scalar_one()
        conn.execute(m.users.update().where(m.users.c.id==reviewers[1].user_id).values(active=False,auth_version=2))
    with pytest.raises(svc.ResolutionError,match="UNAUTHENTICATED"):
        svc.apply(engine,reviewers[1],pid,digest,"revoked")
    raw=("record_id,merchant_id,kind,lookup_key,event_ref,payout_ref,observed_at,source_reference,text\n"
         f"NEW-NOTE,{code},NOTE,NEW,,,2026-11-23T10:00:00+05:30,NEW,extra navigation\n").encode()
    result=import_source(engine,ActorContext(analyst.user_id,1,mid),"EVIDENCE","extra.csv",raw)
    assert result.status=="SUCCEEDED"
    assert get_state(engine,ready)[:2]==("STALE","OPEN")
    before=counts(engine,mid)
    with pytest.raises(svc.ResolutionError,match="STALE_CONTEXT"):
        svc.apply(engine,reviewers[0],pid,digest,"apply")
    assert counts(engine,mid)==before
    # Idempotency returns previously committed decision after context changes.
    assert svc.decide(engine,reviewers[0],pid,digest,"review","APPROVE","checked")["decision"]=="APPROVE"


@pytest.mark.parametrize("stage",["publish_revision","persist_observations","update_cases","audit"])
def test_apply_failure_rolls_back_everything(engine,ready,monkeypatch,stage):
    mid,_,reviewers,pid,digest,*_=ready
    svc.decide(engine,reviewers[0],pid,digest,"review","APPROVE","checked")
    before=counts(engine,mid)
    state=get_state(engine,ready)
    def broken(*args,**kwargs):
        raise RuntimeError("injected failure")
    with monkeypatch.context() as patch:
        patch.setattr(svc,stage,broken)
        with pytest.raises(RuntimeError,match="injected"):
            svc.apply(engine,reviewers[0],pid,digest,"retryable")
    assert counts(engine,mid)==before and get_state(engine,ready)==state
    assert svc.apply(engine,reviewers[0],pid,digest,"retryable")["computed_minor"]=="1565000"


def test_concurrent_decision_and_apply_effectively_once(engine,ready):
    mid,_,reviewers,pid,digest,*_=ready
    barrier=Barrier(2)
    def review(user):
        barrier.wait(timeout=10)
        try:
            return svc.decide(engine,user,pid,digest,"racing-review","APPROVE","checked")
        except svc.ResolutionError as exc:
            return exc.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(review,reviewers))
    assert sum(isinstance(r,dict) for r in results)==1
    winner=reviewers[next(i for i,r in enumerate(results) if isinstance(r,dict))]
    barrier=Barrier(2)
    def run(_):
        barrier.wait(timeout=10)
        return svc.apply(engine,winner,pid,digest,"same-key")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(run,range(2)))
    assert results[0]==results[1]
    assert counts(engine,mid)["applied_actions"]==1 and counts(engine,mid)["event_payout_links"]==4


def test_reject_is_terminal_and_no_financial_write(engine,ready):
    mid,_,reviewers,pid,digest,*_=ready
    before=counts(engine,mid)
    result=svc.decide(engine,reviewers[0],pid,digest,"reject","REJECT","Insufficient operational confidence")
    assert result["decision"]=="REJECT"
    assert get_state(engine,ready)[:2]==("REJECTED","OPEN")
    with pytest.raises(svc.ResolutionError,match="NOT_APPROVED"):
        svc.apply(engine,reviewers[0],pid,digest,"apply")
    assert counts(engine,mid)==before|{"approval_decisions":1}



def test_self_review_after_role_change(engine,ready):
    mid,analyst,_,pid,digest,*_=ready
    before=counts(engine,mid)
    with engine.begin() as conn:
        conn.execute(m.users.update().where(m.users.c.id==analyst.user_id).values(
            role="REVIEWER",auth_version=2))
    changed=Identity(analyst.user_id,mid,analyst.email,"REVIEWER",2)
    settings=Settings(jwt_secret=token_hex(32))
    with TestClient(create_app(settings)) as client:
        response=client.post(f"/api/v1/proposals/{pid}/approve",
            headers={"Authorization":"Bearer "+issue_token(changed,settings),"Idempotency-Key":"self"},
            json={"expected_proposal_digest":digest,"reason":"self-review control"})
        assert response.status_code==403 and response.json()["error"]["code"]=="SELF_REVIEW"
    assert counts(engine,mid)==before


def test_same_revision_later_bank_visibility_stales_approval(engine,tmp_path):
    # Derived test-only input, not a change to the frozen F02 oracle.
    folder=tmp_path/"fixture"
    shutil.copytree(ROOT/"datasets/fixtures/dev-draft-v1/F02",folder)
    bank=folder/"bank_entries.csv"
    raw=bank.read_bytes()
    extra=raw.splitlines()[1].replace(b"BK-1,",b"BK-LATER,",1).replace(b"2026-11-23",b"2026-11-25")
    bank.write_bytes(raw.rstrip(b"\r\n")+b"\n"+extra+b"\n")
    coverage=folder/"coverage.json"
    cov=json.loads(coverage.read_text())
    cov["sources"]["BANK"]["expected_ids"].append("BK-LATER")
    cov["sources"]["BANK"]["payload_sha256"]=parse_csv(bank.read_bytes(),"BANK").payload_sha256
    coverage.write_text(json.dumps(cov))
    mid,snap=load(engine,folder)
    with engine.begin() as conn:
        row=conn.execute(select(m.users).where(m.users.c.merchant_id==mid)).mappings().one()
        analyst=Identity(row["id"],mid,row["email"],"ANALYST",1)
        email=f"{uuid4()}@test.invalid"
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=email,role="REVIEWER",
            password_hash="test-only").returning(m.users.c.id)).scalar_one()
        reviewer=Identity(uid,mid,email,"REVIEWER",1)
    actor=ActorContext(analyst.user_id,1,mid)
    first=run_reconciliation(engine,actor,AS_OF)
    with engine.connect() as conn:
        cid=conn.execute(select(m.exception_cases.c.id).where(m.exception_cases.c.merchant_id==mid)).scalar_one()
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    assert jobs.execute_one(engine,mid)
    with engine.connect() as conn:
        proposal=conn.execute(select(m.resolution_proposals).where(
            m.resolution_proposals.c.investigation_id==jid)).mappings().one()
    pid,digest=proposal["id"],proposal["proposal_digest"]
    svc.decide(engine,reviewer,pid,digest,"review","APPROVE","checked")
    second=run_reconciliation(engine,actor,AS_OF+timedelta(days=1))
    assert first.revision_id==second.revision_id==snap.revision_id
    with engine.connect() as conn:
        assert conn.execute(select(m.resolution_proposals.c.state).where(
            m.resolution_proposals.c.id==pid)).scalar_one()=="STALE"
        assert conn.execute(select(m.reconciliation_observations.c.classification).where(
            m.reconciliation_observations.c.run_id==second.run_id,
            m.reconciliation_observations.c.entity_type=="PAYOUT")).scalar_one()=="AMBIGUOUS_MATCH"
    before=counts(engine,mid)
    with pytest.raises(svc.ResolutionError,match="STALE_CONTEXT"):
        svc.apply(engine,reviewer,pid,digest,"apply")
    assert counts(engine,mid)==before
