"""Recover exact successful frontend/Chromium evidence, never rerun or invent it."""
import base64
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

TESTED="a8f24e1738d8262981149ae30bf18a38fc5a866e"
TREE="088d149d2c2d0ede62c281561910331cd449f621"
MERGE="69783a24c153724ec0db234777fec77d1e632f0a"
ZIP="9540ebef8e349c920095350e2a118493c5d93494c392b5bca9778f8717b805e6"
FILES={"resolved.png":"4ac01388207156a6f77a1066a725221107d663b4dd2de852eb309f23ce011537",
       "ranked-notes.png":"03f55fd05c2101e2388e1744ae1b77cdf80e03150994f87ca89cb49ca2c7bdaa",
       "ranker-fallback.png":"bb82679bd559fcd13b383cd1c952566b0ce6d00b8673c692664aa80b81b64cc9",
       "ranking-api.json":"981b43b1c987a90813829dc44ecd091b7eb3bd372beb41e4fae20c9710d6cfae"}
NODES=["actual analyst-to-reviewer correction and refusal controls",
       "stale reviewer view refuses correction after actual source revision change",
       "expired signed session and integrated proxy security refusals",
       "reviewer rejection is terminal for the proposal and leaves original mismatch"]
UNIT=["int64 exact money","explicit route/method/query allowlist","origin and session-bound csrf"]
FRONT=["Install exact audited lock","Run npm run lint","Run npm test","Run npm run build",
       "Scan tracked files and browser build for credential signatures","Run npm audit --audit-level=high",
       "Verify running Next proxy controls and page render"]
BROWSER=["Run docker compose up -d --wait --wait-timeout 120 db","Run uv sync --locked",
         "Run npm ci && npm run build","Run npm ci","Actual separate API, worker, Next and Chromium"]
DB="Browser independent SQL: 5 successful imports, 4 event links, 1 approval, 1 applied action, sum 1565000 PASS"
CONTROLS=["Browser rejection negative: REJECTED, OPEN, mismatch unchanged, 3 original links, no action PASS",
          "Browser stale negative: no approval/action, original 3 links retained PASS",DB]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git",*args])


def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")


def check_job(source,name,run,job,names,checks):
    meta=json.loads((source/(name+"-job.json")).read_text())
    runmeta=json.loads((source/(name+"-run.json")).read_text())
    assert runmeta["id"]==run and runmeta["head_sha"]==TESTED and runmeta["conclusion"]=="success"
    assert meta["id"]==job and meta["run_id"]==run and meta["conclusion"]=="success"
    log=re.sub(r"\x1b\[[0-9;]*[A-Za-z]","",(source/(name+".log")).read_text(errors="replace"))
    assert MERGE in log and "Merge "+TESTED in log
    steps={s["name"]:s for s in meta["steps"]}
    commands=[]
    for step in names:
        assert steps[step]["conclusion"]=="success"
        commands.append({"command":"Successful original CI shell step: "+step,"expected_exit":0,"actual_exit":0})
    excerpts=[]
    for marker in checks:
        matches=[line for line in log.splitlines() if marker in line]
        assert matches,marker
        excerpts.append(matches[-1])
    return {"run_id":run,"job_id":job,"completed_at":meta["completed_at"],
            "commands":commands,"selected_original_log_lines":excerpts,
            "checkout_sha":MERGE,"tested_tree":TREE}


def main(source,out):
    assert git("rev-parse",TESTED+"^{tree}").decode().strip()==TREE
    subprocess.run(["git","merge-base","--is-ancestor",TESTED,"HEAD"],check=True)
    assert not git("status","--porcelain","--untracked-files=normal").strip()
    assert json.loads((source/"merge.json").read_text())["tree"]["sha"]==TREE
    front=check_job(source,"frontend",46166576065,141045321556,FRONT,
                   UNIT+["Actual Next HTTP: page render, origin, CSRF, session binding, unauthenticated and allowlist refusals PASS",
                         "found 0 vulnerabilities","Compiled successfully"])
    browser=check_job(source,"browser",46166576340,141045322593,BROWSER,
                      NODES+["4 passed (","Disposable fixture: four scoped navigation notes"]+CONTROLS)
    raw=(source/"browser.zip").read_bytes()
    assert sha(raw)==ZIP
    with zipfile.ZipFile(source/"browser.zip") as z:
        assert set(z.namelist())==set(FILES)
        assert all(sha(z.read(n))==d for n,d in FILES.items())
        rank=z.read("ranking-api.json")
    data=json.loads(rank)
    short,full,fallback=(data[k] for k in ("ranked","complete","corrupt"))
    assert len(full["ranks"])==4 and short["ranks"]==full["ranks"][:3]
    assert short["truncated"] and short["remaining_count"]==1 and short["order_digest"]==full["order_digest"]
    assert fallback["ranking"]["fallback_reason"]=="MODEL_UNAVAILABLE_OR_INVALID"
    assert fallback["ranking"]["model_digest"] is None and short["ranking"]["model_digest"] is not None
    assert len({r["score"] for r in full["ranks"]})>1
    out.mkdir(parents=True,exist_ok=False)
    (out/"T35-browser.zip").write_bytes(raw)
    (out/"T51-ranking-api.json").write_bytes(rank)
    paths=["frontend","backend/app","backend/alembic","backend/uv.lock","backend/pyproject.toml",
           "backend/scripts/browser_fixture.py","backend/scripts/smoke_financial_http.py",
           "docker-compose.yml","artifacts/models/ranker-v1","datasets/fixtures/dev-draft-v1/F02",
           ".github/workflows/browser.yml",".github/workflows/frontend.yml","scripts/scan_secrets.py"]
    relevant={}
    # Historical evidence binds exactly the files present at the tested commit.
    # Additive future acceptance tests are not part of the historical run.
    for name in git("ls-tree","-r","--name-only",TESTED,"--",*paths).decode().splitlines():
        digest=sha(Path(name).read_bytes())
        assert digest==sha(git("show",TESTED+":"+name)),name
        relevant[name]=digest
    specs={
      "T31":([front,browser],UNIT+NODES[2:3],
             "Locked Node install, lint, unit tests, production build, actual signed session and proxy controls.",
             "Exact int64, path/query/origin/CSRF/expired session/foreign tenant refused; no browser-readable JWT."),
      "T32":([browser],NODES[:1],
             "Actual analyst login, five multipart uploads, successful source results and current run; SQL confirms 5 successful imports.",
             "Invalid CSV error rendered, role separation and no browser token storage."),
      "T34":([browser],NODES,
             "Actual distinct reviewer approval and correction with independent SQL and same-request retry.",
             "Analyst refusal, stale 409 refresh, terminal reject, repeat key no duplicate."),
      "T35":([browser],NODES,
             "All four Playwright journeys passed; exact 1565000 paise, 4 links, one approval/action.",
             "Wrong role, stale context, signed session and CSRF, tenant isolation and rejected apply refusal."),
      "T51":([browser],NODES[:1],
             "Actual four distinct scores, exact rendered order and digest/API parity, three-lead budget with one remaining.",
             "Corrupt model fallback, escaped untrusted NOTE, exact typed map separate from navigation score.")
    }
    for task,(jobs,nodes,pos,neg) in specs.items():
        name=task+"-frontend-evidence.json"
        evidence={"task_id":task,"tested_sha":TESTED,"tested_tree":TREE,"original_executions":jobs,
                  "artifact_id":15271303449,"artifact_sha256":ZIP,"artifact_members":FILES,
                  "test_node_ids":nodes,"limitations":["Selected safe original log lines, not entire runner logs.",
                  "Actual original steps succeeded; recovery is not new execution."]}
        write(out/name,evidence)
        files={f"docs/receipts/{task}/{name}":sha((out/name).read_bytes()),
               "docs/receipts/T35/T35-browser.zip":ZIP}
        if task=="T51":
            files["docs/receipts/T51/T51-ranking-api.json"]=FILES["ranking-api.json"]
        receipt={"task_id":task,"plan_version":"2.2-A1","tested_sha":TESTED,
                 "utc_timestamp":jobs[-1]["completed_at"],"mode":"REMOTE_IDENTICAL_TREE_EVIDENCE_RECOVERY",
                 "verdict":"PASS","commands":[c for j in jobs for c in j["commands"]],
                 "test_node_ids":nodes,"positive_control":pos,"negative_control":neg,
                 "independent_db_state_check":CONTROLS,"relevant_files":relevant,
                 "evidence_files":files,"blockers":[],
                 "limitations":["Prospective direct remote evidence only; local and dependency requirements remain.",
                                "No independent human semantic review or deployment authorization."]}
        write(out/(task+"-prospective-receipt.json"),receipt)
    for path in sorted(out.iterdir()):
        raw=path.read_bytes()
        print(f"FINANCIAL_FILE {path.name} {len(raw)} {sha(raw)}")
        if path.suffix==".json":
            encoded=base64.b64encode(raw).decode()
            for i in range(0,len(encoded),1800):
                print(f"FINANCIAL_CHUNK {path.name} {i//1800:04d} {encoded[i:i+1800]}")
    print("FRONTEND ARTIFACT RECOVERY PASS; prospective only")


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
