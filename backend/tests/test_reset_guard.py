"""F31: actual subprocess refusal with independently observed sentinel."""
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_reconciler import engine as engine

from app.db import models as m
from app.db.reset_guard import ResetRefused, reset_owned, validate_target

ROOT=Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("target",["postgres","reconcileops_demo","production"])
def test_wrong_reset_target_even_with_confirm(engine,target):
    with engine.begin() as conn:
        sentinel=conn.execute(m.merchants.insert().values(code="RESET-SENTINEL-"+uuid4().hex)
                              .returning(m.merchants.c.id)).scalar_one()
    result=subprocess.run([sys.executable,str(ROOT/"scripts/reset_demo.py"),
        "--execute","--target",target,"--confirm",target,"--installation-id",str(uuid4())],
        env=os.environ,capture_output=True,check=False,timeout=15)
    assert result.returncode==2
    assert b"RESET_REFUSED" in result.stderr
    with engine.connect() as conn:
        assert conn.execute(select(m.merchants.c.id).where(m.merchants.c.id==sentinel)).scalar_one()==sentinel


def test_unowned_or_mismatched_installation_refuses(engine):
    with engine.begin() as conn, pytest.raises(ResetRefused,match="OWNERSHIP_MARKER"):
        validate_target(conn,"test","reconcileops_test","reconcileops_test",uuid4())



def test_shared_regression_database_never_destructively_reset(engine):
    with engine.begin() as conn, pytest.raises(ResetRefused,match="SHARED_TEST_RESET_REFUSED"):
        reset_owned(conn,"test","reconcileops_test","reconcileops_test",uuid4())
