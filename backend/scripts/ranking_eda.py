"""Pre-training EDA; report train/validation only, no test-based selection."""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from app.ml.dataset import load_dataset
from app.ml.features import FEATURE_NAMES


def report(root):
    result={}
    for split in ("TRAIN","VALIDATION"):
        rows=load_dataset(root,split)
        vectors=np.array([r.vector for r in rows],dtype=float)
        labels=np.array([r.relevant for r in rows],dtype=int)
        positive_contexts={r.context_id for r in rows if r.relevant}
        counts=Counter(r.family_id for r in rows)
        result[split]={"pairs":len(rows),"contexts":len({r.context_id for r in rows}),
            "positives":int(labels.sum()),"positive_rate":float(labels.mean()),
            "positive_contexts":len(positive_contexts),"family_pair_counts":dict(counts),
            "features":{name:{"min":float(vectors[:,i].min()),"max":float(vectors[:,i].max()),
                              "mean":float(vectors[:,i].mean()),"std":float(vectors[:,i].std()),
                              "positive_mean":float(vectors[labels==1,i].mean()),
                              "negative_mean":float(vectors[labels==0,i].mean())}
                        for i,name in enumerate(FEATURE_NAMES)}}
    return {"schema_version":1,"feature_names":list(FEATURE_NAMES),
            "TEST":"Deferred to frozen evaluation; no TEST outcome/feature selection.",
            "splits":result}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report(args.data),sort_keys=True,indent=2)+"\n")
    print(args.out)
