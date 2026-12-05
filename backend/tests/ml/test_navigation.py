"""Shared note ordering, identical pool, explicit fallback and authority separation."""
from dataclasses import replace
from types import MappingProxyType

import pytest
from test_evidence_registry import scoped as scoped
from test_reconciler import engine as engine

from app.agent.registry import Registry, ToolError
from app.domain.canonical import canonical_digest
from app.ml.navigation import NavigationPolicy, configured_policy, rank_notes


def expanded_scope(scope,n):
    original=scope.records["EVIDENCE:NOTE-1"]
    rows={}
    for i in range(n):
        key=f"EVIDENCE:NOTE-RANK-{i:03d}"
        payload=dict(original.payload)|{"record_id":key.split(":",1)[1],
          "text":f"pager lead {i} "+("PO-1001" if i%4==0 else "other amount")}
        rows[key]=replace(original,stable_key=key,payload=MappingProxyType(payload),
                          payload_digest=canonical_digest(payload))
    return replace(scope,records=MappingProxyType(dict(scope.records)|rows),scope_digest=canonical_digest(sorted(rows)))


def test_ranker_pool_policy_and_exact_lookup(scoped):
    _,_,scope=scoped
    scope=expanded_scope(scope,205)
    rows=[r for r in scope.records.values() if "NOTE-RANK-" in r.stable_key]
    policy=configured_policy()
    assert policy.model is not None and policy.selected=="HEURISTIC"
    learned=NavigationPolicy(replace(policy.model,policy="LEARNED"),policy.model_digest,None)
    h,_,hm,_=rank_notes(scope,"pager",rows,policy)
    learned_rows,_,lm,_=rank_notes(scope,"pager",rows,learned)
    assert {r.stable_key for r in h}=={r.stable_key for r in learned_rows}
    assert hm["pool_count"]==lm["pool_count"]==200 and hm["excluded_count"]==5
    registry=Registry(scope,"ranked",ranking_policy=policy)
    args={"query":"pager","kind":"NOTE"}
    first=registry.call("search_operational_evidence",args)
    assert len(first["records"])==3 and first["truncated"]
    assert first["ranking"]["score_type"]=="NAVIGATION_RELEVANCE_NOT_AUTHORITY"
    assert len(registry.manifest.seal().entries)==3
    second=registry.call("search_operational_evidence",args|{"cursor":first["next_cursor"]})
    assert not {r["stable_key"] for r in first["records"]}&{r["stable_key"] for r in second["records"]}
    registry.ranking_policy=learned
    with pytest.raises(ToolError,match="INVALID_CURSOR"):
        registry.call("search_operational_evidence",args|{"cursor":first["next_cursor"]})
    # Exact authority lookup is unchanged, and capped notes remain available by key.
    fact=registry.call("get_source_evidence",{"stable_key":"EVIDENCE:MAP-1"})["record"]
    assert fact["authority"]=="TYPED_PROVIDER_MAP"
    assert registry.call("get_source_evidence",{"stable_key":"EVIDENCE:NOTE-RANK-204"})["record"]["authority"]=="UNTRUSTED_NOTE"


def test_corrupt_model_fallback_retains_notes(scoped,tmp_path):
    _,_,scope=scoped
    scope=expanded_scope(scope,8)
    policy=configured_policy(tmp_path)
    assert policy.model is None
    registry=Registry(scope,"fallback",ranking_policy=policy)
    result=registry.call("search_operational_evidence",{"query":"pager","kind":"NOTE","limit":20})
    assert len(result["records"])==8
    assert result["ranking"]["policy"]=="HEURISTIC"
    assert result["ranking"]["fallback_reason"]=="MODEL_UNAVAILABLE_OR_INVALID"
    assert all(r["authority"]=="UNTRUSTED_NOTE" for r in result["records"])
