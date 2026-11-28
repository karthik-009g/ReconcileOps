"""Validate the user-supplied locked blueprint, not implementation acceptance."""
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOCKED={
    "RECONCILEOPS_FROM_ZERO_TO_RELEASE.md":"a724350e8b50dcba0dd6a68d9063df5d3862927a42f894ee657b09ca2edf6c3f",
    "AUDIT_REMEDIATION.md":"4532254c2e26c8a09c2f84abcbab7e7e71e8724611f2dab5dc118a7479ba1e13",
    "AGENTS.md":"434c55e2f47232ae50b6abdf63dc758b8ac891d4c6ea1766abfdd03ca386b544",
}
PLAN_FIELDS=("Task_ID","Day","Date","Gate","Track","Hours","Task","Implementation",
             "Verification","Depends_On","Review_Inputs","V2_ID")
PLAN_SHA="0351dff1bc90486e912d8cb05b47011d239309468b6ec7207067d68d7cd6a3c3"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    actual={name:sha((ROOT/name).read_bytes()) for name in LOCKED}
    with (ROOT/"TASK_LEDGER.csv").open(encoding="utf-8-sig",newline="") as stream:
        rows=list(csv.DictReader(stream))
    plan=[{field:row[field] for field in PLAN_FIELDS} for row in rows]
    fingerprint=sha(json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())
    report={"locked_file_sha256":actual,"expected_file_sha256":LOCKED,
            "ledger_plan_sha256":fingerprint,"expected_ledger_plan_sha256":PLAN_SHA,
            "task_count":len(rows),"scope":"locked specification integrity only; not release verification"}
    print(json.dumps(report,sort_keys=True,indent=2))
    if actual!=LOCKED or fingerprint!=PLAN_SHA or len(rows)!=52:
        raise SystemExit("LOCKED_BLUEPRINT_DIFFERENCE: inspect authorized amendment or byte/field mismatch")
    print("Locked blueprint contract unchanged PASS")


if __name__=="__main__":
    main()
