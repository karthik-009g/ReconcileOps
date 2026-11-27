"""Generate frozen synthetic NOTE ranking data from explicit scenario graphs.

No production code, model, heuristic, or end-to-end held-out inputs are read.
Relevance means a graph edge reaches the specified source locator, not that a
note's claim is financially true. Only separate synthetic navigation data.
"""
import argparse
import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "datasets/ranking/families-v1.json"


def wire(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def digest(value):
    return sha(wire(value).encode("utf-8"))


def timestamp(value):
    return value.isoformat().replace("+00:00", "Z")


def generate(out, seed):
    if out.exists() and any(p.name != 'families-v1.json' for p in out.iterdir()):
        raise ValueError("refusing to overwrite nonempty corpus; regenerate in a new directory")
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    cases, candidates, labels, graphs = [], [], [], []
    family_splits = {}
    splits = {split: [] for split in ("TRAIN", "VALIDATION", "TEST")}
    for family in spec["families"]:
        fid = family["id"]
        ns = family["namespace"]
        family_splits[fid] = family["split"]
        for i in range(family["count"]):
            cid = f"RK-{ns}-{i+1:03d}"
            ref = f"{ns}{rng.randrange(100000, 999999)}-{i+1}"
            lead = f"{ns}-L{rng.randrange(1000,9999)}-{i+1}"
            authority = f"{ns}-A{rng.randrange(10000,99999)}-{i+1}"
            amount = str(rng.randrange(100,90000))
            as_of = datetime(2026, 10, 1, 12, tzinfo=timezone.utc) + timedelta(days=i % 20)
            no_positive = i % 4 == 0
            wanted = 0 if no_positive else (2 if i % 7 == 0 else 1)
            graph = {"context_id": cid, "family_id": fid, "incident_group": cid,
                     "authority_locator": authority if wanted else None,
                     "path_types": family["path"], "edges": []}
            note_specs = []
            for k in range(wanted):
                template = family["positive"][(i+k)%len(family["positive"])]
                note_specs.append((template, lead, authority, True, k))
            # Every context contains unrelated and superficially similar notes.
            while len(note_specs) < 8 + i % 3:
                k = len(note_specs)
                template = family["negative"][(i+k)%len(family["negative"])]
                note_specs.append((template, f"{ns}-X{k}-{i+1}", f"{ns}-W{k}-{i+1}", False, k))
            rng.shuffle(note_specs)
            keys = []
            for slot, (template, pointer, target, positive, original_slot) in enumerate(note_specs):
                note_key = f"NOTE:{cid}-{slot+1:02d}"
                keys.append(note_key)
                wrong = f"{ns}-W{original_slot}-{i+1}"
                other = f"{ns}{rng.randrange(100000,999999)}-D{original_slot}-{i+1}"
                text = template.format(ref=ref, lead=pointer, authority=target,
                                       wrong=wrong, other=other, amount=amount)
                # Separate unique visible source identity from stable evaluator graph.
                row = {"context_id":cid,"note_key":note_key,"text":text,
                       "observed_at":timestamp(as_of-timedelta(hours=rng.randrange(1,120))),
                       "source_reference":f"{ns}-LOG-{i+1:03d}-{slot+1:02d}"}
                row["content_digest"] = digest(row)
                candidates.append(row)
                graph["edges"].append({"note_key":note_key,"lookup_locator":pointer,
                                       "reachable_authority":target})
                relevant = int(graph["authority_locator"] is not None
                               and target == graph["authority_locator"])
                assert relevant == int(positive)
                labels.append({"context_id":cid,"note_key":note_key,"relevant":relevant,
                    "reason":"graph reaches selected authority locator" if relevant else
                             "graph does not reach selected authority locator",
                    "independent_expected_path":[note_key,pointer,target] if relevant else []})
            memo = f"{family['memo']} {ref}"
            # Partial reference variation is visible before opening any note.
            visible = ref if i%3 else ref[:max(3,len(ref)-3)]
            case = {"context_id":cid,"family_id":fid,"incident_group":cid,
                    "as_of":timestamp(as_of),"bank_memo":memo,"visible_references":[visible],
                    "event_kind_clues":[family["kind"]],"description":family["memo"],
                    "amount_minor":amount,"candidate_note_keys":sorted(keys)}
            case["revision_digest"] = digest(case)
            cases.append(case)
            graphs.append(graph)
            splits[family["split"]].append(cid)
    output = {"cases.jsonl":cases,"candidates.jsonl":candidates,"labels.jsonl":labels,
              "scenario-graphs.jsonl":graphs}
    for name, rows in output.items():
        (out/name).write_bytes(("".join(wire(r)+"\n" for r in rows)).encode("utf-8"))
    (out/"splits.json").write_bytes((wire({"families":family_splits,"contexts":splits})+"\n").encode())
    names = list(output)+["splits.json"]
    manifest={"schema_version":1,"dataset_version":"ranking-v1","seed":seed,
              "authorship":"AI-assisted synthetic family graphs; not human ground truth",
              "features_or_model_used":False,"family_spec_sha256":sha(SPEC.read_bytes()),
              "file_sha256":{name:sha((out/name).read_bytes()) for name in names},
              "counts":{"contexts":len(cases),"candidates":len(candidates),
                        "positive_pairs":sum(r["relevant"] for r in labels),
                        "no_positive_contexts":sum(g["authority_locator"] is None for g in graphs),
                        "splits":{k:len(v) for k,v in splits.items()}}}
    (out/"manifest.json").write_bytes((wire(manifest)+"\n").encode())
    print(wire(manifest["counts"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    generate(args.out,args.seed)
