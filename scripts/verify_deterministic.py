"""Independent raw-row check of DEV detection report."""
import hashlib
import json
import sys
from pathlib import Path


def verify(folder):
    raw=folder/"raw.jsonl"
    metrics=json.loads((folder/"metrics.json").read_text())
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==metrics["raw_sha256"]
    rows=[json.loads(line) for line in raw.read_text().splitlines()]
    assert len(rows)==len({r["scenario_id"] for r in rows})
    assert all(r["label_sha256"]==metrics["label_sha256"] for r in rows)
    fault={"F01","F02","F08","F11","F14","F15"}
    clean={"H01","H02","H03","H04","H05","H06","H08","H09"}
    detection={"AMOUNT_MISMATCH","MISSING_BANK_ENTRY","AMBIGUOUS_MATCH","TIMING_DIFFERENCE","UNMATCHED_BANK_CREDIT"}
    values=dict.fromkeys(("tp","fn","fp","tn"),0)
    for row in rows:
        if not row["executed"]:
            assert row["scenario_id"] not in fault|clean
            continue
        if "expected_classification" in row:
            assert row["observed"]["financial_classification"]==row["expected_classification"]
            computed=row["observed"]["computed_minor"]
            if computed is not None:
                assert str(computed)==row["sql_sum_minor"]
        else:
            assert {o["entity_key"]:o["financial_classification"] for o in row["all_observations"]
                    if o["entity_type"]=="PAYOUT"}==row["expected"]["payouts"]
        found=bool({o["financial_classification"] for o in row["all_observations"]}&detection)
        assert found is row["detected"]
        if row["scenario_id"] in fault:
            values["tp" if found else "fn"]+=1
        elif row["scenario_id"] in clean:
            values["fp" if found else "tn"]+=1
    assert all(metrics[k]==v for k,v in values.items())
    for name,n,d in (("precision",values["tp"],values["tp"]+values["fp"]),
                     ("recall",values["tp"],values["tp"]+values["fn"]),
                     ("false_positive_rate",values["fp"],values["fp"]+values["tn"])):
        assert metrics[name]=={"numerator":n,"denominator":d,"value":n/d if d else None}
    print("DEV raw classifications and SQL sums independently verified",values)


if __name__=="__main__":
    verify(Path(sys.argv[1]))
