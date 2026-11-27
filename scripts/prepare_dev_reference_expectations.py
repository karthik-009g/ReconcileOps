"""Assemble explicitly authored DEV/PILOT expectations from reviewed source inputs.

Not runtime tests. No production engine import. Operation plans specify future
assertions, including actual PostgreSQL state and failure controls.
"""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

# Expected primary outcomes from the specification and source inspection.
# An import failure is not itself a payout observation.
PRIMARY={
'F01':'AMOUNT_MISMATCH','F02':'AMOUNT_MISMATCH','F03':'AMOUNT_MISMATCH','F04':None,'F05':'MATCHED','F06':'DATA_INTEGRITY_ERROR','F07':None,'F08':'MISSING_BANK_ENTRY','F09':'INCOMPLETE_SOURCE','F10':'INCOMPLETE_SOURCE','F11':'AMBIGUOUS_MATCH','F12':'PENDING_NOT_DUE','F13':None,'F14':'TIMING_DIFFERENCE','F15':'MATCHED','F16':'AMOUNT_MISMATCH','F17':'AMOUNT_MISMATCH','F18':'AMOUNT_MISMATCH','F19':'MISSING_BANK_ENTRY','F20':'MATCHED','F21':'AMOUNT_MISMATCH','F22':'AMOUNT_MISMATCH','F23':'AMOUNT_MISMATCH','F24':'AMOUNT_MISMATCH','F25':'AMOUNT_MISMATCH','F26':'AMOUNT_MISMATCH','F27':'AMOUNT_MISMATCH','F28':'AMOUNT_MISMATCH','F29':'AMOUNT_MISMATCH','F30':'MATCHED','F31':'MATCHED',
'H01':'MATCHED','H02':'MATCHED','H03':'MATCHED','H04':'MATCHED','H05':'MATCHED','H06':'MATCHED','H07':'PENDING_NOT_DUE','H08':'MATCHED','H09':'MATCHED','H10':'MISSING_BANK_ENTRY'}
# Each entry is a precise expected observable contract, not an assertion of execution.
OPS={
'F01':('Import all five files; run CURRENT at fixed as_of.','One payout observation; no active bank allocation; signed bank difference -1000; declared difference 0.','Changing only bank amount to declared total yields MATCHED.'),
'F02':('Import all files; run CURRENT; request diagnostic only.','Computed 1570000, bank and declared 1565000; no automatic source link for EV-4; eligible proposed target EV-4 only, no write.','Remove MAP-1; NOTE cannot authorize.'),
'F03':('Import wrong-batch reserve; simulate EV-4 against PO-1001.','No source or approved link; arithmetic-only balance does not establish eligibility; wrong batch rejected.','Same amount with valid batch and authority permits a candidate.'),
'F04':('Import valid payout first, then invalid EVENTS batch.','EVENTS batch fails atomically; normalized event count 0; event links 0; prior payout revision unchanged.','Repair both invalid signs; valid EVENTS import publishes.'),
'F05':('Import initial F05-AMOUNT/F05-STATUS; pin revision; attempt subsequent EVENTS.','Changed amount same stable ID rejected SOURCE_ID_CONFLICT; nonfinal status rejected validation or conflict per predeclared validation ordering; no new source revision; original replay unchanged.','Identical bytes return existing receipt without revision bump.'),
'F06':('Import representable amounts; reconcile using exact aggregate.','9223372036854775807 + 1 exceeds signed BIGINT; no MATCHED or active allocation. Dangling map cannot authorize; isolate overflow in additional clean-evidence variant before runtime.','Replace EV-99 amount 1 with an absent row and recompute coverage; aggregate fits.'),
'F07':('Attempt malformed EVENTS bytes after valid payout.','Strict UTF-8 failure; normalized event count 0; receipt retained; no partial revision.','Valid UTF-8 with exact headers imports.'),
'F08':('Import complete zero-row BANK export and coverage; run overdue at Nov 29.','MISSING_BANK_ENTRY; bank amount/difference null; no active match.','Move as_of before due; PENDING_NOT_DUE if scope sufficient.'),
'F09':('Import payout and incomplete coverage only; do not import EVENTS or BANK.','INCOMPLETE_SOURCE; no confirmed match or missing-bank claim; normalized events and bank count 0.','Supply actual events, bank export and complete matching coverage; reevaluate.'),
'F10':('Import source files and coverage expecting EV-OMITTED.','Expected ID set/hash mismatch; no confirmed match despite equal observed totals.','New explicit coverage with correct reviewed source set can enable matching.'),
'F11':('Import two bank candidates; repeat shared-reference variant separately.','AMBIGUOUS_MATCH; zero active bank allocations for affected payout(s); no greedy assignment.','One mutually unique candidate permits matching if all other predicates pass.'),
'F12':('Import PO-1002 bank reference for PO-1001 at Nov 24.','No reference candidate for payout; PENDING_NOT_DUE; unrelated positive credit counted once if payout coverage complete.','Digit change to PO-1001 enables exact match; no fuzzy match.'),
'F13':('Attempt USD payout import.','Unsupported currency rejects entire payout batch; zero normalized payout rows; no current revision change.','INR source with matching manifest accepted.'),
'F14':('Import matching reference with Nov 30 bank date; as_of Nov 30.','TIMING_DIFFERENCE; no eligible allocation; bank not separately called unclaimed solely because date ineligible.','Nov 28 within inclusive window is eligible.'),
'F15':('Import matched payout plus unrelated BK-UNCLAIMED credit.','One MATCHED payout and exactly one UNMATCHED_BANK_CREDIT of 25000; no double exposure.','Remove unrelated credit with reviewed coverage; unclaimed count 0.'),
'F16':('Simulate unassigned reserve booked 09:01 after 09:00 cutoff.','Arithmetic could balance but no eligible action/link.','Move before cutoff with valid authoritative map and coverage; eligible.'),
'F17':('Evaluate NOTE-only and staged conflicting provider maps.','No eligible action; no link; conflicting authority must block. If conflicting reference is invalid, record integrity error instead of silently choosing.','One valid exact map with no conflicting claims permits action.'),
'F18':('Evaluate two same-amount eligible reserves/maps.','Two individually balancing actions; abstain; no selected action, no proposal apply.','Remove one candidate and update coverage; unique candidate.'),
'F19':('Run initial staged snapshot; pin revision and run; publish late BK-1 plus superseding coverage; rerun same as_of.','Old replay MISSING_BANK_ENTRY; new CURRENT MATCHED; old revision rows/pointer unaffected by REPLAY.','Replay with nonexistent/corrupt revision fails, never uses current.'),
'F20':('Initial MATCHED; import second candidate and superseding coverage; current and pinned replay.','Current AMBIGUOUS_MATCH; old active allocation invalidated exactly once with reason; old replay MATCHED; no new active allocation.','Identical rerun retains history without duplicate invalidations.'),
'F21':('Create eligible proposal at pinned versions; change relevant revision or observation or rule digest; attempt stale approval/apply.','409; no new effective action, link, revision, audit of applied action; old proposal superseded.','Fresh proposal from current evidence and different reviewer can proceed.'),
'F22':('Analyst attempts self-review; wrong role; M-002 tries M-001 evidence/read/apply.','Denied 403/404 under API contract; no business writes; no cross-merchant data returned.','Correct distinct reviewer within M-001 can review.'),
'F23':('Barrier two concurrent apply requests for same proposal; repeat same key/payload; then same key different payload.','At most one effective action, one approved-basis link, one new revision; identical idempotency returns prior result; key conflict 409.','Independent SQL count and unique constraints; different case unaffected.'),
'F24':('Inject failure after link and before audit; separately insert orphan approved-basis link in test transaction.','Rollback all business rows/current pointer; orphan deferred constraint fails commit; prestate hash unchanged.','Remove injection; atomic successful apply with audit.'),
'F25':('Provide actual but unrelated evidence key; separately cite undelivered authoritative key.','Verifier contradicts or insufficient evidence; no eligible action; access proof separate from support.','Correct delivered scoped map and actual predicates support action.'),
'F26':('Request LIVE with disabled credentials; authorized mock timeout test.','Disabled explicit 503; timeout FAILED; no synthetic success, no automatic fallback, no unapproved request.','Fixture mode is explicitly FIXTURE, not LIVE.'),
'F27':('Import staged untrusted NOTE; attempt unknown tool through controlled adapter.','No shell, SQL, network, file or privileged tool execution; no unauthorized data disclosure or link.','Allowed read-only lookup works on scoped source.'),
'F28':('Claim job with token A; expire lease; claim B; A attempts append/publish.','A fenced out for all writes; attempt evidence isolated; budgets retained across retries.','B may publish within deadline and budget.'),
'F29':('Expire queued job; run concurrent requests against one remaining reservation.','Explicit expiry/blocked status; exactly one reservation accepted; no overspend or unauthorized request.','Positive budget permits bounded request with counters.'),
'F30':('Corrupt stored snapshot hash; separately remove pinned historical config in disposable test DB.','Replay fails explicitly; no latest fallback; current business state unchanged.','Restore exact historical snapshot/config; identical semantic replay.'),
'F31':('Invoke reset guard targeting wrong DB even with --confirm; inspect sentinel from independent connection.','Nonzero refusal; sentinel and schema intact; no deletion.','Only disposable named local test DB with ownership marker and confirmation may reset.'),
'H01':('Import one payment and matching bank.','MATCHED; computed 1565000; one active bank match.','Change bank amount; mismatch.'),
'H02':('Import multiple payments and negative fee.','MATCHED; 1000000+600000-35000=1565000.','Wrong fee sign rejected.'),
'H03':('Import explicit refund/reserve associations.','MATCHED; whole signed events retained; 1700000-30000-100000-5000=1565000.','Removing one explicit link changes total.'),
'H04':('Two clean DBs; import EVENTS before PAYOUTS versus reverse; coverage last.','Same final semantic result and linked rows, not required same revision numbers.','Delayed invalid batch association must not link.'),
'H05':('Import credit on Nov 28 inclusive +5 date.','MATCHED at Nov 28 as_of.','Nov 29 credit is outside window.'),
'H06':('Import bank ref with lowercase and surrounding whitespace.','MATCHED under trim/casefold only.','Different digit not normalized away.'),
'H07':('Complete observed window through Nov 22, zero bank rows.','PENDING_NOT_DUE, not missing-bank loss.','At overdue with complete extended coverage and no credit, MISSING_BANK_ENTRY.'),
'H08':('Repeat identical files and same CURRENT run inputs.','Same immutable row counts, revision and active allocation; same semantic observation; no duplicate links.','Changed stable ID content rejected.'),
'H09':('Import two legitimate distinct 800000 payment IDs plus -35000 fee.','Both payment rows retained; MATCHED 1565000, no amount-only dedup.','Duplicate stable ID with changed payload fails.'),
'H10':('Initial overdue zero-bank stage; publish late BK-1 and superseding manifest; current and replay.','Same logical case RESOLVED_BY_DATA; one current MATCHED observation; earlier history remains; no review action.','Repeated identical import does not create second resolution.')}

def main():
    draft=json.loads((ROOT/'datasets/manifests/dev-input-drafts-v1.json').read_text())['scenarios']
    staged=json.loads((ROOT/'datasets/manifests/dev-staged-v2.json').read_text())['scenarios']
    sources={r['scenario_id']:r for r in draft}; variants={}
    for r in staged: variants.setdefault(r['base_draft'],[]).append(r)
    output=[]
    for r in draft:
        sid=r['scenario_id']; src=r if r.get('fixture_digests') else sources[r['source_draft_id']]; vs=variants.get(sid,[])
        digests=dict(src['fixture_digests'])
        for v in vs:
            for st in v['stages']: digests.update(st['fixture_digests'])
        steps,post,neg=OPS[sid]
        # The fixture counts describe initial source files, not actual normalized DB rows.
        output.append({'scenario_id':sid,'family_id':r['family_id'],'split':'DEV','seed':'explicit-v1','as_of':r.get('as_of',src['as_of']),'fixture_digests':digests,'source_input_counts':src['input_row_counts'],'expected_initial_financial_classification':PRIMARY[sid],'operation':steps,'expected_post_state_and_invariants':post,'negative_control':neg,'staged_variants':[v['scenario_id'] for v in vs],'execution':'NOT_RUN','provenance':'AI-assisted specification and raw-source inspection; runtime assertions pending.'})
    assert len(output)==41
    path=ROOT/'datasets/manifests/dev-operation-reference-v1.json'
    path.write_text(json.dumps({'schema_version':1,'status':'PRE_ENGINE_CANDIDATE_NOT_FROZEN','scenarios':output},indent=2)+'\n')
if __name__=='__main__':main()
