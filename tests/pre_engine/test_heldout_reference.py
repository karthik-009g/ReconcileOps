import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'evaluation/reference'))
from investigation import reference
from source_coverage import inspect

LABELS=json.loads((ROOT/'datasets/manifests/heldout-reference-v1.json').read_text())['scenarios']

@pytest.mark.parametrize('row',LABELS,ids=lambda row:row['scenario_id'])
def test_reference_outcome(row):
    directory=ROOT/'datasets/fixtures/heldout-v1'/row['scenario_id']
    for path,digest in row['fixture_digests'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
    statuses=inspect(directory)
    expected={'PAYOUTS':'CONSISTENT','EVENTS':'CONSISTENT','BANK':'CONSISTENT','EVIDENCE':'DECLARED_INCOMPLETE' if row['scenario_id']=='HO-11' else 'CONSISTENT'}
    assert statuses==expected
    assert reference(directory,row['as_of'])==row['reference_expectation']


def test_heldout_minima():
    assert len({r['scenario_id'] for r in LABELS})==12
    assert len({r['family_id'] for r in LABELS})==3
    assert sum(r['should_abstain'] for r in LABELS)==6
    assert sum(r['difficult_multisource'] for r in LABELS)>=6
    assert all(r['split']=='HELDOUT' for r in LABELS)
