"""Pure current-case projection; never converts human decisions to MATCHED."""
RESOLVED={"RESOLVED_BY_DATA","RESOLVED_BY_ACTION"}


def project_case(previous, previous_hash, observation, observation_id, now):
    matched=observation.financial_classification=="MATCHED"
    if previous is None:
        if matched:
            return None
        return {"episode":1,"workflow_state":"OPEN","evidence_version":1,
                "workflow_version":1,"latest_observation_id":observation_id,
                "opened_at":now,"updated_at":now}
    values={"latest_observation_id":observation_id,"current_visible":True}
    if previous_hash==observation.relevant_digest and previous["current_visible"]:
        return values
    state=previous["workflow_state"]
    # T18 must supersede proposals/jobs in the same transaction when they exist.
    new_state=("RESOLVED_BY_DATA" if matched else "OPEN")
    values.update(workflow_state=new_state,evidence_version=previous["evidence_version"]+1,
                  workflow_version=previous["workflow_version"]+1,updated_at=now,
                  episode=previous["episode"]+int(state in RESOLVED and not matched))
    return values
