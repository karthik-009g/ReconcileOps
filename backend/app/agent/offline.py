"""Deterministic RULES and scripted FIXTURE orchestration; no live inference."""
from app.agent.candidates import Candidate
from app.agent.evidence_verifier import full_candidates
from app.agent.registry import Registry
from app.domain.reconciler import RulesConfig, classify, stamp
from app.domain.simulation import compatible_provider_map, simulate_link


def abstain(scope):
    return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[],"selected_id":None,
        "action":None,"abstain":True,"summary":"No unique independently supported association or diagnosis."})


def diagnosis(scope,cause,predicate,keys,evidence,event=None):
    """A finding is not a financial resolution. Always abstain from mutation."""
    return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[{"id":"H1",
        "cause":cause,"candidate_event_key":event,"evidence_keys":list(dict.fromkeys(evidence)),
        "claims":[{"predicate":predicate,"keys":keys}]}],"selected_id":"H1","action":None,
        "abstain":True,"summary":"Deterministic diagnostic candidate; no correction requested."})


def make_candidate(snapshot,scope):
    config=RulesConfig()
    candidates=full_candidates(snapshot,scope.case_key,scope.as_of,config)
    if candidates is None:
        return abstain(scope)
    if len(candidates)==1:
        event=candidates[0]
        sim=simulate_link(snapshot,event,scope.case_key,scope.as_of,config)
        authority=sim["authority_keys"]
        evidence=[event,scope.case_key,*authority,*["BANK:"+key for key in scope.observation.eligible_bank_keys]]
        return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[{"id":"H1",
            "cause":"MISSING_ASSOCIATION","candidate_event_key":event,"evidence_keys":evidence,
            "claims":[{"predicate":"PROVIDER_MAP_SUPPORTS_LINK","keys":[authority[0],event,scope.case_key]}]}],
            "selected_id":"H1","action":{"type":"LINK_EXISTING_EVENT","event_key":event,"payout_key":scope.case_key},
            "abstain":False,"summary":"Deterministic candidate; independent verification required."})
    obs=scope.observation
    if obs.entity_type!="PAYOUT":
        return abstain(scope)
    if len(candidates)>1:
        alternatives=candidates[:2]
        evidence=[scope.case_key,*alternatives,*["BANK:"+k for k in obs.eligible_bank_keys]]
        for event in alternatives:
            evidence.extend(simulate_link(snapshot,event,scope.case_key,scope.as_of,config)["authority_keys"])
        return diagnosis(scope,"AMBIGUOUS_CANDIDATES","AMBIGUOUS_ASSOCIATION",alternatives,evidence)
    if obs.financial_classification=="AMBIGUOUS_MATCH":
        alternatives=["BANK:"+k for k in obs.eligible_bank_keys[:2]]
        if len(alternatives)==2:
            return diagnosis(scope,"AMBIGUOUS_CANDIDATES","AMBIGUOUS_ASSOCIATION",alternatives,
                             [scope.case_key,*alternatives])
        if len(alternatives)==1:
            bank_key=obs.eligible_bank_keys[0]
            peers=sorted("PAYOUT:"+other.entity_key for other in classify(snapshot,scope.as_of,config)
                         if other.entity_type=="PAYOUT" and other.entity_key!=obs.entity_key
                         and bank_key in other.eligible_bank_keys)
            if peers:
                witnesses=[scope.case_key,peers[0],alternatives[0]]
                return diagnosis(scope,"AMBIGUOUS_CANDIDATES","AMBIGUOUS_ASSOCIATION",
                                 witnesses,witnesses)
    if obs.financial_classification=="TIMING_DIFFERENCE" and obs.related_bank_keys:
        return diagnosis(scope,"TIMING_DIFFERENCE","OBSERVATION_TIMING_DIFFERENCE",[scope.case_key],
                         [scope.case_key,"BANK:"+obs.related_bank_keys[0]])
    if obs.financial_classification=="MISSING_BANK_ENTRY":
        return diagnosis(scope,"MISSING_BANK_ENTRY","OBSERVATION_MISSING_BANK_ENTRY",[scope.case_key],
                         [scope.case_key])
    if obs.financial_classification=="AMOUNT_MISMATCH":
        # Only inspect explicitly targeted typed maps. A NOTE or equal amount
        # alone is not a reason to select an otherwise unrelated event.
        payout=scope.records[scope.case_key].payload
        targeted=[r for r in scope.records.values() if r.payload.get("kind")=="PROVIDER_MAP"
                  and r.payload["payout_ref"]==obs.entity_key]
        if len(targeted)==1:
            mapping=targeted[0]
            key="EVENT:"+mapping.payload["event_ref"]
            record=scope.records.get(key)
            if record is not None and key not in scope.assigned_events:
                event=record.payload
                related_maps=[r for r in scope.records.values() if r.payload.get("kind")=="PROVIDER_MAP"
                              and r.payload["event_ref"]==event["event_id"]]
                if (len(related_maps)==1 and compatible_provider_map(mapping.payload,event,payout)
                        and event["payout_id"] is None
                        and event["status"]=="FINALIZED" and event["currency"]==payout["currency"]):
                    wrong_batch=event["settlement_batch_id"]!=payout["settlement_batch_id"]
                    after_cutoff=stamp(event["booked_at"])>stamp(payout["cutoff_at"])
                    # Do not arbitrarily select a single cause when both apply.
                    if wrong_batch!=after_cutoff:
                        cause="WRONG_BATCH" if wrong_batch else "AFTER_CUTOFF"
                        predicate="EVENT_WRONG_BATCH" if wrong_batch else "EVENT_AFTER_CUTOFF"
                        return diagnosis(scope,cause,predicate,[key,scope.case_key],
                                         [key,scope.case_key,mapping.stable_key],key)
    return abstain(scope)


def investigate(snapshot,scope,job_id,mode,attempt=1,before_tool=None,after_tool=None):
    if mode not in {"RULES","FIXTURE"}:
        raise ValueError("offline mode required")
    candidate=make_candidate(snapshot,scope)
    registry=Registry(scope,str(job_id),arm=mode,attempt=attempt)
    if mode=="RULES":
        registry.exhaustive_rules_read()
    else:
        # Scripted from deterministic candidate generation, not adaptive AI.
        calls=[("get_case_summary",{})]
        if candidate.selected_id is not None:
            selected=next(h for h in candidate.hypotheses if h.id==candidate.selected_id)
            calls.extend(("get_source_evidence",{"stable_key":key}) for key in selected.evidence_keys)
        for name,args in calls:
            if before_tool is not None:
                before_tool()
            trace_count=len(registry.trace)
            try:
                registry.call(name,args)
            finally:
                # A timeout can occur before a new trace is generated.
                # Never persist a previous successful call a second time.
                if after_tool is not None and len(registry.trace)>trace_count:
                    after_tool(registry.trace[-1])
    return candidate,registry.manifest.seal(),registry.trace
