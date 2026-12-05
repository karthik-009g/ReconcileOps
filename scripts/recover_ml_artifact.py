"""Recover immutable ML/evaluation evidence from the successful exact-head run."""
import base64
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

TESTED = "bfa8ad40e06f8d5569cd76a9ffa39a9b7a585622"
TREE = "1025cb2585a044050e4cb8d29606734985d567de"
EXPECTED = {
    "T28-deterministic-financial.json": "df2e7cef54f5a72dff1cff4c46f6abdc9ece0a928ea5a1e0c92becd89db2997f",
    "T28-deterministic-metrics.json": "d2ba814ecf5c54f091ab92022fb2207f8391bcc30d2ed94b50f4a119f21bebf6",
    "T28-deterministic-raw.jsonl": "76e7a6e618aaea8aedefb12cd6e3c40a2af0067859ca8d3dc9dd0797f88fe391",
    "T28-financial-evidence.json": "4256786e2d7247563dab4846338f9d8d3f9e2e50f5b424bc59b607fb8c4337cf",
    "T28-offline-metrics.json": "d42cbeb3fcbd35e8964fe826af75f8442e0543aa07325025130af398c8ff7d86",
    "T28-offline-raw.jsonl": "018f9e98fb0f0b4db1540d49a6bcc7c5fafbb0280db06d3f08e90ec4f7bd068a",
    "T28-prospective-receipt.json": "30952e3c8c13d8b3d828326faa877680f70286d0a4e8a0394b8656cdfd19f460",
    "T47-eda.json": "54304b15d2cf5c4a220c9b66a394a87c26a10d6e247e32093753d6d8b5bfa526",
    "T47-financial-evidence.json": "122898f0f00aa42e35ddbc2f56b99ca81aef5212abebda331e477ed1fbd37c44",
    "T47-prospective-receipt.json": "33c7afe19e7f208319c8973bfa9392fcdc585964371e79a2eaceb7fb97e6797c",
    "T48-financial-evidence.json": "04b859d43bd519b6d04c8f60d5d1bec89f1f05148a17ecce40c52b046a7a54c2",
    "T48-manifest.json": "3b2e41ed965bb314ddcd4ef0129dcffe77bcc85ede9ba874d0eb80701778ec5c",
    "T48-prospective-receipt.json": "ef8ba00c9c47389118d4457c5ee70850a4849c25d8494ddcd3a3d9674d188afc",
    "T48-ranker.json": "4d241687b30e2fe651d44302324b8206943e2067499bbb3d58157a210612a9b0",
    "T48-reproduction.json": "9ddcc8e1769d1fefbf21e1533a7f241999d21360debf4b33c32c95ac7129dfb6",
    "T48-validation-errors.json": "61463fd7eda0d05da9beafb4afe413bb9bc47b9a32165b696ab0a93b7917f393",
    "T48-validation-ranks.jsonl": "201a20011c1296d44f67c03b9ed69c44275af17a268d7c055d47fd3ce1249f0c",
    "T48-validation.json": "fa7ad3bc721326babf3f901d6fb0ee6386803392fca2df1c7189ac8c8f3f14c5",
    "T50-financial-evidence.json": "382a115d46217c97b2a25765cd985c6ae15869c8d51aa93821770ba4c70c7dab",
    "T50-metrics.json": "ccea428c3cd31cde201d7357fe4e5e3ec73efbaeb867bc625abb2b4414e933f3",
    "T50-prospective-receipt.json": "8c26a73be20ba5923d9e811e8920b746bb5c8204d2ac373310b405dd3f22ed3b",
    "T50-raw.jsonl": "1a903ce1085bb8fb9aa076dd8c6cda289018b974a418221f20eaa03e6601ca53"
}
ZIP = "bb71e95726850f92127adda58c8bf170e040868ca3cf7535642e73927829678a"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main(path, task):
    assert task in {"T28","T47","T48","T50"}
    assert sha(path.read_bytes()) == ZIP
    subprocess.run(["git","merge-base","--is-ancestor",TESTED,"HEAD"],check=True)
    with zipfile.ZipFile(path) as archive:
        assert sum(i.file_size for i in archive.infolist()) < 4000000
        names = {n for n in EXPECTED if n.startswith(task+"-")}
        members = {name:archive.read(name) for name in names}
    assert all(sha(raw)==EXPECTED[name] for name,raw in members.items())
    p=json.loads(members[task+"-prospective-receipt.json"])
    e=json.loads(members[task+"-financial-evidence.json"])
    assert p["tested_sha"]==e["tested_sha"]==TESTED and e["tree"]==TREE
    assert e["run_id"]=="46123532129" and p["verdict"]=="PASS" and not p["blockers"]
    assert len(p["test_node_ids"])=={"T28":2,"T47":9,"T48":3,"T50":2}[task]
    for name,digest in p["relevant_files"].items():
        assert sha(Path(name).read_bytes())==digest
        assert sha(subprocess.check_output(["git","show",TESTED+":"+name]))==digest
    for name,digest in p["evidence_files"].items():
        assert sha(members[name.rsplit("/",1)[1]])==digest
    for name,raw in sorted(members.items()):
        print(f"FINANCIAL_FILE {name} {len(raw)} {sha(raw)}")
        encoded=base64.b64encode(raw).decode()
        for i in range(0,len(encoded),1800):
            print(f"FINANCIAL_CHUNK {name} {i//1800:04d} {encoded[i:i+1800]}")
    print(task,"exact artifact recovery PASS; prospective only")


if __name__=="__main__":
    main(Path(sys.argv[1]),sys.argv[2])
