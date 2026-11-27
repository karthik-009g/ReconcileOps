"""Verify graph-defined labels, scope, splits, bytes and exact regeneration."""
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from generate_ranking_data import generate


def rows(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]


def validate(path):
    manifest=json.loads((path/"manifest.json").read_text())
    split=json.loads((path/"splits.json").read_text())
    cases=rows(path/"cases.jsonl")
    candidates=rows(path/"candidates.jsonl")
    labels=rows(path/"labels.jsonl")
    graphs=rows(path/"scenario-graphs.jsonl")
    assert len(cases)==len(graphs)==120
    assert len({r["context_id"] for r in cases})==120
    assert len({r["incident_group"] for r in cases})==120
    assert len(split["families"])==6
    assert Counter(split["families"].values())=={"TRAIN":2,"VALIDATION":2,"TEST":2}
    assert {k:len(v) for k,v in split["contexts"].items()}=={"TRAIN":60,"VALIDATION":20,"TEST":40}
    assert len({c for v in split["contexts"].values() for c in v})==120
    for name,sha in manifest["file_sha256"].items():
        assert hashlib.sha256((path/name).read_bytes()).hexdigest()==sha
    assert hashlib.sha256((ROOT/"datasets/ranking/families-v1.json").read_bytes()).hexdigest()==manifest["family_spec_sha256"]
    c_by=defaultdict(list)
    for c in candidates:
        c_by[c["context_id"]].append(c)
    index={(l["context_id"],l["note_key"]):l for l in labels}
    assert len(index)==len(labels)==len(candidates)
    by_graph={g["context_id"]:g for g in graphs}
    texts=defaultdict(set)
    positives=Counter()
    no_positive=Counter()
    for c in cases:
        cid=c["context_id"]
        group=split["families"][c["family_id"]]
        assert cid in split["contexts"][group]
        graph=by_graph[cid]
        assert graph["family_id"]==c["family_id"]
        edges={e["note_key"]:e for e in graph["edges"]}
        assert set(edges)==set(c["candidate_note_keys"])=={r["note_key"] for r in c_by[cid]}
        assert 8<=len(edges)<=20
        total=0
        for row in c_by[cid]:
            assert datetime.fromisoformat(row["observed_at"])<=datetime.fromisoformat(c["as_of"])
            assert "relevant" not in row and "authority_locator" not in row
            key=row["note_key"]
            label=index[cid,key]
            edge=edges[key]
            expected=int(graph["authority_locator"] is not None
                         and edge["reachable_authority"]==graph["authority_locator"])
            assert label["relevant"]==expected
            assert label["independent_expected_path"]==([key,edge["lookup_locator"],edge["reachable_authority"]] if expected else [])
            if expected:
                assert edge["reachable_authority"] in row["text"]
            total+=expected
            # Mask variable IDs/amounts, then detect exact cross-family template overlap.
            masked=re.sub(r"[A-Z]{2}(?:-[A-Z])?[0-9-]+[A-Z0-9-]*","<ref>",row["text"])
            masked=re.sub(r"\d+","<n>",masked).casefold()
            texts[group].add(masked)
        if total:
            positives[group]+=1
        else:
            no_positive[group]+=1
    assert sum(no_positive.values())>=20
    assert all(positives[k]>0 and no_positive[k]>0 for k in split["contexts"])
    for a,b in [("TRAIN","VALIDATION"),("TRAIN","TEST"),("VALIDATION","TEST")]:
        assert not texts[a]&texts[b]
    assert len({r["text"] for r in candidates})==len(candidates)
    return manifest


def test_generate_reproduce_and_validate(tmp_path):
    first=tmp_path/"one"
    second=tmp_path/"two"
    generate(first,42)
    generate(second,42)
    assert validate(first)==validate(second)
    assert {p.name:p.read_bytes() for p in first.iterdir()}=={p.name:p.read_bytes() for p in second.iterdir()}
    with pytest.raises(ValueError,match="overwrite"):
        generate(first,42)


def test_frozen_corpus_if_present():
    path=ROOT/"datasets/ranking"
    if not (path/"manifest.json").exists():
        pytest.skip("generation candidate only; freeze not yet committed")
    validate(path)
