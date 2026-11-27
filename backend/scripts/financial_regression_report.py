"""Materialize observed financial DEV rows and independent SQL checks.
No HELDOUT evaluation; no fixture modification. Disposable test database only.
"""
import argparse
import hashlib
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.domain.reconciler import classify

# Reuse test setup, but compare and persist actual observed rows independently.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
reference=importlib.import_module('test_reconciler')
ARITH,CASES,ISOLATED,ROOT,load=(reference.ARITH,reference.CASES,reference.ISOLATED,reference.ROOT,reference.load)


def report(out):
    settings=Settings()
    if settings.app_env!="test":
        raise RuntimeError("disposable database required")
    engine=build_engine(settings)
    rows=[]
    try:
        for case in CASES:
            sid=case["scenario_id"]
            expected=case["expected_initial_financial_classification"]
            if expected is None:
                rows.append({"scenario_id":sid,"executed":False,"reason":"import-only scenario; see parser/import test evidence"})
                continue
            folder=ROOT/"datasets/fixtures/dev-draft-v1"/sid
            mid,snapshot=load(engine,folder,("EVENTS","BANK","EVIDENCE") if sid=="F09" else ())
            observations=classify(snapshot,datetime.fromisoformat(case["as_of"]))
            payout=next(o for o in observations if o.entity_type=="PAYOUT")
            assert payout.financial_classification==expected
            with engine.connect() as conn:
                total=conn.execute(select(func.coalesce(func.sum(m.processor_events.c.signed_amount_minor),0))
                    .join(m.event_payout_links,m.processor_events.c.id==m.event_payout_links.c.event_id)
                    .where(m.processor_events.c.merchant_id==mid,m.event_payout_links.c.merchant_id==mid,
                           m.processor_events.c.provider_event_id.in_(payout.linked_event_keys))).scalar_one()
            if payout.computed_minor is not None:
                assert total==payout.computed_minor
            arithmetic=ARITH[sid]
            if sid!="F09" and "error" not in arithmetic:
                assert payout.computed_minor==arithmetic["computed_minor"]
                assert payout.difference_minor==arithmetic["difference_minor"]
            rows.append({"scenario_id":sid,"executed":True,"expected_classification":expected,
                "expected_arithmetic":arithmetic,"observed":payout.payload(),
                "all_observations":[o.payload() for o in observations],"sql_sum_minor":str(total),
                "revision_digest":snapshot.revision_digest,"fixture_sha256":{
                    p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file()}})
        for case in ISOLATED:
            sid=case["scenario_id"]
            folder=ROOT/"datasets/fixtures/dev-reference-isolated-v1"/sid
            _,snapshot=load(engine,folder)
            observations=classify(snapshot,datetime.fromisoformat(case["as_of"]))
            assert {o.entity_key:o.financial_classification for o in observations if o.entity_type=="PAYOUT"}==case["expected"]["payouts"]
            rows.append({"scenario_id":sid,"executed":True,"expected":case["expected"],
                "all_observations":[o.payload() for o in observations],"revision_digest":snapshot.revision_digest,
                "fixture_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir()) if p.is_file()}})
    finally:
        engine.dispose()
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({"mode":"AI_ASSISTED_DEV_ONLY","rows":rows},sort_keys=True,indent=2)+"\n")
    print("DEV financial report:",sum(r["executed"] for r in rows),"executed,",sum(not r["executed"] for r in rows),"import-only not counted")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    report(args.out)
