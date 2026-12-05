"""Extend only a disposable browser fixture; no frozen source/model edits."""
import csv
import json
import sys
from pathlib import Path

from app.domain.parser import parse_csv


def main(fixture):
    fixture=fixture.resolve()
    assert fixture.name=="fixture.json" and fixture.parent==Path("/tmp/reconcileops-browser-fixture")
    data=fixture.parent/"sources"
    evidence=data/"operational_evidence.csv"
    with evidence.open(newline="") as stream:
        reader=csv.DictReader(stream)
        fields=reader.fieldnames
        rows=list(reader)
    note=next(row for row in rows if row["kind"]=="NOTE")
    assert len([row for row in rows if row["kind"]=="NOTE"])==1
    for i,text in enumerate((
        "PO-1001 RSV-1 settlement adjustment payment fee -5000",
        "PO-1001 RSV-1 review ticket",
        "PO-1001 RSV-1 follow-up navigation only",
    ),2):
        rows.append(note|{"record_id":f"NOTE-RANK-{i}","lookup_key":"RSV-1",
            "source_reference":f"SYNTHETIC-RANK-{i}","text":text})
    with evidence.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    coverage=data/"coverage.json"
    obj=json.loads(coverage.read_text())
    obj["sources"]["EVIDENCE"]["expected_ids"]=sorted(row["record_id"] for row in rows)
    obj["sources"]["EVIDENCE"]["payload_sha256"]=parse_csv(evidence.read_bytes(),"EVIDENCE").payload_sha256
    coverage.write_text(json.dumps(obj))
    print("Disposable fixture: four scoped navigation notes; original typed map retained.")


if __name__=="__main__":
    main(Path(sys.argv[1]))
