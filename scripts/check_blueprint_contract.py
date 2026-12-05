"""Validate original v2.2 plus the explicitly approved ADR-005 amendment."""
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ORIGINAL_V22={
    "RECONCILEOPS_FROM_ZERO_TO_RELEASE.md":"a724350e8b50dcba0dd6a68d9063df5d3862927a42f894ee657b09ca2edf6c3f",
    "AUDIT_REMEDIATION.md":"4532254c2e26c8a09c2f84abcbab7e7e71e8724611f2dab5dc118a7479ba1e13",
    "AGENTS.md":"434c55e2f47232ae50b6abdf63dc758b8ac891d4c6ea1766abfdd03ca386b544",
}
# These exact Git blobs match owner-approved amendment commit 98396404.
LOCKED_A1={
    "RECONCILEOPS_FROM_ZERO_TO_RELEASE.md":"5e728c4da3db83132c8cdceaa70eda7b240bd0197ff6b437f52ebd34bd9def4b",
    "AUDIT_REMEDIATION.md":"6feca08f750958e3409ee4408a78def141274e24d0dfee3321386274be7b2f33",
    "AGENTS.md":"40e8250e2b913466b1c59de3c9fc21dbe4600ca8122178be5bb46ac5f8e65de3",
}
ADR_BLOB="ad68edeb1bf760c8996c020669a6f2a467150bd9"
AMENDMENT_COMMIT="98396404ce3a9671850273df5cd016e26327f3e5"
PLAN_FIELDS=("Task_ID","Day","Date","Gate","Track","Hours","Task","Implementation",
             "Verification","Depends_On","Review_Inputs","V2_ID")
ORIGINAL_PLAN_SHA="0351dff1bc90486e912d8cb05b47011d239309468b6ec7207067d68d7cd6a3c3"
# Independently reconstructed from the original ZIP, changing only the
# approved T03 Task/Implementation/Verification and T46 Implementation.
PLAN_SHA="344154dd8a69fb629ab590a31dc95fe673fbe3d6cf9588fc52a13df08a833a2b"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    actual={name:sha((ROOT/name).read_bytes()) for name in LOCKED_A1}
    raw=(ROOT/"docs/adr/ADR-005-oracle-methodology.md").read_bytes()
    adr_blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
    with (ROOT/"TASK_LEDGER.csv").open(encoding="utf-8-sig",newline="") as stream:
        rows=list(csv.DictReader(stream))
    plan=[{field:row[field] for field in PLAN_FIELDS} for row in rows]
    fingerprint=sha(json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())
    report={"original_v22_file_sha256":ORIGINAL_V22,"original_v22_plan_sha256":ORIGINAL_PLAN_SHA,
            "amendment_commit":AMENDMENT_COMMIT,"adr_git_blob":adr_blob,"expected_adr_git_blob":ADR_BLOB,
            "a1_file_sha256":actual,"expected_a1_file_sha256":LOCKED_A1,
            "ledger_plan_sha256":fingerprint,"expected_ledger_plan_sha256":PLAN_SHA,
            "task_count":len(rows),"scope":"approved amended specification integrity only; not release verification"}
    print(json.dumps(report,sort_keys=True,indent=2))
    if actual!=LOCKED_A1 or adr_blob!=ADR_BLOB or fingerprint!=PLAN_SHA or len(rows)!=52:
        raise SystemExit("LOCKED_BLUEPRINT_DIFFERENCE: inspect unauthorized change or byte/field mismatch")
    print("Locked v2.2-A1 contract unchanged PASS")


if __name__=="__main__":
    main()
