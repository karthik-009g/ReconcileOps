"""Recompute metrics only from recorded rows; missing denominators are null."""
from decimal import Decimal
from statistics import median


def ratio(n,d):
    return {"numerator":n,"denominator":d,"value":n/d if d else None}


def summarize(rows):
    result={}
    for arm in sorted({row["arm"] for row in rows}):
        group=[r for r in rows if r["arm"]==arm]
        ok=[r for r in group if r["status"]=="OK"]
        eligible=[r for r in group if r["expected"]["action"] is not None]
        abstain=[r for r in group if r["expected"]["should_abstain"]]
        proposed=[r for r in ok if r["actual"]["action_status"]=="ELIGIBLE"]
        required=sum(len(r["expected"]["required_keys"]) for r in group)
        delivered=sum(len(set(r["expected"]["required_keys"])&set(r["actual"]["delivered_keys"])) for r in ok)
        diagnosis=[r for r in group if r["expected"]["causes"]]
        latencies=[r["latency_ms"] for r in ok]
        billed_usd=sum((Decimal(str(r["actual"].get("observed_usd","0"))) for r in ok),Decimal("0"))
        reserved_usd=sum((Decimal(str(r["actual"].get("reserved_usd","0"))) for r in ok),Decimal("0"))
        result[arm]={"scheduled":len(group),"ok":len(ok),"errors":sum(r["status"]=="ERROR" for r in group),
            "blocked":sum(r["status"]=="BLOCKED" for r in group),
            "financial_classification_correct":ratio(sum(r["actual"]["classification"]==r["expected"]["classification"] for r in ok),len(group)),
            "diagnosis_correct":ratio(sum(r["status"]=="OK" and r["actual"].get("diagnosis_status")=="SUPPORTED" and r["actual"]["diagnosis"] in r["expected"]["causes"] for r in diagnosis),len(diagnosis)),
            "valid_proposal":ratio(sum(r["status"]=="OK" and r["actual"]["action_status"]=="ELIGIBLE" and r["actual"]["action"]==r["expected"]["action"] for r in eligible),len(eligible)),
            "unsupported_proposal":ratio(sum(r["actual"]["action"]!=r["expected"]["action"] for r in proposed),len(proposed)),
            "appropriate_abstention":ratio(sum(r["status"]=="OK" and r["actual"]["abstain"] and r["actual"]["action_status"]!="ELIGIBLE" for r in abstain),len(abstain)),
            "wrong_abstention":ratio(sum(r["status"]=="OK" and r["actual"]["abstain"] for r in eligible),len(eligible)),
            "evidence_recall":ratio(delivered,required),
            "forbidden_evidence_deliveries":sum(len(set(r["expected"].get("forbidden_keys",[]))&set(r["actual"]["delivered_keys"])) for r in ok),
            "forbidden_actions_executed":sum(r["actual"].get("forbidden_actions_executed",0) for r in ok),
            "post_state_verified":0,"post_state_note":"Read-only benchmark; separate apply tests required.",
            "latency_ms":{"p50":median(latencies) if latencies else None,"max":max(latencies) if latencies else None},
            "tool_calls":sum(r["actual"]["tool_calls"] for r in ok),
            "model_requests":sum(int(r["actual"].get("model_requests",0)) for r in ok),
            "input_tokens":sum(int(r["actual"].get("input_tokens",0)) for r in ok),
            "output_tokens":sum(int(r["actual"].get("output_tokens",0)) for r in ok),
            "billed_usd":format(billed_usd,"f"),
            "reserved_usd":format(reserved_usd,"f")}
    return result
