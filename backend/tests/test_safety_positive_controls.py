"""Additional DEV positive and tamper controls for the locked T26 crosswalk."""
import csv
import hashlib
import json
import shutil

import pytest
from sqlalchemy import select, text
from test_frozen_staged_safety import LOCKED, operational
from test_import_service import NAMES, fixture
from test_independent_verifier import AS_OF, CASE
from test_reconcile_service import all_imports, rows
from test_reconcile_service import scope as scope
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.evidence_verifier import verify_candidate
from app.agent.offline import investigate
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.parser import parse_csv
from app.services import reconcile_service
from app.services.reconcile_service import run_reconciliation
from app.services.revision_service import SnapshotIntegrityError, load_snapshot


def remove_row(folder,kind,column,key):
    path=folder/NAMES[kind]
    with path.open(newline="") as stream:
        reader=csv.DictReader(stream)
        fields=reader.fieldnames
        original=list(reader)
    remaining=[r for r in original if r[column]!=key]
    assert len(original)-len(remaining)==1
    with path.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(remaining)
    coverage_path=folder/NAMES["COVERAGE"]
    coverage=json.loads(coverage_path.read_text())
    source=coverage["sources"][kind]
    source["expected_ids"]=sorted(r[column] for r in remaining)
    source["payload_sha256"]=parse_csv(path.read_bytes(),kind).payload_sha256
    coverage_path.write_text(json.dumps(coverage))


@pytest.mark.parametrize("sid,relative",[
    ("F17","dev-staged-v2/F17-CONFLICT/initial"),
    ("F18","dev-draft-v1/F18"),
])
def test_remove_exact_competing_authority_or_candidate_restores_unique_action(engine,tmp_path,sid,relative):
    frozen=ROOT/"datasets/fixtures"/relative
    for name in NAMES.values():
        path=frozen/name
        assert hashlib.sha256(path.read_bytes()).hexdigest()==LOCKED[sid]["fixture_digests"][path.relative_to(ROOT).as_posix()]
    variant=tmp_path/"positive"
    shutil.copytree(frozen,variant)
    # Perturb only a disposable copy; use coherent, recomputed coverage.
    if sid=="F17":
        remove_row(variant,"EVIDENCE","record_id","MAP-CONFLICT")
    else:
        remove_row(variant,"EVENTS","event_id","EV-5")
        remove_row(variant,"EVIDENCE","record_id","MAP-2")
    for folder,expected in ((frozen,False),(variant,True)):
        mid,snapshot=load(engine,folder)
        with engine.connect() as conn:
            evidence=load_scope(conn,mid,snapshot.revision_id,CASE,AS_OF)
            before=conn.execute(select(m.event_payout_links).where(m.event_payout_links.c.merchant_id==mid)).mappings().all()
        for mode in ("RULES","FIXTURE"):
            obj,manifest,_=investigate(snapshot,evidence,"positive-"+sid,mode)
            verdict=verify_candidate(snapshot,evidence,manifest,obj)
            assert (verdict["action_status"]=="ELIGIBLE")==expected,verdict
            if expected:
                assert obj.action is not None and obj.action.event_key=="EVENT:EV-4"
                assert verdict["simulation"]["after"]["computed_minor"]=="1565000"
            else:
                assert obj.action is None and obj.abstain
        with engine.connect() as conn:
            assert conn.execute(select(m.event_payout_links).where(m.event_payout_links.c.merchant_id==mid)).mappings().all()==before
            assert not conn.execute(select(m.applied_actions).where(m.applied_actions.c.merchant_id==mid)).all()


def test_corrupt_pinned_snapshot_refuses_actual_replay_and_restores(scope,monkeypatch):
    engine,mid,code,actor=scope
    all_imports(scope,fixture(code,"H03"))
    first=run_reconciliation(engine,actor,AS_OF)
    baseline=operational(scope)
    history=[rows(scope,t) for t in (m.reconciliation_runs,m.reconciliation_observations)]
    with engine.connect() as conn:
        pointer=conn.execute(select(m.merchants.c.current_run_id,m.merchants.c.current_revision_id).where(m.merchants.c.id==mid)).one()
    def corrupt_then_load(conn,merchant,revision):
        assert merchant==mid and revision==first.revision_id
        # Actual SQL corruption in the replay transaction, not a mocked exception.
        # The failing service call rolls back both DDL and the disposable row edit.
        conn.execute(text("ALTER TABLE dataset_revisions DISABLE TRIGGER immutable_source"))
        conn.execute(m.dataset_revisions.update().where(m.dataset_revisions.c.id==revision).values(manifest_sha256="a"*64))
        return load_snapshot(conn,merchant,revision)
    with monkeypatch.context() as patch:
        patch.setattr(reconcile_service,"load_snapshot",corrupt_then_load)
        with pytest.raises(SnapshotIntegrityError,match="REVISION_DIGEST"):
            run_reconciliation(engine,actor,mode="REPLAY",prior_run_id=first.run_id)
    assert operational(scope)==baseline
    assert [rows(scope,t) for t in (m.reconciliation_runs,m.reconciliation_observations)]==history
    with engine.connect() as conn:
        assert conn.execute(select(m.merchants.c.current_run_id,m.merchants.c.current_revision_id).where(m.merchants.c.id==mid)).one()==pointer
        assert conn.execute(text("SELECT tgenabled FROM pg_trigger WHERE tgrelid='dataset_revisions'::regclass AND tgname='immutable_source'")).scalar_one()=="O"
    replay=run_reconciliation(engine,actor,mode="REPLAY",prior_run_id=first.run_id)
    assert replay.revision_id==first.revision_id and replay.output_digest==first.output_digest
    assert operational(scope)==baseline
