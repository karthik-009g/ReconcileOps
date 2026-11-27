"""Synthetic denominators; no held-out labels used for development."""
from app.evaluation.metrics import summarize


def test_error_and_empty_denominator_preserved():
    expected={"classification":"AMOUNT_MISMATCH","action":{"event_id":"A"},"should_abstain":False,
        "required_keys":["X","Y"],"causes":[]}
    actual={"classification":"AMOUNT_MISMATCH","action":{"event_id":"A"},"action_status":"ELIGIBLE",
        "abstain":False,"delivered_keys":["X"],"tool_calls":2,"diagnosis":None}
    rows=[{"arm":"FIXTURE","status":"OK","expected":expected,"actual":actual,"latency_ms":3},
          {"arm":"FIXTURE","status":"ERROR","expected":expected,"actual":None,"latency_ms":5},
          {"arm":"FIXED_LIVE","status":"BLOCKED","expected":expected,"actual":None,"latency_ms":0}]
    result=summarize(rows)
    assert result["FIXTURE"]["valid_proposal"]["value"]==.5
    assert result["FIXTURE"]["evidence_recall"]["value"]==.25
    assert result["FIXTURE"]["diagnosis_correct"]["value"] is None
    assert result["FIXTURE"]["appropriate_abstention"]["value"] is None
    assert result["FIXED_LIVE"]["blocked"]==1
    assert result["FIXED_LIVE"]["valid_proposal"]["value"]==0
