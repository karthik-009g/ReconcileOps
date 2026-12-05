"""Actual PostgreSQL deferred constraint and append-only history controls."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.db import models as m
from app.domain.canonical import canonical_digest
from app.domain.reconciler import RulesConfig, classify
from app.domain.workflow import TRANSITIONS, transition
from app.services.import_service import ActorContext
from app.services.reconcile_service import key_index, persist_observations, run_reconciliation
from app.services.revision_service import load_snapshot, publish_revision

NOW=datetime(2026,11,24,6,30,tzinfo=UTC)


def put(conn,table,**values):
    return conn.execute(table.insert().values(**values).returning(table.c.id)).scalar_one()


@pytest.fixture
def pending(engine):
    mid,snap=load(engine,ROOT/"datasets/fixtures/dev-draft-v1/F02")
    with engine.begin() as conn:
        uid=conn.execute(select(m.users.c.id).where(m.users.c.merchant_id==mid)).scalar_one()
        reviewer=put(conn,m.users,merchant_id=mid,email=f"{uuid4()}@test.invalid",role="REVIEWER",password_hash="test-only")
    run=run_reconciliation(engine,ActorContext(uid,1),NOW)
    with engine.begin() as conn:
        case=conn.execute(select(m.exception_cases).where(m.exception_cases.c.merchant_id==mid)).mappings().one()
        obs=conn.execute(select(m.reconciliation_observations).where(m.reconciliation_observations.c.id==case["latest_observation_id"])).mappings().one()
        context=dict(merchant_id=mid,case_id=case["id"],initiator_id=uid,revision_id=snap.revision_id,
            observation_hash=obs["relevant_hash"],case_evidence_version=1,as_of=NOW,rules_digest="a"*64,policy_version="test")
        job=put(conn,m.investigations,**context,mode="RULES",status="COMPLETED",requested_at=NOW,
            queue_expires_at=NOW+timedelta(seconds=120),deadline_at=NOW+timedelta(seconds=210),
            counters_json={},limit_json={},finished_at=NOW)
        proposal=put(conn,m.resolution_proposals,**context,investigation_id=job,creation_workflow_version=3,
            action_args_json={"action_type":"LINK_EXISTING_EVENT","event_key":"EVENT:EV-4","payout_key":"PAYOUT:PO-1001"},
            claims_json=[],manifest_json={},simulation_json={},verifier_json={},proposal_digest="b"*64,state="PROPOSED")
        eid=conn.execute(select(m.processor_events.c.id).where(m.processor_events.c.merchant_id==mid,m.processor_events.c.provider_event_id=="EV-4")).scalar_one()
        pid=conn.execute(select(m.processor_payouts.c.id).where(m.processor_payouts.c.merchant_id==mid)).scalar_one()
    return mid,uid,reviewer,proposal,eid,pid,run


def test_orphan_approved_link_fails_at_commit(engine,pending):
    mid,uid,reviewer,proposal,eid,pid,run=pending
    with pytest.raises(IntegrityError,match="approved link requires"):
        with engine.begin() as conn:
            put(conn,m.event_payout_links,merchant_id=mid,event_id=eid,payout_id=pid,
                basis="APPROVED_ACTION",proposal_id=proposal,created_at=NOW)
            # Immediate FK and CHECK pass; deferred integrity must reject commit.
            assert conn.execute(select(m.event_payout_links.c.id).where(m.event_payout_links.c.event_id==eid)).scalar_one()
    with engine.connect() as conn:
        assert conn.execute(select(m.event_payout_links.c.id).where(m.event_payout_links.c.event_id==eid)).scalar_one_or_none() is None
        assert conn.execute(select(m.merchants.c.current_run_id).where(m.merchants.c.id==mid)).scalar_one()==run.run_id


def test_proposal_immutable_and_terminal_decision_unique(engine,pending):
    mid,uid,reviewer,proposal,*_=pending
    with engine.begin() as conn:
        with pytest.raises(IntegrityError),conn.begin_nested():
            conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(proposal_digest="c"*64))
        values=dict(merchant_id=mid,proposal_id=proposal,reviewer_id=reviewer,decision="APPROVE",
            reason="schema control only",approved_digest="b"*64,evidence_version=1,workflow_version_after=4,
            idempotency_key="one",request_digest="d"*64,created_at=NOW)
        did=put(conn,m.approval_decisions,**values)
        with pytest.raises(IntegrityError),conn.begin_nested():
            put(conn,m.approval_decisions,**(values|{"idempotency_key":"two","decision":"REJECT"}))
        with pytest.raises(IntegrityError),conn.begin_nested():
            conn.execute(m.approval_decisions.delete().where(m.approval_decisions.c.id==did))
        conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(state="APPROVED"))
        with pytest.raises(IntegrityError),conn.begin_nested():
            conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(state="PROPOSED"))


@pytest.mark.parametrize("args,expected",list(TRANSITIONS.items()))
def test_transition_table(args,expected):
    assert transition(*args,7)==(expected,8)


@pytest.mark.parametrize("args",[("OPEN","APPROVE","REVIEWER"),("AWAITING_REVIEW","APPROVE","ANALYST"),
                                 ("APPROVED","APPLY_VERIFIED","ANALYST"),("OPEN","ACCEPT_EXCEPTION","REVIEWER")])
def test_illegal_transition(args):
    with pytest.raises(ValueError,match="illegal"):
        transition(*args,1)



def test_deferred_pair_allows_consistent_schema_control(engine,pending):
    """Test-only direct writes to prove deferred pair can commit; not a public apply path."""
    mid,uid,reviewer,proposal,eid,pid,prior=pending
    config=RulesConfig()
    with engine.begin() as conn:
        merchant=conn.execute(select(m.merchants).where(m.merchants.c.id==mid).with_for_update()).mappings().one()
        values=dict(merchant_id=mid,proposal_id=proposal,reviewer_id=reviewer,decision="APPROVE",
            reason="synthetic schema positive control",approved_digest="b"*64,evidence_version=1,
            workflow_version_after=4,idempotency_key="control",request_digest="d"*64,created_at=NOW)
        with pytest.raises(IntegrityError),conn.begin_nested():
            put(conn,m.approval_decisions,**(values|{"reviewer_id":uid}))
        put(conn,m.approval_decisions,**values)
        conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(state="APPROVED"))
        lid=put(conn,m.event_payout_links,merchant_id=mid,event_id=eid,payout_id=pid,
                basis="APPROVED_ACTION",proposal_id=proposal,created_at=NOW)
        revision,_=publish_revision(conn,merchant,"COVERAGE",NOW)
        snapshot=load_snapshot(conn,mid,revision)
        observations=classify(snapshot,NOW)
        assert len(observations)==1 and observations[0].financial_classification=="MATCHED"
        run=put(conn,m.reconciliation_runs,merchant_id=mid,revision_id=revision,initiated_by=reviewer,
            as_of=NOW,mode="CURRENT",rules_version=config.version,rules_config_json=config.payload(),
            rules_digest=canonical_digest(config.payload()),
            input_digest=canonical_digest({"revision_digest":snapshot.revision_digest,"as_of":NOW,"rules":config.payload()}),
            output_digest=canonical_digest([o.payload() for o in observations]),started_at=NOW,ended_at=NOW)
        persist_observations(conn,mid,run,observations,key_index(conn,mid,m.processor_payouts,"provider_payout_id"),
                             key_index(conn,mid,m.bank_entries,"bank_entry_id"))
        aid=put(conn,m.applied_actions,merchant_id=mid,proposal_id=proposal,event_link_id=lid,
            resulting_revision_id=revision,verification_run_id=run,applied_by=reviewer,idempotency_key="control",
            request_digest="e"*64,result_json={"schema_control":True},applied_at=NOW)
        conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(state="APPLIED"))
    with engine.connect() as conn:
        assert conn.execute(select(m.applied_actions.c.event_link_id).where(m.applied_actions.c.id==aid)).scalar_one()==lid
        assert conn.execute(select(m.resolution_proposals.c.state).where(m.resolution_proposals.c.id==proposal)).scalar_one()=="APPLIED"


def test_applied_state_without_action_rejected_at_commit(engine,pending):
    mid,uid,reviewer,proposal,*_=pending
    with pytest.raises(IntegrityError,match="approved link requires"):
        with engine.begin() as conn:
            conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(state="APPROVED"))
            conn.execute(m.resolution_proposals.update().where(m.resolution_proposals.c.id==proposal).values(state="APPLIED"))
    with engine.connect() as conn:
        assert conn.execute(select(m.resolution_proposals.c.state).where(m.resolution_proposals.c.id==proposal)).scalar_one()=="PROPOSED"
