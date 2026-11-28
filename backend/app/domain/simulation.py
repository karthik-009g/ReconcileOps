"""Pure whole-event counterfactual. No database or model calls."""
from dataclasses import replace

from app.domain.canonical import canonical_digest
from app.domain.event_rules import validate_event_amount
from app.domain.money import parse_minor
from app.domain.reconciler import IST, RulesConfig, classify, stamp, visible
from app.services.revision_service import freeze


def keyed(snapshot,kind,key,as_of):
    field={"EVENTS":"event_id","PAYOUTS":"payout_id"}[kind]
    return next((row for row in visible(snapshot,kind,as_of) if row[field]==key),None)


def compatible_provider_map(mapping,event,payout):
    """Typed source attribution; lookup_key is navigation, not an event ID.

    The map's source_reference identifies the provider report; the event's
    source_reference identifies the event source. They need not be identical.
    Exact stable references, same merchant and nonempty provenance are required.
    Uniqueness, temporal visibility and coverage are enforced by link_predicates.
    """
    return (mapping["kind"]=="PROVIDER_MAP"
            and mapping["merchant_id"]==event["merchant_id"]==payout["merchant_id"]
            and mapping["event_ref"]==event["event_id"]
            and mapping["payout_ref"]==payout["payout_id"]
            and bool(mapping["source_reference"].strip())
            and bool(event["source_reference"].strip()))


def link_predicates(snapshot,event_id,payout_id,as_of):
    """Independent source checks, never use note text or ranking."""
    event=keyed(snapshot,"EVENTS",event_id,as_of)
    payout=keyed(snapshot,"PAYOUTS",payout_id,as_of)
    reasons=[]
    authority=[]
    if event is None or payout is None:
        return ["MISSING_VISIBLE_FACT"],authority
    if event["merchant_id"]!=snapshot.merchant_code or payout["merchant_id"]!=snapshot.merchant_code:
        reasons.append("WRONG_MERCHANT")
    if event["currency"]!="INR" or payout["currency"]!="INR" or event["status"]!="FINALIZED" or payout["status"]!="FINALIZED":
        reasons.append("NOT_FINALIZED_INR")
    if event["payout_id"] is not None or any(link["event_key"]==event_id for link in snapshot.links):
        reasons.append("ALREADY_ASSIGNED_OR_EXPLICIT")
    if event["settlement_batch_id"]!=payout["settlement_batch_id"]:
        reasons.append("WRONG_BATCH")
    if stamp(event["booked_at"])>stamp(payout["cutoff_at"]):
        reasons.append("AFTER_CUTOFF")
    try:
        validate_event_amount(event["event_type"],parse_minor(event["signed_amount_minor"]))
    except ValueError:
        reasons.append("INVALID_EVENT_AMOUNT")
    maps=[r for r in visible(snapshot,"EVIDENCE",as_of) if r["kind"]=="PROVIDER_MAP" and r["event_ref"]==event_id]
    authority=[r for r in maps if compatible_provider_map(r,event,payout)]
    if not authority:
        reasons.append("MISSING_COMPATIBLE_PROVIDER_MAP")
    if len(maps)>1 or (maps and any(r["payout_ref"]!=payout_id for r in maps)):
        reasons.append("CONFLICTING_OR_NONUNIQUE_MAP")
    if not all(snapshot.manifest["coverage_readiness"].get(k,False) for k in ("PAYOUTS","EVENTS","BANK","EVIDENCE")):
        reasons.append("INCOMPLETE_COVERAGE")
    coverage=snapshot.manifest["coverage"]
    if coverage is None:
        reasons.append("INCOMPLETE_COVERAGE")
    else:
        lo,hi=coverage["scope"]["start"],coverage["scope"]["end"]
        dates=[stamp(event["booked_at"]).astimezone(IST).date().isoformat()]
        dates.extend(stamp(r["observed_at"]).astimezone(IST).date().isoformat() for r in authority)
        if not all(lo<=day<=hi for day in dates):
            reasons.append("AUTHORITY_OR_EVENT_OUTSIDE_COVERAGE")
    return sorted(set(reasons)),authority


def simulate_link(snapshot,event_key,payout_key,as_of,config=None):
    config=RulesConfig() if config is None else config
    if not event_key.startswith("EVENT:") or not payout_key.startswith("PAYOUT:"):
        raise ValueError("typed stable keys required")
    event_id,payout_id=event_key.split(":",1)[1],payout_key.split(":",1)[1]
    before=classify(snapshot,as_of,config)
    original=next((o for o in before if o.entity_type=="PAYOUT" and o.entity_key==payout_id),None)
    reasons,maps=link_predicates(snapshot,event_id,payout_id,as_of)
    projected=None
    affected=[]
    if original is None:
        reasons.append("MISSING_PAYOUT_OBSERVATION")
    elif original.financial_classification=="MATCHED":
        reasons.append("ALREADY_MATCHED")
    elif not reasons:
        proposed=replace(snapshot,links=(*snapshot.links,freeze({"event_key":event_id,"payout_key":payout_id,
                                                               "basis":"APPROVED_ACTION"})))
        after=classify(proposed,as_of,config)
        projected=next(o for o in after if o.entity_type=="PAYOUT" and o.entity_key==payout_id)
        before_map={(o.entity_type,o.entity_key):o for o in before}
        after_map={(o.entity_type,o.entity_key):o for o in after}
        for key,o in before_map.items():
            new=after_map.get(key)
            if new!=o:
                affected.append(":".join(key))
            if key!=("PAYOUT",payout_id) and o.financial_classification=="MATCHED" and (
                new is None or new.financial_classification!="MATCHED" or new.allocated_bank_key!=o.allocated_bank_key
            ):
                reasons.append("OTHER_VALID_MATCH_INVALIDATED")
        if projected.financial_classification!="MATCHED":
            reasons.append("COUNTERFACTUAL_NOT_MATCHED")
    payload={"event_key":event_key,"payout_key":payout_key,"revision_digest":snapshot.revision_digest,
             "as_of":as_of,"rules_digest":canonical_digest(config.payload()),
             "before":original.payload() if original else None,"after":projected.payload() if projected else None,
             "violations":sorted(set(reasons)),"authority_keys":sorted("EVIDENCE:"+r["record_id"] for r in maps),
             "affected_keys":sorted(affected),"eligible_counterfactual":not reasons and projected is not None}
    return payload|{"simulation_digest":canonical_digest(payload)}
