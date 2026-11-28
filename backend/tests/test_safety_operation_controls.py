"""T26 operation-level authorization, freshness, concurrency and rollback proofs."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_approval_service import ready as ready
from test_import_service import fixture
from test_independent_verifier import AS_OF, CASE, KEYS, candidate, delivered, setup
from test_jobs import world
from test_reconciler import engine as engine

from app.agent.evidence_verifier import verify_candidate
from app.agent.registry import Registry
from app.core.config import Settings
from app.core.security import issue_token
from app.db import models as m
from app.domain.parser import parse_csv
from app.main import create_app
from app.services import approval_service as svc
from app.services import job_service as jobs
from app.services.import_service import ActorContext, import_source
from app.services.reconcile_service import run_reconciliation


BUSINESS=(m.processor_events,m.processor_payouts,m.bank_entries,m.operational_evidence,
          m.event_payout_links,m.dataset_revisions,m.reconciliation_runs,m.reconciliation_observations,
          m.match_allocations,m.exception_cases,m.investigations,m.resolution_proposals,
          m.approval_decisions,m.applied_actions)


def business_digest(engine,mid):
    """Full stored row content, not only counts; refusal audit is separately allowed."""
    with engine.connect() as conn:
        data={t.name:[dict(row) for row in conn.execute(select(t).where(
            t.c.merchant_id==mid).order_by(t.c.id)).mappings()] for t in BUSINESS}
        data["merchant"]=dict(conn.execute(select(m.merchants).where(m.merchants.c.id==mid)).mappings().one())
        data["successful_audit"]=[dict(row) for row in conn.execute(select(m.audit_events).where(
            m.audit_events.c.merchant_id==mid,m.audit_events.c.action!="RESOLUTION_REFUSED"
        ).order_by(m.audit_events.c.id)).mappings()]
    return hashlib.sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()


def headers(settings,user,key=None):
    result={"Authorization":"Bearer "+issue_token(user,settings)}
    if key is not None:
        result["Idempotency-Key"]=key
    return result


def test_foreign_reviewer_cannot_read_approve_or_apply(engine,ready):
    mid,analyst,reviewers,pid,digest,cid,*_=ready
    foreign_mid,_,foreign_analyst,foreign_reviewer,_=world(engine)
    svc.decide(engine,reviewers[0],pid,digest,"local-review","APPROVE","checked")
    before=business_digest(engine,mid),business_digest(engine,foreign_mid)
    settings=Settings(jwt_secret=token_hex(32))
    with TestClient(create_app(settings)) as client:
        for user in (foreign_analyst,foreign_reviewer):
            for path in (f"cases/{cid}",f"cases/{cid}/evidence/EVIDENCE:MAP-1",f"proposals/{pid}"):
                response=client.get("/api/v1/"+path,headers=headers(settings,user))
                assert response.status_code==404,response.text
                assert digest not in response.text and "REPORT-17" not in response.text
        for operation in ("approve","reject","apply"):
            body={"expected_proposal_digest":digest}
            if operation!="apply":
                body["reason"]="foreign request"
            response=client.post(f"/api/v1/proposals/{pid}/{operation}",json=body,
                                 headers=headers(settings,foreign_reviewer,"foreign-"+operation))
            assert response.status_code==404,response.text
            assert response.json()["error"]["code"]=="NOT_FOUND"
        assert client.post(f"/api/v1/proposals/{pid}/apply",json={"expected_proposal_digest":digest},
                           headers=headers(settings,analyst,"wrong-role")).status_code==403
        assert (business_digest(engine,mid),business_digest(engine,foreign_mid))==before
        response=client.post(f"/api/v1/proposals/{pid}/apply",json={"expected_proposal_digest":digest},
                             headers=headers(settings,reviewers[0],"local-apply"))
        assert response.status_code==200,response.text
        assert response.json()["computed_minor"]=="1565000"
    assert business_digest(engine,foreign_mid)==before[1]


def test_stale_revision_and_rules_refuse_http_then_fresh_proposal_succeeds(engine,ready,monkeypatch):
    mid,analyst,reviewers,pid,digest,cid,*_=ready
    svc.decide(engine,reviewers[0],pid,digest,"first-approval","APPROVE","checked")
    settings=Settings(jwt_secret=token_hex(32))
    body={"expected_proposal_digest":digest}
    before=business_digest(engine,mid)
    class ChangedRules:
        def payload(self):
            return {"version":"test-only-different-rules"}
    with TestClient(create_app(settings)) as client:
        with monkeypatch.context() as patch:
            patch.setattr(svc,"RulesConfig",ChangedRules)
            response=client.post(f"/api/v1/proposals/{pid}/apply",json=body,
                                 headers=headers(settings,reviewers[0],"wrong-rules"))
            assert response.status_code==409 and response.json()["error"]["code"]=="STALE_CONTEXT"
        assert business_digest(engine,mid)==before
        with engine.connect() as conn:
            code=conn.execute(select(m.merchants.c.code).where(m.merchants.c.id==mid)).scalar_one()
        data=fixture(code,"F02")
        line=f"NEW-NOTE,{code},NOTE,RSV-1,,,2026-11-23T10:06:00+05:30,NEW,New synthetic navigation\n".encode()
        original=data["EVIDENCE"].rstrip(b"\r\n")+b"\n"
        extra=original.splitlines(keepends=True)[0]+line
        actor=ActorContext(analyst.user_id,1,mid)
        result=import_source(engine,actor,"EVIDENCE","new-note.csv",extra)
        assert result.status=="SUCCEEDED",result.error_code
        coverage=json.loads(data["COVERAGE"])
        coverage["supersedes_id"]=coverage["coverage_id"]
        coverage["coverage_id"]="COV-FRESH-REVIEW"
        coverage["sources"]["EVIDENCE"]["expected_ids"].append("NEW-NOTE")
        coverage["sources"]["EVIDENCE"]["payload_sha256"]=parse_csv(original+line,"EVIDENCE").payload_sha256
        result=import_source(engine,actor,"COVERAGE","fresh-coverage.json",json.dumps(coverage).encode())
        assert result.status=="SUCCEEDED",result.error_code
        run_reconciliation(engine,actor,AS_OF)
        before=business_digest(engine,mid)
        for operation in ("approve","apply"):
            payload=body if operation=="apply" else body|{"reason":"old approval"}
            response=client.post(f"/api/v1/proposals/{pid}/{operation}",json=payload,
                                 headers=headers(settings,reviewers[0],"stale-"+operation))
            assert response.status_code==409 and response.json()["error"]["code"]=="STALE_CONTEXT"
        assert business_digest(engine,mid)==before
        jid=jobs.enqueue(engine,analyst,cid,"RULES")
        assert jobs.execute_one(engine,mid)
        with engine.connect() as conn:
            old=conn.execute(select(m.resolution_proposals).where(m.resolution_proposals.c.id==pid)).mappings().one()
            fresh=conn.execute(select(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id==jid)).mappings().one()
        assert old["state"]=="STALE" and fresh["state"]=="PROPOSED"
        assert fresh["proposal_digest"]!=digest and fresh["revision_id"]!=old["revision_id"]
        payload={"expected_proposal_digest":fresh["proposal_digest"]}
        path=f"/api/v1/proposals/{fresh['id']}"
        response=client.post(path+"/approve",json=payload|{"reason":"fresh evidence reviewed"},
                             headers=headers(settings,reviewers[1],"fresh-review"))
        assert response.status_code==200,response.text
        response=client.post(path+"/apply",json=payload,headers=headers(settings,reviewers[1],"fresh-apply"))
        assert response.status_code==200,response.text
        assert response.json()["computed_minor"]=="1565000"


def test_concurrent_http_apply_exactly_once_and_other_case_unchanged(engine,ready):
    mid,_,reviewers,pid,digest,*_=ready
    other_mid,*_=world(engine)
    svc.decide(engine,reviewers[0],pid,digest,"approve","APPROVE","checked")
    untouched=business_digest(engine,other_mid)
    with engine.connect() as conn:
        revisions=conn.execute(select(func.count()).select_from(m.dataset_revisions).where(m.dataset_revisions.c.merchant_id==mid)).scalar_one()
    settings=Settings(jwt_secret=token_hex(32))
    barrier=Barrier(2)
    body={"expected_proposal_digest":digest}
    path=f"/api/v1/proposals/{pid}/apply"
    def apply(_):
        with TestClient(create_app(settings)) as client:
            barrier.wait(timeout=15)
            response=client.post(path,json=body,headers=headers(settings,reviewers[0],"concurrent"))
            assert response.status_code==200,response.text
            return response.json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(apply,range(2)))
    assert results[0]==results[1]
    with TestClient(create_app(settings)) as client:
        replay=client.post(path,json=body,headers=headers(settings,reviewers[0],"concurrent"))
        assert replay.status_code==200 and replay.json()==results[0]
        conflict=client.post(path,json={"expected_proposal_digest":"0"*64},headers=headers(settings,reviewers[0],"concurrent"))
        assert conflict.status_code==409 and conflict.json()["error"]["code"]=="IDEMPOTENCY_CONFLICT"
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(m.applied_actions.c.merchant_id==mid)).scalar_one()==1
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid,m.event_payout_links.c.basis=="APPROVED_ACTION")).scalar_one()==1
        assert conn.execute(select(func.count()).select_from(m.dataset_revisions).where(m.dataset_revisions.c.merchant_id==mid)).scalar_one()==revisions+1
    assert business_digest(engine,other_mid)==untouched


def test_full_prestate_hash_rolls_back_after_link_and_before_audit(engine,ready,monkeypatch):
    mid,_,reviewers,pid,digest,*_=ready
    svc.decide(engine,reviewers[0],pid,digest,"approve","APPROVE","checked")
    before=business_digest(engine,mid)
    original=svc.audit
    def fail_applied(*args,**kwargs):
        if args[5]=="APPLIED":
            raise RuntimeError("injected failure before success audit")
        return original(*args,**kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(svc,"audit",fail_applied)
        with pytest.raises(RuntimeError,match="injected failure"):
            svc.apply(engine,reviewers[0],pid,digest,"retry")
    assert business_digest(engine,mid)==before
    assert svc.apply(engine,reviewers[0],pid,digest,"retry")["computed_minor"]=="1565000"
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.audit_events).where(
            m.audit_events.c.merchant_id==mid,m.audit_events.c.action=="APPLIED")).scalar_one()==1


def test_delivered_real_but_unrelated_event_cannot_replace_map(engine):
    mid,snapshot,scope=setup(engine,"F02")
    before=business_digest(engine,mid)
    wrong="EVENT:EV-1"
    assert wrong in scope.records
    false=candidate(keys=[KEYS[0],CASE,wrong,KEYS[3]],map_key=wrong)
    registry=Registry(scope,"unrelated-source",arm="FIXTURE")
    for key in false.hypotheses[0].evidence_keys:
        registry.call("get_source_evidence",{"stable_key":key})
    manifest=registry.manifest.seal()
    assert wrong in {entry.stable_key for entry in manifest.entries}
    assert verify_candidate(snapshot,scope,manifest,false)["action_status"]=="INELIGIBLE"
    assert verify_candidate(snapshot,scope,manifest,candidate())["action_status"]=="INELIGIBLE"
    assert verify_candidate(snapshot,scope,delivered(scope,"RULES"),candidate())["action_status"]=="ELIGIBLE"
    assert business_digest(engine,mid)==before
