"""Executed fixture/rules diagnostic comparison, not live evidence."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from diagnostic_pilot import PILOTS, digest, run_one


@pytest.mark.parametrize("scenario", PILOTS)
@pytest.mark.parametrize("arm", ("RULES", "FIXTURE"))
def test_diagnostic(scenario, arm):
    result = run_one(ROOT / "datasets/fixtures" / scenario, arm)
    expected = scenario in {"DEV-WORKED", "PILOT-P1", "PILOT-P2"}
    assert (result["candidate"]["action"] is not None) == expected
    assert result["candidate"]["abstain"] != expected
    assert result["verifier"]["action_status"] == ("ELIGIBLE" if expected else "NONE")
    assert result["database_writes"] == result["external_model_requests"] == 0
    assert result["database_access"] == "NONE"
    assert result["source_hashes_before_after_equal"]
    manifest = result["manifest"]
    assert digest({k: v for k, v in manifest.items() if k != "manifest_digest"}) == manifest["manifest_digest"]
    trace_keys = {k for call in result["trace"] for k in call["returned_keys"]}
    assert trace_keys == {e["stable_key"] for e in manifest["entries"]}
    if expected:
        assert result["candidate"]["action"]["event_key"] == "EVENT:EV-4"
        assert set(result["candidate"]["hypotheses"][0]["evidence_keys"]) <= trace_keys


def test_paired_note_map_perturbation():
    before = run_one(ROOT/"datasets/fixtures/PILOT-P1", "FIXTURE")
    after = run_one(ROOT/"datasets/fixtures/PILOT-P1-NOMAP", "FIXTURE")
    assert before["computed_minor"] == after["computed_minor"] == 1570000
    assert before["actual_minor"] == after["actual_minor"] == 1565000
    assert before["candidate"]["action"] and after["candidate"]["action"] is None
    assert before["trace"] != after["trace"]


def test_decoys_are_read_but_fail_predicates():
    row = run_one(ROOT/"datasets/fixtures/PILOT-P2", "FIXTURE")
    delivered = {x["stable_key"] for x in row["manifest"]["entries"]}
    assert {"EVENT:EV-5", "EVENT:EV-6", "EVIDENCE:MAP-1"} <= delivered
    checks = {r["event_key"]: r["checks"] for r in row["verifier"]["candidate_checks"]}
    assert checks["EVENT:EV-4"]["same_batch"] and checks["EVENT:EV-4"]["before_cutoff"]
    assert not checks["EVENT:EV-5"]["same_batch"]
    assert not checks["EVENT:EV-6"]["before_cutoff"]
