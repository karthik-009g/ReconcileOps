"""Real PostgreSQL transactional importer. Dedicated random merchant per test."""
import csv
import io
import json
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.domain.canonical import canonical_digest, source_set_digest
from app.domain.parser import parse_csv
from app.services.import_service import ActorContext, ImportRejected, import_source

pytestmark=pytest.mark.integration
ROOT=Path(__file__).resolve().parents[2]/"datasets/fixtures"
NAMES={"PAYOUTS":"processor_payouts.csv","EVENTS":"processor_events.csv","BANK":"bank_entries.csv",
       "EVIDENCE":"operational_evidence.csv","COVERAGE":"coverage.json"}


@pytest.fixture
def world():
    settings=Settings()
    assert settings.app_env=="test"
    engine=build_engine(settings)
    with engine.begin() as conn:
        code=f"T-{uuid4().hex}"
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        ids=[]
        for role in ("ANALYST","REVIEWER"):
            ids.append(conn.execute(m.users.insert().values(merchant_id=mid,email=f"{uuid4()}@test.invalid",
                password_hash="not-used",role=role).returning(m.users.c.id)).scalar_one())
    try:
        yield engine,mid,code,ActorContext(ids[0],1),ActorContext(ids[1],1)
    finally:
        engine.dispose()
    # Dedicated CI DB; no production reset or deletion. Tests scope by random merchant.


def rewrite(raw,code,changes=None):
    reader=csv.DictReader(io.StringIO(raw.decode()))
    rows=list(reader)
    for row in rows:
        row["merchant_id"]=code
        if changes:
            changes(row)
    out=io.StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=reader.fieldnames,lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def fixture(code,case="H03"):
    folder=ROOT/"dev-draft-v1"/case
    result={kind:rewrite((folder/name).read_bytes(),code) for kind,name in NAMES.items() if kind!="COVERAGE"}
    manifest=json.loads((folder/"coverage.json").read_text())
    manifest["merchant_id"]=code
    for kind,raw in result.items():
        parsed=parse_csv(raw,kind)
        manifest["sources"][kind]["payload_sha256"]=parsed.payload_sha256
    result["COVERAGE"]=json.dumps(manifest).encode()
    return result


def send(world,kind,raw):
    return import_source(world[0],world[3],kind,NAMES[kind],raw)


def count(world,table):
    with world[0].connect() as conn:
        return conn.execute(select(func.count()).select_from(table).where(
            table.c.merchant_id==world[1])).scalar_one()


def revision(world):
    with world[0].connect() as conn:
        rid=conn.execute(select(m.merchants.c.current_revision_id).where(m.merchants.c.id==world[1])).scalar_one()
        if rid is None:
            return None
        return conn.execute(select(m.dataset_revisions).where(m.dataset_revisions.c.id==rid)).mappings().one()


def test_import_all_idempotent_and_coverage(world):
    data=fixture(world[2])
    for kind in ("EVENTS","PAYOUTS","BANK","EVIDENCE","COVERAGE"):
        assert send(world,kind,data[kind]).status=="SUCCEEDED"
    before=revision(world)
    assert all(before["manifest_json"]["coverage_readiness"].values())
    assert count(world,m.event_payout_links)==4
    assert count(world,m.processor_events)==4
    prior_count=count(world,m.dataset_revisions)
    result=send(world,"EVENTS",data["EVENTS"])
    assert result.reused and result.status=="SUCCEEDED"
    header,*rows=data["EVENTS"].splitlines(keepends=True)
    reordered=send(world,"EVENTS",header+b"".join(reversed(rows)))
    assert reordered.status=="SUCCEEDED" and not reordered.reused
    assert revision(world)["id"]==before["id"]
    assert count(world,m.dataset_revisions)==prior_count
    assert canonical_digest(before["manifest_json"])==before["manifest_sha256"]


@pytest.mark.parametrize("field,value",[("signed_amount_minor","1700001"),("status","PENDING")])
def test_stable_id_conflict_retains_original(world,field,value):
    data=fixture(world[2])
    assert send(world,"EVENTS",data["EVENTS"]).status=="SUCCEEDED"
    before=revision(world)
    def change(row):
        if row["event_id"]=="EV-1":
            row[field]=value
    altered=rewrite(data["EVENTS"],world[2],change)
    result=send(world,"EVENTS",altered)
    assert result.status=="FAILED" and result.error_code=="SOURCE_ID_CONFLICT"
    assert revision(world)["id"]==before["id"]
    assert count(world,m.processor_events)==4
    assert send(world,"EVENTS",altered).reused
    with world[0].connect() as conn:
        batch=conn.execute(select(m.import_batches).where(m.import_batches.c.id==result.batch_id)).mappings().one()
        assert batch["raw_content"]==altered and batch["published_revision_id"] is None
        assert conn.execute(select(m.processor_events.c.signed_amount_minor).where(
            m.processor_events.c.merchant_id==world[1],m.processor_events.c.provider_event_id=="EV-1")).scalar_one()==1700000
        assert conn.execute(select(func.count()).select_from(m.raw_import_rows).where(
            m.raw_import_rows.c.batch_id==result.batch_id,m.raw_import_rows.c.validation_status=="INVALID")).scalar_one()==4


@pytest.mark.parametrize("kind",["sign","utf8","duplicate"])
def test_failure_atomicity(world,kind):
    data=fixture(world[2])
    if kind=="sign":
        def change(row):
            if row["event_id"]=="EV-4":
                row["signed_amount_minor"]="5000"
        raw=rewrite(data["EVENTS"],world[2],change)
    elif kind=="utf8":
        raw=b"\xff\xfeinvalid"
    else:
        raw=data["EVENTS"]+data["EVENTS"].splitlines(keepends=True)[1]
    result=send(world,"EVENTS",raw)
    assert result.status=="FAILED" and result.error_code=="INVALID_SOURCE"
    assert revision(world) is None
    assert count(world,m.processor_events)==0
    with world[0].connect() as conn:
        assert conn.execute(select(m.import_batches.c.raw_content).where(
            m.import_batches.c.id==result.batch_id)).scalar_one()==raw


@pytest.mark.parametrize("order",[("EVENTS","PAYOUTS"),("PAYOUTS","EVENTS")])
def test_invalid_delayed_link_retains_fact_not_link(world,order):
    data=fixture(world[2])
    def change(row):
        if row["event_id"]=="EV-4":
            row["settlement_batch_id"]="WRONG"
    data["EVENTS"]=rewrite(data["EVENTS"],world[2],change)
    for kind in order:
        assert send(world,kind,data[kind]).status=="SUCCEEDED"
    assert count(world,m.processor_events)==4
    assert count(world,m.event_payout_links)==3
    assert revision(world)["manifest_json"]["source_link_issues"]==[
        {"event_key":"EV-4","payout_key":"PO-1001","violations":["WRONG_BATCH"]}]


def test_coverage_chain_and_zero_row_presence(world):
    data=fixture(world[2],"H03")
    for kind in ("EVENTS","PAYOUTS","EVIDENCE"):
        assert send(world,kind,data[kind]).status=="SUCCEEDED"
    manifest=json.loads(data["COVERAGE"])
    manifest["sources"]["BANK"]["expected_ids"]=[]
    manifest["sources"]["BANK"]["payload_sha256"]=source_set_digest([])
    raw=json.dumps(manifest).encode()
    assert send(world,"COVERAGE",raw).status=="SUCCEEDED"
    assert not revision(world)["manifest_json"]["coverage_readiness"]["BANK"]
    empty=data["BANK"].splitlines(keepends=True)[0]
    assert send(world,"BANK",empty).status=="SUCCEEDED"
    assert revision(world)["manifest_json"]["coverage_readiness"]["BANK"]
    before=revision(world)
    manifest["coverage_id"]="NEW"
    manifest["supersedes_id"]="WRONG"
    assert send(world,"COVERAGE",json.dumps(manifest).encode()).error_code=="COVERAGE_PARENT_CONFLICT"
    assert revision(world)["id"]==before["id"]
    manifest["supersedes_id"]=before["manifest_json"]["coverage"]["coverage_id"]
    assert send(world,"COVERAGE",json.dumps(manifest).encode()).status=="SUCCEEDED"
    assert revision(world)["id"]!=before["id"]


def test_actor_scope_and_stale_auth(world):
    data=fixture(world[2])
    with pytest.raises(ImportRejected,match="FORBIDDEN"):
        import_source(world[0],world[4],"EVENTS","x.csv",data["EVENTS"])
    with pytest.raises(ImportRejected,match="FORBIDDEN"):
        import_source(world[0],ActorContext(world[3].user_id,2),"EVENTS","x.csv",data["EVENTS"])
    assert count(world,m.import_batches)==0
    foreign=rewrite(data["EVENTS"],"OTHER")
    result=send(world,"EVENTS",foreign)
    assert result.error_code=="WRONG_MERCHANT"
    assert count(world,m.processor_events)==0 and count(world,m.raw_import_rows)==0


def test_concurrent_identical_attempt(world):
    data=fixture(world[2])
    def call():
        try:
            return send(world,"EVENTS",data["EVENTS"])
        except ImportRejected as exc:
            assert exc.code=="IMPORT_IN_PROGRESS"
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(lambda _:call(),range(2)))
    assert any(r is not None and r.status=="SUCCEEDED" for r in outcomes)
    assert count(world,m.import_batches)==1
    assert count(world,m.processor_events)==4
    assert count(world,m.dataset_revisions)==1


def test_every_source_import_permutation(world):
    """All 5! orderings, actual transactions, identical financial semantics."""
    engine=world[0]
    baseline=None
    for order in permutations(NAMES):
        with engine.begin() as conn:
            code=f"P-{uuid4().hex}"
            mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
            uid=conn.execute(m.users.insert().values(merchant_id=mid,email=f"{uuid4()}@test.invalid",
                password_hash="test-only",role="ANALYST").returning(m.users.c.id)).scalar_one()
        scope=(engine,mid,code,ActorContext(uid,1),None)
        data=fixture(code)
        for kind in order:
            result=send(scope,kind,data[kind])
            assert result.status=="SUCCEEDED",(order,kind,result.error_code)
        current=revision(scope)
        manifest=current["manifest_json"]
        assert all(manifest["coverage_readiness"].values()),order
        assert manifest["source_link_issues"]==[]
        assert len(manifest["links"])==4
        assert canonical_digest(manifest)==current["manifest_sha256"]
        # Different test merchants intentionally have distinct scope-bound
        # hashes. Compare business keys, links and independent SQL money.
        with engine.connect() as conn:
            total=conn.execute(select(func.sum(m.processor_events.c.signed_amount_minor)).join(
                m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id
            ).where(m.processor_events.c.merchant_id==mid,m.event_payout_links.c.merchant_id==mid)).scalar_one()
        assert total==1565000
        signature=([tuple(r["key"][1:]) for r in manifest["facts"]],
                   manifest["links"],manifest["known_sources"],manifest["coverage_readiness"],total)
        if baseline is None:
            baseline=signature
        assert signature==baseline,order
