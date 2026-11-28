"""Real pinned PG data; all investigator arms use the same independent checks."""
from dataclasses import replace
from datetime import datetime
from types import MappingProxyType

import pytest
from sqlalchemy import func, select
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.candidates import Candidate
from app.agent.evidence_verifier import verify_candidate
from app.agent.registry import Registry
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.canonical import canonical_digest
from app.domain.simulation import simulate_link

AS_OF=datetime.fromisoformat("2026-11-24T12:00:00+05:30")
CASE="PAYOUT:PO-1001"
KEYS=["EVENT:EV-4",CASE,"EVIDENCE:MAP-1","BANK:BK-1"]


def candidate(keys=None,map_key="EVIDENCE:MAP-1",event_key="EVENT:EV-4"):
    keys=list(KEYS) if keys is None else keys
    return Candidate.model_validate({"case_key":CASE,"hypotheses":[{"id":"H1","cause":"MISSING_ASSOCIATION",
        "candidate_event_key":event_key,"evidence_keys":keys,
        "claims":[{"predicate":"PROVIDER_MAP_SUPPORTS_LINK","keys":[map_key,event_key,CASE]}]}],
        "selected_id":"H1","action":{"type":"LINK_EXISTING_EVENT","event_key":event_key,"payout_key":CASE},
        "abstain":False,"summary":"Unverified candidate"})


def setup(engine,sid):
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/sid)
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    return mid,snapshot,scope


def delivered(scope,arm):
    registry=Registry(scope,"verify-"+arm,arm=arm)
    if arm=="RULES":
        registry.exhaustive_rules_read()
    elif arm=="FIXED_LIVE":
        registry.fixed_context()
    else:
        for key in KEYS:
            if key in scope.records:
                registry.call("get_source_evidence",{"stable_key":key})
    return registry.manifest.seal()


@pytest.mark.parametrize("arm",["RULES","FIXTURE","FIXED_LIVE","AGENT_LIVE"])
def test_same_eligible_verdict_and_no_writes(engine,arm):
    mid,snapshot,scope=setup(engine,"F02")
    before=canonical_digest(snapshot.manifest)
    result=verify_candidate(snapshot,scope,delivered(scope,arm),candidate())
    assert result["diagnosis_status"]=="SUPPORTED" and result["action_status"]=="ELIGIBLE",result
    sim=result["simulation"]
    assert sim["before"]["computed_minor"]=="1570000" and sim["after"]["computed_minor"]=="1565000"
    assert sim["after"]["financial_classification"]=="MATCHED"
    assert canonical_digest(snapshot.manifest)==before and len(snapshot.links)==3
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==3
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==mid)).scalar_one()==0


@pytest.mark.parametrize("sid,reason",[("F03","WRONG_BATCH"),("F16","AFTER_CUTOFF"),
    ("F17","MISSING_COMPATIBLE_PROVIDER_MAP"),("F10","INCOMPLETE_COVERAGE")])
def test_invalid_simulation_never_eligible(engine,sid,reason):
    _,snapshot,scope=setup(engine,sid)
    sim=simulate_link(snapshot,"EVENT:EV-4",CASE,AS_OF)
    # Some incomplete-source fixtures omit an event entirely, which is an
    # equally strict refusal; never infer absence from incomplete coverage.
    assert not sim["eligible_counterfactual"]
    assert reason in sim["violations"] or (sid=="F10" and "MISSING_VISIBLE_FACT" in sim["violations"])
    assert verify_candidate(snapshot,scope,delivered(scope,"RULES"),candidate())["action_status"]=="INELIGIBLE"


def test_competing_candidates_and_citation_boundary(engine):
    _,snapshot,scope=setup(engine,"F18")
    result=verify_candidate(snapshot,scope,delivered(scope,"RULES"),candidate())
    assert result["action_status"]=="INELIGIBLE"
    assert "EVENT:EV-5" in result["verifier_only_conflicts"]
    _,snapshot,scope=setup(engine,"F02")
    registry=Registry(scope,"not-delivered")
    for key in ("EVENT:EV-4",CASE,"BANK:BK-1"):
        registry.call("get_source_evidence",{"stable_key":key})
    result=verify_candidate(snapshot,scope,registry.manifest.seal(),candidate())
    assert result["action_status"]=="INELIGIBLE" and "EVIDENCE:MAP-1" in result["missing_evidence"]
    false=candidate(keys=["EVENT:EV-4",CASE,"EVIDENCE:NOTE-1","BANK:BK-1"],map_key="EVIDENCE:NOTE-1")
    assert verify_candidate(snapshot,scope,delivered(scope,"RULES"),false)["action_status"]=="INELIGIBLE"


def test_abstention_is_not_verified_diagnosis(engine):
    _,snapshot,scope=setup(engine,"F17")
    abstain=Candidate.model_validate({"case_key":CASE,"hypotheses":[],"selected_id":None,
                                    "action":None,"abstain":True,"summary":"Not enough evidence"})
    result=verify_candidate(snapshot,scope,delivered(scope,"RULES"),abstain)
    assert (result["diagnosis_status"],result["action_status"],result["run_status"])==(
        "INSUFFICIENT","NONE","NEEDS_EVIDENCE")



def test_wrong_batch_diagnosis_without_action(engine):
    _,snapshot,scope=setup(engine,"F03")
    obj=Candidate.model_validate({"case_key":CASE,"hypotheses":[{"id":"H1","cause":"WRONG_BATCH",
        "candidate_event_key":"EVENT:EV-4","evidence_keys":["EVENT:EV-4",CASE],
        "claims":[{"predicate":"EVENT_WRONG_BATCH","keys":["EVENT:EV-4",CASE]}]}],
        "selected_id":"H1","action":None,"abstain":True,"summary":"No link proposed"})
    result=verify_candidate(snapshot,scope,delivered(scope,"RULES"),obj)
    assert result["diagnosis_status"]=="SUPPORTED" and result["action_status"]=="NONE"
    false=candidate().model_copy(update={"action":None,"abstain":True})
    result=verify_candidate(snapshot,scope,delivered(scope,"RULES"),false)
    assert result["diagnosis_status"]!="SUPPORTED"


def test_forged_payload_cannot_borrow_digest(engine):
    _,snapshot,scope=setup(engine,"F02")
    manifest=delivered(scope,"RULES")
    record=scope.records["EVIDENCE:MAP-1"]
    fake=replace(record,payload=MappingProxyType(dict(record.payload)|{"payout_ref":"OTHER"}))
    modified=replace(scope,records=MappingProxyType(dict(scope.records)|{"EVIDENCE:MAP-1":fake}))
    result=verify_candidate(snapshot,modified,manifest,candidate())
    assert result["action_status"]=="INELIGIBLE"


@pytest.mark.parametrize("sid,cause,predicate",[
    ("F03","WRONG_BATCH","EVENT_WRONG_BATCH"),
    ("F16","AFTER_CUTOFF","EVENT_AFTER_CUTOFF"),
])
def test_diagnosis_cannot_borrow_true_predicate_from_different_event(engine,sid,cause,predicate):
    _,snapshot,scope=setup(engine,sid)
    manifest=delivered(scope,"RULES")
    raw={"case_key":CASE,"hypotheses":[{"id":"H1","cause":cause,
        "candidate_event_key":"EVENT:EV-1","evidence_keys":["EVENT:EV-4","EVENT:EV-1",CASE],
        "claims":[{"predicate":predicate,"keys":["EVENT:EV-4",CASE]}]}],
        "selected_id":"H1","action":None,"abstain":True,"summary":"Mismatched diagnostic witness"}
    result=verify_candidate(snapshot,scope,manifest,Candidate.model_validate(raw))
    assert result["diagnosis_status"]!="SUPPORTED" and result["action_status"]=="NONE"
    raw["hypotheses"][0]["candidate_event_key"]="EVENT:EV-4"
    positive=verify_candidate(snapshot,scope,manifest,Candidate.model_validate(raw))
    assert positive["diagnosis_status"]=="SUPPORTED" and positive["action_status"]=="NONE"
