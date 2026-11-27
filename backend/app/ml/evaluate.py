"""Frozen TEST-only ranking comparison. No selection or model artifact writes."""
import json
import math
import random
from collections import defaultdict
from statistics import mean
from time import perf_counter

from sklearn.metrics import average_precision_score

from app.ml.dataset import load_dataset
from app.ml.features import heuristic
from app.ml.navigation import MODEL_DIGEST, POOL_LIMIT
from app.ml.ranker import load_ranker, sha
from app.ml.train import SEED, array, forest_model

POLICIES=("HEURISTIC","LOGISTIC","FOREST","RANDOM")
KS=(1,3,5)


def ratio(n,d):
    return n/d if d else None


def metrics(rows):
    groups=defaultdict(list)
    for row in rows:
        groups[row["context_id"]].append(row)
    positive=[]
    no_positive=[]
    for cid,group in groups.items():
        ordered=sorted((r for r in group if r["rank"] is not None),key=lambda r:r["rank"])
        positives=sum(r["relevant"] for r in group)
        if positives:
            positive.append((positives,ordered))
        else:
            no_positive.append({"context_id":cid,"top_score":ordered[0]["score"] if ordered else None,
                                "inspected":len(ordered)})
    result={"contexts":len(groups),"positive_contexts":len(positive),"no_positive_contexts":len(no_positive),
            "pairs":len(rows),"positive_rate":ratio(sum(r["relevant"] for r in rows),len(rows)),
            "error_contexts":sum(any(r["error"] for r in group) for group in groups.values()),
            "pool_recall":mean(sum(r["relevant"] for r in order)/n for n,order in positive) if positive else None,
            "no_positive":no_positive}
    rr=[1/next(r["rank"] for r in order if r["relevant"]) if any(r["relevant"] for r in order) else 0.
        for _,order in positive]
    result["mrr"]=mean(rr) if rr else None
    scored=[r for r in rows if r["score"] is not None]
    result["average_precision_scored_pool"]=float(average_precision_score(
        [r["relevant"] for r in scored],[r["score"] for r in scored])) if any(r["relevant"] for r in scored) else None
    result["budget"]={}
    for k in KS:
        successes=[next(r["rank"] for r in order[:k] if r["relevant"]) for _,order in positive
                   if any(r["relevant"] for r in order[:k])]
        result["budget"][str(k)]={"recall":mean(sum(r["relevant"] for r in order[:k])/n for n,order in positive) if positive else None,
             "precision":mean(sum(r["relevant"] for r in order[:k])/len(order[:k]) if order[:k] else 0. for _,order in positive) if positive else None,
             "success_fraction":ratio(len(successes),len(positive)),
             "mean_inspections_among_success":mean(successes) if successes else None,
             "censored_failures":len(positive)-len(successes)}
    return result


def evaluate(data,model_dir,out):
    if out.exists() and any(out.iterdir()):
        raise ValueError("refuse overwrite")
    manifest=json.loads((model_dir/"manifest.json").read_text())
    if manifest["data_manifest_sha256"]!=sha(data/"manifest.json") or manifest["split_sha256"]!=sha(data/"splits.json"):
        raise ValueError("model and corpus mismatch")
    model=load_ranker(model_dir,MODEL_DIGEST)
    training=load_dataset(data,"TRAIN")
    testing=load_dataset(data,"TEST")
    if {r.family_id for r in training}&{r.family_id for r in testing}:
        raise ValueError("family leakage")
    x,y=array(training)
    # Forest is a fixed offline comparator, not a runtime deserialized model.
    forest=forest_model().fit(x,y)
    groups=defaultdict(list)
    for row in testing:
        groups[row.context_id].append(row)
    rows=[]
    for cid,group in sorted(groups.items()):
        ordered=sorted(group,key=lambda r:r.note_key)
        pool=ordered[:POOL_LIMIT]
        rng=random.Random(f"{SEED}:{cid}")
        random_scores={r.note_key:rng.random() for r in pool}
        for policy in POLICIES:
            started=perf_counter()
            scores={}
            error=None
            try:
                if policy=="FOREST":
                    scores=dict(zip((r.note_key for r in pool),map(float,forest.predict_proba(
                        [r.vector for r in pool])[:,1]),strict=True))
                else:
                    for r in pool:
                        scores[r.note_key]=(heuristic(r.vector,model.weights) if policy=="HEURISTIC" else
                                            model.learned(r.vector) if policy=="LOGISTIC" else random_scores[r.note_key])
                if not all(math.isfinite(s) for s in scores.values()):
                    raise ValueError("nonfinite")
            except (ValueError,TypeError,OverflowError) as exc:
                scores={}
                error=type(exc).__name__
            ranked=sorted(scores,key=lambda key:(-scores[key],key))
            ranks={key:i for i,key in enumerate(ranked,1)}
            elapsed=round((perf_counter()-started)*1000,3)
            for r in ordered:
                rows.append({"context_id":cid,"family_id":r.family_id,"split":"TEST","note_key":r.note_key,
                    "policy":policy,"relevant":r.relevant,"score":scores.get(r.note_key),"rank":ranks.get(r.note_key),
                    "in_pool":r in pool,"pool_limit":POOL_LIMIT,"error":error,"elapsed_ms":elapsed,
                    "model_manifest_sha256":MODEL_DIGEST,"dataset_manifest_sha256":manifest["data_manifest_sha256"]})
    out.mkdir(parents=True,exist_ok=True)
    raw=out/"raw.jsonl"
    raw.write_text("".join(json.dumps(r,sort_keys=True,allow_nan=False)+"\n" for r in rows))
    readback=[json.loads(line) for line in raw.read_text().splitlines()]
    report={"mode":"FROZEN_SYNTHETIC_TEST","selected_runtime_policy":model.policy,"raw_sha256":sha(raw),
        "label_sha256":sha(data/"labels.jsonl"),"model_manifest_sha256":MODEL_DIGEST,"policies":{},
        "limitations":["Forest refit on TRAIN only with fixed configuration; no TEST tuning.",
                       "Precision is macro over positive contexts using actual delivered count.",
                       "AP computed on scored candidate pool; errors and out-of-pool positives penalize recall/MRR.",
                       "Synthetic navigation relevance only, not financial authority."]}
    for policy in POLICIES:
        selected=[r for r in readback if r["policy"]==policy]
        report["policies"][policy]=metrics(selected)|{"families":{fam:metrics([r for r in selected if r["family_id"]==fam])
            for fam in sorted({r["family_id"] for r in selected})}}
    failures=[]
    for cid in sorted(groups):
        for policy in ("HEURISTIC","LOGISTIC"):
            context=[r for r in readback if r["context_id"]==cid and r["policy"]==policy]
            missed=[r["note_key"] for r in context if r["relevant"] and (r["rank"] is None or r["rank"]>3)]
            if missed:
                failures.append({"context_id":cid,"family_id":context[0]["family_id"],"policy":policy,
                    "missed_relevant":missed,"top3":[r for r in sorted((r for r in context if r["rank"] is not None),
                        key=lambda r:r["rank"])[:3]],"analysis":"Relevant navigation lead was not delivered within three inspections."})
    report["failure_examples"]=failures[:10]
    (out/"metrics.json").write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps({p:{k:v for k,v in report["policies"][p].items() if k in
        {"contexts","positive_contexts","no_positive_contexts","mrr","pool_recall","budget","average_precision_scored_pool","error_contexts"}}
        for p in POLICIES},sort_keys=True))
    return report
