"""Deterministic RULES and scripted FIXTURE orchestration, never live inference."""
from app.agent.candidates import Candidate
from app.agent.evidence_verifier import full_candidates
from app.agent.registry import Registry
from app.domain.reconciler import RulesConfig
from app.domain.simulation import simulate_link


def make_candidate(snapshot,scope):
    candidates=full_candidates(snapshot,scope.case_key,scope.as_of,RulesConfig())
    if candidates is None or len(candidates)!=1:
        return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[],"selected_id":None,
            "action":None,"abstain":True,"summary":"No unique independently supported association."})
    event=candidates[0]
    sim=simulate_link(snapshot,event,scope.case_key,scope.as_of)
    authority=sim["authority_keys"]
    evidence=[event,scope.case_key,*authority,*["BANK:"+key for key in scope.observation.eligible_bank_keys]]
    return Candidate.model_validate({"case_key":scope.case_key,"hypotheses":[{"id":"H1",
        "cause":"MISSING_ASSOCIATION","candidate_event_key":event,"evidence_keys":evidence,
        "claims":[{"predicate":"PROVIDER_MAP_SUPPORTS_LINK","keys":[authority[0],event,scope.case_key]}]}],
        "selected_id":"H1","action":{"type":"LINK_EXISTING_EVENT","event_key":event,"payout_key":scope.case_key},
        "abstain":False,"summary":"Deterministic candidate; independent verification required."})


def investigate(snapshot,scope,job_id,mode,attempt=1,before_tool=None,after_tool=None):
    if mode not in {"RULES","FIXTURE"}:
        raise ValueError("offline mode required")
    candidate=make_candidate(snapshot,scope)
    registry=Registry(scope,str(job_id),arm=mode,attempt=attempt)
    if mode=="RULES":
        registry.exhaustive_rules_read()
    else:
        # Deliberately scripted from deterministic candidate generation;
        # not proof of independent adaptive evidence discovery.
        calls=[("get_case_summary",{})]
        if candidate.action is not None:
            calls.extend(("get_source_evidence",{"stable_key":key}) for key in candidate.hypotheses[0].evidence_keys)
        for name,args in calls:
            if before_tool is not None:
                before_tool()
            try:
                registry.call(name,args)
            finally:
                if after_tool is not None and registry.trace:
                    after_tool(registry.trace[-1])
    return candidate,registry.manifest.seal(),registry.trace
