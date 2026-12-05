"""T33 disposable pagination fixture and independent persisted state checks."""
import csv
import json
import sys
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select

from app.core.config import Settings
from app.db import models as m
from app.db.session import build_engine
from app.domain.parser import parse_csv


def augment(path):
    assert path.resolve() == Path("/tmp/reconcileops-t33-fixture/fixture.json")
    folder = path.parent / "sources"
    payouts = folder / "processor_payouts.csv"
    with payouts.open(newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        rows = list(reader)
    assert len(rows) == 1 and rows[0]["payout_id"] == "PO-1001"
    for i in range(1, 31):
        rows.append(rows[0] | {
            "payout_id": f"PO-T33-{i:03d}",
            "settlement_batch_id": f"BATCH-T33-{i:03d}",
            "declared_amount_minor": "10000",
            "expected_arrival_at": "2026-11-20T12:00:00+05:30",
        })
    with payouts.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    coverage = folder / "coverage.json"
    obj = json.loads(coverage.read_text())
    obj["sources"]["PAYOUTS"]["expected_ids"] = sorted(row["payout_id"] for row in rows)
    obj["sources"]["PAYOUTS"]["payload_sha256"] = parse_csv(payouts.read_bytes(), "PAYOUTS").payload_sha256
    coverage.write_text(json.dumps(obj))
    print("T33 isolated fixture: 31 unique payouts, original typed evidence unchanged.")


def verify(path):
    settings = Settings()
    assert settings.app_env == "test"
    engine = build_engine(settings)
    assert engine.url.database == "reconcileops_test"
    mid = UUID(json.loads(path.read_text())["merchant_id"])
    try:
        with engine.connect() as conn:
            cases = conn.execute(select(m.exception_cases).where(
                m.exception_cases.c.merchant_id == mid,
                m.exception_cases.c.current_visible.is_(True))).mappings().all()
            assert len(cases) == 31
            jobs = conn.execute(select(m.investigations).where(
                m.investigations.c.merchant_id == mid)).mappings().all()
            assert len(jobs) == 1 and jobs[0]["status"] == "COMPLETED" and jobs[0]["mode"] == "FIXTURE"
            proposals = conn.execute(select(m.resolution_proposals).where(
                m.resolution_proposals.c.merchant_id == mid)).mappings().all()
            assert len(proposals) == 1 and proposals[0]["state"] == "PROPOSED"
            for table, count in ((m.event_payout_links, 3), (m.approval_decisions, 0), (m.applied_actions, 0)):
                assert conn.execute(select(func.count()).select_from(table).where(
                    table.c.merchant_id == mid)).scalar_one() == count
        print("T33 independent SQL: 31 visible cases, one real completed FIXTURE job, one proposed correction, three original links, zero approvals/actions PASS")
    finally:
        engine.dispose()


if __name__ == "__main__":
    {"augment": augment, "verify": verify}[sys.argv[1]](Path(sys.argv[2]))
