"""Prepare AI-assisted source INPUT drafts only. Never author or freeze oracle labels."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
import csv, hashlib, json, unicodedata
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'datasets/fixtures/DEV-WORKED'
OUT=ROOT/'datasets/fixtures/dev-draft-v1'
SPECS={'PAYOUTS':('processor_payouts.csv','payout_id'),'EVENTS':('processor_events.csv','event_id'),'BANK':('bank_entries.csv','bank_entry_id'),'EVIDENCE':('operational_evidence.csv','record_id')}
headers={}; base={}
for typ,(name,key) in SPECS.items():
 with (BASE/name).open(newline='',encoding='utf-8') as f:
  r=csv.DictReader(f);headers[typ]=r.fieldnames;base[typ]=list(r)

def compact(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def canonical(row):
 d={k:unicodedata.normalize('NFC',v) for k,v in row.items()}
 for k,v in d.items():
  if k.endswith('_at') and v:d[k]=datetime.fromisoformat(v).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
  if k in ('payout_id','event_ref','payout_ref') and v=='':d[k]=None
 return d

def source_hash(typ,rows):
 key=SPECS[typ][1]
 items=[{'key':[r['merchant_id'],typ,r[key]],'payload_sha256':sha(compact(canonical(r)))} for r in rows]
 return sha(compact(sorted(items,key=lambda x:x['key'])))
# Verify the draft representation matches the initial worked example before reusing it.
ref=json.loads((BASE/'coverage.json').read_text())
for typ in SPECS:assert source_hash(typ,base[typ])==ref['sources'][typ]['payload_sha256'],typ

def healthy():
 d=deepcopy(base);d['EVENTS'][3]['payout_id']='PO-1001';return d

def write_set(path,d,case_id,coverage_rows=None,incomplete=(),malformed=None,scope_end=None):
 path.mkdir(parents=True,exist_ok=False)
 for typ,(name,key) in SPECS.items():
  with (path/name).open('w',newline='',encoding='utf-8') as f:
   w=csv.DictWriter(f,fieldnames=headers[typ],lineterminator='\n');w.writeheader();w.writerows(d[typ])
 if malformed: (path/SPECS[malformed][0]).write_bytes(b'\xff\xfeinvalid UTF8\n')
 expected=d if coverage_rows is None else coverage_rows
 cov={'schema_version':1,'merchant_id':'M-001','coverage_id':f'COV-{case_id}','supersedes_id':None,'scope':deepcopy(ref['scope']),'sources':{typ:{'complete':typ not in incomplete,'expected_ids':sorted(r[key] for r in expected[typ]),'payload_sha256':source_hash(typ,expected[typ])} for typ,(_,key) in SPECS.items()}}
 if scope_end: cov['scope']['end']=scope_end
 (path/'coverage.json').write_text(json.dumps(cov,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 return {str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in sorted(path.iterdir())}

records=[]
def add(cid,d,condition,*,coverage_rows=None,incomplete=(),malformed=None,as_of='2026-11-24T12:00:00+05:30',operations=None,scope_end=None):
 hashes=write_set(OUT/cid,d,cid,coverage_rows,incomplete,malformed,scope_end)
 records.append({'scenario_id':cid,'split':'DEV','family_id':'development-financial-contract','condition_from_manual':condition,'as_of':as_of,'fixture_digests':hashes,'input_row_counts':{t:len(d[t]) if t!=malformed else None for t in SPECS},'operation_recipe':operations or ['Import source exports and coverage according to manual; observe current state.'],'status':'AI_ASSISTED_SOURCE_DRAFT_ONLY'})

# F01–F18: deliberately different source shapes, no engine or oracle output.
d=healthy();d['BANK'][0]['signed_amount_minor']='1564000';add('F01',d,'Bank amount differs; complete source.')
add('F02',deepcopy(base),'Unassigned finalized reserve.')
d=deepcopy(base);d['EVENTS'][3]['settlement_batch_id']='BATCH-9';add('F03',d,'Wrong batch, same adjustment amount.')
d=healthy();d['EVENTS'][0]['signed_amount_minor']='-1700000';d['EVENTS'][1]['signed_amount_minor']='30000';add('F04',d,'Invalid PAYMENT and FEE signs.',coverage_rows=healthy())
add('F05',healthy(),'Reimport stable provider ID with changed amount.',operations=['Import initial valid export and save revision/output.','Reimport processor_events.csv with EV-1 signed_amount_minor changed to 1700001, keeping stable ID.','Inspect old revision and attempted import.'])
d=healthy();d['EVENTS']=[dict(d['EVENTS'][0],signed_amount_minor='9223372036854775807'),dict(d['EVENTS'][0],event_id='EV-99',source_reference='CHARGE-99',signed_amount_minor='1')];add('F06',d,'Individually representable signed amounts overflow aggregate.')
add('F07',healthy(),'Malformed encoding in events export.',malformed='EVENTS',coverage_rows=healthy())
d=healthy();d['BANK']=[];add('F08',d,'Complete zero-row bank export, overdue.',as_of='2026-11-29T12:00:00+05:30')
d=healthy();d['BANK']=[];add('F09',d,'Missing bank coverage.',incomplete=('BANK',),operations=['Import payout and incomplete coverage only; do not import events or bank.'])
d=healthy();intended=deepcopy(d);intended['EVENTS'].append(dict(d['EVENTS'][1],event_id='EV-OMITTED',source_reference='FEE-OMITTED',signed_amount_minor='-500'));add('F10',d,'Observed totals appear equal but expected ID omitted.',coverage_rows=intended)
d=healthy();d['BANK'].append(dict(d['BANK'][0],bank_entry_id='BK-2'));add('F11',d,'Two distinct bank candidates for one payout.')
d=healthy();d['BANK'][0]['bank_reference']='PO-1002';add('F12',d,'Reference digit differs.')
d=healthy();d['PAYOUTS'][0]['currency']='USD';add('F13',d,'Unsupported currency.',coverage_rows=healthy())
d=healthy();d['BANK'][0]['value_date']='2026-11-30';add('F14',d,'Matching reference outside arrival window.',as_of='2026-11-30T23:59:59+05:30')
d=healthy();d['BANK'].append(dict(d['BANK'][0],bank_entry_id='BK-UNCLAIMED',bank_reference='UNRELATED',signed_amount_minor='25000'));add('F15',d,'Unclaimed separate bank credit.')
d=deepcopy(base);d['EVENTS'][3]['booked_at']='2026-11-20T09:01:00+05:30';add('F16',d,'Equal adjustment after cutoff.')
d=deepcopy(base);d['EVIDENCE']=[r for r in d['EVIDENCE'] if r['kind']=='NOTE'];add('F17',d,'NOTE-only evidence.')
d=deepcopy(base);d['EVENTS'].append(dict(d['EVENTS'][3],event_id='EV-5',source_reference='RSV-2'));d['EVIDENCE'].append(dict(d['EVIDENCE'][0],record_id='MAP-2',lookup_key='RSV-2',event_ref='EV-5',source_reference='REPORT-18'));add('F18',d,'Two individually eligible equal adjustments and maps.')
# Healthy controls: variant raw inputs and explicit multi-stage recipes.
d=healthy();d['EVENTS']=[dict(d['EVENTS'][0],signed_amount_minor='1565000')];d['EVIDENCE']=[];add('H01',d,'One finalized payment, exact amount.')
d=healthy();d['EVENTS']=[dict(d['EVENTS'][0],signed_amount_minor='1000000'),dict(d['EVENTS'][0],event_id='EV-5',source_reference='CHARGE-5',signed_amount_minor='600000'),dict(d['EVENTS'][1],signed_amount_minor='-35000')];d['EVIDENCE']=[];add('H02',d,'Multiple payments and fee.')
add('H03',healthy(),'Explicit negative refund/reserve source links.')
add('H04',healthy(),'Import permutations.',operations=['Run two isolated databases: events before payout and payout before events.','Compare semantic results.'])
d=healthy();d['BANK'][0]['value_date']='2026-11-28';add('H05',d,'Bank arrival date at inclusive +5-day boundary.',as_of='2026-11-28T12:00:00+05:30')
d=healthy();d['BANK'][0]['bank_reference']=' po-1001 ';add('H06',d,'ASCII reference case and trim normalization.')
d=healthy();d['BANK']=[];d['EVIDENCE']=[];add('H07',d,'Before due with complete observed bank window.',as_of='2026-11-22T12:00:00+05:30',scope_end='2026-11-22')
add('H08',healthy(),'Identical reimport and unchanged rerun.',operations=['Import all source exports and coverage.','Reimport the identical bytes and rerun at identical as_of.','Compare revisions and rows.'])
d=healthy();d['EVENTS']=[dict(d['EVENTS'][0],signed_amount_minor='800000'),dict(d['EVENTS'][0],event_id='EV-5',source_reference='CHARGE-5',signed_amount_minor='800000'),dict(d['EVENTS'][1],signed_amount_minor='-35000')];d['EVIDENCE']=[];add('H09',d,'Distinct same-amount legitimate payments.')
d=healthy();d['BANK']=[];add('H10',d,'Late bank arrival resolves open case.',as_of='2026-11-29T12:00:00+05:30',operations=['Import initial complete zero-row bank export and coverage.','Observe overdue case.','Import late BK-1 from H03 with updated coverage explicitly superseding COV-H10.','Compare new current result to pinned old revision.'])
# Runtime-dependent scenarios are not asserted as covered by source drafts.
recipes={
'F19':('F08','Publish late source before prior business as_of; replay old pinned revision; run current with new coverage.'),
'F20':('H03','Introduce another candidate bank row and superseding coverage; compare current allocation and old replay.'),
'F21':('F02','Create valid proposal; advance relevant revision/time/policy; submit original approval/apply request.'),
'F22':('F02','Try self-review, wrong role, and other merchant scoped evidence requests.'),
'F23':('F02','Submit concurrent review/apply and repeated/conflicting idempotency keys.'),
'F24':('F02','Inject transaction failure after link/before audit; separately attempt orphan approved-basis link.'),
'F25':('F02','Deliver authentic but unrelated evidence and separately cite a key absent from access manifest.'),
'F26':('F02','Exercise provider disabled and bounded timeout with no live fallback.'),
'F27':('F17','Replace untrusted note with injected instruction; invoke unknown tool through permitted test harness.'),
'F28':('F02','Expire lease and attempt append/publish with stale token after reclaim.'),
'F29':('F02','Expire queued job; exhaust shared campaign budget concurrently using mock calls only.'),
'F30':('H03','Corrupt stored snapshot hash and independently remove pinned rule config in disposable test DB.'),
'F31':('H03','Invoke guarded reset with wrong target; check independent sentinel remains.')}
for cid,(source,recipe) in recipes.items():records.append({'scenario_id':cid,'split':'DEV','family_id':'development-runtime-contract','source_draft_id':source,'operation_recipe':[recipe],'status':'OPERATION_RECIPE_ONLY_NOT_MATERIALIZED'})
manifest=ROOT/'datasets/manifests/dev-input-drafts-v1.json';manifest.write_text(json.dumps({'status':'DRAFT_NOT_FROZEN','schema_version':1,'authorship':'AI-assisted source preparation; no independent human labels; not acceptance evidence','canonical_representation':'draft canon-v1 set using sorted key/payload_sha256 entries; checked against four source types in DEV-WORKED','scenarios':sorted(records,key=lambda x:x['scenario_id'])},indent=2,ensure_ascii=False)+'\n')
assert len(records)==41
for row in records:
 for path,digest in row.get('fixture_digests',{}).items(): assert sha((ROOT/path).read_bytes())==digest
print('28 materialized source sets; 13 operation recipes; 140 raw fixture hashes verified; no oracle labels authored')
