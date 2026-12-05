"""Real database CURRENT vs pinned REPLAY and allocation/case lifecycle."""
import json
from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_import_service import NAMES, fixture, rewrite

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.domain.canonical import source_set_digest
from app.domain.parser import parse_csv
from app.services import reconcile_service
from app.services.import_service import ActorContext, ImportRejected, import_source
from app.services.reconcile_service import run_reconciliation

AS_OF=datetime.fromisoformat("2026-11-24T12:00:00+05:30")


@pytest.fixture
def scope():
    engine=build_engine(Settings())
    with engine.begin() as conn:
        code=f"C-{uuid4().hex}"
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=f"{uuid4()}@test.invalid",
            password_hash="test-only",role="ANALYST").returning(m.users.c.id)).scalar_one()
    try:
        yield engine,mid,code,ActorContext(uid,1)
    finally:
        engine.dispose()


def send(scope,kind,raw):
    result=import_source(scope[0],scope[3],kind,NAMES[kind],raw)
    assert result.status=="SUCCEEDED",result.error_code
    return result


def rows(scope,table):
    with scope[0].connect() as conn:
        return conn.execute(select(table).where(table.c.merchant_id==scope[1]).order_by(table.c.id)).mappings().all()


def all_imports(scope,data):
    for kind in NAMES:
        send(scope,kind,data[kind])


def current(scope,stamp=AS_OF):
    return run_reconciliation(scope[0],scope[3],stamp)


def test_current_retains_allocation_and_replay_read_only(scope):
    all_imports(scope,fixture(scope[2]))
    first=current(scope)
    alloc=rows(scope,m.match_allocations)
    assert len(alloc)==1 and alloc[0]["amount_minor"]==1565000
    second=current(scope)
    assert first.output_digest==second.output_digest and rows(scope,m.match_allocations)==alloc
    assert rows(scope,m.exception_cases)==[]
    before=(rows(scope,m.match_allocations),rows(scope,m.exception_cases),rows(scope,m.dataset_revisions))
    replay=run_reconciliation(scope[0],scope[3],mode="REPLAY",prior_run_id=first.run_id)
    assert replay.output_digest==first.output_digest and replay.run_id!=first.run_id
    assert before==(rows(scope,m.match_allocations),rows(scope,m.exception_cases),rows(scope,m.dataset_revisions))
    with scope[0].connect() as conn:
        assert conn.execute(select(m.merchants.c.current_run_id).where(m.merchants.c.id==scope[1])).scalar_one()==second.run_id
    with pytest.raises(ImportRejected,match="STALE_AS_OF"):
        current(scope,datetime.fromisoformat("2026-11-23T12:00:00+05:30"))


def test_late_bank_resolves_then_ambiguity_reopens(scope):
    data=fixture(scope[2])
    coverage=json.loads(data["COVERAGE"])
    initial=json.loads(data["COVERAGE"])
    initial["sources"]["BANK"]["expected_ids"]=[]
    initial["sources"]["BANK"]["payload_sha256"]=source_set_digest([])
    for kind in ("PAYOUTS","EVENTS","EVIDENCE"):
        send(scope,kind,data[kind])
    send(scope,"BANK",data["BANK"].splitlines(keepends=True)[0])
    send(scope,"COVERAGE",json.dumps(initial).encode())
    first=current(scope)
    case=rows(scope,m.exception_cases)[0]
    assert case["workflow_state"]=="OPEN" and case["episode"]==1
    same=current(scope)
    repeated=rows(scope,m.exception_cases)[0]
    assert same.output_digest==first.output_digest
    assert repeated["evidence_version"]==case["evidence_version"]
    send(scope,"BANK",data["BANK"])
    coverage["coverage_id"]="COV-LATE"
    coverage["supersedes_id"]=initial["coverage_id"]
    send(scope,"COVERAGE",json.dumps(coverage).encode())
    current(scope)
    resolved=rows(scope,m.exception_cases)[0]
    assert resolved["id"]==case["id"] and resolved["workflow_state"]=="RESOLVED_BY_DATA"
    assert len(rows(scope,m.match_allocations))==1
    extra=rewrite(data["BANK"],scope[2],lambda row:row.update(bank_entry_id="BK-DUPLICATE"))
    send(scope,"BANK",extra)
    header,*original=data["BANK"].splitlines(keepends=True)
    combined=header+b"".join(original)+extra.splitlines(keepends=True)[1]
    coverage["supersedes_id"]="COV-LATE"
    coverage["coverage_id"]="COV-AMBIGUOUS"
    coverage["sources"]["BANK"]["expected_ids"]=["BK-1","BK-DUPLICATE"]
    coverage["sources"]["BANK"]["payload_sha256"]=parse_csv(combined,"BANK").payload_sha256
    send(scope,"COVERAGE",json.dumps(coverage).encode())
    latest=current(scope)
    reopened=rows(scope,m.exception_cases)[0]
    assert reopened["id"]==case["id"] and reopened["episode"]==2 and reopened["workflow_state"]=="OPEN"
    allocation=rows(scope,m.match_allocations)[0]
    assert allocation["invalidated_run_id"]==latest.run_id and allocation["invalidation_reason"]
    before=(rows(scope,m.exception_cases),rows(scope,m.match_allocations))
    replay=run_reconciliation(scope[0],scope[3],mode="REPLAY",prior_run_id=first.run_id)
    assert replay.output_digest==first.output_digest
    assert before==(rows(scope,m.exception_cases),rows(scope,m.match_allocations))



def test_same_revision_time_change_resolves_and_replays(scope):
    all_imports(scope,fixture(scope[2]))
    early=current(scope,datetime.fromisoformat("2026-11-22T12:00:00+05:30"))
    before=rows(scope,m.exception_cases)[0]
    assert before["workflow_state"]=="OPEN"
    later=current(scope)
    assert early.revision_id==later.revision_id and early.output_digest!=later.output_digest
    after=rows(scope,m.exception_cases)[0]
    assert before["id"]==after["id"] and after["workflow_state"]=="RESOLVED_BY_DATA"
    replay=run_reconciliation(scope[0],scope[3],mode="REPLAY",prior_run_id=early.run_id)
    assert replay.output_digest==early.output_digest and rows(scope,m.exception_cases)[0]==after


def test_unclaimed_credit_becomes_matched_without_double_counting(scope):
    data=fixture(scope[2])
    initial=json.loads(data["COVERAGE"])
    for kind in ("PAYOUTS","EVENTS"):
        initial["sources"][kind]["expected_ids"]=[]
        initial["sources"][kind]["payload_sha256"]=source_set_digest([])
        send(scope,kind,data[kind].splitlines(keepends=True)[0])
    for kind in ("BANK","EVIDENCE"):
        send(scope,kind,data[kind])
    send(scope,"COVERAGE",json.dumps(initial).encode())
    first=current(scope)
    old=rows(scope,m.exception_cases)[0]
    assert old["entity_type"]=="BANK" and old["current_visible"]
    for kind in ("EVENTS","PAYOUTS"):
        send(scope,kind,data[kind])
    complete=json.loads(data["COVERAGE"])
    complete["coverage_id"]="LATE-PAYOUT"
    complete["supersedes_id"]=initial["coverage_id"]
    send(scope,"COVERAGE",json.dumps(complete).encode())
    matched=current(scope)
    assert matched.observation_count==1
    new=rows(scope,m.exception_cases)[0]
    assert new["id"]==old["id"] and not new["current_visible"]
    assert new["workflow_state"]=="RESOLVED_BY_DATA"
    assert len(rows(scope,m.match_allocations))==1
    replay=run_reconciliation(scope[0],scope[3],mode="REPLAY",prior_run_id=first.run_id)
    assert replay.output_digest==first.output_digest and rows(scope,m.exception_cases)[0]==new



def test_missing_historical_rules_refuses_replay_without_writes(scope,monkeypatch):
    all_imports(scope,fixture(scope[2]))
    first=current(scope)
    tables=(m.reconciliation_runs,m.reconciliation_observations,m.match_allocations,
            m.exception_cases,m.dataset_revisions)
    before=[rows(scope,table) for table in tables]

    class IncompatibleRules:
        def payload(self):
            return {"version":"hypothetical-unavailable-historical-rules"}

    # Explicit test-only mutation of the available rules registry, not the
    # immutable stored run. Must fail before classifying or persisting replay.
    with monkeypatch.context() as patch:
        patch.setattr(reconcile_service,"RulesConfig",IncompatibleRules)
        with pytest.raises(ImportRejected,match="RULES_VERSION_UNAVAILABLE"):
            run_reconciliation(scope[0],scope[3],mode="REPLAY",prior_run_id=first.run_id)
    assert before==[rows(scope,table) for table in tables]
    recovered=run_reconciliation(scope[0],scope[3],mode="REPLAY",prior_run_id=first.run_id)
    assert recovered.output_digest==first.output_digest
    with scope[0].connect() as conn:
        assert conn.execute(select(m.merchants.c.current_run_id).where(
            m.merchants.c.id==scope[1])).scalar_one()==first.run_id
