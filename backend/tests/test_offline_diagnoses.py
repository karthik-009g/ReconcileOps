"""DEV-only typed diagnostic regression on real PostgreSQL; no heldout labels."""
from dataclasses import replace
from datetime import datetime

import pytest
from sqlalchemy import func, select
from test_independent_verifier import AS_OF, CASE
from test_jobs import row, world
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.candidates import Candidate
from app.agent.evidence_verifier import verify_candidate
from app.agent.offline import investigate
from app.agent.registry import Registry
from app.agent.tools import load_scope
from app.db import models as m
from app.services import job_service as jobs

DEV=[
    ("F03",AS_OF,"WRONG_BATCH"),
    ("F08",datetime.fromisoformat("2026-11-29T12:00:00+05:30"),"MISSING_BANK_ENTRY"),
    ("F11",AS_OF,"AMBIGUOUS_CANDIDATES"),
    ("F14",datetime.fromisoformat("2026-11-30T23:59:59+05:30"),"TIMING_DIFFERENCE"),
    ("F16",AS_OF,"AFTER_CUTOFF"),
    ("F18",AS_OF,"AMBIGUOUS_CANDIDATES"),
]


@pytest.mark.parametrize("sid,as_of,cause",DEV,ids=[x[0] for x in DEV])
@pytest.mark.parametrize("mode",["RULES","FIXTURE"])
def test_actual_dev_diagnoses_never_authorize_write(engine,sid,as_of,cause,mode):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/sid)
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,as_of)
        before=conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()
    candidate,manifest,trace=investigate(snapshot,scope,"dev-diagnostic",mode)
    assert candidate.action is None and candidate.abstain
    assert candidate.hypotheses[0].cause==cause,candidate
    assert set(candidate.hypotheses[0].evidence_keys)<={e.stable_key for e in manifest.entries}
    result=verify_candidate(snapshot,scope,manifest,candidate)
    assert (result["diagnosis_status"],result["action_status"],result["run_status"])==(
        "SUPPORTED","NONE","COMPLETED"),result
    if mode=="FIXTURE":
        assert len(trace)==manifest.budget_consumed<=12
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==before
        for table in (m.resolution_proposals,m.applied_actions):
            assert conn.execute(select(func.count()).select_from(table).where(
                table.c.merchant_id==mid)).scalar_one()==0


@pytest.mark.parametrize("mode",["RULES","FIXTURE"])
def test_worker_completes_diagnosis_but_leaves_case_unresolved(engine,mode):
    mid,_,analyst,_,cid=world(engine,"F03")
    jid=jobs.enqueue(engine,analyst,cid,mode)
    assert jobs.execute_one(engine,mid)
    job=row(engine,jid)
    assert job["status"]=="COMPLETED" and job["error_json"] is None
    assert job["finding_json"]["diagnosis_status"]=="SUPPORTED"
    assert job["finding_json"]["action_status"]=="NONE"
    assert job["finding_json"]["candidate"]["hypotheses"][0]["cause"]=="WRONG_BATCH"
    with engine.connect() as conn:
        assert conn.execute(select(m.exception_cases.c.workflow_state).where(
            m.exception_cases.c.id==cid)).scalar_one()=="NEEDS_EVIDENCE"
        for table in (m.resolution_proposals,m.applied_actions):
            assert conn.execute(select(func.count()).select_from(table).where(
                table.c.merchant_id==mid)).scalar_one()==0
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==3


def test_ambiguous_duplicate_bank_witness_rejected(engine):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/"F11")
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    candidate,manifest,_=investigate(snapshot,scope,"dup","RULES")
    raw=candidate.model_dump()
    raw["hypotheses"][0]["claims"][0]["keys"]=["BANK:BK-1","BANK:BK-1"]
    forged=Candidate.model_validate(raw)
    assert verify_candidate(snapshot,scope,manifest,forged)["diagnosis_status"]!="SUPPORTED"


def test_timing_witness_not_delivered_and_forged_observation_refused(engine):
    sid,as_of,_=DEV[3]
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/sid)
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,as_of)
    candidate,manifest,_=investigate(snapshot,scope,"timing","RULES")
    registry=Registry(scope,"missing-bank-witness")
    registry.call("get_source_evidence",{"stable_key":CASE})
    raw=candidate.model_dump()
    raw["hypotheses"][0]["evidence_keys"]=[CASE]
    missing=verify_candidate(snapshot,scope,registry.manifest.seal(),Candidate.model_validate(raw))
    assert missing["diagnosis_status"]=="INSUFFICIENT" and "BANK:BK-1" in missing["missing_evidence"]
    forged=replace(scope,observation=replace(scope.observation,financial_classification="MISSING_BANK_ENTRY"))
    assert verify_candidate(snapshot,forged,manifest,candidate)["diagnosis_status"]!="SUPPORTED"


def test_ambiguous_events_require_delivered_maps_and_bank(engine):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/"F18")
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    candidate,_,_=investigate(snapshot,scope,"maps","RULES")
    registry=Registry(scope,"only-events")
    raw=candidate.model_dump()
    raw["hypotheses"][0]["evidence_keys"]=[CASE,"EVENT:EV-4","EVENT:EV-5"]
    for key in raw["hypotheses"][0]["evidence_keys"]:
        registry.call("get_source_evidence",{"stable_key":key})
    result=verify_candidate(snapshot,scope,registry.manifest.seal(),Candidate.model_validate(raw))
    assert result["diagnosis_status"]=="INSUFFICIENT"
    assert set(result["missing_evidence"])=={"EVIDENCE:MAP-1","EVIDENCE:MAP-2","BANK:BK-1"}


@pytest.mark.parametrize("mode",["RULES","FIXTURE"])
@pytest.mark.parametrize("case",["PAYOUT:PO-1001","PAYOUT:PO-1001 "])
def test_globally_contested_bank_has_delivered_read_only_diagnosis(engine,mode,case):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-staged-v2/F11-SHARED/initial")
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,case,AS_OF)
        before=conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()
    obj,manifest,trace=investigate(snapshot,scope,"contested-bank",mode)
    assert obj.action is None and obj.abstain
    hypothesis=obj.hypotheses[0]
    assert hypothesis.cause=="AMBIGUOUS_CANDIDATES"
    witnesses={"PAYOUT:PO-1001","PAYOUT:PO-1001 ","BANK:BK-1"}
    assert set(hypothesis.claims[0].keys)==witnesses
    assert witnesses<={e.stable_key for e in manifest.entries}
    result=verify_candidate(snapshot,scope,manifest,obj)
    assert (result["diagnosis_status"],result["action_status"])==("SUPPORTED","NONE"),result
    assert scope.observation.allocated_bank_key is None
    if mode=="FIXTURE":
        assert len(trace)==manifest.budget_consumed<=12
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==before
        for table in (m.resolution_proposals,m.applied_actions):
            assert conn.execute(select(func.count()).select_from(table).where(
                table.c.merchant_id==mid)).scalar_one()==0


def test_contested_bank_requires_distinct_delivered_peer(engine):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-staged-v2/F11-SHARED/initial")
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    obj,manifest,_=investigate(snapshot,scope,"contested-control","RULES")
    registry=Registry(scope,"missing-peer")
    for key in (CASE,"BANK:BK-1"):
        registry.call("get_source_evidence",{"stable_key":key})
    assert verify_candidate(snapshot,scope,registry.manifest.seal(),obj)["diagnosis_status"]!="SUPPORTED"
    raw=obj.model_dump()
    raw["hypotheses"][0]["claims"][0]["keys"]=[CASE,CASE,"BANK:BK-1"]
    assert verify_candidate(snapshot,scope,manifest,Candidate.model_validate(raw))["diagnosis_status"]!="SUPPORTED"


def test_forged_scope_metadata_rejected(engine):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1/F03")
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    obj,manifest,_=investigate(snapshot,scope,"metadata-control","RULES")
    record=scope.records[CASE]
    for modified in (replace(record,source_type="BANK"),replace(record,payload_digest="0"*64),
                     replace(record,stable_key="PAYOUT:OTHER")):
        forged=replace(scope,records=dict(scope.records)|{CASE:modified})
        result=verify_candidate(snapshot,forged,manifest,obj)
        assert result["checks"][0]["predicate"]=="PINNED_MANIFEST"
        assert result["checks"][0]["status"]=="FAIL"
        assert result["diagnosis_status"]!="SUPPORTED"
