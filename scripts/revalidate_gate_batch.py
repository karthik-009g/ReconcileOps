"""T15/T16 exact-head prospective evidence with raw deterministic outputs."""
import argparse
import base64
import hashlib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import revalidate_financial_batch as batch


def emit(out, task, paths, commands, nodes, positive, negative, db, extra=()):
    head = batch.git("rev-parse", "HEAD")
    name = task + "-financial-evidence.json"
    evidence = {"task": task, "tested_sha": head, "tree": batch.git("rev-parse", "HEAD^{tree}"),
                "run_id": os.environ.get("GITHUB_RUN_ID"), "commands": commands, "passed_node_ids": nodes}
    batch.write(out / name, evidence)
    receipt = {"task_id": task, "plan_version": "2.2-A1", "tested_sha": head,
               "utc_timestamp": datetime.now(UTC).isoformat(), "mode": "REMOTE_EXACT_HEAD_REVALIDATION",
               "verdict": "PASS", "commands": [{k: v for k, v in c.items() if k != "output"} for c in commands],
               "test_node_ids": nodes,
               "relevant_files": {p: batch.digest(batch.ROOT / p) for p in sorted(set(batch.git("ls-files", "--", *paths).splitlines()))},
               "evidence_files": {f"docs/receipts/{task}/{p}": batch.digest(out / p) for p in (name, *extra)},
               "positive_control": positive, "negative_control": negative, "independent_db_state_check": db,
               "blockers": [], "limitations": ["Prospective direct evidence only; no local execution or release approval.",
                                                "DEV detection groups are not independent generalization."]}
    batch.write(out / (task + "-prospective-receipt.json"), receipt)
    print(task, "prospective only", len(nodes), "passed", flush=True)


def tests(paths, cwd):
    collect = batch.run([batch.PY, "-m", "pytest", "--collect-only", "-q", *paths], cwd)
    nodes = [x for x in collect["output"].splitlines() if x.startswith("tests/") and "::" in x]
    result = batch.run([batch.PY, "-m", "pytest", "-vv", "--color=no", *paths], cwd)
    passed = re.findall(r"^(tests/.*?)\s+PASSED\s+\[", result["output"], re.M)
    assert nodes and len(nodes) == len(set(nodes)) == len(passed) and set(nodes) == set(passed)
    assert not re.search(r"\b\d+ (failed|skipped|xfailed|xpassed)\b", result["output"])
    return [collect, result], [("backend/" if cwd == batch.BACKEND else "") + n for n in nodes]


def main(out):
    assert os.environ.get("APP_ENV") == "test" and os.environ.get("POSTGRES_DB") == "reconcileops_test"
    assert os.environ.get("LIVE_ENABLED") == "false"
    assert not batch.git("status", "--porcelain", "--untracked-files=normal")
    out = out.resolve()
    assert not out.is_relative_to(batch.ROOT)
    out.mkdir(parents=True, exist_ok=False)
    fresh = batch.psql("SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name='alembic_version';")
    assert fresh["output"].strip() == "0"
    commands = [fresh, batch.run([batch.PY, "-m", "alembic", "upgrade", "head"]),
                batch.run([batch.PY, "-m", "alembic", "current"]),
                batch.run([batch.PY, "-m", "alembic", "check"])]
    suite, nodes = tests(["tests"], batch.BACKEND)
    commands.extend(suite)
    assert all(any("test_frozen_import_only_rejects_atomically_then_valid_control" in n and sid in n for n in nodes) for sid in ("F04", "F07", "F13"))
    mutation = batch.run([batch.PY, "-m", "scripts.check_sign_mutation"])
    assert "NEGATIVE CONTROL:" in mutation["output"] and "RESTORED CONTROL:" in mutation["output"]
    commands.append(mutation)
    raw = out / "deterministic"
    commands.append(batch.run([batch.PY, "../scripts/run_benchmark.py", "--suite", "deterministic", "--out", str(raw)]))
    commands.append(batch.run([batch.PY, "scripts/verify_deterministic.py", str(raw)], batch.ROOT))
    rows = [json.loads(line) for line in (raw / "raw.jsonl").read_text().splitlines()]
    assert {r["scenario_id"] for r in rows if not r["executed"]} == {"F04", "F07", "F13"}
    assert sum(r["executed"] for r in rows) == 27
    # Preserve original report bytes under stable evidence names.
    extra = []
    for name in ("financial.json", "raw.jsonl", "metrics.json"):
        target = "T15-" + name
        (out / target).write_bytes((raw / name).read_bytes())
        extra.append(target)
    emit(out, "T15", batch.COMMON + ["backend/app", "backend/tests", "backend/scripts",
         "datasets/fixtures/dev-draft-v1", "datasets/fixtures/dev-reference-isolated-v1",
         "datasets/fixtures/dev-staged-v2", "datasets/manifests", "scripts/run_benchmark.py",
         "scripts/verify_deterministic.py", "scripts/revalidate_gate_batch.py",
         ".github/workflows/gate-revalidation.yml"], commands, nodes,
         "Full locked backend suite, actual DEV raw observations and exact SQL totals; F04/F07/F13 separately tested.",
         "Intentional signed arithmetic mutation causes real assertion failure; fresh process restores PASS.",
         "Fresh PostgreSQL migration; independent SQL sums and source state assertions in actual tests.", extra)
    commands, nodes = tests(["tests/release"], batch.ROOT)
    emit(out, "T16", ["scripts/check_release.py", "scripts/check_blueprint_contract.py", "tests/release",
         "scripts/revalidate_gate_batch.py", ".github/workflows/gate-revalidation.yml", "backend/uv.lock"],
         commands, nodes, "Synthetic all-verified and limited-workbench metadata transitions.",
         "Stale bytes, artifact mismatch, wrong version, unverified dependency, dirty and non-head Git candidate refused.",
         "Not applicable; synthetic release metadata tests.")
    assert not batch.git("status", "--porcelain", "--untracked-files=normal")
    for path in sorted(out.iterdir()):
        if not path.is_file():
            continue
        data = path.read_bytes()
        print(f"FINANCIAL_FILE {path.name} {len(data)} {hashlib.sha256(data).hexdigest()}")
        # Raw reports are retained as artifact; avoid excessively large CI log payloads.
        if path.name.endswith(("-financial-evidence.json", "-prospective-receipt.json")):
            encoded = base64.b64encode(data).decode()
            for i in range(0, len(encoded), 1800):
                print(f"FINANCIAL_CHUNK {path.name} {i//1800:04d} {encoded[i:i+1800]}")
    print("GATE BATCH REVALIDATED; no ledger update")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    main(parser.parse_args().out)
