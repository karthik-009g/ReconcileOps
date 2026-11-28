"""Real PostgreSQL lease recovery, fencing and actual offline investigation API."""
import subprocess
import sys
import time
from datetime import timedelta
from secrets import token_hex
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
from app.main import create_app
from app.services import job_service as jobs
from app.services.approval_service import ResolutionError
from app.services.import_service import ActorContext
from app.services.reconcile_service import run_reconciliation


def world(engine,sid="F02"):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/sid)
    with engine.begin() as conn:
        row=conn.execute(select(m.users).where(m.users.c.merchant_id==mid)).mappings().one()
        analyst=Identity(row["id"],mid,row["email"],"ANALYST",1)
        email=f"{uuid4()}@test.invalid"
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=email,role="REVIEWER",
            password_hash="test-only").returning(m.users.c.id)).scalar_one()
        reviewer=Identity(uid,mid,email,"REVIEWER",1)
    run_reconciliation(engine,ActorContext(analyst.user_id,1,mid),AS_OF)
    with engine.connect() as conn:
        cid=conn.execute(select(m.exception_cases.c.id).where(m.exception_cases.c.merchant_id==mid)).scalar_one()
    return mid,snapshot,analyst,reviewer,cid


def row(engine,jid):
    with engine.connect() as conn:
        return conn.execute(select(m.investigations).where(m.investigations.c.id==jid)).mappings().one()


@pytest.mark.parametrize("mode",["RULES","FIXTURE"])
def test_actual_job_review_and_apply(engine,mode):
    mid,snapshot,analyst,reviewer,cid=world(engine)
    settings=Settings(jwt_secret=token_hex(32))
    with TestClient(create_app(settings)) as client:
        ah={"Authorization":"Bearer "+issue_token(analyst,settings)}
        rh={"Authorization":"Bearer "+issue_token(reviewer,settings),"Idempotency-Key":"review"}
        path=f"/api/v1/cases/{cid}/investigations"
        assert client.post(path,headers=ah,json={"mode":"AGENT_LIVE"}).status_code==503
        started=client.post(path,headers=ah,json={"mode":mode})
        assert started.status_code==202,started.text
        jid=started.json()["investigation_id"]
        assert client.post(path,headers=ah,json={"mode":mode}).json()==started.json()
        other="FIXTURE" if mode=="RULES" else "RULES"
        assert client.post(path,headers=ah,json={"mode":other}).status_code==409
        assert jobs.execute_one(engine,mid)
        result=client.get(f"/api/v1/investigations/{jid}",headers=ah)
        assert result.status_code==200,result.text
        info=result.json()
        assert info["status"]=="COMPLETED",info
        assert info["counters"]["tools"]==(5 if mode=="FIXTURE" else 0)
        prop=client.get(f"/api/v1/proposals/{info['proposal_id']}",headers=rh).json()
        assert prop["state"]=="PROPOSED" and prop["verification"]["action_status"]=="ELIGIBLE"
        body={"expected_proposal_digest":prop["proposal_digest"]}
        review=client.post(f"/api/v1/proposals/{info['proposal_id']}/approve",
            headers=rh,json=body|{"reason":"independently verified map"})
        assert review.status_code==200,review.text
        applied=client.post(f"/api/v1/proposals/{info['proposal_id']}/apply",headers=rh|{"Idempotency-Key":"apply"},json=body)
        assert applied.status_code==200,applied.text
        assert applied.json()["computed_minor"]=="1565000"


def test_worker_reclaim_and_total_budget_fencing(engine):
    mid,snapshot,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"FIXTURE")
    lease=jobs.claim_next(engine,mid)
    assert lease.job_id==jid and lease.attempt==1
    jobs.heartbeat(engine,lease,reserve_tool=True)
    scope=build_scope(snapshot,"PAYOUT:PO-1001",AS_OF)
    registry=Registry(scope,str(jid),arm="FIXTURE")
    registry.call("get_case_summary",{})
    jobs.append_step(engine,lease,registry.trace[-1])
    first=row(engine,jid)
    with engine.begin() as conn:
        conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
            lease_until=jobs.clock(conn)-timedelta(seconds=1)))
    newer=jobs.claim_next(engine,mid)
    assert newer.attempt==2 and newer.token!=lease.token
    second=row(engine,jid)
    assert second["first_claim_at"]==first["first_claim_at"] and second["deadline_at"]==first["deadline_at"]
    assert second["counters_json"]["tools"]==1
    for operation in (lambda:jobs.heartbeat(engine,lease,reserve_tool=True),
                      lambda:jobs.append_step(engine,lease,registry.trace[-1]),
                      lambda:jobs.finish(engine,lease,candidate(),registry.manifest.seal())):
        with pytest.raises(ResolutionError,match="LEASE_LOST"):
            operation()
    for _ in range(11):
        jobs.heartbeat(engine,newer,reserve_tool=True)
    with pytest.raises(ResolutionError,match="BUDGET_EXHAUSTED"):
        jobs.heartbeat(engine,newer,reserve_tool=True)
    with engine.begin() as conn:
        conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
            lease_until=jobs.clock(conn)-timedelta(seconds=1)))
    assert jobs.claim_next(engine,mid) is None
    assert row(engine,jid)["status"]=="FAILED"
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.investigation_steps).where(
            m.investigation_steps.c.investigation_id==jid)).scalar_one()==1
        assert conn.execute(select(func.count()).select_from(m.resolution_proposals).where(
            m.resolution_proposals.c.investigation_id==jid)).scalar_one()==0


def test_queued_expiry_and_revoked_analyst(engine):
    mid,snapshot,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    with engine.begin() as conn:
        stamp=jobs.clock(conn)
        conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
            requested_at=stamp-timedelta(seconds=130),queue_expires_at=stamp-timedelta(seconds=1)))
    assert jobs.claim_next(engine,mid) is None and row(engine,jid)["status"]=="EXPIRED"
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    lease=jobs.claim_next(engine,mid)
    scope=build_scope(snapshot,"PAYOUT:PO-1001",AS_OF)
    registry=Registry(scope,str(jid),arm="RULES")
    registry.exhaustive_rules_read()
    with engine.begin() as conn:
        conn.execute(m.users.update().where(m.users.c.id==analyst.user_id).values(auth_version=2))
    assert jobs.finish(engine,lease,candidate(),registry.manifest.seal()) is None
    assert row(engine,jid)["error_json"]["code"]=="INITIATOR_REVOKED"


def test_note_only_worker_abstains(engine):
    mid,_,analyst,_,cid=world(engine,"F17")
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    assert jobs.execute_one(engine,mid)
    result=row(engine,jid)
    assert result["status"]=="NEEDS_EVIDENCE",result["error_json"]
    assert result["finding_json"]["action_status"]=="NONE"



def test_killed_worker_reclaim_in_separate_process(engine):
    mid,_,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"FIXTURE")
    code="""from uuid import UUID
import sys,time
from app.core.config import Settings
from app.db.session import build_engine
from app.services.job_service import claim_next,heartbeat
engine=build_engine(Settings())
lease=claim_next(engine,UUID(sys.argv[1]))
assert lease is not None
heartbeat(engine,lease,reserve_tool=True)
print(str(lease.job_id),flush=True)
time.sleep(60)
"""
    proc=subprocess.Popen([sys.executable,"-c",code,str(mid)],stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,text=True)
    try:
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if row(engine,jid)["counters_json"]["tools"]==1:
                break
            assert proc.poll() is None
            time.sleep(.1)
        else:
            pytest.fail("worker failed to claim and reserve")
        first=row(engine,jid)
        assert first["attempt_no"]==1
        proc.kill()
        assert proc.wait(timeout=5)!=0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        if proc.stdout:
            proc.stdout.close()
    # Test-only clock boundary setup: no sleeping or production lease bypass.
    with engine.begin() as conn:
        conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
            lease_until=jobs.clock(conn)-timedelta(seconds=1)))
    code="""from uuid import UUID
import sys
from app.core.config import Settings
from app.db.session import build_engine
from app.services.job_service import execute_one
engine=build_engine(Settings())
try:
    assert execute_one(engine,UUID(sys.argv[1]))
finally:
    engine.dispose()
"""
    result=subprocess.run([sys.executable,"-c",code,str(mid)],capture_output=True,check=False,timeout=25)
    assert result.returncode==0,"replacement worker failed"
    second=row(engine,jid)
    assert second["status"]=="COMPLETED",second["error_json"]
    assert second["attempt_no"]==2 and second["counters_json"]["tools"]==6
    assert second["first_claim_at"]==first["first_claim_at"]
    assert second["deadline_at"]==first["deadline_at"]
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.resolution_proposals).where(
            m.resolution_proposals.c.investigation_id==jid)).scalar_one()==1
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==mid)).scalar_one()==0



def test_fixture_timeout_no_synthetic_success(engine,monkeypatch):
    mid,_,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"FIXTURE")

    def timeout(*args,**kwargs):
        raise TimeoutError("synthetic fixture timeout")

    # Explicit offline fault injection. This is not a live provider call.
    monkeypatch.setattr(Registry,"_execute",timeout)
    assert jobs.execute_one(engine,mid)
    job=row(engine,jid)
    assert job["status"]=="FAILED" and job["error_json"]["code"]=="TOOL_TIMEOUT"
    assert job["counters_json"]["tools"]==1 and job["counters_json"]["models"]==0
    with engine.connect() as conn:
        for table in (m.resolution_proposals,m.applied_actions):
            assert conn.execute(select(func.count()).select_from(table).where(
                table.c.merchant_id==mid)).scalar_one()==0
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==3
        assert conn.execute(select(m.exception_cases.c.workflow_state).where(
            m.exception_cases.c.id==cid)).scalar_one()=="OPEN"


def test_timeout_after_success_never_replays_previous_trace(engine,monkeypatch):
    mid,_,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"FIXTURE")
    original=Registry._execute

    def timeout_second(self,name,args):
        if name=="get_source_evidence":
            raise TimeoutError("synthetic second-call timeout")
        return original(self,name,args)

    monkeypatch.setattr(Registry,"_execute",timeout_second)
    assert jobs.execute_one(engine,mid)
    job=row(engine,jid)
    assert job["status"]=="FAILED" and job["error_json"]["code"]=="TOOL_TIMEOUT"
    assert job["counters_json"]["tools"]==2
    with engine.connect() as conn:
        steps=conn.execute(select(m.investigation_steps).where(
            m.investigation_steps.c.investigation_id==jid)).mappings().all()
        assert len(steps)==1 and steps[0]["sequence_no"]==1 and steps[0]["status"]=="OK"
        assert conn.execute(select(func.count()).select_from(m.resolution_proposals).where(
            m.resolution_proposals.c.investigation_id==jid)).scalar_one()==0


def test_tool_trace_requires_reservation_and_order(engine):
    mid,snapshot,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"FIXTURE")
    lease=jobs.claim_next(engine,mid)
    registry=Registry(build_scope(snapshot,"PAYOUT:PO-1001",AS_OF),str(jid),arm="FIXTURE")
    registry.call("get_case_summary",{})
    trace=registry.trace[-1]
    with pytest.raises(ResolutionError,match="TOOL_TRACE_NOT_RESERVED"):
        jobs.append_step(engine,lease,trace)
    jobs.heartbeat(engine,lease,reserve_tool=True)
    jobs.append_step(engine,lease,trace)
    jobs.heartbeat(engine,lease,reserve_tool=True)
    with pytest.raises(ResolutionError,match="TOOL_TRACE_SEQUENCE_MISMATCH"):
        jobs.append_step(engine,lease,trace)
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.investigation_steps).where(
            m.investigation_steps.c.investigation_id==jid)).scalar_one()==1


def test_manifest_first_delivery_call_identity_is_verified(engine):
    mid,snapshot,analyst,_,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"FIXTURE")
    lease=jobs.claim_next(engine,mid)
    scope=build_scope(snapshot,"PAYOUT:PO-1001",AS_OF)
    registry=Registry(scope,str(jid),arm="FIXTURE",attempt=lease.attempt)
    for key in ("EVENT:EV-4","PAYOUT:PO-1001","EVIDENCE:MAP-1","BANK:BK-1"):
        jobs.heartbeat(engine,lease,reserve_tool=True)
        registry.call("get_source_evidence",{"stable_key":key})
        jobs.append_step(engine,lease,registry.trace[-1])
    # Re-seal a structurally valid manifest with a false delivery-call ID.
    entry=registry.manifest.entries["EVENT:EV-4"]
    registry.manifest.entries["EVENT:EV-4"]=entry.model_copy(update={"source_call_id":"call-2"})
    manifest=registry.manifest.seal()
    assert manifest.verify(scope)
    assert jobs.finish(engine,lease,candidate(),manifest) is None
    assert row(engine,jid)["error_json"]["code"]=="MANIFEST_TRACE_MISMATCH"
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.resolution_proposals).where(
            m.resolution_proposals.c.investigation_id==jid)).scalar_one()==0
