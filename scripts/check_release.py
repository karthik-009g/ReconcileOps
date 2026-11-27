"""Small fail-closed gate checker. Metadata eligibility is not human release approval."""
import argparse
import csv
import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

GATES=("G1","G2","G3")
VERSIONS={"2.2","2.2-A1"}
SHA=re.compile(r"^[0-9a-f]{40}$")
DIGEST=re.compile(r"^[0-9a-f]{64}$")


def unique_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise ValueError("duplicate JSON key")
        out[key]=value
    return out


def safe_file(root,name):
    if not isinstance(name,str) or not name or "\\" in name:
        raise ValueError("invalid path")
    path=Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("path escapes repository")
    resolved=(root/path).resolve()
    if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
        raise ValueError("missing or out-of-scope file")
    return resolved


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ledger_rows(root):
    with (root/"TASK_LEDGER.csv").open(encoding="utf-8-sig",newline="") as stream:
        raw=list(csv.DictReader(stream))
    rows={}
    for row in raw:
        task=row["Task_ID"]
        if task in rows or not re.fullmatch(r"T[0-9]{2}",task):
            raise ValueError("duplicate or invalid task ID")
        if row["Gate"] not in GATES or row["Track"] not in {"BASE","FULL","CHECKPOINT"}:
            raise ValueError("invalid track/gate")
        rows[task]=row
    for row in rows.values():
        for dep in dependencies(row):
            if dep not in rows:
                raise ValueError("unknown dependency "+dep)
            if rows[dep]["Track"]=="CHECKPOINT":
                raise ValueError("checkpoint cannot be a hard dependency")
            if row["Track"]=="BASE" and rows[dep]["Track"]=="FULL":
                raise ValueError("BASE cannot hard-depend on FULL")
    seen=set()
    visiting=set()
    def visit(task):
        if task in visiting:
            raise ValueError("dependency cycle")
        if task in seen:
            return
        visiting.add(task)
        for dep in dependencies(rows[task]):
            visit(dep)
        visiting.remove(task)
        seen.add(task)
    for task in rows:
        visit(task)
    return rows


def dependencies(row):
    return tuple(part.strip() for part in row.get("Depends_On","").split(",") if part.strip())


def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],capture_output=True,text=True,check=False,timeout=10)


def valid_candidate(root,candidate):
    if not SHA.fullmatch(candidate):
        return False
    head=git(root,"rev-parse","HEAD")
    clean=git(root,"status","--porcelain","--untracked-files=normal")
    return head.returncode==0 and head.stdout.strip()==candidate and clean.returncode==0 and not clean.stdout.strip()


def verify_receipt(root,row,candidate,ancestor):
    """Return reason rather than assuming ledger PASS is current proof."""
    if row["Status"]!="DONE" or row["Receipt_Verdict"]!="PASS":
        return "NOT_ACCEPTED"
    try:
        task=row["Task_ID"]
        path=row["Receipt_Path"]
        if not path.startswith(f"docs/receipts/{task}/"):
            return "WRONG_RECEIPT_PATH"
        receipt=json.loads(safe_file(root,path).read_text(),object_pairs_hook=unique_pairs)
        if receipt["task_id"]!=task or receipt["verdict"]!="PASS" or receipt["plan_version"] not in VERSIONS:
            return "RECEIPT_ID_VERSION_OR_VERDICT"
        tested=receipt["tested_sha"]
        if tested!=row["Tested_SHA"] or not SHA.fullmatch(tested) or not ancestor(tested,candidate):
            return "INCOMPATIBLE_TESTED_SHA"
        stamp=datetime.fromisoformat(receipt["utc_timestamp"].replace("Z","+00:00"))
        if stamp.utcoffset() is None:
            return "INVALID_TIMESTAMP"
        if not receipt["mode"] or not receipt["commands"]:
            return "MISSING_EXECUTION_EVIDENCE"
        for command in receipt["commands"]:
            if (not command["command"] or type(command["actual_exit"]) is not int
                    or type(command["expected_exit"]) is not int
                    or command["actual_exit"]!=command["expected_exit"]):
                return "COMMAND_NOT_VERIFIED"
        if not isinstance(receipt["test_node_ids"],list):
            return "MISSING_TEST_IDS"
        if not receipt["positive_control"] or not receipt["negative_control"]:
            return "MISSING_CONTROLS"
        if "independent_db_state_check" not in receipt or "limitations" not in receipt or "blockers" not in receipt:
            return "MISSING_RECEIPT_FIELDS"
        relevant=receipt["relevant_files"]
        artifacts=receipt["evidence_files"]
        if not isinstance(relevant,dict) or not relevant or not isinstance(artifacts,dict) or not artifacts:
            return "MISSING_DIGESTS"
        for files,reason in ((relevant,"STALE"),(artifacts,"ARTIFACT_MISMATCH")):
            for name,expected in files.items():
                if not isinstance(expected,str) or not DIGEST.fullmatch(expected) or sha(safe_file(root,name))!=expected:
                    return reason
        if receipt["blockers"]:
            return "RECEIPT_BLOCKED"
        return "VERIFIED"
    except (KeyError,ValueError,TypeError,OSError,AttributeError):
        return "INCOMPLETE_OR_INVALID_RECEIPT"


def evaluate(rows,gate,verify):
    if gate not in GATES:
        raise ValueError("unknown gate")
    chosen={task for task,row in rows.items() if GATES.index(row["Gate"])<=GATES.index(gate)
            and row["Track"] in {"BASE","FULL"}}
    results={}
    def evaluate_one(task):
        if task in results:
            return results[task]
        row=rows[task]
        if row["Track"]=="CHECKPOINT":
            raise ValueError("checkpoint dependency")
        for dep in dependencies(row):
            if evaluate_one(dep)!="VERIFIED":
                results[task]="DEPENDENCY_UNVERIFIED:"+dep
                return results[task]
        results[task]=verify(row)
        return results[task]
    for task in sorted(chosen):
        evaluate_one(task)
    base=[task for task in sorted(chosen) if rows[task]["Track"]=="BASE" and results[task]!="VERIFIED"]
    full=[task for task in sorted(chosen) if rows[task]["Track"]=="FULL" and results[task]!="VERIFIED"]
    return {"gate":gate,"metadata_eligibility":"NOT_RELEASED" if base else
            "LIMITED_WORKBENCH" if full else "FULL_AGENT","base_blockers":base,"full_blockers":full,
            "results":results,"human_release_review_required":True}


def check(root,candidate,gate):
    rows=ledger_rows(root)
    if not valid_candidate(root,candidate):
        return {"gate":gate,"metadata_eligibility":"NOT_RELEASED","candidate":candidate,
                "blocker":"CANDIDATE_NOT_EXACT_CLEAN_HEAD","human_release_review_required":True}
    def ancestor(tested,current):
        return git(root,"merge-base","--is-ancestor",tested,current).returncode==0
    report=evaluate(rows,gate,lambda row:verify_receipt(root,row,candidate,ancestor))
    report["candidate"]=candidate
    # The final clean-clone regression is a separately signed human review input.
    # No automated metadata result can itself authorize a deployment.
    report["release_authorized"]=False
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--gate",choices=GATES,default="G3")
    args=parser.parse_args()
    print(json.dumps(check(args.root,args.candidate,args.gate),indent=2,sort_keys=True))
