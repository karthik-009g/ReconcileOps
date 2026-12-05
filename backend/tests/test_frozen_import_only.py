"""Exact frozen import-only controls excluded from financial detection metrics."""
import pytest
from test_import_service import NAMES, ROOT, count, fixture, revision, rewrite, send
from test_import_service import world as world

from app.db import models as m


@pytest.mark.parametrize("sid,kind", [("F04", "EVENTS"), ("F07", "EVENTS"), ("F13", "PAYOUTS")])
def test_frozen_import_only_rejects_atomically_then_valid_control(world, sid, kind):
    raw = (ROOT / "dev-draft-v1" / sid / NAMES[kind]).read_bytes()
    good = fixture(world[2], "H03")
    if kind == "EVENTS":
        assert send(world, "PAYOUTS", good["PAYOUTS"]).status == "SUCCEEDED"
    before = revision(world)
    # Only rewrite merchant identity for parseable inputs; preserve malformed bytes.
    if sid != "F07":
        raw = rewrite(raw, world[2])
    rejected = send(world, kind, raw)
    assert rejected.status == "FAILED" and rejected.error_code == "INVALID_SOURCE"
    assert count(world, m.processor_events) == 0
    assert count(world, m.event_payout_links) == 0
    assert count(world, m.processor_payouts) == (1 if kind == "EVENTS" else 0)
    assert revision(world) == before
    assert send(world, kind, raw).reused
    assert send(world, kind, good[kind]).status == "SUCCEEDED"
    assert revision(world) is not None
    assert count(world, m.processor_events if kind == "EVENTS" else m.processor_payouts) == (4 if kind == "EVENTS" else 1)
