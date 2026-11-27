"""Load exact frozen corpus and one explicitly selected group split."""
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.ml.features import FeatureContext, FeatureNote, features

FILES={"cases.jsonl","candidates.jsonl","labels.jsonl","scenario-graphs.jsonl","splits.json"}


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,
        separators=(",",":"),allow_nan=False).encode()).hexdigest()


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def checked_time(value):
    instant=datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("naive timestamp")
    return instant


@dataclass(frozen=True)
class Example:
    context_id: str
    family_id: str
    note_key: str
    vector: tuple[float,...]
    relevant: int


def context_view(row):
    # Explicit projection: evaluator metadata never becomes a feature.
    return FeatureContext(row["bank_memo"],tuple(row["visible_references"]),
        tuple(row["event_kind_clues"]),row["description"],row["amount_minor"],
        checked_time(row["as_of"]))


def note_view(row):
    return FeatureNote(row["text"],checked_time(row["observed_at"]) if row["observed_at"] else None)


def load_dataset(root: Path, split: str) -> tuple[Example,...]:
    if split not in {"TRAIN","VALIDATION","TEST"}:
        raise ValueError("explicit split required")
    manifest=json.loads((root/"manifest.json").read_text())
    if (manifest["schema_version"]!=1 or manifest["dataset_version"]!="ranking-v1"
            or set(manifest["file_sha256"])!=FILES):
        raise ValueError("unsupported corpus manifest")
    for name,expected in manifest["file_sha256"].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:
            raise ValueError("dataset digest mismatch")
    splits=json.loads((root/"splits.json").read_text())
    all_ids=[cid for group in splits["contexts"].values() for cid in group]
    if len(all_ids)!=len(set(all_ids)):
        raise ValueError("context split overlap")
    allowed=set(splits["contexts"][split])
    cases={}
    for row in jsonl(root/"cases.jsonl"):
        cid=row["context_id"]
        if cid not in allowed:
            continue
        if cid in cases or splits["families"].get(row["family_id"])!=split:
            raise ValueError("duplicate context or family leakage")
        if digest({k:v for k,v in row.items() if k!="revision_digest"})!=row["revision_digest"]:
            raise ValueError("case digest mismatch")
        cases[cid]=row
    if set(cases)!=allowed:
        raise ValueError("missing context")
    labels={}
    for row in jsonl(root/"labels.jsonl"):
        cid=row["context_id"]
        if cid not in allowed:
            continue
        key=(cid,row["note_key"])
        if key in labels or type(row["relevant"]) is not int or row["relevant"] not in (0,1):
            raise ValueError("duplicate or invalid label")
        labels[key]=row["relevant"]
    result=[]
    seen=set()
    by_case=defaultdict(set)
    for row in jsonl(root/"candidates.jsonl"):
        cid=row["context_id"]
        if cid not in allowed:
            continue
        key=(cid,row["note_key"])
        if key in seen or key not in labels or key[1] not in cases[cid]["candidate_note_keys"]:
            raise ValueError("duplicate, unscoped or unlabeled pair")
        if digest({k:v for k,v in row.items() if k!="content_digest"})!=row["content_digest"]:
            raise ValueError("note digest mismatch")
        seen.add(key)
        by_case[cid].add(key[1])
        result.append(Example(cid,cases[cid]["family_id"],key[1],
            features(context_view(cases[cid]),note_view(row)),labels[key]))
    if seen!=set(labels) or any(by_case[cid]!=set(row["candidate_note_keys"]) for cid,row in cases.items()):
        raise ValueError("incomplete candidate/label join")
    return tuple(sorted(result,key=lambda r:(r.context_id,r.note_key)))
