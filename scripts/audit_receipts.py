"""Read-only direct task receipt diagnostics; do not alter the gate checker."""
import argparse
import json
from pathlib import Path

from check_release import dependencies, evaluate, git, ledger_rows, valid_candidate, verify_receipt


def audit(root, candidate):
    if not valid_candidate(root,candidate):
        raise ValueError("exact clean HEAD required")
    rows=ledger_rows(root)
    def ancestor(tested,current):
        return git(root,"merge-base","--is-ancestor",tested,current).returncode==0
    direct={}
    for task,row in rows.items():
        if row["Track"]=="CHECKPOINT":
            continue
        result=verify_receipt(root,row,candidate,ancestor)
        direct[task]={"historical_status":row["Status"],"historical_verdict":row["Receipt_Verdict"],
                      "direct_receipt_status":result,"dependencies":dependencies(row),
                      "receipt_path":row["Receipt_Path"],"tested_sha":row["Tested_SHA"]}
    gates={gate:evaluate(rows,gate,lambda row:direct[row["Task_ID"]]["direct_receipt_status"])
           for gate in ("G1","G2","G3")}
    return {"candidate":candidate,"historical_pass_count":sum(
        r["historical_status"]=="DONE" and r["historical_verdict"]=="PASS" for r in direct.values()),
        "direct_verified_count":sum(r["direct_receipt_status"]=="VERIFIED" for r in direct.values()),
        "tasks":direct,"gates":gates,"release_authorized":False,
        "note":"Historical evidence is not strict final release eligibility; no receipts changed."}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=audit(args.root,args.candidate)
    args.out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print("Historical passes:",result["historical_pass_count"],"direct strict verified:",result["direct_verified_count"])
    for gate,value in result["gates"].items():
        print(gate,value["metadata_eligibility"],"BASE blockers",len(value["base_blockers"]),"FULL blockers",len(value["full_blockers"]))
