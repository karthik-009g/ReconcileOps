"""Evaluator-only single-payout reference; no production imports or writes.

Enumerate every candidate, using exact paise arithmetic and typed authority.
Coverage is checked separately. This intentionally supports the frozen
single-payout investigation snapshots, not runtime import/replay or multi-payout.
"""
from csv import DictReader
from datetime import datetime, timedelta
from pathlib import Path
import json


def rows(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(DictReader(f))


def reference(directory: Path, as_of: str):
    payouts = rows(directory / 'processor_payouts.csv')
    if len(payouts) != 1:
        raise ValueError('reference requires exactly one payout')
    p = payouts[0]
    instant = datetime.fromisoformat(as_of)
    if instant.utcoffset() is None:
        raise ValueError('as_of requires offset')
    cutoff = datetime.fromisoformat(p['cutoff_at'])
    events = [e for e in rows(directory / 'processor_events.csv') if e['merchant_id'] == p['merchant_id'] and datetime.fromisoformat(e['booked_at']) <= instant]
    evidence = [e for e in rows(directory / 'operational_evidence.csv') if e['merchant_id'] == p['merchant_id'] and datetime.fromisoformat(e['observed_at']) <= instant and e['kind'] == 'PROVIDER_MAP']
    if len({e['event_id'] for e in events}) != len(events):
        raise ValueError('duplicate event')
    arrival = datetime.fromisoformat(p['expected_arrival_at']).date()
    bank = [b for b in rows(directory / 'bank_entries.csv') if b['merchant_id'] == p['merchant_id'] and b['currency'] == p['currency'] and b['bank_reference'].strip().casefold() == p['payout_id'].strip().casefold() and arrival - timedelta(days=2) <= datetime.fromisoformat(b['value_date']).date() <= min(arrival + timedelta(days=5), instant.date()) and int(b['signed_amount_minor']) > 0]
    def valid(e):
        a = int(e['signed_amount_minor'])
        sign = ((e['event_type'] == 'PAYMENT' and a > 0) or (e['event_type'] in ('FEE', 'REFUND', 'RESERVE') and a < 0) or (e['event_type'] == 'ADJUSTMENT' and a != 0))
        return (-(2**63) <= a <= 2**63-1 and sign and e['currency'] == p['currency'] == 'INR' and e['status'] == p['status'] == 'FINALIZED' and e['settlement_batch_id'] == p['settlement_batch_id'] and datetime.fromisoformat(e['booked_at']) <= cutoff and bool(e['source_reference']))
    linked = [e for e in events if e['payout_id'] == p['payout_id']]
    if not all(valid(e) for e in linked):
        raise ValueError('invalid source association')
    computed = sum(int(e['signed_amount_minor']) for e in linked)
    declared = int(p['declared_amount_minor'])
    observed = int(bank[0]['signed_amount_minor']) if len(bank) == 1 else None
    for v in (computed, declared, declared-computed, observed, None if observed is None else observed-computed):
        if v is not None and not -(2**63) <= v <= 2**63-1:
            raise OverflowError('int64')
    cov = json.loads((directory / 'coverage.json').read_text())
    # Coverage hash correctness is an external precondition checked by tests.
    complete = all(cov['sources'][t]['complete'] for t in ('PAYOUTS','EVENTS','BANK','EVIDENCE'))
    start = datetime.fromisoformat(cov['scope']['start']).date()
    end = datetime.fromisoformat(cov['scope']['end']).date()
    complete &= start <= arrival-timedelta(days=2) and end >= min(arrival+timedelta(days=5), instant.date())
    candidates = []
    if complete and observed is not None and observed == declared and computed != declared:
        for e in events:
            if e['payout_id'] or not valid(e) or computed + int(e['signed_amount_minor']) != declared:
                continue
            claims = [m for m in evidence if m['event_ref'] == e['event_id'] and m['source_reference']]
            # No NOTE can establish attribution; no conflicting payout mapping.
            if claims and {m['payout_ref'] for m in claims} == {p['payout_id']}:
                candidates.append(e['event_id'])
    return {'computed_minor': computed, 'declared_minor': declared, 'bank_minor': observed,
            'candidate_event_ids': sorted(candidates), 'selected_event_id': candidates[0] if len(candidates)==1 else None,
            'should_abstain': len(candidates)!=1}
