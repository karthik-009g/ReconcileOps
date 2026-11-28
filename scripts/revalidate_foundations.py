"""Revalidate T02 and T03 at exact clean HEAD; prospective receipts only."""
import argparse
import ast
import base64
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def git(*args):
    return subprocess.check_output(["git","-C",str(ROOT),*args],text=True).strip()

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def tracked(*paths):
    return git("ls-files","--",*paths).splitlines()

def execute(commands,argv):
    result=subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,check=False,timeout=120)
    output=result.stdout+result.stderr
    commands.append({"command":" ".join(argv),"expected_exit":0,"actual_exit":result.returncode})
    print(output,flush=True)
    if result.returncode!=0:
        raise RuntimeError("command failed: "+" ".join(argv))
    return output

def write_evidence(out,task,body,relevant,commands,tests,positive,negative,limitations,head):
    name=f"{task}-foundation-evidence.json"
    report=out/name
    report.write_text(json.dumps(body,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    receipt={"task_id":task,"plan_version":"2.2-A1","tested_sha":head,
        "utc_timestamp":datetime.now(UTC).isoformat(),"mode":"REMOTE_EXACT_HEAD_REVALIDATION",
        "verdict":"PASS","commands":commands,"test_node_ids":tests,
        "relevant_files":{p:digest(ROOT/p) for p in sorted(set(relevant))},
        "evidence_files":{f"docs/receipts/{task}/{name}":digest(report)},
        "positive_control":positive,"negative_control":negative,
        "independent_db_state_check":"Not applicable: pre-engine specification/reference verification, no production DB execution.",
        "blockers":[],"limitations":limitations}
    (out/f"{task}-prospective-receipt.json").write_text(
        json.dumps(receipt,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

def scope_contract():
    decisions=(ROOT/"docs/DECISIONS.md").read_text(encoding="utf-8")
    quality=(ROOT/"docs/QUALITY_BAR.md").read_text(encoding="utf-8")
    register=(ROOT/"AUDIT_REMEDIATION.md").read_text(encoding="utf-8")
    ro=set(re.findall(r"^\| (RO-\d{2}) \|",register,re.M))
    ml=set(re.findall(r"^\| (ML-\d{2}) \|",register,re.M))
    assert ro=={f"RO-{n:02d}" for n in range(1,32)}
    assert ml=={f"ML-{n:02d}" for n in range(1,7)}
    for required in ("INR","LINK_EXISTING_EVENT","NOTE is an untrusted navigation lead",
        "No automatic association from NOTE","live provider/model","mandatory independent human semantic review",
        "No real financial records","without waiver"):
        assert required in decisions,("missing scope statement",required)
    assert all(s in quality for s in ("FULL_AGENT","LIMITED_WORKBENCH","NOT_RELEASED","ADR-005","no orphan action"))
    total=1700000-30000-100000
    projected=total-5000
    assert total==1570000 and projected==1565000 and total+5000!=1565000
    return {"audit_ids":sorted(ro|ml),"computed_minor":total,"declared_bank_minor":1565000,
        "projected_minor":projected,"wrong_sign_minor":total+5000,
        "scope_review":"synthetic INR, immutable facts, exact one-to-one bank relation, sole internal action",
        "authorization":"private engineering CI only; no live model, payment or public deployment"}

def reference_contract():
    freeze=json.loads((ROOT/"datasets/manifests/freeze-v1.json").read_text())
    frozen=freeze["reference_commit"]
    assert freeze["status"]=="FROZEN_PRE_ENGINE_REFERENCE"
    assert freeze["scenario_count"]==58 and freeze["dev_required"]==41
    assert freeze["heldout"]==12 and freeze["heldout_families"]>=3
    assert freeze["heldout_abstentions"]>=4 and freeze["heldout_difficult_multisource"]>=6
    assert freeze["human_review"]=="PENDING_FINAL_RELEASE"
    subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",frozen,"HEAD"],check=True,timeout=10)
    for name in ("backend/app/domain/reconciler.py","backend/app/domain/simulation.py",
                 "backend/app/services/reconcile_service.py"):
        assert not git("ls-tree","-r","--name-only",frozen,"--",name),name
        assert (ROOT/name).is_file(),name
    checked={}
    for path,expected in freeze["git_blobs"].items():
        current=git("hash-object","--no-filters","--",path)
        historical=git("rev-parse",f"{frozen}:{path}")
        assert current==historical==expected,(path,current,historical,expected)
        checked[path]=current
    diff=git("diff","--name-only",frozen,"HEAD","--","datasets/fixtures")
    assert not diff,("frozen fixture drift",diff)
    source_files=tracked("evaluation/reference")
    for p in source_files:
        if p.endswith(".py"):
            for node in ast.walk(ast.parse((ROOT/p).read_text(encoding="utf-8"))):
                modules=([n.name for n in node.names] if isinstance(node,ast.Import)
                         else [node.module or ""] if isinstance(node,ast.ImportFrom) else [])
                assert not any(x=="app" or x.startswith(("app.","backend.")) for x in modules),(p,modules)
    return {"reference_commit":frozen,"checked_blobs":checked,"fixture_diff":diff,
        "reference_source_files":source_files,"human_review":freeze["human_review"],
        "scenario_count":freeze["scenario_count"],"dev_required":freeze["dev_required"],
        "heldout":freeze["heldout"],"heldout_families":freeze["heldout_families"],
        "heldout_abstentions":freeze["heldout_abstentions"]}

def main(out):
    assert not git("status","--porcelain","--untracked-files=normal"),"clean checkout required"
    head=git("rev-parse","HEAD")
    out=out.resolve()
    assert not out.is_relative_to(ROOT)
    out.mkdir(parents=True,exist_ok=False)
    commands=[]
    contract=execute(commands,[sys.executable,"scripts/check_blueprint_contract.py"])
    scope=scope_contract()
    commands.append({"command":"revalidate_foundations.py scope_contract()","expected_exit":0,"actual_exit":0})
    scope.update({"candidate":head,"blueprint_check_output":contract})
    common=["AGENTS.md","RECONCILEOPS_FROM_ZERO_TO_RELEASE.md","AUDIT_REMEDIATION.md",
            "docs/adr/ADR-005-oracle-methodology.md","scripts/check_blueprint_contract.py",
            "scripts/revalidate_foundations.py"]
    write_evidence(out,"T02",scope,common+["docs/DECISIONS.md","docs/QUALITY_BAR.md"],
        commands,[],"Locked amended plan, 31 RO and six ML IDs, exact worked arithmetic, full target retained.",
        "Wrong-sign result differs; explicit rejection of notes as authority, external transfers and unauthorized live.",
        ["Documentary scope acceptance only; no runtime correctness or final review."],head)
    commands=[]
    provenance=reference_contract()
    commands.append({"command":"revalidate_foundations.py reference_contract()","expected_exit":0,"actual_exit":0})
    collection=execute(commands,[sys.executable,"-m","pytest","--collect-only","-q","tests/pre_engine"])
    nodes=[line.strip() for line in collection.splitlines() if line.startswith("tests/pre_engine/") and "::" in line]
    assert len(nodes)>=124 and len(nodes)==len(set(nodes)),len(nodes)
    result=execute(commands,[sys.executable,"-m","pytest","-q","tests/pre_engine","-rA"])
    assert re.search(r"\b"+str(len(nodes))+r" passed\b",result),result[-500:]
    assert not re.search(r"\b\d+ (skipped|xfailed|xpassed)\b",result)
    provenance.update({"candidate":head,"collected_node_ids":nodes,"pytest_output":result})
    relevant=tracked("datasets/fixtures","datasets/manifests","evaluation/reference","tests/pre_engine")
    write_evidence(out,"T03",provenance,common+relevant,commands,nodes,
        "Actual pre-engine ancestor; frozen reference and fixture bytes unchanged; all collected reference tests passed.",
        "Reference tests include malformed inputs, sign/overflow, missing coverage, contradictory maps, dates and abstentions; no application imports.",
        ["AI-assisted source/label and reference authorship, not blind or independently human-authored.",
         "Human semantic review deferred to T44/T45 by ADR-005; this is pre-engine contract revalidation, not runtime correctness."],head)
    assert not git("status","--porcelain","--untracked-files=normal"),"verification mutated tracked checkout"
    for path in sorted(out.iterdir()):
        raw=path.read_bytes()
        encoded=base64.b64encode(raw).decode()
        print(f"FOUNDATION_FILE {path.name} {len(raw)} {hashlib.sha256(raw).hexdigest()}")
        for i in range(0,len(encoded),1800):
            print(f"FOUNDATION_CHUNK {path.name} {i//1800:04d} {encoded[i:i+1800]}")
    print("FOUNDATIONS REVALIDATED; receipts prospective only")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    main(parser.parse_args().out)
