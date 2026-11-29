"""F23: concurrent correction must not change an unrelated same-merchant case."""
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_independent_verifier import AS_OF
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.core.config import Settings
from app.core.security import Identity, issue_token
from app.db import models as m
from app.domain.parser import parse_csv
from app.main import create_app
from app.services import approval_service as svc
from app.services import job_service as jobs
from app.services.import_service import ActorContext
from app.services.reconcile_service import run_reconciliation


def test_concurrent_apply_preserves_unrelated_same_merchant_case(engine,tmp_path):
    folder=tmp_path/"derived-f23"
    shutil.copytree(ROOT/"datasets/fixtures/dev-draft-v1/F02",folder)
    # Test-only additive payout, distinct batch/reference; frozen F02 stays intact.
    payout=folder/"processor_payouts.csv"
    raw=payout.read_bytes().rstrip(b"\r\n")
    extra=raw.splitlines()[1].replace(b"PO-1001,",b"PO-F23-OTHER,",1).replace(
        b"BATCH-1,",b"BATCH-F23-OTHER,",1)
    assert extra!=raw.splitlines()[1]
    payout.write_bytes(raw+b"\n"+extra+b"\n")
    coverage=folder/"coverage.json"
    cov=json.loads(coverage.read_text())
    cov["sources"]["PAYOUTS"]["expected_ids"].append("PO-F23-OTHER")
    cov["sources"]["PAYOUTS"]["payload_sha256"]=parse_csv(payout.read_bytes(),"PAYOUTS").payload_sha256
    coverage.write_text(json.dumps(cov))
    mid,_=load(engine,folder)
    with engine.begin() as conn:
        user=conn.execute(select(m.users).where(m.users.c.merchant_id==mid)).mappings().one()
        analyst=Identity(user["id"],mid,user["email"],"ANALYST",1)
        email=f"{uuid4()}@test.invalid"
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=email,role="REVIEWER",
            password_hash="test-only").returning(m.users.c.id)).scalar_one()
        reviewer=Identity(uid,mid,email,"REVIEWER",1)
    prior=run_reconciliation(engine,ActorContext(analyst.user_id,1,mid),AS_OF)
    with engine.connect() as conn:
        cases={r["stable_entity_key"]:dict(r) for r in conn.execute(select(m.exception_cases).where(
            m.exception_cases.c.merchant_id==mid)).mappings()}
        assert set(cases)=={"PO-1001","PO-F23-OTHER"}
        target,other=cases["PO-1001"],cases["PO-F23-OTHER"]
        before=dict(conn.execute(select(m.reconciliation_observations).where(
            m.reconciliation_observations.c.id==other["latest_observation_id"])).mappings().one())
        assert other["workflow_state"]=="OPEN" and before["classification"]=="PENDING_NOT_DUE"
    jid=jobs.enqueue(engine,analyst,target["id"],"RULES")
    assert jobs.execute_one(engine,mid)
    with engine.connect() as conn:
        proposal=conn.execute(select(m.resolution_proposals).where(
            m.resolution_proposals.c.investigation_id==jid)).mappings().one()
        assert proposal["state"]=="PROPOSED"
        pid,digest=proposal["id"],proposal["proposal_digest"]
        revisions=conn.execute(select(func.count()).select_from(m.dataset_revisions).where(
            m.dataset_revisions.c.merchant_id==mid)).scalar_one()
    svc.decide(engine,reviewer,pid,digest,"review-f23","APPROVE","checked typed evidence")
    settings=Settings(jwt_secret=token_hex(32))
    headers={"Authorization":"Bearer "+issue_token(reviewer,settings),"Idempotency-Key":"apply-f23"}
    body={"expected_proposal_digest":digest}
    path=f"/api/v1/proposals/{pid}/apply"
    barrier=Barrier(2)
    def apply(_):
        with TestClient(create_app(settings)) as client:
            barrier.wait(timeout=15)
            response=client.post(path,headers=headers,json=body)
            assert response.status_code==200,response.text
            return response.json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(apply,range(2)))
    assert results[0]==results[1]
    assert results[0]["computed_minor"]=="1565000"
    with TestClient(create_app(settings)) as client:
        repeat=client.post(path,headers=headers,json=body)
        assert repeat.status_code==200 and repeat.json()==results[0]
        conflict=client.post(path,headers=headers,json={"expected_proposal_digest":"0"*64})
        assert conflict.status_code==409 and conflict.json()["error"]["code"]=="IDEMPOTENCY_CONFLICT"
    with engine.connect() as conn:
        current=dict(conn.execute(select(m.exception_cases).where(
            m.exception_cases.c.id==other["id"])).mappings().one())
        # A global reconciliation run advances the pointer, not business state.
        assert current["latest_observation_id"]!=other["latest_observation_id"]
        assert {k:v for k,v in current.items() if k!="latest_observation_id"}=={
            k:v for k,v in other.items() if k!="latest_observation_id"}
        historical=dict(conn.execute(select(m.reconciliation_observations).where(
            m.reconciliation_observations.c.id==other["latest_observation_id"])).mappings().one())
        after=dict(conn.execute(select(m.reconciliation_observations).where(
            m.reconciliation_observations.c.id==current["latest_observation_id"])).mappings().one())
        assert historical==before and historical["run_id"]==prior.run_id
        assert str(after["run_id"])==results[0]["verification_run_id"]
        assert {k:v for k,v in after.items() if k not in {"id","run_id"}}=={
            k:v for k,v in before.items() if k not in {"id","run_id"}}
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==mid)).scalar_one()==1
        link=conn.execute(select(m.event_payout_links).where(m.event_payout_links.c.merchant_id==mid,
            m.event_payout_links.c.basis=="APPROVED_ACTION")).mappings().one()
        assert link["proposal_id"]==pid
        assert conn.execute(select(m.processor_payouts.c.provider_payout_id).where(
            m.processor_payouts.c.id==link["payout_id"])).scalar_one()=="PO-1001"
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==4
        assert conn.execute(select(func.count()).select_from(m.dataset_revisions).where(
            m.dataset_revisions.c.merchant_id==mid)).scalar_one()==revisions+1
        assert conn.execute(select(m.exception_cases.c.workflow_state).where(
            m.exception_cases.c.id==target["id"])).scalar_one()=="RESOLVED_BY_ACTION"
        assert conn.execute(select(func.count()).select_from(m.audit_events).where(
            m.audit_events.c.merchant_id==mid,m.audit_events.c.subject_type=="CASE",
            m.audit_events.c.subject_id==other["id"])).scalar_one()==0
