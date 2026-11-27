"""Expanded source-level checks, not runtime financial outcomes."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation/reference"))
from snapshot_arithmetic import calculate
from source_coverage import inspect

DRAFT = json.loads((ROOT / "datasets/manifests/dev-input-drafts-v1.json").read_text())
STAGED = json.loads((ROOT / "datasets/manifests/dev-staged-v2.json").read_text())
EXPECT = json.loads((ROOT / "datasets/manifests/reference-snapshot-v2.json").read_text())
SOURCE = {row["scenario_id"]: row for row in DRAFT["scenarios"]}
ERRORS = {"ValueError": ValueError, "OverflowError": OverflowError,
          "UnicodeDecodeError": UnicodeDecodeError}


@pytest.mark.parametrize("row", EXPECT["scenarios"], ids=lambda row: row["scenario_id"])
def test_materialized_snapshot(row):
    source = SOURCE[row["scenario_id"]]
    directory = ROOT / "datasets/fixtures/dev-draft-v1" / row["scenario_id"]
    for name, expected in source["fixture_digests"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected
    assert inspect(directory) == row["coverage"]
    expected = row["arithmetic"]
    if "error" in expected:
        with pytest.raises(ERRORS[expected["error"]]):
            calculate(directory, source["as_of"])
    else:
        assert calculate(directory, source["as_of"]) == expected


@pytest.mark.parametrize("row", STAGED["scenarios"], ids=lambda row: row["scenario_id"])
def test_staged_raw_bytes(row):
    for stage in row["stages"]:
        for name, expected in stage["fixture_digests"].items():
            assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected
    # This does not exercise imports, publication, coverage supersession or replay.


def test_materialized_snapshot_inventory():
    assert len(EXPECT["scenarios"]) == 28
    assert {row["scenario_id"] for row in EXPECT["scenarios"]} == {
        row["scenario_id"] for row in DRAFT["scenarios"] if row.get("fixture_digests")
    }
