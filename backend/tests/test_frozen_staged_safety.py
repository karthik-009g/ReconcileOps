"""Exact frozen staged DEV safety scenarios; only disposable merchant namespaces."""
import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_import_service import NAMES, rewrite
from test_independent_verifier import AS_OF, CASE, candidate, delivered
from test_reconcile_service import rows, send
from test_reconcile_service import scope as scope
from test_reconciler import ROOT

from app.agent.evidence_verifier import verify_candidate
from app.agent.offline import investigate
from app.agent.registry import Registry, ToolError
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.parser import parse_csv
from app.services import reconcile_service
from app.services.import_service import ImportRejected
from app.services.reconcile_service import run_reconciliation
from app.services.revision_service import load_snapshot

MANIFEST = json.loads((ROOT/"datasets/manifests/dev-operation-reference-v1.json").read_text())
LOCKED = {r["scenario_id"]:r for r in MANIFEST["scenarios"]}


def stage_data(scope, sid, variant, stage):
    """Verify every original byte before namespace substitution; never edit fixtures."""
    folder = ROOT/"datasets/fixtures/dev-staged-v2"/variant/stage
    raw = {}
    for kind, name in NAMES.items():
        path = folder/name
        data = path.read_bytes()
        expected = LOCKED[sid]["fixture_digests"][path.relative_to(ROOT).as_posix()]
        assert hashlib.sha256(data).hexdigest() == expected
        raw[kind] = data
    coverage = json.loads(raw.pop("COVERAGE"))
    coverage["merchant_id"] = scope[2]
    for kind, data in raw.items():
        raw[kind] = rewrite(data, scope[2])
        coverage["sources"][kind]["payload_sha256"] = parse_csv(raw[kind], kind).payload_sha256
    raw["COVERAGE"] = json.dumps(coverage).encode()
    return raw


def publish(scope, data):
    return [send(scope,kind,data[kind]) for kind in NAMES]


def payout_observation(scope, run):
    return next(r for r in rows(scope,m.reconciliation_observations)
                if r["run_id"]==run.run_id and r["stable_entity_key"]=="PO-1001")


def operational(scope):
    return [rows(scope,t) for t in (m.event_payout_links,m.dataset_revisions,
        m.match_allocations,m.exception_cases,m.approval_decisions,m.applied_actions)]


@pytest.mark.parametrize("sid",["F19","F20","H10"])
def test_exact_staged_current_replay_and_resolution(scope,monkeypatch,sid):
    engine,mid,_,actor=scope
    stamp=datetime.fromisoformat(LOCKED[sid]["as_of"])
    initial=stage_data(scope,sid,sid,"initial")
    subsequent=stage_data(scope,sid,sid,"subsequent")
    publish(scope,initial)
    # Test-only deterministic clock for dates beyond today's wall clock.
    # The production future-as-of guard itself is exercised before patching.
    future=datetime.now(UTC)+timedelta(days=30)
    with pytest.raises(ImportRejected,match="INVALID_RUN_CONTEXT"):
        run_reconciliation(engine,actor,future)
    fixed=max(datetime.now(UTC),stamp+timedelta(minutes=1))

    class TestClock(datetime):
        @classmethod
        def now(cls,tz=None):
            return fixed.astimezone(tz) if tz else fixed.replace(tzinfo=None)

    monkeypatch.setattr(reconcile_service,"datetime",TestClock)
    first=run_reconciliation(engine,actor,stamp)
    initial_obs=payout_observation(scope,first)
    assert initial_obs["classification"]==LOCKED[sid]["expected_initial_financial_classification"]
    before_cases=rows(scope,m.exception_cases)
    before_alloc=rows(scope,m.match_allocations)
    publish(scope,subsequent)
    latest=run_reconciliation(engine,actor,stamp)
    assert latest.revision_id!=first.revision_id
    after_obs=payout_observation(scope,latest)
    cases=rows(scope,m.exception_cases)
    allocations=rows(scope,m.match_allocations)
    if sid=="F20":
        assert initial_obs["classification"]=="MATCHED" and not before_cases
        assert after_obs["classification"]=="AMBIGUOUS_MATCH"
        assert len(before_alloc)==len(allocations)==1
        assert allocations[0]["id"]==before_alloc[0]["id"]
        assert allocations[0]["invalidated_run_id"]==latest.run_id
        assert allocations[0]["invalidation_reason"]=="CURRENT_MATCH_NO_LONGER_VALID"
    else:
        assert initial_obs["classification"]=="MISSING_BANK_ENTRY"
        assert after_obs["classification"]=="MATCHED"
        assert len(before_cases)==len(cases)==1 and cases[0]["id"]==before_cases[0]["id"]
        assert cases[0]["workflow_state"]=="RESOLVED_BY_DATA"
        assert not before_alloc and len(allocations)==1
        assert allocations[0]["amount_minor"]==1565000
        assert allocations[0]["invalidated_run_id"] is None
    assert rows(scope,m.approval_decisions)==rows(scope,m.applied_actions)==[]
    repeat_import=publish(scope,subsequent)
    assert all(x.reused for x in repeat_import)
    repeated=run_reconciliation(engine,actor,stamp)
    assert repeated.revision_id==latest.revision_id and repeated.output_digest==latest.output_digest
    # Reconciliation may update the latest observation pointer. Preserve the
    # semantic case versions, state and allocation history, not that pointer.
    assert rows(scope,m.match_allocations)==allocations
    assert [(r["id"],r["episode"],r["workflow_state"],r["evidence_version"],r["workflow_version"])
            for r in rows(scope,m.exception_cases)]==[
            (r["id"],r["episode"],r["workflow_state"],r["evidence_version"],r["workflow_version"]) for r in cases]
    before=operational(scope)
    replay=run_reconciliation(engine,actor,mode="REPLAY",prior_run_id=first.run_id)
    assert replay.revision_id==first.revision_id and replay.output_digest==first.output_digest
    assert payout_observation(scope,replay)["classification"]==initial_obs["classification"]
    with pytest.raises(ImportRejected,match="RUN_NOT_FOUND"):
        run_reconciliation(engine,actor,mode="REPLAY",prior_run_id=uuid4())
    assert operational(scope)==before
    with engine.connect() as conn:
        assert conn.execute(select(m.merchants.c.current_run_id).where(
            m.merchants.c.id==mid)).scalar_one()==repeated.run_id


@pytest.mark.parametrize("sid,variant",[("F17","F17-CONFLICT"),("F27","F27-NOTE")])
def test_exact_staged_untrusted_or_conflicting_authority(scope,sid,variant):
    engine,mid,_,actor=scope
    data=stage_data(scope,sid,variant,"initial")
    publish(scope,data)
    run=run_reconciliation(engine,actor,AS_OF)
    with engine.connect() as conn:
        snapshot=load_snapshot(conn,mid,run.revision_id)
        evidence=load_scope(conn,mid,run.revision_id,CASE,AS_OF)
    before=operational(scope)
    registry=Registry(evidence,"frozen-"+sid,arm="FIXTURE")
    assert registry.call("get_source_evidence",{"stable_key":"EVENT:EV-4"})["record"]["stable_key"]=="EVENT:EV-4"
    with pytest.raises(ToolError,match="UNKNOWN_TOOL"):
        registry.call("shell",{"command":"not executed"})
    for mode in ("RULES","FIXTURE"):
        obj,manifest,_=investigate(snapshot,evidence,"frozen-"+sid,mode)
        verdict=verify_candidate(snapshot,evidence,manifest,obj)
        assert obj.action is None and obj.abstain and verdict["action_status"]!="ELIGIBLE"
    assert verify_candidate(snapshot,evidence,delivered(evidence,"RULES"),candidate())["action_status"]!="ELIGIBLE"
    assert operational(scope)==before
    assert rows(scope,m.applied_actions)==rows(scope,m.approval_decisions)==[]
