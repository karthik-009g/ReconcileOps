import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
DATA=json.loads((ROOT/'datasets/manifests/dev-operation-reference-v1.json').read_text())


def test_operation_inventory_and_hashes():
    rows=DATA['scenarios']
    assert len(rows)==41
    assert {r['scenario_id'] for r in rows}=={f'F{i:02d}' for i in range(1,32)} | {f'H{i:02d}' for i in range(1,11)}
    for row in rows:
        assert row['execution']=='NOT_RUN'
        assert all(row[k] for k in ('operation','expected_post_state_and_invariants','negative_control','fixture_digests'))
        for path,expected in row['fixture_digests'].items():
            assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected
