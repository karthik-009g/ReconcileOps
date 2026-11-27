"""Structural preflight for reviewer-authored oracle, never a semantic verifier.

No engine imports, financial calculations, label generation, freeze or writes.
A successful run proves only that the supplied manifest meets mechanical checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA256 = re.compile(r'^[a-f0-9]{64}$')
DEV_REQUIRED = {f'F{i:02d}' for i in range(1, 32)} | {f'H{i:02d}' for i in range(1, 11)}
FIELDS = {'scenario_id', 'family_id', 'split', 'seed', 'fixture_digests', 'expected_row_counts', 'as_of',
          'manual_calculation_and_source_rationale', 'expected_financial_classification', 'expected_cause_set',
          'expected_required_evidence_keys', 'expected_forbidden_evidence_keys', 'valid_action',
          'should_abstain', 'expected_post_state', 'negative_control', 'operation_recipe_and_invariants'}


def aware(value):
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).utcoffset() is not None
    except ValueError:
        return False


def check(data, root):
    errors = []
    if not isinstance(data, dict):
        return ['manifest must be an object']
    if data.get('schema_version') != 1:
        errors.append('schema_version must be 1')
    if not isinstance(data.get('human_author'), str) or not data['human_author'].strip():
        errors.append('human_author missing (cannot establish independence mechanically)')
    if not aware(data.get('authored_at_utc')):
        errors.append('authored_at_utc must be timezone-aware')
    if 'DRAFT' in str(data.get('status', '')).upper() or 'TEMPLATE' in str(data.get('status', '')).upper():
        errors.append('submission is explicitly a draft/template')
    scenarios = data.get('scenarios')
    if not isinstance(scenarios, list) or not scenarios:
        return errors + ['scenarios missing or empty']
    ids, dev_ids, family_splits, heldout_families = set(), set(), {}, set()
    heldout = difficult = abstain = 0
    for i, row in enumerate(scenarios):
        if not isinstance(row, dict):
            errors.append(f'row {i}: must be object'); continue
        sid, family, split = row.get('scenario_id'), row.get('family_id'), row.get('split')
        label = f'row {i} ({sid})'
        missing = FIELDS - row.keys()
        if missing:
            errors.append(f'{label}: missing fields {sorted(missing)}')
        if not isinstance(sid, str) or not sid.strip():
            errors.append(f'{label}: missing scenario ID')
        elif sid in ids:
            errors.append(f'{label}: duplicate ID')
        else:
            ids.add(sid)
            if split == 'DEV': dev_ids.add(sid)
        if split not in ('DEV', 'PILOT', 'HELDOUT'):
            errors.append(f'{label}: invalid split')
        if not isinstance(family, str) or not family.strip():
            errors.append(f'{label}: missing family ID')
        elif split in ('DEV', 'PILOT', 'HELDOUT'):
            if family in family_splits and family_splits[family] != split:
                errors.append(f'{label}: family crosses splits: {family}')
            family_splits[family] = split
        if split == 'HELDOUT':
            heldout += 1
            if isinstance(family, str) and family.strip(): heldout_families.add(family)
            if row.get('difficult_multisource') is True: difficult += 1
            if row.get('should_abstain') is True: abstain += 1
        if not aware(row.get('as_of')):
            errors.append(f'{label}: invalid as_of')
        if type(row.get('should_abstain')) is not bool:
            errors.append(f'{label}: should_abstain must be explicit boolean')
        if row.get('seed') is None:
            errors.append(f'{label}: seed not supplied')
        if row.get('expected_post_state') is None or row.get('negative_control') is None:
            errors.append(f'{label}: post-state or negative control missing')
        for key in ('manual_calculation_and_source_rationale', 'operation_recipe_and_invariants'):
            if not row.get(key): errors.append(f'{label}: missing {key}')
        for key in ('expected_cause_set', 'expected_required_evidence_keys', 'expected_forbidden_evidence_keys'):
            if not isinstance(row.get(key), list): errors.append(f'{label}: {key} must be list')
        counts = row.get('expected_row_counts')
        if not isinstance(counts, dict) or not counts:
            errors.append(f'{label}: expected row counts missing')
        action = row.get('valid_action')
        if action is not None and (not isinstance(action, dict) or action.get('action_type') != 'LINK_EXISTING_EVENT'):
            errors.append(f'{label}: action must be null or LINK_EXISTING_EVENT (action_type field)')
        digests = row.get('fixture_digests')
        if not isinstance(digests, dict) or not digests:
            errors.append(f'{label}: fixture digests missing'); continue
        for filename, expected in digests.items():
            if not isinstance(filename, str) or not isinstance(expected, str) or not SHA256.fullmatch(expected):
                errors.append(f'{label}: invalid filename/digest'); continue
            path = Path(filename)
            resolved = (root / path).resolve()
            fixture_root = (root / 'datasets/fixtures').resolve()
            if path.is_absolute() or not resolved.is_relative_to(fixture_root) or not resolved.is_file():
                errors.append(f'{label}: missing or unsafe fixture path {filename}'); continue
            if hashlib.sha256(resolved.read_bytes()).hexdigest() != expected:
                errors.append(f'{label}: byte digest mismatch {filename}')
    if missing := DEV_REQUIRED - dev_ids:
        errors.append(f'DEV required IDs missing: {sorted(missing)}')
    if heldout < 12 or len(heldout_families) < 3 or difficult < 6 or abstain < 4:
        errors.append(f'held-out minima unmet: cases={heldout}/12, families={len(heldout_families)}/3, difficult={difficult}/6, abstention={abstain}/4')
    return errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path, help='Reviewer-authored local manifest, not draft labels')
    args = p.parse_args()
    try:
        data = json.loads(args.manifest.read_text(encoding='utf-8'))
        errors = check(data, ROOT)
    except (OSError, ValueError) as exc:
        p.exit(2, f'Cannot read manifest: {exc}\n')
    if errors:
        print('\n'.join(f'FAIL: {e}' for e in errors))
        return 1
    print('STRUCTURAL CHECK ONLY: PASS. Human semantic review, actual independence and freeze still required.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
