"""Real PostgreSQL pinned scope and read-only tool controls."""
from dataclasses import replace
from datetime import datetime
from types import MappingProxyType
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.fixture_provider import FixtureCall, execute_fixture
from app.agent.registry import Registry, ToolError, schemas
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.canonical import canonical_digest

AS_OF=datetime.fromisoformat("2026-11-24T12:00:00+05:30")


@pytest.fixture
def scoped(engine):
    mid,snap=load(engine,ROOT/"datasets/fixtures/dev-draft-v1/F02")
    with engine.connect() as conn:
        scope=load_scope(conn,mid,snap.revision_id,"PAYOUT:PO-1001",AS_OF)
    return mid,snap,scope


def test_registry_real_tools_and_manifest(engine,scoped):
    mid,snap,scope=scoped
    registry=Registry(scope,"fixture-1")
    summary=registry.call("get_case_summary",{})
    assert summary["observation"]["financial_classification"]=="AMOUNT_MISMATCH"
    assert registry.manifest.seal().entries==()
    linked=registry.call("list_payout_events",{})
    assert len(linked["records"])==3
    related=registry.call("search_related_events",{"event_type":"RESERVE","amount_minor":"-5000"})
    assert any(r["stable_key"]=="EVENT:EV-4" for r in related["records"])
    mapping=registry.call("search_operational_evidence",{"query":"EV-4","kind":"PROVIDER_MAP"})
    assert any(r["stable_key"]=="EVIDENCE:MAP-1" for r in mapping["records"])
    fact=registry.call("get_source_evidence",{"stable_key":"EVIDENCE:MAP-1"})["record"]
    assert fact["provenance"]["filename"] and fact["provenance"]["row_number"]>=1
    preview=registry.call("simulate_candidate_link",{"event_key":"EVENT:EV-4"})
    assert preview["computed_after_minor"]=="1565000" and preview["authorization"]=="NOT_EVALUATED"
    manifest=registry.manifest.seal()
    assert manifest.verify(scope) and manifest.budget_consumed==6
    assert len(manifest.entries)==len({k for t in registry.trace for k in t["evidence_keys"]})
    with engine.connect() as conn:
        links=conn.execute(select(m.event_payout_links).where(m.event_payout_links.c.merchant_id==mid)).all()
        assert len(links)==3
        assert conn.execute(select(m.merchants.c.current_revision_id).where(m.merchants.c.id==mid)).scalar_one()==snap.revision_id


def test_reject_unsafe_and_forged_manifest(engine,scoped):
    mid,snap,scope=scoped
    registry=Registry(scope,"fixture-negative")
    for name,args in [("shell",{}),("get_case_summary",{"merchant_id":"other"}),
                      ("get_source_evidence",{"stable_key":"EVENT:invented"}),
                      ("search_related_events",{}),("search_related_events",{"amount_minor":"1.2"}),
                      ("search_operational_evidence",{"query":"x","cursor":"invalid"})]:
        with pytest.raises(ToolError):
            registry.call(name,args)
    assert registry.manifest.seal().entries==()
    registry.call("get_source_evidence",{"stable_key":"EVENT:EV-1"})
    manifest=registry.manifest.seal()
    with pytest.raises(ValueError,match="digest"):
        manifest.model_copy(update={"manifest_digest":"0"*64}).verify(scope)
    with engine.connect() as conn:
        with pytest.raises(ValueError):
            load_scope(conn,uuid4(),snap.revision_id,"PAYOUT:PO-1001",AS_OF)
    other_mid,other=load(engine,ROOT/"datasets/fixtures/dev-draft-v1/F02")
    assert other_mid!=mid
    with engine.connect() as conn:
        other_scope=load_scope(conn,other_mid,other.revision_id,"PAYOUT:PO-1001",AS_OF)
    with pytest.raises(ValueError,match="scope"):
        manifest.verify(other_scope)


def test_rules_fixed_and_attempt_isolation(scoped):
    _,_,scope=scoped
    rules=Registry(scope,"rules",arm="RULES")
    delivered=rules.exhaustive_rules_read()
    manifest=rules.manifest.seal()
    assert len(manifest.entries)==len(delivered)==len(scope.records)
    assert manifest.budget_consumed==0
    fixed=Registry(scope,"fixed",arm="FIXED_LIVE")
    payload=fixed.fixed_context()
    assert len(fixed.manifest.seal().entries)==len(payload["records"])
    retry=Registry(scope,"fixture",attempt=2)
    assert retry.manifest.seal().entries==()
    for _ in range(12):
        retry.call("get_case_summary",{})
    with pytest.raises(ToolError,match="BUDGET"):
        retry.call("get_case_summary",{})
    assert len(schemas())==6



def test_pagination_records_only_delivered_and_fixture_dispatch(scoped):
    _,_,scope=scoped
    original=scope.records["EVIDENCE:NOTE-1"]
    extra={}
    for i in range(45):
        key=f"EVIDENCE:NOTE-PAGE-{i:02d}"
        payload=dict(original.payload)|{"record_id":key.split(":",1)[1],"text":"pager synthetic navigation"}
        extra[key]=replace(original,stable_key=key,payload=MappingProxyType(payload),
                           payload_digest=canonical_digest(payload))
    expanded=replace(scope,records=MappingProxyType(dict(scope.records)|extra),
                     scope_digest=canonical_digest(sorted(extra)))
    registry=Registry(expanded,"fixture-page")
    first=execute_fixture(registry,[FixtureCall("search_operational_evidence",{"query":"pager","kind":"NOTE","limit":20})])[0]
    assert first["truncated"] and len(first["records"])==20 and first["remaining_count"]==25
    assert len(registry.manifest.seal().entries)==20
    second=registry.call("search_operational_evidence",{"query":"pager","kind":"NOTE","limit":20,"cursor":first["next_cursor"]})
    assert len(second["records"])==20 and second["truncated"]
    third=registry.call("search_operational_evidence",{"query":"pager","kind":"NOTE","limit":20,"cursor":second["next_cursor"]})
    assert len(third["records"])==5 and not third["truncated"]
    assert len(registry.manifest.seal().entries)==45
    with pytest.raises(ToolError,match="INVALID_CURSOR"):
        registry.call("search_operational_evidence",{"query":"other","kind":"NOTE","limit":20,"cursor":first["next_cursor"]})
    with pytest.raises(ToolError,match="INVALID_CURSOR"):
        Registry(expanded,"new-attempt").call("search_operational_evidence",
            {"query":"pager","kind":"NOTE","limit":20,"cursor":first["next_cursor"]})


@pytest.mark.parametrize("name",[None,42,[],{},["get_case_summary"]])
def test_malformed_tool_name_is_safe_traced_failure(scoped,name):
    _,_,scope=scoped
    registry=Registry(scope,"malformed-tool")
    with pytest.raises(ToolError,match="UNKNOWN_TOOL"):
        registry.call(name,{})
    assert registry.manifest.budget_consumed==1
    assert registry.manifest.seal().entries==()
    assert len(registry.trace)==1
    assert registry.trace[0]["tool"]=="UNKNOWN" and registry.trace[0]["status"]=="UNKNOWN_TOOL"
    assert registry.trace[0]["evidence_keys"]==[]


@pytest.mark.parametrize("value",[float("nan"),float("inf"),-float("inf")])
def test_non_json_tool_arguments_rejected_without_delivery(scoped,value):
    _,_,scope=scoped
    registry=Registry(scope,"non-json-tool")
    with pytest.raises(ToolError,match="INVALID_ARGUMENTS_OR_SCOPE"):
        registry.call("get_case_summary",{"invalid":value})
    assert registry.manifest.seal().entries==()
    assert registry.trace[0]["status"]=="INVALID_ARGUMENTS_OR_SCOPE"


def test_fixed_context_prioritizes_case_and_tracks_exclusions(scoped):
    _,_,scope=scoped
    original=scope.records["EVIDENCE:NOTE-1"]
    extra={}
    for i in range(45):
        key=f"EVIDENCE:NOTE-AA-{i:02d}"
        payload=dict(original.payload)|{"record_id":f"NOTE-AA-{i:02d}","lookup_key":f"UNRELATED-{i:02d}",
                                       "text":"unrelated background memo"}
        extra[key]=replace(original,stable_key=key,payload=MappingProxyType(payload),
                           payload_digest=canonical_digest(payload))
    expanded=replace(scope,records=MappingProxyType(dict(scope.records)|extra),
                     scope_digest=canonical_digest(sorted(extra)))
    fixed=Registry(expanded,"fixed-priority",arm="FIXED_LIVE")
    bundle=fixed.fixed_context(max_records=20)
    keys=[r["stable_key"] for r in bundle["records"]]
    assert len(keys)==20
    assert bundle["truncated"] is True
    assert bundle["excluded_count"]==len(expanded.records)-20
    assert set(bundle["excluded_keys"])==set(expanded.records)-set(keys)
    assert "PAYOUT:PO-1001" in keys
    assert "BANK:BK-1" in keys
    assert "EVIDENCE:MAP-1" in keys
    manifest=fixed.manifest.seal()
    assert {e.stable_key for e in manifest.entries}==set(keys)
