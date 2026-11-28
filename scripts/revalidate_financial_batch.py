"""Exact-head financial foundation evidence. Outputs prospective receipts only."""
import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PY = sys.executable
COMMON = ["backend/app/core", "backend/app/db", "backend/alembic",
          "backend/alembic.ini", "backend/pyproject.toml", "backend/uv.lock",
          "scripts/revalidate_financial_batch.py", ".github/workflows/financial-revalidation.yml",
          "docker-compose.yml"]
DOMAIN = ["backend/app/domain/canonical.py", "backend/app/domain/event_rules.py",
          "backend/app/domain/input_schemas.py", "backend/app/domain/money.py",
          "backend/app/domain/parser.py"]
IMPORT = ["backend/app/services/import_service.py", "backend/app/services/revision_service.py",
          "backend/app/services/workflow_state.py", "backend/tests/test_import_service.py",
          "datasets/fixtures/dev-draft-v1/H03"]
SPECS = {
    "T07": (["tests/test_core_schema.py", "tests/test_upgrade_workflow.py"],
            COMMON + DOMAIN + IMPORT,
            "Fresh migrations and populated isolated schema upgrade; separate seeded identities and ownership marker.",
            "Invalid event semantics, duplicate IDs, wrong scope, immutable sources and links refused.",
            "Independent psql table inventory, revision and zero-row rollback control; direct SQL assertions in tests."),
    "T08": (["tests/test_source_parsing.py"], COMMON + DOMAIN + ["datasets/fixtures/DEV-WORKED"],
            "Exact int64 boundary round trips, canonical fixture hashes, UTC/NFC and reordered sources.",
            "Overflow, wrong sign, malformed UTF-8/headers/dates, duplicate keys and coverage errors refused.",
            "Not applicable to pure parser; actual source hashes and boundary assertions."),
    "T09": (["tests/test_import_service.py"], COMMON + DOMAIN + IMPORT,
            "Real atomic imports, all 120 source orders, coverage chain and idempotent/concurrent retries.",
            "Invalid UTF-8/sign/duplicates, changed stable ID, invalid delayed link, foreign scope and parent refused.",
            "Independent SQL SUM and persisted raw/source/revision counts asserted inside actual PostgreSQL tests."),
    "T10": (["tests/test_revision_snapshot.py"], COMMON + DOMAIN + IMPORT,
            "Pinned old revision replay, late links, equal semantic digests in separately migrated schemas.",
            "Corrupt/missing historical fact, wrong merchant and absent revision refused without latest fallback.",
            "Actual PostgreSQL current pointer, immutable historical view, rollback and isolated-schema assertions."),
}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv, cwd=BACKEND):
    result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=240, check=False)
    output = result.stdout + result.stderr
    print(output, flush=True)
    if result.returncode:
        raise RuntimeError("command failed: " + " ".join(argv))
    return {"command": " ".join(argv), "expected_exit": 0, "actual_exit": result.returncode,
            "output": output}


def psql(query):
    return run(["docker", "compose", "exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1",
                "-U", os.environ["POSTGRES_USER"], "-d", os.environ["POSTGRES_DB"], "-Atc", query], ROOT)


def write(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")


def main(out):
    if os.environ.get("APP_ENV") != "test" or os.environ.get("POSTGRES_DB") != "reconcileops_test":
        raise ValueError("disposable test database required")
    assert os.environ.get("LIVE_ENABLED") == "false"
    assert not git("status", "--porcelain", "--untracked-files=normal")
    head = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    out = out.resolve()
    assert not out.is_relative_to(ROOT)
    out.mkdir(parents=True, exist_ok=False)
    fresh = psql("SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name='alembic_version';")
    assert fresh["output"].strip() == "0", "fresh schema required"
    migration = [fresh, run([PY,"-m","alembic","upgrade","head"]),
                 run([PY,"-m","alembic","current"]), run([PY,"-m","alembic","check"])]
    inventory = psql("SELECT version_num FROM alembic_version; SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name;")
    assert inventory["output"].splitlines()[0] == "0008_reset_scope"
    migration.append(inventory)
    count_query = ("SELECT (SELECT count(*) FROM merchants), (SELECT count(*) FROM users),"
                   "(SELECT count(*) FROM processor_events), (SELECT count(*) FROM raw_import_rows),"
                   "(SELECT count(*) FROM dataset_revisions);")
    before = psql(count_query)
    assert before["output"].strip() == "0|0|0|0|0"
    for task,(tests,paths,positive,negative,db) in SPECS.items():
        commands = []
        if task == "T07":
            commands.extend(migration + [before])
        collect = run([PY,"-m","pytest","--collect-only","-q",*tests])
        nodes = [line for line in collect["output"].splitlines() if line.startswith("tests/") and "::" in line]
        assert nodes and len(nodes)==len(set(nodes))
        executed = run([PY,"-m","pytest","-vv","--color=no",*tests])
        passed = re.findall(r"^(tests/.*?)\s+PASSED\s+\[", executed["output"], re.M)
        assert len(passed)==len(nodes) and set(passed)==set(nodes)
        assert re.search(r"\b"+str(len(nodes))+r" passed\b",executed["output"])
        assert not re.search(r"\b\d+ (skipped|xfailed|xpassed|failed)\b",executed["output"])
        commands.extend([collect,executed])
        if task=="T07":
            after=psql(count_query)
            assert after["output"].strip()==before["output"].strip()
            commands.append(after)
        relevant=git("ls-files","--",*paths,*["backend/"+name for name in tests]).splitlines()
        assert all((ROOT/name).is_file() for name in relevant)
        evidence_name=task+"-financial-evidence.json"
        evidence={"task":task,"tested_sha":head,"tree":tree,"run_id":os.environ.get("GITHUB_RUN_ID"),
                  "commands":commands,"passed_node_ids":["backend/"+n for n in passed],
                  "control_scope":"Actual disposable PostgreSQL or pure parsing as indicated; no live inference."}
        write(out/evidence_name,evidence)
        receipt={"task_id":task,"plan_version":"2.2-A1","tested_sha":head,
                 "utc_timestamp":datetime.now(UTC).isoformat(),"mode":"REMOTE_EXACT_HEAD_REVALIDATION",
                 "verdict":"PASS","commands":[{k:v for k,v in c.items() if k!="output"} for c in commands],
                 "test_node_ids":evidence["passed_node_ids"],
                 "relevant_files":{name:digest(ROOT/name) for name in sorted(set(relevant))},
                 "evidence_files":{f"docs/receipts/{task}/{evidence_name}":digest(out/evidence_name)},
                 "positive_control":positive,"negative_control":negative,"independent_db_state_check":db,
                 "blockers":[],"limitations":["Prospective direct receipt; review raw output before ledger update.",
                    "Remote disposable CI does not satisfy local T01/T29/T39 or final human review."]}
        write(out/(task+"-prospective-receipt.json"),receipt)
        print(task,"prospective only",len(nodes),"passed",len(relevant),"relevant files",flush=True)
    assert not git("status","--porcelain","--untracked-files=normal")
    for path in sorted(out.iterdir()):
        raw=path.read_bytes()
        encoded=base64.b64encode(raw).decode()
        print(f"FINANCIAL_FILE {path.name} {len(raw)} {hashlib.sha256(raw).hexdigest()}")
        for index in range(0,len(encoded),1800):
            print(f"FINANCIAL_CHUNK {path.name} {index//1800:04d} {encoded[index:index+1800]}")
    print("FINANCIAL BATCH REVALIDATED; no ledger update")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    main(parser.parse_args().out)
