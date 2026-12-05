"""Fresh DEV-derived authority controls; never read or tune on heldout labels."""
import csv
import json
import shutil

import pytest
from sqlalchemy import func, select
from test_independent_verifier import AS_OF, CASE, candidate
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.evidence_verifier import verify_candidate
from app.agent.offline import investigate
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.parser import parse_csv
from app.domain.simulation import compatible_provider_map, simulate_link


def variant(tmp_path, change):
    folder=tmp_path/"fresh-dev-authority"
    shutil.copytree(ROOT/"datasets/fixtures/dev-draft-v1/F02",folder)
    path=folder/"operational_evidence.csv"
    with path.open(newline="") as stream:
        reader=csv.DictReader(stream)
        fields=reader.fieldnames
        rows=list(reader)
    mapping=next(r for r in rows if r["kind"]=="PROVIDER_MAP")
    # A provider-report-local lookup token is distinct from the event reference.
    mapping["lookup_key"]="REPORT-17:SECTION-C:ROW-004"
    if change=="wrong_event":
        mapping["event_ref"]="EV-1"
    elif change=="wrong_payout":
        mapping["payout_ref"]="PO-UNRELATED"
    elif change=="duplicate":
        rows.append(mapping|{"record_id":"MAP-2","source_reference":"REPORT-18"})
    elif change=="conflict":
        rows.append(mapping|{"record_id":"MAP-2","payout_ref":"PO-UNRELATED"})
    elif change=="missing":
        rows.remove(mapping)
    elif change=="future":
        mapping["observed_at"]="2026-11-25T10:00:00+05:30"
    with path.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    coverage_path=folder/"coverage.json"
    coverage=json.loads(coverage_path.read_text())
    coverage["sources"]["EVIDENCE"]["expected_ids"]=sorted(r["record_id"] for r in rows)
    coverage["sources"]["EVIDENCE"]["payload_sha256"]=parse_csv(path.read_bytes(),"EVIDENCE").payload_sha256
    coverage_path.write_text(json.dumps(coverage))
    return folder


@pytest.mark.parametrize("mode",["RULES","FIXTURE"])
def test_distinct_lookup_alias_with_exact_typed_authority(engine,tmp_path,mode):
    mid,snapshot=load(engine,variant(tmp_path,"valid"))
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    obj,manifest,_=investigate(snapshot,scope,"fresh-dev-alias",mode)
    assert obj.action is not None and obj.action.event_key=="EVENT:EV-4"
    result=verify_candidate(snapshot,scope,manifest,obj)
    assert result["action_status"]=="ELIGIBLE",result
    assert result["simulation"]["after"]["computed_minor"]=="1565000"
    assert result["simulation"]["authority_keys"]==["EVIDENCE:MAP-1"]
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==3
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==mid)).scalar_one()==0


@pytest.mark.parametrize("change",["wrong_event","wrong_payout","duplicate","conflict","missing","future"])
def test_alias_never_overrides_exact_authority_or_visibility(engine,tmp_path,change):
    mid,snapshot=load(engine,variant(tmp_path,change))
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
    for mode in ("RULES","FIXTURE"):
        obj,manifest,_=investigate(snapshot,scope,"fresh-dev-negative",mode)
        assert obj.action is None
        assert verify_candidate(snapshot,scope,manifest,obj)["action_status"]=="NONE"
    sim=simulate_link(snapshot,"EVENT:EV-4",CASE,AS_OF)
    assert not sim["eligible_counterfactual"],sim
    # A forged candidate must also fail despite real delivery of available facts.
    from app.agent.registry import Registry
    registry=Registry(scope,"fresh-dev-forged",arm="RULES")
    registry.exhaustive_rules_read()
    assert verify_candidate(snapshot,scope,registry.manifest.seal(),candidate())["action_status"]=="INELIGIBLE"
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(
            m.event_payout_links.c.merchant_id==mid)).scalar_one()==3
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==mid)).scalar_one()==0


@pytest.mark.parametrize("field,value",[("kind","NOTE"),("merchant_id","OTHER"),
    ("event_ref","OTHER"),("payout_ref","OTHER"),("source_reference"," ")])
def test_authority_predicate_negative_controls(field,value):
    event={"event_id":"EV-4","merchant_id":"M","source_reference":"EVENT-REF"}
    payout={"payout_id":"PO-1","merchant_id":"M"}
    mapping={"kind":"PROVIDER_MAP","merchant_id":"M","event_ref":"EV-4","payout_ref":"PO-1",
             "source_reference":"REPORT-17","lookup_key":"ALIAS"}
    assert compatible_provider_map(mapping,event,payout)
    assert not compatible_provider_map(mapping|{field:value},event,payout)
