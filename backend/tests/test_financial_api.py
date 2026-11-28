"""Authenticated multipart and reconciliation integration on real PostgreSQL."""
import json
from pathlib import Path
from uuid import UUID

import pytest

from sqlalchemy import func, select
from test_auth import login
from test_auth import world as world
from test_import_service import NAMES, fixture, rewrite

from app.db import models as m
from app.domain.parser import parse_csv

ROOT=Path(__file__).resolve().parents[2]/"datasets/fixtures/dev-draft-v1/F02"
AS_OF="2026-11-24T12:00:00+05:30"


def headers(token):
    return {"Authorization":"Bearer "+token}


def upload(client,auth,kind,data):
    return client.post("/api/v1/imports",headers=auth,data={"source_type":kind},
                       files={"file":(NAMES[kind],data,"application/octet-stream")})


def test_financial_api_vertical_slice(world):
    client,engine,_,mids,_=world
    auth=headers(login(world))
    foreign=headers(login(world,1))
    with engine.connect() as conn:
        code=conn.execute(select(m.merchants.c.code).where(m.merchants.c.id==mids[0])).scalar_one()
    data={kind:rewrite((ROOT/name).read_bytes(),code) for kind,name in NAMES.items() if kind!="COVERAGE"}
    coverage=json.loads((ROOT/"coverage.json").read_text())
    coverage["merchant_id"]=code
    for kind,raw in data.items():
        coverage["sources"][kind]["payload_sha256"]=parse_csv(raw,kind).payload_sha256
    data["COVERAGE"]=json.dumps(coverage).encode()
    for kind in NAMES:
        r=upload(client,auth,kind,data[kind])
        assert r.status_code==201,r.text
        receipt=r.json()
        detail=client.get("/api/v1/imports/"+receipt["batch_id"],headers=auth)
        assert detail.status_code==200 and "raw_content" not in detail.json()
        assert client.get("/api/v1/imports/"+receipt["batch_id"],headers=foreign).status_code==404
    assert upload(client,auth,"EVENTS",data["EVENTS"]).json()["reused"]
    r=client.post("/api/v1/reconciliation-runs",headers=auth,json={"mode":"CURRENT","as_of":AS_OF})
    assert r.status_code==201,r.text
    run=r.json()
    detail=client.get("/api/v1/reconciliation-runs/"+run["run_id"],headers=auth).json()
    obs=detail["observations"][0]
    assert obs["financial_classification"]=="AMOUNT_MISMATCH"
    assert obs["computed_minor"]=="1570000" and obs["difference_minor"]=="-5000"
    with engine.connect() as conn:
        total=conn.execute(select(func.sum(m.processor_events.c.signed_amount_minor))
            .join(m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id)
            .where(m.processor_events.c.merchant_id==mids[0],m.event_payout_links.c.merchant_id==mids[0])).scalar_one()
        assert str(total)==obs["computed_minor"]
    assert client.get("/api/v1/reconciliation-runs/"+run["run_id"],headers=foreign).status_code==404
    payout=client.get("/api/v1/payouts/PO-1001",headers=auth)
    assert payout.status_code==200,payout.text
    assert payout.json()["observation"]==obs
    assert client.get("/api/v1/payouts/PO-1001",headers=foreign).status_code==404
    queue=client.get("/api/v1/cases",headers=auth).json()
    case=queue["items"][0]
    assert case["workflow_state"]=="OPEN" and case["observation"]==obs
    cid=case["case_id"]
    assert "EVENT:EV-4" in case["evidence_keys"]
    assert "EVIDENCE:MAP-1" in case["evidence_keys"]
    evidence=client.get(f"/api/v1/cases/{cid}/evidence/EVIDENCE:MAP-1",headers=auth)
    assert evidence.status_code==200,evidence.text
    assert evidence.json()["authority"]=="TYPED_PROVIDER_MAP"
    assert evidence.json()["fields"]["event_ref"]=="EV-4"
    assert evidence.json()["row_number"]>=1
    assert client.get(f"/api/v1/cases/{cid}/evidence/EVENT:EV-999",headers=auth).status_code==404
    assert client.get(f"/api/v1/cases/{cid}",headers=foreign).status_code==404
    assert client.get(f"/api/v1/cases/{cid}/evidence/EVIDENCE:MAP-1",headers=foreign).status_code==404
    replay=client.post("/api/v1/reconciliation-runs",headers=auth,
                       json={"mode":"REPLAY","prior_run_id":run["run_id"]})
    assert replay.status_code==201 and replay.json()["output_digest"]==run["output_digest"]
    assert client.get(f"/api/v1/cases/{cid}",headers=auth).json()==case


def test_upload_errors_and_role(world):
    client,engine,_,mids,_=world
    auth=headers(login(world))
    reviewer=headers(login(world,1))
    with engine.connect() as conn:
        code=conn.execute(select(m.merchants.c.code).where(m.merchants.c.id==mids[0])).scalar_one()
    data=fixture(code)
    assert upload(client,reviewer,"PAYOUTS",data["PAYOUTS"]).status_code==403
    query_only=client.post("/api/v1/imports?source_type=PAYOUTS",headers=auth,
                           files={"file":("p.csv",data["PAYOUTS"])})
    assert query_only.status_code==422
    assert upload(client,auth,"EVENTS",b"x"*(5*1024*1024+1)).status_code==413
    invalid=upload(client,auth,"EVENTS",b"\xff\xfe")
    assert invalid.status_code==422
    bid=invalid.json()["error"]["details"]["batch_id"]
    detail=client.get("/api/v1/imports/"+bid,headers=auth).json()
    assert detail["status"]=="FAILED" and detail["revision_id"] is None
    assert upload(client,auth,"EVENTS",data["EVENTS"]).status_code==201
    changed=rewrite(data["EVENTS"],code,lambda r:r.update(status="PENDING"))
    conflict=upload(client,auth,"EVENTS",changed)
    assert conflict.status_code==409
    bid=conflict.json()["error"]["details"]["batch_id"]
    first=client.get("/api/v1/imports/"+bid+"?limit=1",headers=auth).json()
    assert len(first["errors"])==1 and first["next_cursor"]
    second=client.get("/api/v1/imports/"+bid,headers=auth,params={"limit":1,"cursor":first["next_cursor"]})
    assert second.status_code==200 and second.json()["errors"][0]["row_number"]!=first["errors"][0]["row_number"]
    assert client.get("/api/v1/imports/"+bid,headers=auth,params={"cursor":first["next_cursor"]+"x"}).status_code==409
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.import_batches)
            .where(m.import_batches.c.merchant_id==mids[1])).scalar_one()==0


def import_folder(world,auth,folder):
    client,engine,_,mids,_=world
    with engine.connect() as conn:
        code=conn.execute(select(m.merchants.c.code).where(m.merchants.c.id==mids[0])).scalar_one()
    data={kind:rewrite((folder/name).read_bytes(),code) for kind,name in NAMES.items() if kind!="COVERAGE"}
    cov=json.loads((folder/"coverage.json").read_text())
    cov["merchant_id"]=code
    for kind,raw in data.items():
        cov["sources"][kind]["payload_sha256"]=parse_csv(raw,kind).payload_sha256
    data["COVERAGE"]=json.dumps(cov).encode()
    for kind in NAMES:
        response=upload(client,auth,kind,data[kind])
        assert response.status_code==201,response.text
    result=client.post("/api/v1/reconciliation-runs",headers=auth,json={"mode":"CURRENT","as_of":AS_OF})
    assert result.status_code==201,result.text
    return result.json()


@pytest.mark.parametrize("scenario,witness",[
    ("dev-draft-v1/F03","EVENT:EV-4"),
    ("dev-staged-v2/F11-SHARED/initial","PAYOUT:PO-1001 "),
])
def test_browser_evidence_exposes_scoped_diagnostic_witness(world,scenario,witness):
    client,engine,_,mids,_=world
    auth=headers(login(world))
    foreign=headers(login(world,1))
    root=ROOT.parents[1]
    import_folder(world,auth,root/scenario)
    cases=client.get("/api/v1/cases",headers=auth).json()["items"]
    case=next(c for c in cases if c["entity_key"]=="PO-1001")
    assert witness in case["evidence_keys"]
    path=f"/api/v1/cases/{case['case_id']}/evidence/"
    result=client.get(path+witness,headers=auth)
    assert result.status_code==200,result.text
    assert result.json()["stable_key"]==witness
    assert result.json()["authority"]=="SOURCE_FACT"
    assert result.json()["revision_id"]==case["revision_id"]
    assert "merchant_id" not in result.json()["fields"]
    assert client.get(path+witness,headers=foreign).status_code==404
    assert client.get(path+"EVENT:DOES-NOT-EXIST",headers=auth).status_code==404
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(
            m.applied_actions.c.merchant_id==mids[0])).scalar_one()==0


def test_financial_pagination_typed_contract_and_workflow_staleness(world):
    client,_,_,_,_=world
    auth=headers(login(world))
    foreign=headers(login(world,1))
    run=import_folder(world,auth,ROOT.parents[1]/"dev-staged-v2/F11-SHARED/initial")
    for endpoint,field in (("/api/v1/payouts","items"),("/api/v1/cases","items"),
                           ("/api/v1/reconciliation-runs/"+run["run_id"],"observations")):
        first=client.get(endpoint,headers=auth,params={"limit":1}).json()
        cursor=first["next_cursor"]
        assert len(first[field])==1 and cursor
        second=client.get(endpoint,headers=auth,params={"limit":1,"cursor":cursor})
        assert second.status_code==200,second.text
        assert len(second.json()[field])==1 and second.json()[field]!=first[field]
        assert second.json()["next_cursor"] is None
        assert client.get(endpoint,headers=auth,params={"limit":1,"cursor":cursor+"!"}).status_code==409
        assert client.get(endpoint,headers=auth,params={"limit":0}).status_code==422
        if endpoint=="/api/v1/payouts":
            assert all(isinstance(p["declared_amount_minor"],str) for p in first[field]+second.json()[field])
        if endpoint=="/api/v1/cases":
            assert client.get(endpoint,headers=foreign,params={"cursor":cursor}).status_code==409
    filtered=client.get("/api/v1/cases",headers=auth,
                        params={"financial":"AMBIGUOUS_MATCH","workflow":"OPEN","limit":1}).json()
    assert filtered["next_cursor"]
    assert client.get("/api/v1/cases",headers=auth,params={"cursor":filtered["next_cursor"]}).status_code==409
    cid=filtered["items"][0]["case_id"]
    started=client.post(f"/api/v1/cases/{cid}/investigations",headers=auth,json={"mode":"RULES"})
    assert started.status_code==202,started.text
    stale=client.get("/api/v1/cases",headers=auth,params={"financial":"AMBIGUOUS_MATCH",
                     "workflow":"OPEN","limit":1,"cursor":filtered["next_cursor"]})
    assert stale.status_code==409 and stale.json()["error"]["code"]=="INVALID_CURSOR"
    schema=client.get("/openapi.json").json()
    components=schema["components"]["schemas"]
    assert components["PayoutResponse"]["properties"]["declared_amount_minor"]["type"]=="string"
    assert {"string","null"}=={x["type"] for x in components["ObservationResponse"]["properties"]["computed_minor"]["anyOf"]}
    assert client.get("/api/v1/payouts",headers=auth,params={"revision_id":str(UUID(int=0))}).status_code==404
