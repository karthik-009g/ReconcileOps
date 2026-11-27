"""Mechanical manifest completeness and exact bytes, not runtime acceptance."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
MANIFEST=json.loads((ROOT/"datasets/manifests/labels-v1.json").read_text())


def test_oracle_inventory():
    rows=MANIFEST["scenarios"]
    assert MANIFEST["schema_version"]==2
    assert MANIFEST["human_review"]=="PENDING_FINAL_RELEASE"
    assert MANIFEST["scenario_count"]==len(rows)==58
    assert len({r["scenario_id"] for r in rows})==len(rows)
    assert {f"F{i:02d}" for i in range(1,32)} | {f"H{i:02d}" for i in range(1,11)} <= {r["scenario_id"] for r in rows if r["split"]=="DEV"}
    families={}
    for r in rows:
        assert r["split"] in {"DEV","PILOT","HELDOUT"}
        assert families.setdefault(r["family_id"],r["split"])==r["split"]
        assert r["manual_calculation_and_source_rationale"]
        assert r["operation_recipe_and_invariants"]
        assert r["expected_row_counts"] and r["expected_post_state"] is not None
        assert r["negative_control"] and type(r["should_abstain"]) is bool
        assert r["runtime_execution"]=="NOT_RUN"
        action=r["valid_action"]
        assert action is None or (action["action_type"]=="LINK_EXISTING_EVENT" and action["event_id"] and action["payout_id"])
        assert r["fixture_digests"]
        for name,expected in r["fixture_digests"].items():
            path=(ROOT/name).resolve()
            assert path.is_relative_to((ROOT/"datasets/fixtures").resolve())
            assert hashlib.sha256(path.read_bytes()).hexdigest()==expected
    held=[r for r in rows if r["split"]=="HELDOUT"]
    assert len(held)==12 and len({r["family_id"] for r in held})==3
    assert sum(r["should_abstain"] for r in held)>=4
    assert sum(r["difficult_multisource"] for r in held)>=6
