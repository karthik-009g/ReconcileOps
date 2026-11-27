"""T07 real PostgreSQL schema tests; every mutation rolled back."""
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db import models as m
from app.db.seed import seed
from app.db.session import build_engine

pytestmark = pytest.mark.integration
NOW = datetime(2026, 11, 20, 9, tzinfo=UTC)


@pytest.fixture
def db():
    settings = Settings()
    assert settings.app_env == "test"
    engine = build_engine(settings)
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            yield conn
        finally:
            transaction.rollback()
    engine.dispose()


def put(db, table, **kwargs):
    return db.execute(table.insert().values(**kwargs).returning(table.c.id)).scalar_one()


def rejected(db, operation):
    with pytest.raises(IntegrityError), db.begin_nested():
        operation()


@pytest.fixture
def source(db):
    merchant = put(db, m.merchants, code=str(uuid4()))
    other = put(db, m.merchants, code=str(uuid4()))
    actor = put(db, m.users, email=f"{uuid4()}@test.invalid", merchant_id=merchant,
                role="ANALYST", password_hash="not-used-by-auth")
    batch = put(db, m.import_batches, merchant_id=merchant, actor_id=actor,
                source_type="EVENTS", filename="test.csv", content_sha256="a"*64,
                status="RECEIVED", row_count=1, created_at=NOW)
    raw = put(db, m.raw_import_rows, merchant_id=merchant, batch_id=batch, row_number=1,
              payload_json={}, payload_sha256="b"*64, validation_status="VALID")
    event = dict(merchant_id=merchant, provider_event_id="EV-1", settlement_batch_id="B-1",
                 source_payout_ref="PO-1", event_type="PAYMENT", signed_amount_minor=100,
                 currency="INR", status="FINALIZED", booked_at=NOW, source_reference="R-1", raw_row_id=raw)
    payout = dict(merchant_id=merchant, provider_payout_id="PO-1", settlement_batch_id="B-1",
                  currency="INR", declared_amount_minor=100, status="FINALIZED",
                  created_at=NOW, cutoff_at=NOW, expected_arrival_at=NOW, raw_row_id=raw)
    return merchant, other, actor, batch, raw, event, payout


def test_real_schema_and_revision(db):
    expected=set(m.Base.metadata.tables)
    assert expected <= set(inspect(db).get_table_names())
    assert db.execute(text("select version_num from alembic_version")).scalar_one()=="0006_controlled_resolution"
    assert db.execute(text("select current_database()")).scalar_one()=="reconcileops_test"


@pytest.mark.parametrize("override", [
    {"status":"PENDING"}, {"currency":"USD"}, {"signed_amount_minor":-1},
    {"event_type":"FEE"}, {"event_type":"REFUND"}, {"event_type":"RESERVE"},
    {"event_type":"ADJUSTMENT","signed_amount_minor":0}, {"source_reference":""},
])
def test_event_semantics(db, source, override):
    event=source[-2]
    rejected(db, lambda: put(db,m.processor_events,**(event|override)))
    assert db.execute(select(func.count()).select_from(m.processor_events).where(
        m.processor_events.c.merchant_id==source[0])).scalar_one()==0


def test_unique_and_scoped_raw_rows(db,source):
    merchant,other,_,_,_,event,payout=source
    put(db,m.processor_events,**event)
    rejected(db,lambda:put(db,m.processor_events,**event))
    rejected(db,lambda:put(db,m.processor_events,**(event|{"merchant_id":other})))
    rejected(db,lambda:put(db,m.processor_payouts,**(payout|{"declared_amount_minor":0})))
    put(db,m.processor_payouts,**payout)
    rejected(db,lambda:put(db,m.processor_payouts,**payout))
    assert db.execute(select(func.count()).select_from(m.processor_events).where(
        m.processor_events.c.merchant_id==merchant)).scalar_one()==1


def test_immutable_facts_and_finalized_raw(db,source):
    _,_,_,batch,raw,event,_=source
    eid=put(db,m.processor_events,**event)
    rejected(db,lambda:db.execute(m.processor_events.update().where(
        m.processor_events.c.id==eid).values(signed_amount_minor=999)))
    rejected(db,lambda:db.execute(m.processor_events.delete().where(m.processor_events.c.id==eid)))
    db.execute(m.import_batches.update().where(m.import_batches.c.id==batch).values(status="SUCCEEDED"))
    rejected(db,lambda:db.execute(m.import_batches.update().where(m.import_batches.c.id==batch).values(status="RECEIVED")))
    rejected(db,lambda:db.execute(m.raw_import_rows.update().where(m.raw_import_rows.c.id==raw).values(payload_json={"x":1})))
    rejected(db,lambda:put(db,m.raw_import_rows,merchant_id=source[0],batch_id=batch,row_number=2,
                           payload_json={},payload_sha256="c"*64,validation_status="VALID"))
    assert db.execute(select(m.processor_events.c.signed_amount_minor).where(
        m.processor_events.c.id==eid)).scalar_one()==100


def test_whole_event_link_and_scope(db,source):
    merchant,other,_,_,_,event,payout=source
    eid=put(db,m.processor_events,**event)
    pid=put(db,m.processor_payouts,**payout)
    link=dict(merchant_id=merchant,event_id=eid,payout_id=pid,basis="SOURCE",created_at=NOW)
    rejected(db,lambda:put(db,m.event_payout_links,**(link|{"merchant_id":other})))
    rejected(db,lambda:put(db,m.event_payout_links,**(link|{"basis":"APPROVED_ACTION","proposal_id":uuid4()})))
    lid=put(db,m.event_payout_links,**link)
    rejected(db,lambda:put(db,m.event_payout_links,**link))
    rejected(db,lambda:db.execute(m.event_payout_links.delete().where(m.event_payout_links.c.id==lid)))


def test_revision_pointer_scope(db,source):
    merchant,other,*_=source
    rid=put(db,m.dataset_revisions,merchant_id=merchant,revision_no=1,published_at=NOW,
            manifest_json={},manifest_sha256="d"*64,schema_version=1)
    rejected(db,lambda:db.execute(m.merchants.update().where(m.merchants.c.id==other).values(current_revision_id=rid)))
    db.execute(m.merchants.update().where(m.merchants.c.id==merchant).values(current_revision_id=rid))
    assert db.execute(select(m.merchants.c.current_revision_id).where(m.merchants.c.id==merchant)).scalar_one()==rid


def test_bank_evidence_constraints(db,source):
    merchant,_,_,_,raw,*_=source
    bank=dict(merchant_id=merchant,bank_entry_id="B1",bank_reference="PO-1",currency="INR",
              signed_amount_minor=-50,value_date=date(2026,11,23),description="",raw_row_id=raw)
    put(db,m.bank_entries,**bank)
    rejected(db,lambda:put(db,m.bank_entries,**(bank|{"bank_entry_id":"B2","signed_amount_minor":0})))
    note=dict(merchant_id=merchant,record_id="N1",kind="NOTE",lookup_key="Q",
              event_ref=None,payout_ref=None,observed_at=NOW,source_reference="R",text="",raw_row_id=raw)
    put(db,m.operational_evidence,**note)
    rejected(db,lambda:put(db,m.operational_evidence,**(note|{"record_id":"N2","kind":"PROVIDER_MAP"})))


def test_seed_distinct_roles_and_idempotence(db):
    # Independent empty schema inside rolled-back test transaction. Seed must
    # refuse claiming a nonempty unowned schema, regardless of pytest order.
    schema="seed_"+uuid4().hex
    db.execute(text(f'CREATE SCHEMA "{schema}"'))
    db.execute(text(f'SET LOCAL search_path TO "{schema}"'))
    m.Base.metadata.create_all(db,checkfirst=False)
    first=seed(db,"temporary-test-analyst","temporary-test-reviewer")
    assert first==seed(db,"temporary-test-analyst","temporary-test-reviewer")
    assert len(set(first.values()))==6
    assert db.execute(select(func.count()).select_from(m.users).where(m.users.c.merchant_id.in_([first["M-001"],first["M-002"]]))).scalar_one()==4
    assert db.execute(select(m.fixture_ownership.c.owner_tag)).scalar_one()=="reconcileops-synthetic-v2"
