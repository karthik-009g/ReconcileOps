"""Independent raw ranking metrics check (no imports from evaluated package)."""
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path


def close(a,b):
    if a is None or b is None:
        assert a is b
    else:
        assert math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10),(a,b)


def verify(folder):
    report=json.loads((folder/"metrics.json").read_text())
    raw=folder/"raw.jsonl"
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==report["raw_sha256"]
    rows=[json.loads(s) for s in raw.read_text().splitlines()]
    pairs={(r["context_id"],r["note_key"],r["policy"]) for r in rows}
    assert len(pairs)==len(rows)
    base=None
    for policy,m in report["policies"].items():
        groups=defaultdict(list)
        for r in rows:
            if r["policy"]==policy:
                groups[r["context_id"]].append(r)
        population={(r["context_id"],r["note_key"],r["relevant"],r["in_pool"]) for g in groups.values() for r in g}
        if base is not None:
            assert population==base
        base=population
        assert len(groups)==m["contexts"]
        positives=[g for g in groups.values() if any(r["relevant"] for r in g)]
        assert len(positives)==m["positive_contexts"]
        assert len(groups)-len(positives)==m["no_positive_contexts"]
        n=len(positives)
        if n:
            close(sum(sum(r["relevant"] for r in g if r["rank"] is not None)/sum(r["relevant"] for r in g) for g in positives)/n,m["pool_recall"])
            close(sum(max((1/r["rank"] for r in g if r["relevant"] and r["rank"] is not None),default=0) for g in positives)/n,m["mrr"])
        for k in (1,3,5):
            retrieved=[[r for r in g if r["rank"] is not None and r["rank"]<=k] for g in positives]
            hits=[sum(r["relevant"] for r in g) for g in retrieved]
            result=m["budget"][str(k)]
            close(sum(hit/sum(r["relevant"] for r in original) for hit,original in zip(hits,positives))/n if n else None,result["recall"])
            close(sum(hit/len(found) if found else 0 for hit,found in zip(hits,retrieved))/n if n else None,result["precision"])
            close(sum(h>0 for h in hits)/n if n else None,result["success_fraction"])
        # Average precision computed using score thresholds, including tied groups.
        scores=defaultdict(list)
        for group in groups.values():
            ranked=[r for r in group if r["rank"] is not None]
            assert sorted(r["rank"] for r in ranked)==list(range(1,len(ranked)+1))
            for r in ranked:
                assert r["in_pool"]
                scores[r["score"]].append(r["relevant"])
        total=sum(sum(v) for v in scores.values())
        hit=count=0
        ap=0.
        for score in sorted(scores,reverse=True):
            current=scores[score]
            positive=sum(current)
            hit+=positive
            count+=len(current)
            if total:
                ap+=positive/total*hit/count
        close(ap if total else None,m["average_precision_scored_pool"])
        assert m["error_contexts"]==0
        print(policy,"raw ranking metrics independently verified",m["contexts"],"contexts")


if __name__=="__main__":
    verify(Path(sys.argv[1]))
