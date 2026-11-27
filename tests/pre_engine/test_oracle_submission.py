"""Tests for the structural reviewer handoff tool, not application or financial tests."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('checker', ROOT / 'scripts/check_oracle_submission.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


def mock_complete(tmp_path):
    path = tmp_path / 'datasets/fixtures/mock.txt'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'not financial data')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    records = []
    for i, sid in enumerate(sorted(checker.DEV_REQUIRED) + [f'TEST-MOCK-{i}' for i in range(12)]):
        held = sid.startswith('TEST-MOCK-')
        records.append(dict(scenario_id=sid, family_id=f'mock-{i % 3}' if held else 'mock-dev',
            split='HELDOUT' if held else 'DEV', seed=i,
            fixture_digests={'datasets/fixtures/mock.txt': digest}, expected_row_counts={'fake': 1},
            as_of='2026-01-01T00:00:00Z', manual_calculation_and_source_rationale='synthetic test sentinel only',
            expected_financial_classification=None, expected_cause_set=[], expected_required_evidence_keys=[],
            expected_forbidden_evidence_keys=[], valid_action=None, should_abstain=held,
            expected_post_state={'mock': True}, negative_control='test sentinel',
            operation_recipe_and_invariants='test sentinel', difficult_multisource=held))
    return {'schema_version': 1, 'human_author': 'MOCK TEST ONLY', 'authored_at_utc': '2026-01-01T00:00:00Z', 'scenarios': records}


def test_structural_shape_not_semantics(tmp_path):
    assert checker.check(mock_complete(tmp_path), tmp_path) == []


def test_draft_rejected():
    data = json.loads((ROOT / 'datasets/manifests/human-label-template.json').read_text())
    assert checker.check(data, ROOT)


def test_detects_duplicate_missing_family_leak(tmp_path):
    data = mock_complete(tmp_path)
    data['scenarios'][-1]['scenario_id'] = data['scenarios'][0]['scenario_id']
    data['scenarios'][-1]['family_id'] = 'mock-dev'
    errors = checker.check(data, tmp_path)
    assert any('duplicate ID' in e for e in errors)
    assert any('crosses splits' in e for e in errors)


def test_detects_tampered_fixture_and_path_escape(tmp_path):
    data = mock_complete(tmp_path)
    (tmp_path / 'datasets/fixtures/mock.txt').write_bytes(b'tampered')
    data['scenarios'][0]['fixture_digests']['../../outside.txt'] = '0' * 64
    errors = checker.check(data, tmp_path)
    assert any('digest mismatch' in e for e in errors)
    assert any('unsafe fixture path' in e for e in errors)


def test_detects_bad_time_action_and_minimum(tmp_path):
    data = mock_complete(tmp_path)
    data['scenarios'][0]['as_of'] = '2026-01-01T00:00:00'
    data['scenarios'][0]['valid_action'] = {'action_type': 'REFUND'}
    data['scenarios'].pop()
    errors = checker.check(data, tmp_path)
    assert any('invalid as_of' in e for e in errors)
    assert any('LINK_EXISTING_EVENT' in e for e in errors)
    assert any('minima unmet' in e for e in errors)
