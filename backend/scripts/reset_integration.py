"""Positive reset control ONLY in fresh isolated Compose CI database."""
import os
from secrets import token_hex
from uuid import uuid4

from sqlalchemy import func, select, text

from app.core.config import Settings
from app.db import models as m
from app.db.reset_guard import ResetRefused, reset_owned
from app.db.seed import seed
from app.db.session import build_engine


def main():
    settings=Settings()
    if settings.app_env!="test" or os.environ.get("RESET_ISOLATED_CI")!="true":
        raise SystemExit("isolated CI only")
    engine=build_engine(settings)
    target="reconcileops_test_composeci"
    if engine.url.database!=target:
        raise SystemExit("exact isolated test DB required")
    try:
        with engine.begin() as conn:
            assert conn.execute(select(func.count()).select_from(m.merchants)).scalar_one()==0
            assert conn.execute(select(func.count()).select_from(m.fixture_ownership)).scalar_one()==0
            seed(conn,token_hex(24),token_hex(24))
            marker=conn.execute(select(m.fixture_ownership.c.installation_id)).scalar_one()
        try:
            with engine.begin() as conn:
                reset_owned(conn,"test",target,target,uuid4())
        except ResetRefused:
            pass
        else:
            raise AssertionError("wrong installation was accepted")
        with engine.begin() as conn:
            assert conn.execute(select(func.count()).select_from(m.users)).scalar_one()==4
            # Additional unrelated public table must cause refusal.
            conn.execute(text("CREATE TABLE reset_unrelated_sentinel(id integer PRIMARY KEY)"))
            conn.execute(text("INSERT INTO reset_unrelated_sentinel VALUES (1)"))
        try:
            with engine.begin() as conn:
                reset_owned(conn,"test",target,target,marker)
        except ResetRefused as exc:
            assert str(exc)=="UNEXPECTED_SCHEMA"
        else:
            raise AssertionError("unexpected schema accepted")
        with engine.begin() as conn:
            assert conn.execute(text("SELECT id FROM reset_unrelated_sentinel")).scalar_one()==1
            assert conn.execute(select(func.count()).select_from(m.users)).scalar_one()==4
            conn.execute(text("DROP TABLE reset_unrelated_sentinel"))
        with engine.begin() as conn:
            reset_owned(conn,"test",target,target,marker)
        # Independently query persisted post-state after commit.
        with engine.connect() as conn:
            assert conn.execute(select(m.fixture_ownership.c.installation_id)).scalar_one()==marker
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()=="0008_reset_scope"
            for name,table in m.Base.metadata.tables.items():
                if name!="fixture_ownership":
                    assert conn.execute(select(func.count()).select_from(table)).scalar_one()==0
        print("Isolated owned reset: wrong UUID and unexpected schema refused; exact owned data reset; marker and schema retained PASS")
    finally:
        engine.dispose()


if __name__=="__main__":
    main()
