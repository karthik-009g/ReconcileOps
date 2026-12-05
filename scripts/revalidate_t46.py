"""T46 corpus-only verification. No model inference, training, or live requests."""
import base64
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import revalidate_financial_batch as b
from revalidate_gate_batch import emit, tests

ROOT=b.ROOT
DATA=ROOT/"datasets/ranking"


def rows(name):
    return [json.loads(line) for line in (DATA/name).read_text(encoding="utf-8").splitlines()]


def normalized(text):
    text=re.sub(r"[A-Z]{2}(?:-[A-Z])?[0-9-]+[A-Z0-9-]*","REF",text)
    text=re.sub(r"\d+","N",text).casefold()
    return " ".join(re.sub(r"[^a-z0-9 ]"," ",text).split())


def inspect():
    cases={r["context_id"]:r for r in rows("cases.jsonl")}
    notes={r["note_key"]:r for r in rows("candidates.jsonl")}
    labels=rows("labels.jsonl")
    graphs={r["context_id"]:r for r in rows("scenario-graphs.jsonl")}
    split=json.loads((DATA/"splits.json").read_text())
    heldout=json.loads((ROOT/"datasets/manifests/heldout-reference-v1.json").read_text())
    held_families={r["family_id"] for r in heldout["scenarios"]}
    assert not held_families & set(split["families"])
    assert not set(cases) & {r["scenario_id"] for r in heldout["scenarios"]}
    counts=defaultdict(Counter)
    templates=defaultdict(dict)
    for cid,c in cases.items():
        counts[c["family_id"]]["contexts"]+=1
        counts[c["family_id"]]["no_positive"]+=int(graphs[cid]["authority_locator"] is None)
    for label in labels:
        c=cases[label["context_id"]]
        g=graphs[c["context_id"]]
        note=notes[label["note_key"]]
        edge=next(e for e in g["edges"] if e["note_key"]==note["note_key"])
        family=c["family_id"]
        counts[family]["notes"]+=1
        counts[family]["positives"]+=label["relevant"]
        if label["relevant"]:
            # Check visible text, not just the graph-derived label.
            ref=c["bank_memo"].split()[-1]
            assert all(value in note["text"] for value in (ref,edge["lookup_locator"],edge["reachable_authority"]))
        elif g["authority_locator"] is not None:
            assert g["authority_locator"] not in note["text"]
        templates[split["families"][family]][normalized(note["text"])]=note["note_key"]
    similarity=[]
    for a,z in (("TRAIN","VALIDATION"),("TRAIN","TEST"),("VALIDATION","TEST")):
        assert not templates[a].keys() & templates[z].keys()
        best=(-1,"","")
        for x,xkey in templates[a].items():
            for y,ykey in templates[z].items():
                first,second=set(x.split()),set(y.split())
                score=len(first & second)/len(first | second)
                best=max(best,(score,xkey,ykey))
        # Explicit conservative diagnostic threshold; not semantic proof.
        assert best[0]<0.8,best
        similarity.append({"splits":[a,z],"max_masked_token_jaccard":best[0],"example_keys":list(best[1:])})
    return {"family_counts":{k:dict(v) for k,v in counts.items()},
            "heldout_family_ids":sorted(held_families),"heldout_family_overlap":[],
            "cross_split_masked_template_counts":{k:len(v) for k,v in templates.items()},
            "cross_split_similarity":similarity,"positive_visible_locator_checks":sum(r["relevant"] for r in labels),
            "negative_authority_exclusion_checks":sum(not r["relevant"] for r in labels),
            "limitations":["Token similarity is not a complete semantic duplicate detector.",
              "AI-assisted synthetic labels, not independent human ground truth.",
              "No model scores or feature selection examined; final independent human review remains mandatory."]}


def main():
    assert not b.git("status","--porcelain","--untracked-files=normal")
    out=Path("/tmp/t46-revalidation")
    out.mkdir(exist_ok=False)
    commands,nodes=tests(["tests/ranking"],ROOT)
    with tempfile.TemporaryDirectory() as d:
        fresh=Path(d)/"ranking"
        commands.append(b.run([b.PY,"scripts/generate_ranking_data.py","--seed","42","--out",str(fresh)],ROOT))
        names=["cases.jsonl","candidates.jsonl","labels.jsonl","scenario-graphs.jsonl","splits.json","manifest.json"]
        for name in names:
            assert (fresh/name).read_bytes()==(DATA/name).read_bytes(),name
        report=inspect()
        report["byte_identical_regenerated_files"]=names
    b.write(out/"T46-corpus-audit.json",report)
    commands.append({"command":"T46 byte comparison, visible locator, cross-split and heldout-family assertions",
                     "expected_exit":0,"actual_exit":0,"output":json.dumps(report,sort_keys=True)})
    emit(out,"T46",["datasets/ranking","datasets/manifests/heldout-reference-v1.json",
          "scripts/generate_ranking_data.py","tests/ranking","scripts/revalidate_t46.py",
          "scripts/revalidate_gate_batch.py","scripts/revalidate_financial_batch.py",
          "docs/adr/ADR-005-oracle-methodology.md","docs/evaluation/ranking-corpus-review.md",
          "docs/evaluation/T46_SOURCE_SPOT_CHECKS.md",".github/workflows/t46-revalidation.yml"],
         commands,nodes,"Exact frozen corpus reproduction and visible reference/locator/path checks; AI-assisted family spot review per ADR-005.",
         "Overwrite refusal, graph/label and split invariants, masked cross-split similarity and held-out family exclusion.",
         "Not applicable: corpus-only, no database mutation or provider traffic.",["T46-corpus-audit.json"])
    assert not b.git("status","--porcelain","--untracked-files=normal")
    for path in sorted(out.iterdir()):
        raw=path.read_bytes()
        print(f"T46_FILE {path.name} {len(raw)} {hashlib.sha256(raw).hexdigest()}")
        encoded=base64.b64encode(raw).decode()
        for i in range(0,len(encoded),1800):
            print(f"T46_CHUNK {path.name} {i//1800:04d} {encoded[i:i+1800]}")


if __name__=="__main__":
    main()
