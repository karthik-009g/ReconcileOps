import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'evaluation/reference'))
from classification import classify
from source_coverage import inspect

DATA=json.loads((ROOT/'datasets/manifests/isolated-reference-v1.json').read_text())['scenarios']

@pytest.mark.parametrize('row',DATA,ids=lambda row:row['scenario_id'])
def test_isolated_fault(row):
    for name,digest in row['fixture_digests'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
    directory=ROOT/'datasets/fixtures/dev-reference-isolated-v1'/row['scenario_id']
    assert set(inspect(directory).values())=={'CONSISTENT'}
    assert classify(directory,row['as_of'])==row['expected']
