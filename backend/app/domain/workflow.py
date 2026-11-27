"""Explicit workflow transitions; no user override of a financial classification."""
TRANSITIONS={
    ("OPEN","START","ANALYST"):"INVESTIGATING",
    ("NEEDS_EVIDENCE","START","ANALYST"):"INVESTIGATING",
    ("INVESTIGATING","ABSTAIN","SYSTEM"):"NEEDS_EVIDENCE",
    ("INVESTIGATING","FAIL","SYSTEM"):"OPEN",
    ("INVESTIGATING","PUBLISH_VERIFIED","SYSTEM"):"AWAITING_REVIEW",
    ("AWAITING_REVIEW","APPROVE","REVIEWER"):"APPROVED",
    ("AWAITING_REVIEW","REJECT","REVIEWER"):"OPEN",
    ("APPROVED","APPLY_VERIFIED","REVIEWER"):"RESOLVED_BY_ACTION",
}


def transition(state,operation,role,version):
    if type(version) is not int or version<1:
        raise ValueError("invalid workflow version")
    result=TRANSITIONS.get((state,operation,role))
    if result is None:
        raise ValueError("illegal workflow transition")
    return result,version+1
