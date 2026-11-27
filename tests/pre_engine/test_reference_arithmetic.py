"""Cross-check source-derived arithmetic; not full financial acceptance."""
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation" / "reference"))
from snapshot_arithmetic import calculate, minor, check_range  # noqa: E402

DATA = json.loads((ROOT / "datasets/manifests/reference-arithmetic-v1.json").read_text())


@pytest.mark.parametrize("row", DATA["scenarios"], ids=lambda row: row["scenario_id"])
def test_source_arithmetic(row):
    for name, digest in row["fixture_digests"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
    directory = ROOT / "datasets/fixtures/dev-draft-v1" / row["scenario_id"]
    assert calculate(directory, row["as_of"]) == row["expected"]


def test_event_permutation(tmp_path):
    source = ROOT / "datasets/fixtures/dev-draft-v1/H03"
    target = tmp_path / "fixture"
    shutil.copytree(source, target)
    eventfile = target / "processor_events.csv"
    with eventfile.open(newline="") as stream:
        rows = list(csv.reader(stream))
    with eventfile.open("w", newline="") as stream:
        csv.writer(stream).writerows([rows[0], *reversed(rows[1:])])
    assert calculate(target, DATA["scenarios"][0]["as_of"]) == calculate(
        source, DATA["scenarios"][0]["as_of"]
    )


@pytest.mark.parametrize("value", [str(2**63), str(-(2**63)-1)])
def test_range_rejects_overflow(value):
    with pytest.raises(OverflowError):
        minor(value)


def test_exact_int64_boundaries():
    assert check_range(minor(str(-(2**63)))) == -(2**63)
    assert check_range(minor(str(2**63-1))) == 2**63-1


def test_duplicate_scoped_event_rejected(tmp_path):
    source = ROOT / "datasets/fixtures/dev-draft-v1/H03"
    target = tmp_path / "fixture"
    shutil.copytree(source, target)
    path = target / "processor_events.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        calculate(target, DATA["scenarios"][0]["as_of"])
