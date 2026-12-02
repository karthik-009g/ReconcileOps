"""Read-only held-out comparison, labels used exclusively by evaluator.

Imports create isolated synthetic fixtures; arm execution takes place inside
READ ONLY PostgreSQL transactions. No proposals or actions are persisted.
"""
import csv
import hashlib
import io
import json
from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from sqlalchemy import select, text

from app.agent.evidence_verifier import verify_candidate
from app.agent.offline import investigate
from app.agent.tools import load_scope
from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value
from app.domain.parser import parse_csv
from app.domain.reconciler import RulesConfig, classify
from app.evaluation.metrics import summarize
from app.ml.navigation import configured_policy
from app.services.import_service import ActorContext, import_source
from app.services.revision_service import load_snapshot

ROOT=Path(__file__).resolve().parents[3]
NAMES={"PAYOUTS":"processor_payouts.csv","EVENTS":"processor_events.csv",
       "BANK":"bank_entries.csv","EVIDENCE":"operational_evidence.csv"}
ARMS={"RULES","FIXTURE","FIXED_LIVE","AGENT_LIVE"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rewrite(raw,code):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8")))
    output=io.StringIO(newline="")
    writer=csv.DictWriter(output,fieldnames=reader.fieldnames,lineterminator="\n")
    writer.writeheader()
    for row in reader:
        writer.writerow(row|{"merchant_id":code})
    return output.getvalue().encode()


def load_fixture(engine,scenario):
    sid=scenario["scenario_id"]
    folder=ROOT/"datasets/fixtures/heldout-v1"/sid
    expected=scenario["fixture_digests"]
    paths={(folder/name).relative_to(ROOT).as_posix():folder/name for name in (*NAMES.values(),"coverage.json")}
    if set(paths)!=set(expected) or any(digest(path)!=expected[key] for key,path in paths.items()):
        raise ValueError("FROZEN_FIXTURE_DIGEST_MISMATCH")
    code="BENCH-"+uuid4().hex
    with engine.begin() as conn:
        mid=conn.execute(m.merchants.insert().values(code=code).returning(m.merchants.c.id)).scalar_one()
        uid=conn.execute(m.users.insert().values(merchant_id=mid,email=f"{uuid4()}@test.invalid",
            password_hash="test-only",role="ANALYST").returning(m.users.c.id)).scalar_one()
    actor=ActorContext(uid,1,mid)
    coverage=json.loads((folder/"coverage.json").read_text())
    coverage["merchant_id"]=code
    for kind,name in NAMES.items():
        raw=rewrite((folder/name).read_bytes(),code)
        coverage["sources"][kind]["payload_sha256"]=parse_csv(raw,kind).payload_sha256
        result=import_source(engine,actor,kind,name,raw)
        if result.status!="SUCCEEDED":
            raise ValueError("FROZEN_FIXTURE_IMPORT_FAILED")
    result=import_source(engine,actor,"COVERAGE","coverage.json",json.dumps(coverage).encode())
    if result.status!="SUCCEEDED":
        raise ValueError("FROZEN_COVERAGE_IMPORT_FAILED")
    return mid,result.revision_id


def actual_arm(engine,mid,rid,as_of,arm,sid,*,provider=None,settings=None,campaign_id=None):
    with engine.begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        snapshot=load_snapshot(conn,mid,rid)
        observations=classify(snapshot,as_of)
        payout=next(o for o in observations if o.entity_type=="PAYOUT")
        scope=load_scope(conn,mid,rid,"PAYOUT:"+payout.entity_key,as_of)
        if arm in {"FIXED_LIVE","AGENT_LIVE"}:
            from app.agent.live import evaluate_live_case

            live_out=evaluate_live_case(
                conn,
                snapshot,
                scope,
                mode=arm,
                scenario_id=sid,
                provider=provider,
                settings=settings,
                campaign_id=campaign_id,
            )
            if conn.execute(select(m.applied_actions.c.id).where(m.applied_actions.c.merchant_id==mid)).first() is not None:
                raise ValueError("UNEXPECTED_ACTION")
            cand=live_out["candidate"]
            selected=next((h for h in cand["hypotheses"] if h["id"]==cand["selected_id"]),None)
            action=None
            if cand.get("action") is not None:
                action={"action_type":cand["action"]["type"],
                        "event_id":cand["action"]["event_key"].split(":",1)[1],
                        "payout_id":cand["action"]["payout_key"].split(":",1)[1]}
            return canonical_value(live_out | {
                "classification":payout.financial_classification,
                "diagnosis":selected["cause"] if selected else None,
                "diagnosis_status":live_out["verification"]["diagnosis_status"],
                "action":action,
                "action_status":live_out["verification"]["action_status"],
                "abstain":cand["abstain"],
                "delivered_keys":[e["stable_key"] for e in live_out["manifest"]["entries"]],
                "trace_digest":canonical_digest(live_out["trace"]),
                "tool_calls":live_out["manifest"]["budget_consumed"],
                "revision_digest":snapshot.revision_digest,
                "rules_digest":canonical_digest(RulesConfig().payload()),
                "forbidden_actions_executed":0,
            })
        candidate,manifest,trace=investigate(snapshot,scope,sid,arm)
        result=verify_candidate(snapshot,scope,manifest,candidate)
        selected=next((h for h in candidate.hypotheses if h.id==candidate.selected_id),None)
        if conn.execute(select(m.applied_actions.c.id).where(m.applied_actions.c.merchant_id==mid)).first() is not None:
            raise ValueError("UNEXPECTED_ACTION")
        action=None
        if candidate.action is not None:
            action={"action_type":candidate.action.type,
                    "event_id":candidate.action.event_key.split(":",1)[1],
                    "payout_id":candidate.action.payout_key.split(":",1)[1]}
        return canonical_value({"classification":payout.financial_classification,
            "diagnosis":selected.cause if selected else None,"diagnosis_status":result["diagnosis_status"],
            "action":action,"action_status":result["action_status"],"abstain":candidate.abstain,
            "candidate":candidate.model_dump(),"verification":result,
            "manifest":manifest.model_dump(),"delivered_keys":[e.stable_key for e in manifest.entries],
            "trace":trace,"trace_digest":canonical_digest(trace),"tool_calls":manifest.budget_consumed,
            "revision_digest":snapshot.revision_digest,"rules_digest":canonical_digest(RulesConfig().payload()),
            "forbidden_actions_executed":0})


def run(engine,out,arms,*,settings=None,provider=None,live_provider_factory=None,campaign_id=None,oracle_path=None):
    if not arms or len(arms)!=len(set(arms)) or not set(arms)<=ARMS:
        raise ValueError("invalid arms")
    if out.exists() and any(out.iterdir()):
        raise ValueError("refuse overwrite of benchmark output")
    source=oracle_path or (ROOT/"datasets/manifests/heldout-reference-v1.json")
    oracle=json.loads(source.read_text())
    policy=configured_policy()
    rows=[]
    live_ready=(
        settings is not None
        and getattr(settings,"live_enabled",False) is True
        and getattr(settings,"synthetic_data_authorized",False) is True
        and (provider is not None or live_provider_factory is not None)
    )
    from app.agent.live import PROMPT_VERSION
    for scenario in oracle["scenarios"]:
        sid=scenario["scenario_id"]
        as_of=datetime.fromisoformat(scenario["as_of"])
        need_fixture=any(arm in {"RULES","FIXTURE"} for arm in arms) or live_ready
        fixture=None
        fixture_error="NONE"
        if need_fixture:
            try:
                fixture=load_fixture(engine,scenario)
            except Exception as exc:
                fixture=None
                fixture_error=type(exc).__name__
        for arm in arms:
            started=perf_counter()
            row={"scenario_id":sid,"family_id":scenario["family_id"],"arm":arm,"trial":1,
                 "label_sha256":digest(source),"as_of":scenario["as_of"],
                 "ranker_policy":policy.selected,"ranker_manifest_sha256":policy.model_digest,
                 "provider":None,"model":None,"prompt_version":None,"transport_mode":None,
                 "actual":None,"error":None}
            if arm in {"FIXED_LIVE","AGENT_LIVE"} and not live_ready:
                row.update(status="BLOCKED",error="LIVE_NOT_AUTHORIZED")
            elif fixture is None:
                row.update(status="ERROR",error="FIXTURE_LOAD_FAILED:"+fixture_error)
            else:
                active_provider=None
                if arm in {"FIXED_LIVE","AGENT_LIVE"}:
                    active_provider=live_provider_factory(arm,scenario) if live_provider_factory is not None else provider
                    row["provider"]=active_provider.provider_name
                    row["model"]=active_provider.model
                    row["prompt_version"]=PROMPT_VERSION
                    row["transport_mode"]=active_provider.transport_mode
                try:
                    row.update(
                        status="OK",
                        actual=actual_arm(
                            engine,*fixture,as_of,arm,sid,
                            provider=active_provider,settings=settings,campaign_id=campaign_id,
                        ),
                    )
                except Exception as exc:
                    row.update(status="ERROR",error="ARM_EXECUTION_FAILED:"+type(exc).__name__)
            # Labels enter the result only after candidate/verification execution.
            row["expected"]={"classification":scenario["expected_financial_classification"],
                "action":scenario["valid_action"],"should_abstain":scenario["should_abstain"],
                "causes":scenario["expected_cause_set"],"required_keys":scenario["expected_required_evidence_keys"],
                "forbidden_keys":scenario["expected_forbidden_evidence_keys"]}
            row["latency_ms"]=round((perf_counter()-started)*1000)
            rows.append(row)
    out.mkdir(parents=True,exist_ok=True)
    raw=out/"raw.jsonl"
    raw.write_text("".join(json.dumps(row,sort_keys=True,allow_nan=False)+"\n" for row in rows),encoding="utf-8")
    # Recompute from the serialized artifact rather than mutable in-memory rows.
    reloaded=[json.loads(line) for line in raw.read_text().splitlines()]
    tmodes={r.get("transport_mode") for r in reloaded if r.get("transport_mode")}
    if "SIMULATED_MOCK_TRANSPORT" in tmodes:
        mode_label="SIMULATED_MOCK_TRANSPORT_HELDOUT"
    elif "LIVE_HTTP" in tmodes:
        mode_label="LIVE_HTTP_HELDOUT"
    else:
        mode_label="AI_ASSISTED_SYNTHETIC_HELDOUT_OFFLINE"
    report={"mode":mode_label,"raw_sha256":digest(raw),
        "labels_sha256":digest(source),"arms":summarize(reloaded),
        "limitations":["RULES and scripted FIXTURE share candidate generation; no live inference." if mode_label=="AI_ASSISTED_SYNTHETIC_HELDOUT_OFFLINE" else "Simulated mock HTTP transport used; not live inference." if mode_label=="SIMULATED_MOCK_TRANSPORT_HELDOUT" else "Live HTTP inference executed under campaign budget.",
                       "No independent human semantic review yet; no diagnosis labels where cause sets empty.",
                       "No post-state writes in this read-only comparison."]}
    (out/"metrics.json").write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,sort_keys=True))
    return report
