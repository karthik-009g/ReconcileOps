"""Upgrade a populated prior schema on a disposable test DB; preserve source data."""
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from test_import_service import NAMES, fixture

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.services.import_service import ActorContext, import_source
from app.services.revision_service import load_snapshot

BACKEND=Path(__file__).resolve().parents[1]


def test_upgrade_populated_0005_to_0006():
    settings=Settings()
    assert settings.app_env=="test"
    engine=build_engine(settings)
    schema="upgrade_"+uuid4().hex
    try:
        with engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        dburl=make_url(settings.database_url.get_secret_value()).update_query_dict(
            {"options":f"-csearch_path={schema}"}).render_as_string(hide_password=False)
        env=os.environ|{"DATABASE_URL":dburl}
        def migrate(target):
            result=subprocess.run([sys.executable,"-m","alembic","upgrade",target],
                cwd=BACKEND,env=env,capture_output=True,check=False,timeout=60)
            assert result.returncode==0,"isolated upgrade failed"
        migrate("0005_case_visibility")
        scoped=build_engine(Settings(database_url=dburl,app_env="test"))
        try:
            with scoped.begin() as conn:
                mid=conn.execute(m.merchants.insert().values(code="M-001").returning(m.merchants.c.id)).scalar_one()
                uid=conn.execute(m.users.insert().values(merchant_id=mid,email="upgrade@test.invalid",
                    role="ANALYST",password_hash="test-only").returning(m.users.c.id)).scalar_one()
            data=fixture("M-001")
            for kind,name in NAMES.items():
                result=import_source(scoped,ActorContext(uid,1),kind,name,data[kind])
                assert result.status=="SUCCEEDED",result.error_code
            with scoped.connect() as conn:
                before=load_snapshot(conn,mid,result.revision_id)
            migrate("head")
            with scoped.connect() as conn:
                assert conn.execute(text("select version_num from alembic_version")).scalar_one()=="0006_controlled_resolution"
                assert load_snapshot(conn,mid,result.revision_id)==before
                assert conn.execute(select(m.investigations)).all()==[]
        finally:
            scoped.dispose()
    finally:
        with engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()
