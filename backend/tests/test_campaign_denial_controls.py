"""Fail-closed synthetic campaign admission controls; no provider or transport."""
from datetime import timedelta

import pytest
from sqlalchemy import select
from test_jobs import row, world
from test_live_disabled_boundary import synthetic_campaign, substitute_synthetic_mode
from test_reconciler import engine as engine
from test_safety_operation_controls import business_digest

from app.db import models as m
from app.services import job_service as jobs
from app.services.approval_service import ResolutionError
from app.services.campaign_budget import reserve_model


@pytest.mark.parametrize("condition,expected",[
    ("revoked_campaign","CAMPAIGN_UNAUTHORIZED"),
    ("expired_campaign","CAMPAIGN_UNAUTHORIZED"),
    ("wrong_provider","CAMPAIGN_UNAUTHORIZED"),
    ("wrong_model","CAMPAIGN_UNAUTHORIZED"),
    ("inactive_reviewer","CAMPAIGN_UNAUTHORIZED"),
    ("analyst_authorizer","CAMPAIGN_UNAUTHORIZED"),
    ("not_synthetic","CAMPAIGN_UNAUTHORIZED"),
    ("unverified_bounds","CAMPAIGN_UNAUTHORIZED"),
    ("context_limit","CONTEXT_LIMIT"),
    ("missing_price","INVALID_BUDGET"),
    ("negative_price","INVALID_BUDGET"),
    ("usd_cap","BUDGET_EXHAUSTED"),
    ("zero_input","INVALID_BUDGET"),
])
def test_synthetic_campaign_denial_preserves_all_rows(engine,condition,expected):
    mid,_,analyst,reviewer,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    lease=jobs.claim_next(engine,mid)
    assert lease is not None
    with engine.begin() as conn:
        campaign=synthetic_campaign(conn,mid,reviewer)
        substitute_synthetic_mode(conn,jid,campaign,"AGENT_LIVE")
        c=conn.execute(select(m.campaign_budgets).where(
            m.campaign_budgets.c.id==campaign)).mappings().one()
        caps=dict(c["caps_json"])
        rates=dict(c["price_assumptions_json"])
        changes={}
        if condition=="revoked_campaign":
            changes["status"]="REVOKED"
        elif condition=="expired_campaign":
            changes["expires_at"]=jobs.clock(conn)-timedelta(seconds=1)
        elif condition=="wrong_provider":
            changes["provider"]="another-synthetic-provider"
        elif condition=="wrong_model":
            changes["model"]="another-synthetic-model"
        elif condition=="inactive_reviewer":
            conn.execute(m.users.update().where(m.users.c.id==reviewer.user_id).values(active=False))
        elif condition=="analyst_authorizer":
            changes["authorized_by"]=analyst.user_id
        elif condition=="not_synthetic":
            caps["synthetic_only"]=False
        elif condition=="unverified_bounds":
            rates["bounds_verified"]=False
        elif condition=="context_limit":
            rates["context_tokens"]=1000
        elif condition=="missing_price":
            del rates["input_per_million_usd"]
        elif condition=="negative_price":
            rates["input_per_million_usd"]="-1"
        elif condition=="usd_cap":
            caps["usd"]="0.0001"
        conn.execute(m.campaign_budgets.update().where(
            m.campaign_budgets.c.id==campaign).values(caps_json=caps,price_assumptions_json=rates,**changes))
    before=business_digest(engine,mid)
    prior=row(engine,jid)
    with pytest.raises(ResolutionError,match=expected):
        reserve_model(engine,lease,input_bound=0 if condition=="zero_input" else 1000,
                      output_bound=100,live_enabled=True)
    assert business_digest(engine,mid)==before
    assert row(engine,jid)["counters_json"]==prior["counters_json"]==jobs.ZERO
    with engine.connect() as conn:
        c=conn.execute(select(m.campaign_budgets).where(
            m.campaign_budgets.c.id==campaign)).mappings().one()
        assert c["reserved_json"]=={"models":0,"input_tokens":0,"output_tokens":0,"usd":"0"}
        assert c["observed_json"]=={}


def test_fixed_synthetic_arm_cannot_reserve_second_call(engine):
    mid,_,analyst,reviewer,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    lease=jobs.claim_next(engine,mid)
    assert lease is not None
    with engine.begin() as conn:
        campaign=synthetic_campaign(conn,mid,reviewer)
        substitute_synthetic_mode(conn,jid,campaign,"FIXED_LIVE")
        c=conn.execute(select(m.campaign_budgets).where(
            m.campaign_budgets.c.id==campaign)).mappings().one()
        conn.execute(m.campaign_budgets.update().where(m.campaign_budgets.c.id==campaign).values(
            caps_json=dict(c["caps_json"])|{"models":2,"input_tokens":2000,"output_tokens":200,"usd":"0.004"}))
    result=reserve_model(engine,lease,input_bound=1000,output_bound=100,live_enabled=True)
    assert result["reserved_usd"]=="0.0012"
    before=business_digest(engine,mid)
    with pytest.raises(ResolutionError,match="BUDGET_EXHAUSTED"):
        reserve_model(engine,lease,input_bound=1000,output_bound=100,live_enabled=True)
    assert business_digest(engine,mid)==before
    assert row(engine,jid)["counters_json"]=={"models":1,"tools":0,"input_tokens":1000,"output_tokens":100}
