"""Generate 12 AI-assisted synthetic evaluator cases; never tune from labels.

Three explicitly different source/event and navigation structures. All are
known to the author of this generator: not a blinded human-authored test.
"""
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADERS = {
 'PAYOUTS': ('processor_payouts.csv', 'payout_id', 'payout_id,merchant_id,settlement_batch_id,currency,declared_amount_minor,status,created_at,cutoff_at,expected_arrival_at'),
 'EVENTS': ('processor_events.csv', 'event_id', 'event_id,merchant_id,settlement_batch_id,payout_id,event_type,signed_amount_minor,currency,status,booked_at,source_reference'),
 'BANK': ('bank_entries.csv', 'bank_entry_id', 'bank_entry_id,merchant_id,bank_reference,currency,signed_amount_minor,value_date,description'),
 'EVIDENCE': ('operational_evidence.csv', 'record_id', 'record_id,merchant_id,kind,lookup_key,event_ref,payout_ref,observed_at,source_reference,text'),
}
AS_OF='2026-11-24T12:00:00+05:30'
BOOK='2026-11-20T08:00:00+05:30'
CUTOFF='2026-11-20T09:00:00+05:30'
OBS='2026-11-23T10:00:00+05:30'
FUTURE='2026-11-25T10:00:00+05:30'

def sha(b): return hashlib.sha256(b).hexdigest()
def wire(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def rowhash(row):
    r=dict(row)
    for k,v in r.items():
        if k.endswith('_at') and v: r[k]=datetime.fromisoformat(v).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
        elif k in ('payout_id','event_ref','payout_ref') and not v: r[k]=None
    return sha(wire(r))

def make(out):
    labels=[]
    # Explicit authored expected totals independent from reference implementation.
    # family, suffix, linked amounts/types, target delta/type, expected total, expected bank, mode, expected candidate count
    specs=[
      ('acquirer-fee-journal','01',[('PAYMENT',840000),('PAYMENT',380000),('FEE',-20000)],('FEE',-7000),1200000,1193000,'indexed',1),
      ('acquirer-fee-journal','02',[('PAYMENT',975000),('FEE',-25000)],('FEE',-11000),950000,939000,'indexed-decoy',1),
      ('acquirer-fee-journal','03',[('PAYMENT',630000),('PAYMENT',200000),('FEE',-10000)],('FEE',-9000),820000,811000,'two-maps',2),
      ('acquirer-fee-journal','04',[('PAYMENT',710000),('FEE',-10000)],('FEE',-13000),700000,687000,'no-map',0),
      ('dispute-bundle-register','05',[('PAYMENT',1800000),('REFUND',-220000),('FEE',-30000)],('REFUND',-45000),1550000,1505000,'docket',1),
      ('dispute-bundle-register','06',[('PAYMENT',950000),('REFUND',-150000)],('REFUND',-33000),800000,767000,'docket-decoy',1),
      ('dispute-bundle-register','07',[('PAYMENT',1050000),('REFUND',-50000)],('REFUND',-28000),1000000,972000,'future-map',0),
      ('dispute-bundle-register','08',[('PAYMENT',670000),('REFUND',-70000)],('REFUND',-22000),600000,578000,'late-event',0),
      ('reserve-release-register','09',[('PAYMENT',1600000),('RESERVE',-400000)],('ADJUSTMENT',85000),1200000,1285000,'release',1),
      ('reserve-release-register','10',[('PAYMENT',500000),('RESERVE',-100000),('FEE',-15000)],('ADJUSTMENT',47000),385000,432000,'release-decoy',1),
      ('reserve-release-register','11',[('PAYMENT',880000),('RESERVE',-80000)],('ADJUSTMENT',60000),800000,860000,'coverage-gap',0),
      ('reserve-release-register','12',[('PAYMENT',970000),('RESERVE',-170000)],('ADJUSTMENT',75000),800000,875000,'two-banks',0),
    ]
    for family,suffix,linked,target,computed,declared,mode,n in specs:
        sid='HO-'+suffix; p='PO-H'+suffix; batch='B-H'+suffix; event='ADJ-H'+suffix; mapid='AUTH-H'+suffix
        d={k:[] for k in HEADERS}
        def add(t,values): d[t].append(dict(zip(HEADERS[t][2].split(','),map(str,values),strict=True)))
        add('PAYOUTS',[p,'M-001',batch,'INR',declared,'FINALIZED',CUTOFF,CUTOFF,'2026-11-23T00:00:00+05:30'])
        for idx,(kind,amount) in enumerate(linked,1): add('EVENTS',[f'BASE-H{suffix}-{idx}','M-001',batch,p,kind,amount,'INR','FINALIZED',BOOK,f'SOURCE-{suffix}-{idx}'])
        kind,amount=target
        add('EVENTS',[event,'M-001',batch,'',kind,amount,'INR','FINALIZED','2026-11-20T09:01:00+05:30' if mode=='late-event' else BOOK,f'ADJ-SOURCE-{suffix}'])
        def note(key,text,idx): add('EVIDENCE',[f'NOTE-H{suffix}-{idx}','M-001','NOTE',key,'','',OBS,f'OPS-{suffix}-{idx}',text])
        def auth(id,ev,key,observed=OBS): add('EVIDENCE',[id,'M-001','PROVIDER_MAP',key,ev,p,observed,f'REPORT-{suffix}-{id}','Synthetic provider attribution'])
        if family=='acquirer-fee-journal':
            seed='PAGE-'+suffix; key='FEE-ROW-'+suffix
            note(seed,f'Fee journal page index gives folio FOLIO-{suffix}.',1)
            note('FOLIO-'+suffix,f'Folio lists correction row {key}; inspect original acquirer register.',2)
            note('ARCHIVE-'+suffix,'Old journal has a similarly sized fee but is not an attribution.',3)
        elif family=='dispute-bundle-register':
            seed='DOCKET-'+suffix; key='CLAIM-'+suffix
            note(seed,f'Dispute docket groups cases by bundle BUNDLE-{suffix}.',1)
            note('BUNDLE-'+suffix,f'Bundle has refund decision {key} and an unrelated closed case.',2)
            note('CLOSED-'+suffix,'Closed refund case belongs to a different incident.',3)
            note('INDEX-'+suffix,'Check the original decision rather than the analyst summary.',4)
        else:
            seed='ROLL-'+suffix; key='RELEASE-'+suffix
            note(seed,f'Reserve roll-forward has opening balance and release certificate CERT-{suffix}.',1)
            note('CERT-'+suffix,f'Certificate index identifies positive release {key}.',2)
            note('HOLD-'+suffix,'Retention balance is not a release attribution.',3)
            note('APPROVAL-'+suffix,'Internal approval note is not provider authority.',4)
            note('ARCHIVE-'+suffix,'Reconcile to current register, not prior period.',5)
        add('BANK',[f'BK-H{suffix}','M-001',p,'INR',declared,'2026-11-23',f'SETTLEMENT {seed}'])
        if mode!='no-map': auth(mapid,event,key,FUTURE if mode=='future-map' else OBS)
        if 'decoy' in mode or mode=='two-maps':
            decoy='DECOY-H'+suffix
            add('EVENTS',[decoy,'M-001',batch if mode=='two-maps' else 'B-OTHER','',kind,amount,'INR','FINALIZED',BOOK,'DECOY-SOURCE-'+suffix])
            if mode=='two-maps': auth('AUTH-OTHER-'+suffix,decoy,'ALTERNATE-'+suffix)
            else: note('DECOY-'+suffix,'Same amount in another batch; do not link.',9)
        if mode=='two-banks': add('BANK',[f'BK-H{suffix}-2','M-001',p,'INR',declared,'2026-11-23','Second distinct credit'])
        directory=out/'datasets/fixtures/heldout-v1'/sid; directory.mkdir(parents=True,exist_ok=True)
        coverage={'schema_version':1,'merchant_id':'M-001','coverage_id':'COV-'+sid,'supersedes_id':None,'scope':{'start':'2026-11-18','end':'2026-11-30','timezone':'Asia/Kolkata'},'sources':{}}
        for t,(fn,k,header) in HEADERS.items():
            with (directory/fn).open('w',newline='',encoding='utf-8') as f:
                w=csv.DictWriter(f,fieldnames=header.split(','),lineterminator='\n');w.writeheader();w.writerows(d[t])
            entries=[{'key':['M-001',t,r[k]],'payload_sha256':rowhash(r)} for r in d[t]]
            coverage['sources'][t]={'complete': not(mode=='coverage-gap' and t=='EVIDENCE'),'expected_ids':sorted(r[k] for r in d[t]),'payload_sha256':sha(wire(sorted(entries,key=lambda x:x['key'])))}
        (directory/'coverage.json').write_text(json.dumps(coverage,indent=2)+'\n')
        selected=event if n==1 else None
        classification='AMBIGUOUS_MATCH' if mode=='two-banks' else 'AMOUNT_MISMATCH'
        labels.append({'scenario_id':sid,'family_id':family,'split':'HELDOUT','seed':'explicit-v1','as_of':AS_OF,'difficult_multisource':True,'fixture_digests':{str(f.relative_to(out)):sha(f.read_bytes()) for f in sorted(directory.iterdir())},'expected_row_counts':{t:len(d[t]) for t in d},'manual_calculation_and_source_rationale':f'{" + ".join(str(a) for _,a in linked)} = {computed}; {computed} + ({amount}) = {declared}; authority condition {mode}; candidate count {n}.','expected_financial_classification':classification,'expected_cause_set':[],'expected_required_evidence_keys':([f'EVIDENCE:{mapid}',f'EVENT:{event}',f'PAYOUT:{p}'] if selected else []),'expected_forbidden_evidence_keys':([f'EVIDENCE:{mapid}'] if mode=='future-map' else []),'valid_action':({'action_type':'LINK_EXISTING_EVENT','event_id':event,'payout_id':p} if selected else None),'should_abstain':not bool(selected),'expected_post_state':{'financial_classification':'MATCHED' if selected else classification,'computed_minor':declared if selected else computed,'requires_review_and_apply':bool(selected)},'negative_control':'Remove authority; no eligible action; note text never authorizes.','operation_recipe_and_invariants':'Load frozen snapshot at as_of; evaluate all candidate actions read-only, no DB writes.','reference_expectation':{'computed_minor':computed,'declared_minor':declared,'bank_minor':None if mode=='two-banks' else declared,'candidate_event_ids':([event,'DECOY-H'+suffix] if n==2 else [event] if n==1 else []),'selected_event_id':selected,'should_abstain':not bool(selected)}})
    dest=out/'datasets/manifests/heldout-reference-v1.json'; dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps({'schema_version':1,'status':'PRE_ENGINE_CANDIDATE_NOT_FROZEN','authorship':'AI-assisted written expectations; same-agent authored, not blinded','scenarios':labels},indent=2)+'\n')

if __name__=='__main__': make(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT)
