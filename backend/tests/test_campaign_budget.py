"""Concurrent synthetic budget reservation; no provider traffic."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_jobs import world
from test_reconciler import engine as engine

from app.db import models as m
from app.services import job_service as jobs
from app.services.approval_service import ResolutionError
from app.services.campaign_budget import reserve_model


def test_shared_budget_competing_reservations(engine):
    mid,_,analyst,reviewer,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    lease=jobs.claim_next(engine,mid)
    with engine.begin() as conn:
        stamp=jobs.clock(conn)
        campaign=conn.execute(m.campaign_budgets.insert().values(merchant_id=mid,authorized_by=reviewer.user_id,
            provider="synthetic-mock",model="no-network",caps_json={"models":1,"input_tokens":1000,
              "output_tokens":100,"usd":"0.002","synthetic_only":True},
            price_assumptions_json={"bounds_verified":True,"context_tokens":4096,
              "input_per_million_usd":"1","output_per_million_usd":"2"},
            reserved_json={"models":0,"input_tokens":0,"output_tokens":0,"usd":"0"},observed_json={},
            expires_at=stamp+timedelta(seconds=120),status="ACTIVE").returning(m.campaign_budgets.c.id)).scalar_one()
        # Explicit synthetic reservation-only test fixture. Production enqueue
        # rejects both LIVE modes and Settings refuses LIVE_ENABLED=true.
        conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
            mode="AGENT_LIVE",provider="synthetic-mock",model="no-network",prompt_version="test-only",
            campaign_id=campaign))
    with pytest.raises(ResolutionError,match="LIVE_DISABLED"):
        reserve_model(engine,lease,input_bound=1000,output_bound=100)
    barrier=Barrier(2)
    def reserve(_):
        barrier.wait(timeout=10)
        try:
            return reserve_model(engine,lease,input_bound=1000,output_bound=100,live_enabled=True)
        except ResolutionError as exc:
            return exc.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(reserve,range(2)))
    assert sum(isinstance(r,dict) for r in results)==1 and "BUDGET_EXHAUSTED" in results
    success=next(r for r in results if isinstance(r,dict))
    assert success["reserved_usd"]=="0.0012"
    with engine.begin() as conn:
        stored=conn.execute(select(m.campaign_budgets.c.reserved_json).where(m.campaign_budgets.c.id==campaign)).scalar_one()
        assert stored=={"models":1,"input_tokens":1000,"output_tokens":100,"usd":"0.0012"}
        counters=conn.execute(select(m.investigations.c.counters_json).where(m.investigations.c.id==jid)).scalar_one()
        assert counters["models"]==1
        _,case,job,stamp=jobs.fenced(conn,lease)
        jobs.terminate(conn,job,case,"FAILED","SYNTHETIC_CONTROL_COMPLETE",stamp)
