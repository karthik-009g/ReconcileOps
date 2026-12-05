"""Recover exact T15 raw files from checksum-pinned successful CI artifact."""
import base64
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

EXPECTED = {
    "T15-financial.json": "a1db5292762cc0e12ce14596e36eede72d37b936bebaea6a8c476c98ec9c5fb5",
    "T15-financial-evidence.json": "9c4ad0e0da7fbd97c6e604ed13ebc4633e125567b02e2a26becdbe05ad834b5c",
    "T15-metrics.json": "da0d80557ccada4e630cc666feb9b3f404cf6112cfcb1f4c50e79a074fb031d6",
    "T15-prospective-receipt.json": "3e7de42957a79ca0657df1655808c30425ae777cd2e49c24f7a8c76c485cbe6a",
    "T15-raw.jsonl": "d9c38f9526e4d5490367ec0108fb67730344dc2c40ba363549ba7b1e3d1633d8",
}
TESTED = "ee4c32db571f2bf66235478b4bf43ff6c236b438"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main(path):
    assert sha(path.read_bytes()) == "a54fd2910d055b57f0b504cc89feef0e655198eed86a9eeccecefd7de354e41c"
    subprocess.run(["git", "merge-base", "--is-ancestor", TESTED, "HEAD"], check=True)
    with zipfile.ZipFile(path) as archive:
        assert sum(i.file_size for i in archive.infolist()) < 700000
        members = {name: archive.read(name) for name in EXPECTED}
    assert all(sha(raw) == EXPECTED[name] for name, raw in members.items())
    receipt = json.loads(members["T15-prospective-receipt.json"])
    assert receipt["tested_sha"] == TESTED and receipt["verdict"] == "PASS"
    assert len(receipt["test_node_ids"]) == 274 and not receipt["blockers"]
    for name, expected in receipt["relevant_files"].items():
        assert sha(Path(name).read_bytes()) == expected
        assert sha(subprocess.check_output(["git", "show", TESTED + ":" + name])) == expected
    for name, expected in receipt["evidence_files"].items():
        assert sha(members[name.rsplit("/", 1)[1]]) == expected
    for name, raw in members.items():
        print(f"FINANCIAL_FILE {name} {len(raw)} {sha(raw)}")
        encoded = base64.b64encode(raw).decode()
        for i in range(0, len(encoded), 1800):
            print(f"FINANCIAL_CHUNK {name} {i//1800:04d} {encoded[i:i+1800]}")
    print("T15 exact artifact recovery PASS; prospective only")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
