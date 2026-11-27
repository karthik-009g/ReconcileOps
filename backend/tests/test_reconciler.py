"""Production matcher against the pre-engine DEV oracle and independent SQL."""
import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_import_service import NAMES, rewrite

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.domain.parser import parse_csv
from app.domain.reconciler import classify
from app.services.import_service import ActorContext, import_source
from app.services.revision_service import load_snapshot

ROOT=Path(__file__).resolve().parents[2]
OPS=json.loads((ROOT/"datasets/manifests/dev-operation-reference-v1.json").read_text())
ARITH={r["scenario_id"]:r["arithmetic"] for r in json.loads(
    (ROOT/"datasets/manifests/reference-snapshot-v2.json").read_text())["scenarios"]}
CASES=[r for r in OPS["scenarios"] if r["scenario_id"] in
    {f"F{i:02d}" for i in range(1,19)}|{f"H{i:02d}" for i in range(1,10)}]
ISOLATED=json.loads((ROOT/"datasets/manifests/isolated-reference-v1.json").read_text())["scenarios"]


@pytest.fixture
def engine():
    settings=Settings()
    assert settings.app_env=="test"
    engine=build_engine(settings)
    try:
        yield engine
    finally:
        engine.dispose()


def load(engine,folder,omit=()):
    code=f"R-{uuid4().hex}"
    with engine.begin() as conn:
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=f"{uuid4()}@test.invalid",
            password_hash="test-only",role="ANALYST").returning(m.users.c.id)).scalar_one()
    actor=ActorContext(uid,1)
    coverage=json.loads((folder/"coverage.json").read_text())
    coverage["merchant_id"]=code
    rid=None
    for kind,name in NAMES.items():
        if kind in omit or kind=="COVERAGE":
            continue
        raw=rewrite((folder/name).read_bytes(),code)
        parsed=parse_csv(raw,kind)
        coverage["sources"][kind]["payload_sha256"]=parsed.payload_sha256
        result=import_source(engine,actor,kind,name,raw)
        assert result.status=="SUCCEEDED",(kind,result.error_code)
        rid=result.revision_id
    result=import_source(engine,actor,"COVERAGE","coverage.json",json.dumps(coverage).encode())
    assert result.status=="SUCCEEDED",result.error_code
    rid=result.revision_id
    with engine.connect() as conn:
        return mid,load_snapshot(conn,mid,rid)


@pytest.mark.parametrize("row",[r for r in CASES if r["expected_initial_financial_classification"] is not None],
                         ids=lambda r:r["scenario_id"])
def test_oracle(engine,row):
    sid=row["scenario_id"]
    mid,snapshot=load(engine,ROOT/"datasets/fixtures/dev-draft-v1"/sid,
                      ("EVENTS","BANK","EVIDENCE") if sid=="F09" else ())
    stamp=datetime.fromisoformat(row["as_of"])
    outcomes=classify(snapshot,stamp)
    payout=[o for o in outcomes if o.entity_type=="PAYOUT"]
    assert len(payout)==1
    o=payout[0]
    assert o.financial_classification==row["expected_initial_financial_classification"]
    if sid=="F09":
        assert o.computed_minor==0 and o.actual_minor is None
    elif "error" not in ARITH[sid]:
        a=ARITH[sid]
        assert (o.computed_minor,o.declared_minor,o.actual_minor,o.difference_minor,o.declared_difference_minor)==(
            a["computed_minor"],a["declared_minor"],a["bank_minor"],a["difference_minor"],a["declared_difference_minor"])
        assert len(o.linked_event_keys)==a["linked_event_count"]
    assert (o.allocated_bank_key is not None)==(o.financial_classification=="MATCHED")
    if o.computed_minor is not None:
        with engine.connect() as conn:
            amount=conn.execute(select(func.coalesce(func.sum(m.processor_events.c.signed_amount_minor),0))
                .join(m.event_payout_links,m.event_payout_links.c.event_id==m.processor_events.c.id)
                .where(m.processor_events.c.merchant_id==mid,m.event_payout_links.c.merchant_id==mid,
                       m.processor_events.c.provider_event_id.in_(o.linked_event_keys))).scalar_one()
        assert amount==o.computed_minor
    assert [x.entity_key for x in outcomes if x.entity_type=="BANK"]==(
        ["BK-1"] if sid=="F12" else ["BK-UNCLAIMED"] if sid=="F15" else [])
    assert outcomes==classify(snapshot,stamp)


@pytest.mark.parametrize("row",ISOLATED,ids=lambda r:r["scenario_id"])
def test_isolated_overflow_and_authority(engine,row):
    _,snapshot=load(engine,ROOT/"datasets/fixtures/dev-reference-isolated-v1"/row["scenario_id"])
    outcomes=classify(snapshot,datetime.fromisoformat(row["as_of"]))
    assert {o.entity_key:o.financial_classification for o in outcomes if o.entity_type=="PAYOUT"}==row["expected"]["payouts"]
    assert all(o.allocated_bank_key is None for o in outcomes)


def test_shared_reference_is_never_greedy(engine):
    _,snapshot=load(engine,ROOT/"datasets/fixtures/dev-staged-v2/F11-SHARED/initial")
    outcomes=classify(snapshot,datetime.fromisoformat("2026-11-24T12:00:00+05:30"))
    assert len(outcomes)==2
    assert all(o.financial_classification=="AMBIGUOUS_MATCH" and o.actual_minor is None
               and o.allocated_bank_key is None for o in outcomes)
