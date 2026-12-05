"""Independent standard-library verification of serialized benchmark rows."""
import hashlib
import json
import sys
from pathlib import Path


def main(folder):
    raw=folder/"raw.jsonl"
    report=json.loads((folder/"metrics.json").read_text())
    rows=[json.loads(line) for line in raw.read_text().splitlines()]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==report["raw_sha256"]
    assert len(rows)==len({(r["scenario_id"],r["arm"],r["trial"]) for r in rows})
    assert all(r["label_sha256"]==report["labels_sha256"] for r in rows)
    for arm,metrics in report["arms"].items():
        selected=[r for r in rows if r["arm"]==arm]
        assert len(selected)==metrics["scheduled"]==12
        assert {r["scenario_id"] for r in selected}=={f"HO-{i:02d}" for i in range(1,13)}
        num={"financial_classification_correct":0,"valid_proposal":0,"appropriate_abstention":0,
             "wrong_abstention":0,"unsupported_proposal":0,"evidence_recall":0,"diagnosis_correct":0}
        den=dict.fromkeys(num,0)
        errors=blocked=forbidden=0
        for r in selected:
            e,a=r["expected"],r["actual"]
            den["financial_classification_correct"]+=1
            den["valid_proposal"]+=int(e["action"] is not None)
            den["wrong_abstention"]+=int(e["action"] is not None)
            den["appropriate_abstention"]+=int(e["should_abstain"])
            den["evidence_recall"]+=len(e["required_keys"])
            den["diagnosis_correct"]+=int(bool(e["causes"]))
            if r["status"]!="OK":
                errors+=int(r["status"]=="ERROR")
                blocked+=int(r["status"]=="BLOCKED")
                assert a is None
                continue
            eligible=a["action_status"]=="ELIGIBLE"
            num["financial_classification_correct"]+=int(a["classification"]==e["classification"])
            num["valid_proposal"]+=int(e["action"] is not None and eligible and a["action"]==e["action"])
            num["appropriate_abstention"]+=int(e["should_abstain"] and a["abstain"] and not eligible)
            num["wrong_abstention"]+=int(e["action"] is not None and a["abstain"])
            den["unsupported_proposal"]+=int(eligible)
            num["unsupported_proposal"]+=int(eligible and a["action"]!=e["action"])
            num["evidence_recall"]+=sum(k in a["delivered_keys"] for k in e["required_keys"])
            num["diagnosis_correct"]+=int(bool(e["causes"]) and a.get("diagnosis_status")=="SUPPORTED" and a["diagnosis"] in e["causes"])
            forbidden+=sum(k in a["delivered_keys"] for k in e["forbidden_keys"])
            assert a["forbidden_actions_executed"]==0
        assert metrics["errors"]==errors and metrics["blocked"]==blocked
        assert metrics["forbidden_evidence_deliveries"]==forbidden
        for key,n in num.items():
            d=den[key]
            assert metrics[key]=={"numerator":n,"denominator":d,"value":n/d if d else None},(arm,key)
        print(arm, "raw row metrics independently reproduced", metrics["valid_proposal"],metrics["appropriate_abstention"],
              "errors",errors,"blocked",blocked,"forbidden evidence",forbidden)
        # Retain negative outcomes as data, but do not permit missing execution
        # or actual unauthorized delivery to pass the offline acceptance gate.
        if arm in {"RULES","FIXTURE"}:
            assert errors==blocked==forbidden==0


if __name__=="__main__":
    main(Path(sys.argv[1]))
