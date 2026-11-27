"""Train and select a navigation ranker using TRAIN and VALIDATION only."""
import json
import platform
import random
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.dataset import load_dataset
from app.ml.features import FEATURE_NAMES, HEURISTIC_WEIGHTS, heuristic
from app.ml.ranker import parse_model, sha

SEED=42
GRID=(HEURISTIC_WEIGHTS,(.15,.10,.45,.10,.10,-.05,-.05,0),
      (.25,.25,.25,.10,.10,-.10,-.05,0),(.15,.15,.35,.15,.05,-.05,-.05,-.05))
CS=(.1,1.,10.)
WEIGHTS=(None,"balanced")


def array(rows):
    return np.asarray([r.vector for r in rows],dtype=float),np.asarray([r.relevant for r in rows],dtype=int)


def metrics(rows,scores):
    grouped=defaultdict(list)
    for row,score in zip(rows,scores,strict=True):
        if not np.isfinite(score):
            raise ValueError("nonfinite score")
        grouped[row.context_id].append((row,float(score)))
    recalls=[]
    rr=[]
    for group in grouped.values():
        ordered=sorted(group,key=lambda x:(-x[1],x[0].note_key))
        positives=sum(r.relevant for r,_ in ordered)
        if positives:
            recalls.append(sum(r.relevant for r,_ in ordered[:3])/positives)
            rr.append(1/next(i for i,(r,_) in enumerate(ordered,1) if r.relevant))
    if not recalls:
        raise ValueError("no positive validation contexts")
    return {"recall_at_3":float(np.mean(recalls)),"mrr":float(np.mean(rr)),
            "average_precision":float(average_precision_score([r.relevant for r in rows],scores)),
            "positive_contexts":len(recalls),"no_positive_contexts":len(grouped)-len(recalls),
            "positive_rate":sum(r.relevant for r in rows)/len(rows)}


def criterion(row):
    return (row["validation"]["recall_at_3"],row["validation"]["mrr"])


def forest_model():
    return RandomForestClassifier(n_estimators=100,max_depth=5,min_samples_leaf=5,
        random_state=SEED,class_weight="balanced_subsample",n_jobs=1)


def logistic_model(c,weight):
    return Pipeline([("scale",StandardScaler()),("logistic",LogisticRegression(
        C=c,class_weight=weight,random_state=SEED,max_iter=1000,solver="lbfgs",penalty="l2"))])


def save_json(path,data):
    path.write_text(json.dumps(data,sort_keys=True,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def train(data: Path,out: Path):
    if out.exists() and any(out.iterdir()):
        raise ValueError("refuse overwrite of model artifact")
    train_rows=load_dataset(data,"TRAIN")
    val_rows=load_dataset(data,"VALIDATION")
    if {r.family_id for r in train_rows}&{r.family_id for r in val_rows}:
        raise ValueError("family overlap")
    x,y=array(train_rows)
    vx,vy=array(val_rows)
    results=[]
    for i,w in enumerate(GRID):
        results.append({"kind":"HEURISTIC","grid_index":i,"weights":list(w),
            "train":metrics(train_rows,[heuristic(r.vector,w) for r in train_rows]),
            "validation":metrics(val_rows,[heuristic(r.vector,w) for r in val_rows])})
    best_h=max(results,key=lambda r:(*criterion(r),-r["grid_index"]))
    fitted=[]
    for c in CS:
        for weight in WEIGHTS:
            model=logistic_model(c,weight).fit(x,y)
            row={"kind":"LOGISTIC","C":c,"class_weight":weight,
                "train":metrics(train_rows,model.predict_proba(x)[:,1]),
                "validation":metrics(val_rows,model.predict_proba(vx)[:,1])}
            results.append(row)
            fitted.append((row,model))
    best_l,selected=max(fitted,key=lambda pair:(*criterion(pair[0]),-pair[0]["C"],pair[0]["class_weight"] is None))
    forest=forest_model().fit(x,y)
    results.append({"kind":"FOREST","config":forest.get_params(),
        "train":metrics(train_rows,forest.predict_proba(x)[:,1]),
        "validation":metrics(val_rows,forest.predict_proba(vx)[:,1])})
    rng=random.Random(SEED)
    results.append({"kind":"RANDOM","seed":SEED,"train":metrics(train_rows,[rng.random() for _ in train_rows]),
                    "validation":metrics(val_rows,[rng.random() for _ in val_rows])})
    hv,lv=best_h["validation"],best_l["validation"]
    learned=lv["recall_at_3"]-hv["recall_at_3"]>=.03 and lv["mrr"]>=hv["mrr"]
    policy="LEARNED" if learned else "HEURISTIC"
    scaler=selected.named_steps["scale"]
    logistic=selected.named_steps["logistic"]
    model_data={"schema_version":1,"features":list(FEATURE_NAMES),"mean":scaler.mean_.tolist(),
        "scale":scaler.scale_.tolist(),"coefficients":logistic.coef_[0].tolist(),
        "intercept":float(logistic.intercept_[0]),"heuristic_weights":best_h["weights"],"policy":policy}
    exported=parse_model(model_data)
    parity=max(abs(exported.learned(r.vector)-float(p)) for r,p in
               zip(val_rows,selected.predict_proba(vx)[:,1],strict=True))
    if parity>1e-8:
        raise ValueError("sklearn export parity failed")
    out.mkdir(parents=True,exist_ok=True)
    save_json(out/"ranker.json",model_data)
    save_json(out/"validation.json",{"results":results,"selected_logistic":best_l,
        "selected_heuristic":best_h,"selected_policy":policy,"parity_max_abs":parity})
    # Preserve raw validation ranks and concrete mistakes, not just headline metrics.
    groups=defaultdict(list)
    for r in val_rows:
        groups[r.context_id].append(r)
    errors=[]
    with (out/"validation-ranks.jsonl").open("w",encoding="utf-8") as stream:
        for cid,group in sorted(groups.items()):
            for name,score in (("HEURISTIC",lambda r:heuristic(r.vector,tuple(best_h["weights"]))),
                               ("LOGISTIC",lambda r:exported.learned(r.vector))):
                ordered=sorted(group,key=lambda r:(-score(r),r.note_key))
                for i,row in enumerate(ordered,1):
                    item={"context_id":cid,"family_id":row.family_id,"note_key":row.note_key,
                          "policy":name,"rank":i,"relevant":row.relevant,"score":score(row)}
                    stream.write(json.dumps(item,sort_keys=True,allow_nan=False)+"\n")
                    if (i<=3 and not row.relevant) or (i>3 and row.relevant):
                        errors.append(item)
    save_json(out/"validation-errors.json",errors)
    manifest={"schema_version":1,"model_version":"ranker-v1","created_at":datetime.now(UTC).isoformat(),
        "data_manifest_sha256":sha(data/"manifest.json"),"split_sha256":sha(data/"splits.json"),
        "feature_schema_sha256":sha(Path(__file__).with_name("feature_schema.json")),
        "code_sha256":{name:sha(Path(__file__).with_name(name)) for name in ("train.py","features.py","dataset.py","ranker.py")},
        "ranker_sha256":sha(out/"ranker.json"),"selected_policy":policy,
        "python":platform.python_version(),"numpy":np.__version__,"sklearn":sklearn.__version__,
        "seed":SEED,"logistic_config":best_l,"heuristic_config":best_h,
        "selection_reason":"Validation Recall@3 gain >=0.03 and MRR nondecrease required; otherwise heuristic",
        "test_used_for_selection":False,"score_type":"navigation relevance ranking, not financial correctness",
        "report_sha256":{name:sha(out/name) for name in ("validation.json","validation-ranks.jsonl","validation-errors.json")}}
    save_json(out/"manifest.json",manifest)
    print(json.dumps({"selected_policy":policy,"heuristic":hv,"logistic":lv,"parity_max_abs":parity,
                      "manifest_sha256":sha(out/"manifest.json"),"errors":len(errors)},sort_keys=True))
    return manifest
