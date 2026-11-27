"""Read-only ranked note navigation, bound to frozen runtime policy."""
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.domain.canonical import canonical_digest
from app.domain.money import minor_string
from app.ml.features import FeatureContext, FeatureNote, features, heuristic
from app.ml.ranker import Ranker, load_ranker

MODEL_PATH=Path(__file__).resolve().parents[3]/"artifacts/models/ranker-v1"
MODEL_DIGEST="673598f1525ec949112e954c22cf193ce31bb1e0ad1c0546a9acc8d3b74aa1c2"
POOL_LIMIT=200
VERSION="navigation-v1"


@dataclass(frozen=True)
class NavigationPolicy:
    model: Ranker | None
    model_digest: str | None
    fallback_reason: str | None

    @property
    def selected(self):
        return self.model.policy if self.model is not None else "HEURISTIC"


def configured_policy(directory=MODEL_PATH,expected=MODEL_DIGEST):
    try:
        return NavigationPolicy(load_ranker(directory,expected),expected,None)
    except (OSError,ValueError,KeyError,TypeError):
        return NavigationPolicy(None,None,"MODEL_UNAVAILABLE_OR_INVALID")


def context(scope,query):
    banks=[r.payload for r in scope.records.values() if r.source_type=="BANK"]
    payout=scope.records.get(scope.case_key)
    refs={scope.case_key.split(":",1)[1]}|{r["bank_reference"] for r in banks}
    if payout is not None and payout.source_type=="PAYOUTS":
        refs.add(payout.payload["settlement_batch_id"])
    linked=[scope.records[k].payload for k in scope.linked_events]
    refs.update(r["source_reference"] for r in linked)
    # Do not include unlinked candidate attributes, mapping authority or labels.
    amount=scope.observation.difference_minor
    return FeatureContext(" ".join(r["description"] for r in banks),tuple(sorted(refs)),
        tuple(sorted({r["event_type"] for r in linked})),query,
        minor_string(amount) if amount is not None else None,scope.as_of)


def rank_notes(scope,query,records,policy):
    """Same deterministic candidate ceiling for all policies; no truth inference."""
    ordered=sorted(records,key=lambda r:r.stable_key)
    pool=ordered[:POOL_LIMIT]
    if any(r.payload.get("kind")!="NOTE" for r in pool):
        raise ValueError("navigation accepts NOTE only")
    ctx=context(scope,query)
    selected=policy.selected
    fallback=policy.fallback_reason
    scores={}
    try:
        for row in pool:
            note=FeatureNote(row.payload["text"],datetime.fromisoformat(row.payload["observed_at"]))
            vec=features(ctx,note)
            score=policy.model.score(vec) if policy.model is not None else heuristic(vec)
            if not math.isfinite(score):
                raise ValueError("nonfinite navigation score")
            scores[row.stable_key]=score
    except (ValueError,TypeError,KeyError,OverflowError):
        # Preserve pool and explicit fallback. Invalid features do not acquire
        # invented zero scores; such records use deterministic unscored order.
        selected="HEURISTIC"
        fallback="RANKER_OR_FEATURE_FAILURE"
        scores={}
        for row in pool:
            try:
                score=heuristic(features(ctx,FeatureNote(row.payload["text"],
                    datetime.fromisoformat(row.payload["observed_at"]))))
                if math.isfinite(score):
                    scores[row.stable_key]=score
            except (ValueError,TypeError,KeyError,OverflowError):
                continue
    ranked=sorted(pool,key=lambda r:(r.stable_key not in scores,-scores.get(r.stable_key,0),r.stable_key))
    # Canonical financial serialization prohibits binary floats; expose score
    # as fixed decimal text, explicitly not a financial amount or probability.
    rank_info=[{"stable_key":r.stable_key,"rank":i,
                "score":format(scores[r.stable_key],".12g") if r.stable_key in scores else None}
               for i,r in enumerate(ranked,1)]
    meta={"policy":selected,"model_digest":policy.model_digest,"ranker_version":VERSION,
          "fallback_reason":fallback,"score_type":"NAVIGATION_RELEVANCE_NOT_AUTHORITY",
          "candidate_count":len(ordered),"pool_count":len(pool),"excluded_count":len(ordered)-len(pool),
          "excluded_reason":"DETERMINISTIC_POOL_CAP" if len(ordered)>len(pool) else None}
    order_digest=canonical_digest({"meta":meta,"ranks":rank_info})
    return ranked,rank_info,meta,order_digest
