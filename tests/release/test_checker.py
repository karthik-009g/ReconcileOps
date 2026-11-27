"""Synthetic metadata tests only; no release claim."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from check_release import evaluate, sha, verify_receipt


def task(t,track,gate="G1",deps=""):
    return {"Task_ID":t,"Track":track,"Gate":gate,"Depends_On":deps,
            "Status":"DONE","Receipt_Verdict":"PASS","Receipt_Path":f"docs/receipts/{t}/test.json",
            "Tested_SHA":"a"*40}


def test_gate_metadata():
    rows={"T01":task("T01","BASE"),"T02":task("T02","FULL"),
          "T03":task("T03","CHECKPOINT",deps="T02"),
          "T04":task("T04","BASE","G2","T01")}
    assert evaluate(rows,"G1",lambda r:"VERIFIED" if r["Track"]=="BASE" else "BLOCKED")["metadata_eligibility"]=="LIMITED_WORKBENCH"
    assert evaluate(rows,"G2",lambda r:"FAILED" if r["Task_ID"]=="T01" else "VERIFIED")["metadata_eligibility"]=="NOT_RELEASED"
    assert evaluate(rows,"G2",lambda r:"VERIFIED")["metadata_eligibility"]=="FULL_AGENT"
    assert "T03" not in evaluate(rows,"G2",lambda r:"VERIFIED")["results"]


def test_exact_receipt_hash_stale_and_wrong_version(tmp_path):
    row=task("T01","BASE")
    path=tmp_path/row["Receipt_Path"]
    path.parent.mkdir(parents=True)
    source=tmp_path/"app.py"
    evidence=tmp_path/"proof.json"
    source.write_text("code")
    evidence.write_text("{}")
    receipt={"task_id":"T01","verdict":"PASS","plan_version":"2.2-A1","tested_sha":"a"*40,
             "utc_timestamp":"2026-11-27T00:00:00Z","mode":"SYNTHETIC_METADATA_TEST",
             "commands":[{"command":"example","expected_exit":0,"actual_exit":0}],"test_node_ids":["example"],
             "positive_control":"example","negative_control":"example","independent_db_state_check":"N/A",
             "limitations":[],"blockers":[],"relevant_files":{"app.py":sha(source)},
             "evidence_files":{"proof.json":sha(evidence)}}
    def write():
        path.write_text(json.dumps(receipt))
    def verify():
        return verify_receipt(tmp_path,row,"b"*40,lambda a,b:True)
    write()
    assert verify()=="VERIFIED"
    source.write_text("changed")
    assert verify()=="STALE"
    source.write_text("code")
    evidence.write_text("changed")
    assert verify()=="ARTIFACT_MISMATCH"
    evidence.write_text("{}")
    receipt["plan_version"]="wrong"
    write()
    assert verify()=="RECEIPT_ID_VERSION_OR_VERDICT"
    receipt["plan_version"]="2.2-A1"
    receipt.pop("relevant_files")
    write()
    assert verify()=="INCOMPLETE_OR_INVALID_RECEIPT"
