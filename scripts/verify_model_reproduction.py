"""Compare fresh TRAIN/VALIDATION export against frozen model, without TEST selection.

Timestamp and platform-dependent floating-point representation need not be
byte-identical. The original frozen manifest and payload remain immutable.
"""
import argparse
import json
import math
from pathlib import Path

from app.ml.dataset import load_dataset
from app.ml.navigation import MODEL_DIGEST
from app.ml.ranker import load_ranker, sha


def verify(data, frozen, fresh, output):
    original=load_ranker(frozen,MODEL_DIGEST)
    fresh_digest=sha(fresh/"manifest.json")
    reproduced=load_ranker(fresh,fresh_digest)
    old=json.loads((frozen/"manifest.json").read_text())
    new=json.loads((fresh/"manifest.json").read_text())
    for key in ("schema_version","model_version","data_manifest_sha256","split_sha256",
                "feature_schema_sha256","code_sha256","seed","selected_policy",
                "test_used_for_selection","numpy","sklearn","python"):
        if old[key]!=new[key]:
            raise ValueError("reproduction metadata mismatch: "+key)
    if new["test_used_for_selection"] is not False:
        raise ValueError("TEST selection is prohibited")
    if old["logistic_config"]["C"]!=new["logistic_config"]["C"] or old["logistic_config"]["class_weight"]!=new["logistic_config"]["class_weight"]:
        raise ValueError("logistic selection changed")
    if old["heuristic_config"]["grid_index"]!=new["heuristic_config"]["grid_index"]:
        raise ValueError("heuristic selection changed")
    if original.policy!=reproduced.policy:
        raise ValueError("runtime policy changed")
    parameters=0
    for field in ("mean","scale","coefficients","weights","intercept"):
        a,b=getattr(original,field),getattr(reproduced,field)
        pairs=zip(a,b,strict=True) if isinstance(a,tuple) else [(a,b)]
        for x,y in pairs:
            if not math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-8):
                raise ValueError("numerical reproduction mismatch: "+field)
            parameters+=1
    for manifest,folder in ((old,frozen),(new,fresh)):
        for name,digest in manifest["report_sha256"].items():
            if sha(folder/name)!=digest:
                raise ValueError("report integrity mismatch")
    rows=load_dataset(data,"TRAIN")+load_dataset(data,"VALIDATION")
    drift=max(abs(original.learned(r.vector)-reproduced.learned(r.vector)) for r in rows)
    if drift>1e-8:
        raise ValueError("score reproduction mismatch")
    report={"frozen_manifest_sha256":MODEL_DIGEST,"retrained_manifest_sha256":fresh_digest,
        "frozen_ranker_sha256":old["ranker_sha256"],"retrained_ranker_sha256":new["ranker_sha256"],
        "parameter_count":parameters,"train_validation_pairs":len(rows),"max_learned_score_delta":drift,
        "selected_policy":original.policy,"test_used_for_selection":False,
        "byte_identical_ranker":old["ranker_sha256"]==new["ranker_sha256"],
        "criterion":"all parameters and scores reproduce within 1e-8; frozen file digests checked separately"}
    output.write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print("Frozen model numerical reproduction PASS",json.dumps(report,sort_keys=True))
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--frozen",type=Path,required=True)
    parser.add_argument("--fresh",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    verify(args.data,args.frozen,args.fresh,args.out)
