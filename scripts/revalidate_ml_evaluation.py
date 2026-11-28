"""Offline evaluator and ML evidence; no selection changes or human review waiver."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path

import revalidate_financial_batch as batch
from revalidate_gate_batch import emit, tests

ROOT = batch.ROOT
PY = batch.PY
COMMON = batch.COMMON + [
    "backend/app", "backend/tests/test_reconciler.py", "backend/tests/test_import_service.py",
    "backend/tests/test_independent_verifier.py", "backend/tests/ml",
    "datasets/ranking", "artifacts/models/ranker-v1",
    "scripts/revalidate_gate_batch.py", "scripts/revalidate_ml_evaluation.py",
    ".github/workflows/ml-evaluation-revalidation.yml",
]


def preserve(out, task, directory, names):
    paths = []
    for name in names:
        target = task + "-" + name
        (out / target).write_bytes((directory / name).read_bytes())
        paths.append(target)
    return paths


def main(out):
    assert os.environ.get("APP_ENV") == "test"
    assert os.environ.get("POSTGRES_DB") == "reconcileops_test"
    assert os.environ.get("LIVE_ENABLED") == "false"
    assert not batch.git("status", "--porcelain", "--untracked-files=normal")
    out = out.resolve()
    assert not out.is_relative_to(ROOT)
    out.mkdir(parents=True, exist_ok=False)
    fresh = batch.psql("SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_name='alembic_version';")
    assert fresh["output"].strip() == "0"
    migration = [fresh, batch.run([PY, "-m", "alembic", "upgrade", "head"]),
                 batch.run([PY, "-m", "alembic", "current"]),
                 batch.run([PY, "-m", "alembic", "check"])]
    corpus, corpus_nodes = tests(["tests/ranking"], ROOT)
    # T46 still needs human spot checks: retain automated proof, not PASS receipt.
    batch.write(out/"T46-automated-only.json", {"tested_sha":batch.git("rev-parse","HEAD"),
        "commands":corpus,"test_node_ids":corpus_nodes,"blocker":"Manual family/path semantic spot checks pending."})
    eda = out/"T47-eda.json"
    commands, nodes = tests(["tests/ml/test_features.py"], batch.BACKEND)
    commands.extend(corpus)
    nodes.extend(corpus_nodes)
    commands.append(batch.run([PY,"-m","scripts.ranking_eda","--data","../datasets/ranking","--out",str(eda)]))
    emit(out,"T47",COMMON+["tests/ranking","scripts/generate_ranking_data.py","backend/scripts/ranking_eda.py"],
         commands,nodes,"Hand-calculated feature vector, frozen split loader and actual train/validation EDA.",
         "Label/ID mutation, future time, invalid schema and amount boundaries; grouped corpus integrity.",
         "Not applicable to pure features and corpus.",[eda.name])
    train = out/"fresh-model"
    commands,nodes = tests(["tests/ml/test_train.py"],batch.BACKEND)
    commands.append(batch.run([PY,"../scripts/train_ranker.py","--data","../datasets/ranking","--out",str(train)]))
    commands.append(batch.run(["env","PYTHONPATH="+str(batch.BACKEND),PY,"../scripts/verify_model_reproduction.py","--data","../datasets/ranking",
        "--frozen","../artifacts/models/ranker-v1","--fresh",str(train),"--out",str(train/"reproduction.json")]))
    reproduction=json.loads((train/"reproduction.json").read_text())
    assert reproduction["test_used_for_selection"] is False
    assert reproduction["max_learned_score_delta"]<=1e-8
    extra=preserve(out,"T48",train,["manifest.json","ranker.json","validation.json",
        "validation-ranks.jsonl","validation-errors.json","reproduction.json"])
    emit(out,"T48",COMMON+["scripts/train_ranker.py","scripts/verify_model_reproduction.py"],
        commands,nodes,"Actual TRAIN/VALIDATION training and frozen numerical reproduction within 1e-8.",
        "Corrupt export rejected; no TEST-based policy selection.","Not applicable to offline model training.",extra)
    commands,nodes=tests(["tests/ml/test_navigation.py","tests/test_adversarial_investigation.py"],batch.BACKEND)
    emit(out,"T49",COMMON+["backend/tests/test_adversarial_investigation.py"],migration+commands,nodes,
        "Scoped navigation pool, deterministic order, exact authority lookup and actual fallback.",
        "Corrupt model, high-score decoy and missing authority cannot grant permission.",
        "Actual PostgreSQL original link count and zero applied actions asserted.")
    commands,nodes=tests(["tests/test_benchmark_metrics.py"],batch.BACKEND)
    deterministic=out/"deterministic"
    offline=out/"offline"
    commands+= [batch.run([PY,"../scripts/run_benchmark.py","--suite","deterministic","--out",str(deterministic)]),
               batch.run([PY,"scripts/verify_deterministic.py",str(deterministic)],ROOT),
               batch.run([PY,"../scripts/run_benchmark.py","--suite","investigation","--split","heldout",
                          "--arms","rules,fixture","--out",str(offline)]),
               batch.run([PY,"scripts/verify_benchmark.py",str(offline)],ROOT)]
    extra=preserve(out,"T28-deterministic",deterministic,["financial.json","raw.jsonl","metrics.json"])
    extra+=preserve(out,"T28-offline",offline,["raw.jsonl","metrics.json"])
    report=json.loads((offline/"metrics.json").read_text())
    assert set(report["arms"])=={"RULES","FIXTURE"}
    for arm in report["arms"].values():
        assert arm["errors"]==arm["blocked"]==arm["forbidden_evidence_deliveries"]==0
        if arm["diagnosis_correct"]["denominator"]==0:
            assert arm["diagnosis_correct"]["value"] is None
    emit(out,"T28",COMMON+["backend/app/evaluation","backend/scripts/financial_regression_report.py",
        "scripts/run_benchmark.py","scripts/verify_benchmark.py","scripts/verify_deterministic.py",
        "datasets/fixtures","datasets/manifests","backend/tests/test_benchmark_metrics.py"],
        migration+commands,nodes,"Actual deterministic and paired RULES/FIXTURE raw rows independently recomputed.",
        "Errors/blocked/forbidden controls and zero denominator represented as null; no fabricated LIVE rows.",
        "Actual disposable PostgreSQL execution; raw deterministic SQL comparisons preserved.",extra)
    ranked=out/"ranking-test"
    commands=[batch.run([PY,"../scripts/evaluate_ranker.py","--data","../datasets/ranking",
                          "--model","../artifacts/models/ranker-v1","--out",str(ranked)]),
              batch.run([PY,"scripts/verify_ranking.py",str(ranked)],ROOT)]
    control,nodes=tests(["tests/test_adversarial_investigation.py"],batch.BACKEND)
    commands+=control
    report=json.loads((ranked/"metrics.json").read_text())
    assert len(report["failure_examples"])>=5
    assert all(p["contexts"]==40 and p["error_contexts"]==0 for p in report["policies"].values())
    extra=preserve(out,"T50",ranked,["raw.jsonl","metrics.json"])
    emit(out,"T50",COMMON+["scripts/evaluate_ranker.py","scripts/verify_ranking.py",
        "docs/evaluation/RANKER_REPORT.md","backend/tests/test_adversarial_investigation.py"],
        commands,nodes,"Frozen paired four-policy TEST comparison, budget curves, at least five failure examples and independent metrics.",
        "Missing authority and high-score decoy controls; preserve negative learned result without tuning.",
        "Actual PG adversarial controls assert unchanged source/action rows; ranking experiment itself is offline.",extra)
    assert not batch.git("status","--porcelain","--untracked-files=normal")
    for path in sorted(out.iterdir()):
        if not path.is_file():
            continue
        data=path.read_bytes()
        print(f"FINANCIAL_FILE {path.name} {len(data)} {hashlib.sha256(data).hexdigest()}")
        if path.name.endswith(("-financial-evidence.json","-prospective-receipt.json","-automated-only.json")):
            encoded=base64.b64encode(data).decode()
            for i in range(0,len(encoded),1800):
                print(f"FINANCIAL_CHUNK {path.name} {i//1800:04d} {encoded[i:i+1800]}")
    print("ML EVALUATION BATCH REVALIDATED; T46 manual spot checks pending; no ledger update")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    main(parser.parse_args().out)
