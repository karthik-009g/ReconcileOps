"""Pure deterministic reconciliation of one verified pinned snapshot.

No database writes, guesses, amount-based matching, or ranking-model access.
Money is integer paise internally; public serialization uses decimal strings.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.domain.canonical import canonical_digest
from app.domain.event_rules import normalized_bank_reference, validate_event_amount
from app.domain.money import MoneyError, difference_minor, minor_string, parse_minor, sum_minor

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class RulesConfig:
    version: str="financial-v1"
    early_days: int=2
    late_days: int=5

    def __post_init__(self):
        if self.version!="financial-v1" or self.early_days!=2 or self.late_days!=5:
            raise ValueError("unsupported rules configuration")

    def payload(self):
        return {"version":self.version,"early_days":self.early_days,"late_days":self.late_days,
                "timezone":"Asia/Kolkata","due_basis":"calendar_date_inclusive"}


@dataclass(frozen=True)
class Observation:
    entity_type: str
    entity_key: str
    financial_classification: str
    declared_minor: int | None
    computed_minor: int | None
    actual_minor: int | None
    difference_minor: int | None
    declared_difference_minor: int | None
    linked_event_keys: tuple[str,...]
    eligible_bank_keys: tuple[str,...]
    related_bank_keys: tuple[str,...]
    allocated_bank_key: str | None
    reasons: tuple[str,...]
    relevant_digest: str

    def payload(self):
        fields=dict(vars(self))
        for key in ("declared_minor","computed_minor","actual_minor","difference_minor","declared_difference_minor"):
            fields[key]=None if fields[key] is None else minor_string(fields[key])
        return fields


def stamp(value):
    instant=datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("naive source instant")
    return instant


def visible(snapshot,kind,as_of):
    field={"PAYOUTS":"created_at","EVENTS":"booked_at","BANK":"value_date","EVIDENCE":"observed_at"}[kind]
    if kind=="BANK":
        today=as_of.astimezone(IST).date()
        return [r for r in snapshot.facts[kind] if date.fromisoformat(r[field])<=today]
    return [r for r in snapshot.facts[kind] if stamp(r[field])<=as_of]


def classify(snapshot,as_of: datetime,config: RulesConfig=RulesConfig()) -> tuple[Observation,...]:
    if as_of.utcoffset() is None:
        raise ValueError("aware as_of required")
    if sum(len(rows) for rows in snapshot.facts.values())>40000:
        raise ValueError("snapshot exceeds bounded reconciliation scope")
    today=as_of.astimezone(IST).date()
    payouts={r["payout_id"]:r for r in visible(snapshot,"PAYOUTS",as_of)}
    events={r["event_id"]:r for r in visible(snapshot,"EVENTS",as_of)}
    bank={r["bank_entry_id"]:r for r in visible(snapshot,"BANK",as_of)
          if parse_minor(r["signed_amount_minor"])>0}
    visible_evidence=visible(snapshot,"EVIDENCE",as_of)
    maps=[r for r in visible_evidence if r["kind"]=="PROVIDER_MAP"]
    # Positive credits only; index by normalized exact reference and currency.
    by_ref=defaultdict(list)
    for key,r in bank.items():
        by_ref[r["merchant_id"],r["currency"],normalized_bank_reference(r["bank_reference"])].append(key)
    related,eligible,windows={},{},{}
    for key,p in payouts.items():
        arrival=stamp(p["expected_arrival_at"]).astimezone(IST).date()
        lo,hi=arrival-timedelta(days=config.early_days),arrival+timedelta(days=config.late_days)
        windows[key]=(lo,hi)
        related[key]=tuple(sorted(by_ref[p["merchant_id"],p["currency"],normalized_bank_reference(key)]))
        eligible[key]=tuple(k for k in related[key] if lo<=date.fromisoformat(bank[k]["value_date"])<=hi)
    counts=Counter(k for ks in eligible.values() for k in ks)
    all_related={k for ks in related.values() for k in ks}
    linked=defaultdict(list)
    for link in snapshot.links:
        if link["payout_key"] in payouts and link["event_key"] in events:
            linked[link["payout_key"]].append(link["event_key"])
    authority=defaultdict(set)
    for row in maps:
        authority[row["event_ref"]].add(row["payout_ref"])
    coverage=snapshot.manifest["coverage"]
    ready=snapshot.manifest["coverage_readiness"]
    scope=coverage["scope"] if coverage else None

    def covers(start,end):
        return (scope is not None and date.fromisoformat(scope["start"])<=start
                and date.fromisoformat(scope["end"])>=end)

    def covered_record(kind,row):
        field={"PAYOUTS":"created_at","EVENTS":"booked_at","BANK":"value_date"}[kind]
        day=date.fromisoformat(row[field]) if kind=="BANK" else stamp(row[field]).astimezone(IST).date()
        return covers(day,day)

    result=[]
    for key,p in sorted(payouts.items()):
        links=tuple(sorted(linked[key]))
        candidates=eligible[key]
        unique=len(candidates)==1 and counts[candidates[0]]==1
        observed=parse_minor(bank[candidates[0]]["signed_amount_minor"]) if unique else None
        declared=parse_minor(p["declared_amount_minor"])
        computed=declared_delta=delta=None
        integrity=[]
        reasons=[]
        if p["currency"]!="INR" or p["status"]!="FINALIZED" or declared<=0:
            integrity.append("INVALID_PAYOUT")
        for ek in links:
            e=events[ek]
            try:
                validate_event_amount(e["event_type"],parse_minor(e["signed_amount_minor"]))
                if (e["merchant_id"]!=p["merchant_id"] or e["currency"]!=p["currency"]
                        or e["status"]!="FINALIZED" or e["settlement_batch_id"]!=p["settlement_batch_id"]
                        or not e["source_reference"] or stamp(e["booked_at"])>stamp(p["cutoff_at"])):
                    raise ValueError("invalid linked fact")
            except ValueError:
                integrity.append("INVALID_LINKED_EVENT")
        for issue in snapshot.manifest["source_link_issues"]:
            if issue["payout_key"]==key and issue["event_key"] in events:
                integrity.extend(issue["violations"])
        for ek,targets in authority.items():
            if key in targets and (len(targets)>1 or ek not in events):
                # A future event is not visible evidence. Missing event in an
                # incomplete export is not known invalid; contradictory maps are.
                if len(targets)>1:
                    integrity.append("CONTRADICTORY_PROVIDER_MAP")
                elif ready["EVENTS"] and ek not in {r["event_id"] for r in snapshot.facts["EVENTS"]}:
                    integrity.append("DANGLING_PROVIDER_MAP")
            if ek in links and any(target!=key for target in targets):
                integrity.append("CONTRADICTORY_PROVIDER_MAP")
        try:
            computed=sum_minor(parse_minor(events[ek]["signed_amount_minor"]) for ek in links)
            declared_delta=difference_minor(declared,computed)
            delta=difference_minor(observed,computed) if observed is not None else None
        except MoneyError:
            integrity.append("INT64_OVERFLOW")
            # Retain only representable quantities; never report an overflow as zero.
        lo,hi=windows[key]
        complete=(all(ready[k] for k in ("PAYOUTS","EVENTS","BANK"))
                  and covers(min(lo,today),min(hi,today))
                  and covered_record("PAYOUTS",p)
                  and all(covered_record("EVENTS",events[ek]) for ek in links)
                  and all(covered_record("BANK",bank[bk]) for bk in related[key]))
        if integrity:
            category="DATA_INTEGRITY_ERROR"
            reasons.extend(integrity)
        elif not complete:
            category="INCOMPLETE_SOURCE"
            reasons.append("SOURCE_COVERAGE_NOT_ESTABLISHED")
        elif candidates and not unique:
            category="AMBIGUOUS_MATCH"
            reasons.append("NON_UNIQUE_BANK_RELATION")
        elif unique:
            category="MATCHED" if computed==declared==observed and computed>0 else "AMOUNT_MISMATCH"
        elif related[key]:
            category="TIMING_DIFFERENCE"
            reasons.append("BANK_DATE_OUTSIDE_WINDOW")
        elif today<=hi:
            category="PENDING_NOT_DUE"
        else:
            category="MISSING_BANK_ENTRY"
        if declared_delta not in (None,0):
            reasons.append("COMPONENT_TOTAL_MISMATCH")
        # Unknown/ambiguous actual amount is null; no allocation except a match.
        allocation=candidates[0] if category=="MATCHED" else None
        relevant={"payout":p,"linked_events":[events[e] for e in links],
                  "bank_candidates":[bank[b] for b in related[key]],
                  "maps":[r for r in maps if r["payout_ref"]==key or r["event_ref"] in links],
                  "classification":category,"reasons":sorted(set(reasons)),
                  "eligible":candidates,"unique":unique,"coverage_complete":complete,
                  "rules":config.payload()}
        if category!="MATCHED":
            # Conservative invalidation: all visible navigation notes can be
            # queried for this unresolved merchant, plus same-batch candidates
            # and their typed maps. Unrelated merchant data never participates.
            possible=[e for e in events.values() if e["settlement_batch_id"]==p["settlement_batch_id"]]
            possible_keys={e["event_id"] for e in possible}
            relevant["investigation_scope"]={"events":possible,
                "evidence":[r for r in visible_evidence if r["kind"]=="NOTE"
                    or r["event_ref"] in possible_keys or r["payout_ref"]==key],
                "evidence_coverage":ready["EVIDENCE"]}
        result.append(Observation("PAYOUT",key,category,declared,computed,observed,delta,declared_delta,
            links,candidates,related[key],allocation,tuple(sorted(set(reasons))),canonical_digest(relevant)))
    for key,b in sorted(bank.items()):
        day=date.fromisoformat(b["value_date"])
        # A bank-only credit needs coverage for potential payout dates, not
        # merely a successful BANK upload.
        if key in all_related or not (ready["PAYOUTS"] and ready["BANK"] and covers(day,day)):
            continue
        amount=parse_minor(b["signed_amount_minor"])
        relevant={"bank":b,"classification":"UNMATCHED_BANK_CREDIT","rules":config.payload()}
        result.append(Observation("BANK",key,"UNMATCHED_BANK_CREDIT",None,None,amount,None,None,
            (),(),(),None,(),canonical_digest(relevant)))
    return tuple(result)
