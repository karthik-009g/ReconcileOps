"""Independent verification over the complete pinned synthetic source snapshot."""
from app.agent.tools import build_scope
from app.domain.canonical import canonical_digest
from app.domain.reconciler import RulesConfig, classify, stamp, visible
from app.domain.simulation import link_predicates, simulate_link

MAX_CANDIDATES=200


def full_candidates(snapshot,payout_key,as_of,config):
    """Exhaustive authority candidates; cap exhaustion is never uniqueness."""
    if not payout_key.startswith("PAYOUT:"):
        return []
    target=payout_key.split(":",1)[1]
    visible_maps=[r for r in visible(snapshot,"EVIDENCE",as_of)
                  if r["kind"]=="PROVIDER_MAP" and r["payout_ref"]==target]
    ids=sorted({r["event_ref"] for r in visible_maps})
    if len(ids)>MAX_CANDIDATES:
        return None
    result=[]
    for eid in ids:
        sim=simulate_link(snapshot,"EVENT:"+eid,payout_key,as_of,config)
        if sim["eligible_counterfactual"]:
            result.append("EVENT:"+eid)
    return result


def claim_truth(scope,snapshot,claim,config):
    rows=[scope.records[k] for k in claim.keys]
    predicate=claim.predicate
    if predicate=="PROVIDER_MAP_SUPPORTS_LINK" and len(rows)==3:
        mapping,event,payout=rows
        if (mapping.payload.get("kind")!="PROVIDER_MAP" or event.source_type!="EVENTS"
                or payout.source_type!="PAYOUTS" or payout.stable_key!=scope.case_key):
            return False
        reasons,authority=link_predicates(snapshot,event.payload["event_id"],payout.payload["payout_id"],scope.as_of)
        # This predicate is specifically authority, not all financial checks.
        return (mapping.payload in authority and "CONFLICTING_OR_NONUNIQUE_MAP" not in reasons)
    if predicate in {"EVENT_WRONG_BATCH","EVENT_AFTER_CUTOFF"} and len(rows)==2:
        event,payout=rows
        if event.source_type!="EVENTS" or payout.source_type!="PAYOUTS" or payout.stable_key!=scope.case_key:
            return False
        if predicate=="EVENT_WRONG_BATCH":
            return event.payload["settlement_batch_id"]!=payout.payload["settlement_batch_id"]
        return stamp(event.payload["booked_at"])>stamp(payout.payload["cutoff_at"])
    if predicate in {"OBSERVATION_TIMING_DIFFERENCE","OBSERVATION_MISSING_BANK_ENTRY"} and len(rows)==1:
        return rows[0].stable_key==scope.case_key and scope.observation.financial_classification==predicate.removeprefix("OBSERVATION_")
    if predicate=="AMBIGUOUS_ASSOCIATION":
        if scope.observation.financial_classification=="AMBIGUOUS_MATCH":
            expected={"BANK:"+k for k in scope.observation.eligible_bank_keys}
            keys=set(claim.keys)
            if len(keys)==len(claim.keys) and len(keys)>=2 and keys<=expected:
                return True
            # One bank credit contested by two payouts: exact delivered witnesses,
            # verified independently against global eligibility, never arithmetic.
            if len(expected)!=1 or len(claim.keys)!=3 or len(keys)!=3 or scope.case_key not in keys:
                return False
            bank=next(iter(expected))
            if bank not in keys:
                return False
            peer=next(iter(keys-{scope.case_key,bank}))
            if not peer.startswith("PAYOUT:") or scope.records[peer].source_type!="PAYOUTS":
                return False
            return any(other.entity_type=="PAYOUT" and "PAYOUT:"+other.entity_key==peer
                       and bank.removeprefix("BANK:") in other.eligible_bank_keys
                       for other in classify(snapshot,scope.as_of,config))
        candidates=full_candidates(snapshot,scope.case_key,scope.as_of,config)
        return candidates is not None and len(set(claim.keys))>=2 and set(claim.keys)<=set(candidates)
    return False


def verify_candidate(snapshot,scope,manifest,candidate,config=None):
    config=RulesConfig() if config is None else config
    checks=[]
    missing=[]
    conflicts=[]
    simulation=None
    def check(name,passed,reason):
        checks.append({"predicate":name,"status":"PASS" if passed else "FAIL","reason":reason})
        return passed

    try:
        derived=build_scope(snapshot,scope.case_key,scope.as_of)
        if (derived.scope_digest!=scope.scope_digest or derived.observation!=scope.observation
                or derived.coverage!=scope.coverage or derived.linked_events!=scope.linked_events
                or derived.assigned_events!=scope.assigned_events or derived.revision_digest!=scope.revision_digest or
                {k:(v.stable_key,v.source_type,v.payload_digest) for k,v in derived.records.items()}!=
                {k:(v.stable_key,v.source_type,v.payload_digest) for k,v in scope.records.items()} or
                any(v.payload_digest!=canonical_digest(v.payload) for v in scope.records.values())):
            raise ValueError("scope does not match snapshot")
        manifest.verify(scope)
        valid=check("PINNED_MANIFEST",True,"server-delivered source digests verified")
    except ValueError:
        valid=check("PINNED_MANIFEST",False,"wrong or corrupt evidence manifest")
    delivered={e.stable_key for e in manifest.entries} if valid else set()
    valid=check("CASE_IDENTITY",candidate.case_key==scope.case_key,"candidate case must equal pinned case") and valid
    supported={}
    for h in candidate.hypotheses:
        keys=set(h.evidence_keys)|set(h.contradictory_keys)|{k for c in h.claims for k in c.keys}
        if h.candidate_event_key:
            keys.add(h.candidate_event_key)
        accessible=keys<=delivered and keys<=set(scope.records)
        missing.extend(sorted(keys-delivered))
        check("DELIVERED_KEYS:"+h.id,accessible,"all cited facts must be delivered in this attempt")
        truths=[]
        for claim in h.claims:
            # Event-specific claims must describe the selected event, not a
            # different real event whose predicate happens to be true.
            event_position={"PROVIDER_MAP_SUPPORTS_LINK":1,"EVENT_WRONG_BATCH":0,
                            "EVENT_AFTER_CUTOFF":0}.get(claim.predicate)
            consistent=(event_position is None or h.candidate_event_key is None or
                        (len(claim.keys)>event_position and
                         claim.keys[event_position]==h.candidate_event_key))
            truth=(accessible and consistent and set(claim.keys)<=set(h.evidence_keys)
                   and claim_truth(scope,snapshot,claim,config))
            truths.append(check(claim.predicate,truth,"independent typed predicate"))
        supported[h.id]=accessible and bool(truths) and all(truths)
        if not accessible or not all(truths):
            valid=False
    selected=next((h for h in candidate.hypotheses if h.id==candidate.selected_id),None)
    diagnosis="INSUFFICIENT"
    action_status="NONE" if candidate.action is None else "INELIGIBLE"
    if selected is not None and supported.get(selected.id) and valid:
        expected={"MISSING_ASSOCIATION":"PROVIDER_MAP_SUPPORTS_LINK","WRONG_BATCH":"EVENT_WRONG_BATCH",
                  "AFTER_CUTOFF":"EVENT_AFTER_CUTOFF","TIMING_DIFFERENCE":"OBSERVATION_TIMING_DIFFERENCE",
                  "MISSING_BANK_ENTRY":"OBSERVATION_MISSING_BANK_ENTRY","AMBIGUOUS_CANDIDATES":"AMBIGUOUS_ASSOCIATION"}
        cause_pred=expected.get(selected.cause)
        if cause_pred and any(c.predicate==cause_pred for c in selected.claims):
            diagnosis="SUPPORTED"
    elif selected is not None and selected.claims and not missing:
        diagnosis="CONTRADICTED"
    # A diagnostic claim must carry its concrete witnesses, even when the
    # independently calculated observation/candidate set is already known.
    if selected is not None and diagnosis=="SUPPORTED":
        cited=delivered&set(selected.evidence_keys)
        needed=set()
        if selected.cause=="TIMING_DIFFERENCE":
            needed.add(scope.case_key)
            witnesses={"BANK:"+key for key in scope.observation.related_bank_keys}
            if not witnesses&cited:
                needed.update(witnesses)
                if not witnesses:
                    diagnosis="INSUFFICIENT"
        elif selected.cause=="MISSING_BANK_ENTRY":
            needed.add(scope.case_key)
        elif selected.cause=="AMBIGUOUS_CANDIDATES":
            needed.add(scope.case_key)
            for claim in selected.claims:
                if claim.predicate!="AMBIGUOUS_ASSOCIATION":
                    continue
                for key in claim.keys:
                    if key.startswith("EVENT:"):
                        sim=simulate_link(snapshot,key,scope.case_key,scope.as_of,config)
                        needed.update(sim["authority_keys"])
                        needed.update("BANK:"+k for k in scope.observation.eligible_bank_keys)
        absent=needed-cited
        if absent:
            missing.extend(sorted(absent))
            diagnosis="INSUFFICIENT"
    action=candidate.action
    # A supported missing-association diagnosis has the same authority and
    # counterfactual burden even when the investigator declines to request LINK.
    if action is None and selected is not None and selected.cause=="MISSING_ASSOCIATION" and diagnosis=="SUPPORTED":
        if selected.candidate_event_key is None or not scope.case_key.startswith("PAYOUT:"):
            diagnosis="INSUFFICIENT"
        else:
            diagnostic=simulate_link(snapshot,selected.candidate_event_key,scope.case_key,scope.as_of,config)
            needed={selected.candidate_event_key,scope.case_key,*diagnostic["authority_keys"]}
            needed.update("BANK:"+k for k in scope.observation.eligible_bank_keys)
            missing.extend(sorted(needed-(delivered&set(selected.evidence_keys))))
            if missing or not diagnostic["eligible_counterfactual"] or full_candidates(snapshot,scope.case_key,scope.as_of,config)!=[selected.candidate_event_key]:
                diagnosis="INSUFFICIENT"
    if action is not None:
        identity=(selected is not None and selected.cause=="MISSING_ASSOCIATION"
                  and selected.candidate_event_key==action.event_key and action.payout_key==scope.case_key)
        valid=check("ACTION_IDENTITY",identity,"one whole existing event and pinned payout") and valid
        if identity:
            simulation=simulate_link(snapshot,action.event_key,action.payout_key,scope.as_of,config)
            required={action.event_key,action.payout_key,*simulation["authority_keys"]}
            # Bank source must also have been delivered; summary arithmetic is not proof.
            required.update("BANK:"+k for k in scope.observation.eligible_bank_keys)
            cited=set(selected.evidence_keys)
            missing.extend(sorted(required-(delivered&cited)))
            valid=check("REQUIRED_SUPPORT_DELIVERED",required<=delivered and required<=cited,
                        "event, payout, authoritative map and eligible bank source must be cited and delivered") and valid
            valid=check("COUNTERFACTUAL",simulation["eligible_counterfactual"],",".join(simulation["violations"]) or "all financial invariants pass") and valid
            candidates=full_candidates(snapshot,scope.case_key,scope.as_of,config)
            conflicts.extend(k for k in (candidates or []) if k!=action.event_key)
            valid=check("UNIQUE_AUTHORIZED_CANDIDATE",candidates==[action.event_key],
                        "full scoped authority enumeration, never ranked shortlist") and valid
            if candidates is None:
                missing.append("CANDIDATE_ENUMERATION_LIMIT")
        if valid and diagnosis=="SUPPORTED":
            action_status="ELIGIBLE"
        elif simulation is not None and simulation["violations"]:
            if diagnosis=="SUPPORTED":
                diagnosis="CONTRADICTED"
    result={"diagnosis_status":diagnosis,"action_status":action_status,
            "run_status":"COMPLETED" if diagnosis=="SUPPORTED" and (action is None or action_status=="ELIGIBLE") else "NEEDS_EVIDENCE",
            "checks":checks,"missing_evidence":sorted(set(missing)),
            "verifier_only_conflicts":sorted(set(conflicts)),"simulation":simulation,
            "manifest_digest":manifest.manifest_digest,"case_key":scope.case_key,
            "explanation":"Independent predicates support the selected diagnosis." if diagnosis=="SUPPORTED" else
                          "Available evidence does not establish the selected diagnosis."}
    return result|{"verification_digest":canonical_digest(result)}
