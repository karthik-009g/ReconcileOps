"""F26/F29 supplemental safety controls, entirely synthetic and network-free.

The timeout injects a mock at the worker execution boundary after a test-only
lease/mode substitution. It does not implement or enable a production adapter.
"""
from datetime import timedelta
from secrets import token_hex
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from test_jobs import row, world
from test_reconciler import engine as engine
from test_safety_operation_controls import business_digest

from app.core.config import Settings
from app.core.security import issue_token
from app.db import models as m
from app.main import create_app
from app.services import job_service as jobs
from app.services.campaign_budget import reserve_model


def synthetic_campaign(conn, mid, reviewer):
    return conn.execute(m.campaign_budgets.insert().values(
        merchant_id=mid, authorized_by=reviewer.user_id,
        provider="synthetic-mock", model="no-network",
        caps_json={"models":1,"input_tokens":1000,"output_tokens":100,
                   "usd":"0.002","synthetic_only":True},
        price_assumptions_json={"bounds_verified":True,"context_tokens":4096,
            "input_per_million_usd":"1","output_per_million_usd":"2"},
        reserved_json={"models":0,"input_tokens":0,"output_tokens":0,"usd":"0"},
        observed_json={}, expires_at=jobs.clock(conn)+timedelta(seconds=120),
        status="ACTIVE").returning(m.campaign_budgets.c.id)).scalar_one()


def substitute_synthetic_mode(conn, jid, campaign, mode):
    conn.execute(m.investigations.update().where(m.investigations.c.id==jid).values(
        mode=mode, provider="synthetic-mock", model="no-network",
        prompt_version="test-only", campaign_id=campaign))


def unchanged_financial_state(engine, mid):
    with engine.connect() as conn:
        for table, count in ((m.event_payout_links,3),(m.resolution_proposals,0),
                             (m.approval_decisions,0),(m.applied_actions,0),
                             (m.investigation_steps,0)):
            assert conn.execute(select(func.count()).select_from(table).where(
                table.c.merchant_id==mid)).scalar_one()==count


@pytest.mark.parametrize("mode",["FIXED_LIVE","AGENT_LIVE"])
def test_disabled_live_refusal_and_persisted_queue_fail_closed(engine, monkeypatch, mode):
    mid,_,analyst,reviewer,cid=world(engine)
    before=business_digest(engine,mid)
    settings=Settings(jwt_secret=token_hex(32), live_enabled=False)
    with TestClient(create_app(settings)) as client:
        response=client.post(f"/api/v1/cases/{cid}/investigations",
            headers={"Authorization":"Bearer "+issue_token(analyst,settings)},json={"mode":mode})
        assert response.status_code==503
        assert response.json()["error"]["code"]=="LIVE_DISABLED"
    assert business_digest(engine,mid)==before

    # Simulate an already persisted synthetic LIVE job, not API authorization.
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    with engine.begin() as conn:
        campaign=synthetic_campaign(conn,mid,reviewer)
        substitute_synthetic_mode(conn,jid,campaign,mode)
    forbidden=Mock(side_effect=AssertionError("LIVE must not dispatch offline or provider execution"))
    monkeypatch.setattr(jobs,"investigate",forbidden)
    assert jobs.execute_one(engine,mid) is False
    forbidden.assert_not_called()
    stored=row(engine,jid)
    assert stored["status"]=="FAILED" and stored["mode"]==mode
    assert stored["error_json"]=={"code":"LIVE_DISABLED"}
    assert stored["finding_json"] is None and stored["counters_json"]==jobs.ZERO
    with engine.connect() as conn:
        assert conn.execute(select(m.exception_cases.c.workflow_state).where(
            m.exception_cases.c.id==cid)).scalar_one()=="OPEN"
        assert conn.execute(select(m.campaign_budgets.c.reserved_json).where(
            m.campaign_budgets.c.id==campaign)).scalar_one()=={
                "models":0,"input_tokens":0,"output_tokens":0,"usd":"0"}
    unchanged_financial_state(engine,mid)


@pytest.mark.parametrize("mode",["FIXED_LIVE","AGENT_LIVE"])
def test_synthetic_reserved_model_timeout_uses_real_worker_failure_handler(engine, monkeypatch, mode):
    mid,_,analyst,reviewer,cid=world(engine)
    jid=jobs.enqueue(engine,analyst,cid,"RULES")
    lease=jobs.claim_next(engine,mid)
    assert lease is not None and lease.job_id==jid
    with engine.begin() as conn:
        campaign=synthetic_campaign(conn,mid,reviewer)
        substitute_synthetic_mode(conn,jid,campaign,mode)

    # Test-only claim substitution: production claim_next refuses LIVE.
    # The execution function below is a mock boundary, not a provider adapter.
    claim=Mock(return_value=lease)
    transport=Mock(side_effect=TimeoutError("synthetic model timeout"))
    monkeypatch.setattr(jobs,"claim_next",claim)
    def injected(snapshot,scope,job_id,job_mode,attempt,**callbacks):
        assert job_id==jid and job_mode==mode and attempt==1
        reserved=reserve_model(engine,lease,input_bound=1000,output_bound=100,live_enabled=True)
        assert reserved["reserved_usd"]=="0.0012"
        return transport()
    dispatch=Mock(side_effect=injected)
    monkeypatch.setattr(jobs,"investigate",dispatch)
    assert jobs.execute_one(engine,mid) is True
    claim.assert_called_once_with(engine,mid)
    dispatch.assert_called_once()
    transport.assert_called_once_with()
    stored=row(engine,jid)
    assert stored["status"]=="FAILED" and stored["mode"]==mode
    assert stored["error_json"]=={"code":"TOOL_TIMEOUT"}
    assert stored["finding_json"] is None and stored["attempt_no"]==1
    assert stored["counters_json"]=={"models":1,"tools":0,"input_tokens":1000,"output_tokens":100}
    with engine.connect() as conn:
        budget=conn.execute(select(m.campaign_budgets).where(
            m.campaign_budgets.c.id==campaign)).mappings().one()
        assert budget["reserved_json"]=={"models":1,"input_tokens":1000,
                                        "output_tokens":100,"usd":"0.0012"}
        assert budget["observed_json"]=={}
        assert conn.execute(select(m.exception_cases.c.workflow_state).where(
            m.exception_cases.c.id==cid)).scalar_one()=="OPEN"
    unchanged_financial_state(engine,mid)
