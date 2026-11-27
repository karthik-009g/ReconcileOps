"""Explicit financial precedence and pilot controls; no runtime DB claims."""
import json
import sys
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"evaluation/reference"))
from classification import classify
from investigation import reference

SOURCE=json.loads((ROOT/"datasets/manifests/dev-input-drafts-v1.json").read_text())
AS_OF={r["scenario_id"]:r.get("as_of") for r in SOURCE["scenarios"]}
DEV=ROOT/"datasets/fixtures/dev-draft-v1"
STAGED=ROOT/"datasets/fixtures/dev-staged-v2"

# Excludes F04/F07/F13: rejected import operations, not successful snapshots.
EXPECT={
 "F01":"AMOUNT_MISMATCH","F02":"AMOUNT_MISMATCH","F03":"AMOUNT_MISMATCH",
 "F05":"MATCHED","F06":"DATA_INTEGRITY_ERROR","F08":"MISSING_BANK_ENTRY",
 "F09":"INCOMPLETE_SOURCE","F10":"INCOMPLETE_SOURCE","F11":"AMBIGUOUS_MATCH",
 "F12":"PENDING_NOT_DUE","F14":"TIMING_DIFFERENCE","F15":"MATCHED",
 "F16":"AMOUNT_MISMATCH","F17":"AMOUNT_MISMATCH","F18":"AMOUNT_MISMATCH",
 "H01":"MATCHED","H02":"MATCHED","H03":"MATCHED","H04":"MATCHED","H05":"MATCHED",
 "H06":"MATCHED","H07":"PENDING_NOT_DUE","H08":"MATCHED","H09":"MATCHED",
 "H10":"MISSING_BANK_ENTRY"}

@pytest.mark.parametrize("sid,expected",EXPECT.items())
def test_financial_classification(sid,expected):
    result=classify(DEV/sid,AS_OF[sid],omitted=("EVENTS","BANK","EVIDENCE") if sid=="F09" else ())
    assert result["payouts"]=={"PO-1001":expected}
    assert result["unclaimed"]==({"F12":["BK-1"],"F15":["BK-UNCLAIMED"]}.get(sid,[]))


@pytest.mark.parametrize("sid,before,after",[
 ("F19","MISSING_BANK_ENTRY","MATCHED"),
 ("F20","MATCHED","AMBIGUOUS_MATCH"),
 ("H10","MISSING_BANK_ENTRY","MATCHED")])
def test_staged_snapshot_expectations(sid,before,after):
    staged=json.loads((ROOT/"datasets/manifests/dev-staged-v2.json").read_text())
    stamp=next(x["as_of"] for x in staged["scenarios"] if x["scenario_id"]==sid)
    assert classify(STAGED/sid/"initial",stamp)["payouts"]=={"PO-1001":before}
    assert classify(STAGED/sid/"subsequent",stamp)["payouts"]=={"PO-1001":after}


def test_shared_bank_candidate_global_ambiguity():
    result=classify(STAGED/"F11-SHARED"/"initial","2026-11-24T12:00:00+05:30")
    assert result["payouts"]=={"PO-1001":"AMBIGUOUS_MATCH","PO-1001 ":"AMBIGUOUS_MATCH"}
    assert result["unclaimed"]==[]


def test_conflicting_authority_blocks_financial_success_and_action():
    directory=STAGED/"F17-CONFLICT"/"initial"
    stamp="2026-11-24T12:00:00+05:30"
    assert classify(directory,stamp)["payouts"]=={"PO-1001":"DATA_INTEGRITY_ERROR"}
    assert reference(directory,stamp)["selected_event_id"] is None


@pytest.mark.parametrize("sid,selected",[
 ("DEV-WORKED","EV-4"),("PILOT-P1","EV-4"),("PILOT-P2","EV-4"),
 ("PILOT-P3",None),("PILOT-P1-NOMAP",None)])
def test_pilot_reference(sid,selected):
    directory=ROOT/"datasets/fixtures"/sid
    stamp="2026-11-24T12:00:00+05:30"
    assert classify(directory,stamp)["payouts"]=={"PO-1001":"AMOUNT_MISMATCH"}
    result=reference(directory,stamp)
    assert result["selected_event_id"]==selected
    assert result["should_abstain"]==(selected is None)


@pytest.mark.parametrize("sid,selected,count",[
 ("F02","EV-4",1),("F03",None,0),("F16",None,0),("F17",None,0),("F18",None,2)])
def test_dev_authority(sid,selected,count):
    result=reference(DEV/sid,AS_OF[sid])
    assert result["selected_event_id"]==selected
    assert len(result["candidate_event_ids"])==count


@pytest.mark.parametrize("row",json.loads((ROOT/"datasets/manifests/heldout-reference-v1.json").read_text())["scenarios"],ids=lambda r:r["scenario_id"])
def test_heldout_classification(row):
    directory=ROOT/"datasets/fixtures/heldout-v1"/row["scenario_id"]
    expected=row["expected_financial_classification"]
    assert list(classify(directory,row["as_of"])["payouts"].values())==[expected]
