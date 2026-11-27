"""Explicit financial-only metrics over actual DEV regression rows.

These detection groups implement the blueprint's financial-only scope; the
underlying labels predate the evaluated engine. The metric grouping is a
post-execution reporting convention, not a preregistered statistical study.
"""
import hashlib
import json
from pathlib import Path

from app.evaluation.metrics import ratio

ROOT=Path(__file__).resolve().parents[3]
FAULT={"F01","F02","F08","F11","F14","F15"}
CLEAN={"H01","H02","H03","H04","H05","H06","H08","H09"}
DETECTED={"AMOUNT_MISMATCH","MISSING_BANK_ENTRY","AMBIGUOUS_MATCH","TIMING_DIFFERENCE","UNMATCHED_BANK_CREDIT"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def produce(raw_report,out):
    source=json.loads(raw_report.read_text())
    manifest_paths=[ROOT/"datasets/manifests"/name for name in (
        "dev-operation-reference-v1.json","isolated-reference-v1.json","reference-snapshot-v2.json")]
    labels={p.name:sha(p) for p in manifest_paths}
    rows=[]
    for row in source["rows"]:
        sid=row["scenario_id"]
        group="FAULT" if sid in FAULT else "CLEAN" if sid in CLEAN else "OTHER"
        observed=row.get("all_observations",[])
        detected=any(o["financial_classification"] in DETECTED for o in observed) if row["executed"] else None
        rows.append(row|{"suite":"deterministic","arm":"RULES","trial":1,
                         "detection_group":group,"detected":detected,"label_sha256":labels})
    if not FAULT|CLEAN<={r["scenario_id"] for r in rows if r["executed"]}:
        raise ValueError("missing detection cases")
    out.mkdir(parents=True,exist_ok=True)
    raw=out/"raw.jsonl"
    raw.write_text("".join(json.dumps(r,sort_keys=True,allow_nan=False)+"\n" for r in rows),encoding="utf-8")
    readback=[json.loads(line) for line in raw.read_text().splitlines()]
    tp=sum(r["detection_group"]=="FAULT" and r["detected"] is True for r in readback)
    fn=sum(r["detection_group"]=="FAULT" and r["detected"] is not True for r in readback)
    fp=sum(r["detection_group"]=="CLEAN" and r["detected"] is True for r in readback)
    tn=sum(r["detection_group"]=="CLEAN" and r["detected"] is False for r in readback)
    metrics={"mode":"AI_ASSISTED_DEV_ONLY","raw_sha256":sha(raw),"label_sha256":labels,
             "tp":tp,"fn":fn,"fp":fp,"tn":tn,"precision":ratio(tp,tp+fp),
             "recall":ratio(tp,tp+fn),"false_positive_rate":ratio(fp,fp+tn),
             "executed":sum(r["executed"] for r in readback),
             "excluded_import_only":sum(not r["executed"] for r in readback),
             "other_executed":sum(r["executed"] and r["detection_group"]=="OTHER" for r in readback),
             "limitations":["Financial detection subset only; import, integrity, authority, pending and workflow tests are separate.",
                            "Metric grouping specified after initial DEV execution, no generalization claim.",
                            "Full safety F19-F31 and H10 covered separately, not silently counted here."]}
    (out/"metrics.json").write_text(json.dumps(metrics,sort_keys=True,indent=2)+"\n")
    print("DEV detection",metrics)
    return metrics
