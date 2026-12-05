"""Package previously executed T04/T05 evidence; no runtime or gate claims."""
import argparse
import base64
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTED = "c62b9cfaa2a57aa164cc9e4224849cd88fe25cac"
MERGE = "50150d817435172a934e0d13ce1a50c62d75f291"
TREE = "ca0e40f86be7c0166628274cd24d9ef4f41cb993"
SPECS = {
    "T04": (15253637433, "01009dad29348d0174bc943c91d0b08f3168ceb4f43dcff703de3bee6dabe0bb",
            46121294220, 140906186880, "2026-11-28T07:29:49Z"),
    "T05": (15251380269, "ebed0f29c224155c712e391f0f054f52d4c44936cbee0fe3d575849063a12088",
            46114680061, 140885712189, "2026-11-28T06:01:33Z"),
}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], timeout=30)

def require(condition, message):
    if not condition:
        raise ValueError(message)

def pack(task, archive, out):
    aid, expected, run, job, stamp = SPECS[task]
    raw = archive.read_bytes()
    require(sha(raw) == expected, "artifact digest mismatch")
    require(git("rev-parse", TESTED+"^{tree}").decode().strip() == TREE, "tested tree mismatch")
    # The actual PR merge checkout is recorded in the archive and independently
    # compared to the branch tree. Tested branch must be an ancestor of current HEAD.
    subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", TESTED, "HEAD"],
                   check=True, timeout=30)
    expected_names = ({"checkout.txt", "health-tests.txt", "independent-db.txt",
                       "negative-control.txt", "relevant-sha256.txt"} if task == "T04" else
                      {"checkout.txt", "diagnostic.jsonl", "execution.txt", "read-only-control.txt",
                       "relevant-sha256.txt", "tests.txt"})
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(set(z.namelist()) == expected_names and len(z.namelist()) == len(expected_names),
                "unexpected archive members")
        require(sum(i.file_size for i in z.infolist()) < 500000, "oversized evidence")
        members = {name: z.read(name) for name in expected_names}
    require(members["checkout.txt"].decode().splitlines() == [MERGE, TREE], "checkout mismatch")
    relevant = {}
    for line in members["relevant-sha256.txt"].decode().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, "invalid checksum line")
        digest, name = match.groups()
        path = Path(name)
        require(not path.is_absolute() and ".." not in path.parts and name not in relevant,
                "invalid manifest path")
        require(sha(git("show", f"{TESTED}:{name}")) == digest, "tested blob mismatch: "+name)
        require((ROOT/path).is_file() and sha((ROOT/path).read_bytes()) == digest,
                "current input drift: "+name)
        relevant[name] = digest
    scopes = (["backend/app", "backend/alembic", "backend/alembic.ini", "backend/pyproject.toml",
               "backend/uv.lock", "backend/tests/test_health.py", "backend/scripts/smoke_http.py",
               "docker-compose.yml", ".github/workflows/backend-bootstrap.yml"] if task == "T04" else
              ["scripts/diagnostic_pilot.py", "tests/pilot", "datasets/fixtures/DEV-WORKED",
               "datasets/fixtures/PILOT-*", ".github/workflows/diagnostic-pilot.yml"])
    tracked = set(git("ls-files", "--", *scopes).decode().splitlines())
    require(set(relevant) == tracked, "incomplete relevant manifest")
    test_text = members["health-tests.txt" if task == "T04" else "tests.txt"].decode()
    nodes = re.findall(r"^(tests/\S+)\s+PASSED\s+\[", test_text, re.M)
    count = 6 if task == "T04" else 12
    require(len(set(nodes)) == len(nodes) == count and re.search(rf"\b{count} passed\b", test_text),
            "incomplete test outcomes")
    require(not re.search(r"\b\d+ (failed|skipped|xfailed|xpassed)\b", test_text), "unexpected test outcomes")
    if task == "T04":
        require(members["independent-db.txt"].decode().splitlines() == ["1", "0008_reset_scope"],
                "independent database control failed")
        require("503 and liveness 200" in members["negative-control.txt"].decode(), "negative missing")
        nodes = ["backend/"+n for n in nodes]
        commands = [
            "docker compose config --quiet; docker compose up -d --wait --wait-timeout 120 db; psql SELECT 1",
            "uv sync --locked; uv run --locked ruff check .; uv run --locked alembic upgrade head; uv run --locked alembic current; uv run --locked alembic check; uv run --locked pytest -q",
            "uv run --locked pytest -vv tests/test_health.py",
            "psql SELECT 1; SELECT version_num FROM alembic_version",
            "uv run --locked python scripts/smoke_http.py",
            "docker compose stop db; TestClient live 200 and ready 503",
        ]
        positive = "Real PostgreSQL, locked environment, six health tests, HTTP and migration head."
        negative = "Real stopped database returns 503; liveness remains 200."
        db = "Independent psql returned 1 and 0008_reset_scope."
        limitations = ["Remote bootstrap only; T01 local prerequisite still unverified.",
                       "Full backend suite 274 passed with seven warnings in original job."]
    else:
        rows = [json.loads(line) for line in members["diagnostic.jsonl"].splitlines()]
        expected_cases = {"DEV-WORKED", "PILOT-P1", "PILOT-P2", "PILOT-P3", "PILOT-P1-NOMAP"}
        require(len(rows) == 10 and {(r["scenario_id"], r["arm"]) for r in rows} ==
                {(case, arm) for case in expected_cases for arm in ("RULES", "FIXTURE")}, "pilot inventory")
        for row in rows:
            eligible = row["scenario_id"] in {"DEV-WORKED", "PILOT-P1", "PILOT-P2"}
            require(row["verifier"]["action_status"] == ("ELIGIBLE" if eligible else "NONE")
                    and row["candidate"]["abstain"] is (not eligible)
                    and (row["candidate"]["action"] is not None) is eligible
                    and row["database_writes"] == 0 and row["database_access"] == "NONE"
                    and row["external_model_requests"] == 0
                    and row["source_hashes_before_after_equal"] is True
                    and row["manifest"]["budget_consumed"]["model_requests"] == 0, "pilot control failed")
        require("unchanged frozen fixture bytes" in members["read-only-control.txt"].decode(), "read-only control missing")
        commands = ["python -m pytest -vv tests/pilot",
                    "python scripts/diagnostic_pilot.py --out /tmp/t05-pilot-evidence/diagnostic.jsonl",
                    "git diff --exit-code -- datasets/fixtures; clean git status assertion"]
        positive = "Ten paired diagnostic rows; each arm three eligible and two abstentions."
        negative = "Missing authority and decoy controls, including paired map perturbation, abstain."
        db = "No database access or writes in standalone pilot; fixture hashes unchanged."
        limitations = ["Scripted FIXTURE, not LIVE; no proposal/application writes or heldout generalization.",
                       "T04 and its T01 dependency must be gate-verified separately."]
    evidence = {"artifact_id": aid, "zip_sha256": expected, "workflow_run": run, "job_id": job,
                "actual_checkout": MERGE, "tested_branch_sha": TESTED, "identical_tree": TREE,
                "archive_base64": base64.b64encode(raw).decode(),
                "member_sha256": {n: sha(v) for n,v in sorted(members.items())},
                "scope": "Previously executed remote CI; original archive retained losslessly."}
    name = task+"-runtime-evidence-002.json"
    payload = (json.dumps(evidence, sort_keys=True, indent=2)+"\n").encode()
    (out/name).write_bytes(payload)
    receipt = {"plan_version": "2.2-A1", "task_id": task, "verdict": "PASS", "tested_sha": TESTED,
               "utc_timestamp": stamp, "mode": "REMOTE_CI_IDENTICAL_TREE",
               "commands": [{"command": c, "expected_exit": 0, "actual_exit": 0,
                             "exit_provenance": "Successful original GitHub Actions fail-fast step"}
                            for c in commands], "test_node_ids": nodes, "relevant_files": relevant,
               "evidence_files": {f"docs/receipts/{task}/{name}": sha(payload)},
               "positive_control": positive, "negative_control": negative,
               "independent_db_state_check": db, "blockers": [], "limitations": limitations}
    (out/(task+"-prospective-receipt-002.json")).write_text(json.dumps(receipt, sort_keys=True, indent=2)+"\n")
    print(task, "prospective only;", len(relevant), "relevant files;", count, "tests")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--t04",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    require(not args.out.resolve().is_relative_to(ROOT),"output outside repository required")
    args.out.mkdir(parents=True,exist_ok=False)
    pack("T04",args.t04,args.out)
    for path in sorted(args.out.iterdir()):
        raw=path.read_bytes()
        encoded=base64.b64encode(raw).decode()
        print(f"RUNTIME_FILE {path.name} {len(raw)} {sha(raw)}")
        for i in range(0,len(encoded),1800):
            print(f"RUNTIME_CHUNK {path.name} {i//1800:04d} {encoded[i:i+1800]}")

if __name__=="__main__":
    main()
