"""Pinned historical facts, independent clean schemas, fail-closed tamper controls."""
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.domain.canonical import source_set_digest
from app.services.import_service import ActorContext, import_source
from app.services.revision_service import SnapshotIntegrityError, load_snapshot

from test_import_service import NAMES, fixture, rewrite

pytestmark=pytest.mark.integration
BACKEND=Path(__file__).resolve().parents[1]


def identity(engine,code):
    with engine.begin() as conn:
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=f"{uuid4()}@test.invalid",
            password_hash="not-used",role="ANALYST").returning(m.users.c.id)).scalar_one()
    return mid,ActorContext(uid,1)


@pytest.fixture
def setup_snapshot():
    settings=Settings()
    assert settings.app_env=="test"
    engine=build_engine(settings)
    code=f"S-{uuid4().hex}"
    mid,actor=identity(engine,code)
    data=fixture(code,"H03")
    for kind in ("EVENTS","PAYOUTS","EVIDENCE"):
        assert import_source(engine,actor,kind,NAMES[kind],data[kind]).status=="SUCCEEDED"
    try:
        yield engine,mid,actor,code,data
    finally:
        engine.dispose()


def upload(scope,kind,raw):
    engine,mid,actor,code,data=scope
    result=import_source(engine,actor,kind,NAMES[kind],raw)
    assert result.status=="SUCCEEDED",result.error_code
    return result.revision_id


def test_late_backdated_fact_absent_from_pinned_revision(setup_snapshot):
    scope=setup_snapshot
    engine,mid,actor,code,data=scope
    empty=data["BANK"].splitlines(keepends=True)[0]
    coverage=json.loads(data["COVERAGE"])
    coverage["sources"]["BANK"]["expected_ids"]=[]
    coverage["sources"]["BANK"]["payload_sha256"]=source_set_digest([])
    upload(scope,"BANK",empty)
    old_id=upload(scope,"COVERAGE",json.dumps(coverage).encode())
    with engine.connect() as conn:
        old=load_snapshot(conn,mid,old_id)
        assert old.facts["BANK"]==()
        assert old.manifest["coverage_readiness"]["BANK"]
    upload(scope,"BANK",data["BANK"])
    newer=json.loads(data["COVERAGE"])
    newer["coverage_id"]="LATE"
    newer["supersedes_id"]=coverage["coverage_id"]
    new_id=upload(scope,"COVERAGE",json.dumps(newer).encode())
    with engine.connect() as conn:
        replay=load_snapshot(conn,mid,old_id)
        current=load_snapshot(conn,mid,new_id)
        assert replay==old
        assert current.facts["BANK"][0]["bank_entry_id"]=="BK-1"
        assert current.manifest["coverage_readiness"]["BANK"]
        assert replay.revision_digest!=current.revision_digest
        assert conn.execute(select(m.merchants.c.current_revision_id).where(
            m.merchants.c.id==mid)).scalar_one()==new_id
        with pytest.raises(TypeError):
            replay.manifest["schema_version"]=2


def test_late_explicit_link_not_visible_in_old_snapshot():
    engine=build_engine(Settings())
    try:
        code=f"L-{uuid4().hex}"
        mid,actor=identity(engine,code)
        data=fixture(code)
        event=import_source(engine,actor,"EVENTS","events.csv",data["EVENTS"])
        assert event.status=="SUCCEEDED"
        payout=import_source(engine,actor,"PAYOUTS","payouts.csv",data["PAYOUTS"])
        assert payout.status=="SUCCEEDED"
        with engine.connect() as conn:
            old=load_snapshot(conn,mid,event.revision_id)
            new=load_snapshot(conn,mid,payout.revision_id)
            assert old.links==() and len(new.links)==4
    finally:
        engine.dispose()


def test_corrupt_or_missing_fact_fails_closed(setup_snapshot):
    scope=setup_snapshot
    engine,mid,actor,code,data=scope
    rid=upload(scope,"BANK",data["BANK"])
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            # Disposable test database only, DDL and tamper rolled back.
            conn.execute(text("ALTER TABLE dataset_revisions DISABLE TRIGGER immutable_source"))
            conn.execute(m.dataset_revisions.update().where(m.dataset_revisions.c.id==rid).values(manifest_sha256="a"*64))
            with pytest.raises(SnapshotIntegrityError,match="REVISION_DIGEST"):
                load_snapshot(conn,mid,rid)
        finally:
            tx.rollback()
    with engine.connect() as conn:
        tx=conn.begin()
        try:
            conn.execute(text("ALTER TABLE bank_entries DISABLE TRIGGER immutable_source"))
            conn.execute(m.bank_entries.delete().where(m.bank_entries.c.merchant_id==mid))
            with pytest.raises(SnapshotIntegrityError,match="MISSING_HISTORICAL_FACT"):
                load_snapshot(conn,mid,rid)
        finally:
            tx.rollback()
    with engine.connect() as conn:
        assert len(load_snapshot(conn,mid,rid).facts["BANK"])==1
        with pytest.raises(SnapshotIntegrityError,match="REVISION_NOT_FOUND"):
            load_snapshot(conn,uuid4(),rid)
        with pytest.raises(SnapshotIntegrityError,match="EXPLICIT_REVISION_REQUIRED"):
            load_snapshot(conn,mid,None)


def test_semantic_digest_clean_schema_permutation():
    settings=Settings()
    assert settings.app_env=="test"
    main=build_engine(settings)
    schemas=["snapshot_"+uuid4().hex for _ in range(2)]
    outputs=[]
    try:
        for index,schema in enumerate(schemas):
            with main.begin() as conn:
                conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            url=make_url(settings.database_url.get_secret_value()).update_query_dict(
                {"options":f"-csearch_path={schema}"})
            dburl=url.render_as_string(hide_password=False)
            env=os.environ|{"DATABASE_URL":dburl}
            result=subprocess.run([sys.executable,"-m","alembic","upgrade","head"],
                cwd=BACKEND,env=env,capture_output=True,check=False,timeout=60)
            assert result.returncode==0,"isolated schema migration failed"
            scoped=build_engine(Settings(database_url=dburl,app_env="test"))
            try:
                with scoped.connect() as conn:
                    assert conn.execute(text("select current_schema()")).scalar_one()==schema
                mid,actor=identity(scoped,"M-001")
                data=fixture("M-001")
                if index:
                    # Raw order differs while canonical facts and coverage agree.
                    data["EVENTS"]=rewrite(data["EVENTS"],"M-001")
                    header,*rows=data["EVENTS"].splitlines(keepends=True)
                    data["EVENTS"]=header+b"".join(reversed(rows))
                for kind in (tuple(NAMES) if index==0 else tuple(reversed(NAMES))):
                    imported=import_source(scoped,actor,kind,NAMES[kind],data[kind])
                    assert imported.status=="SUCCEEDED",imported.error_code
                with scoped.connect() as conn:
                    snapshot=load_snapshot(conn,mid,imported.revision_id)
                    outputs.append((snapshot.revision_digest,snapshot.manifest))
            finally:
                scoped.dispose()
        assert outputs[0]==outputs[1]
    finally:
        # Only our uniquely created test schemas; no public data reset.
        for schema in schemas:
            with main.begin() as conn:
                conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        main.dispose()
