"""Conservative exact-decimal reservation only; does not call a provider.

Current application configuration refuses LIVE. This internal primitive is
tested against explicit synthetic authorization rows, not live billing.
"""
import re
from decimal import Decimal

from sqlalchemy import select

from app.db import models as m
from app.services.approval_service import ResolutionError
from app.services.job_service import fenced
from app.services.workflow_state import audit

MILLION=Decimal(1_000_000)
FIELDS=("models","input_tokens","output_tokens")


def dollars(value,precision=18):
    if not isinstance(value,str) or re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,"+str(precision)+r"})?",value) is None:
        raise ResolutionError("INVALID_BUDGET")
    return Decimal(value)


def quantity(value,maximum):
    if type(value) is not int or not 0<=value<=maximum:
        raise ResolutionError("INVALID_BUDGET")
    return value


def reserve_model(engine,lease,*,input_bound,output_bound,live_enabled=False):
    """Trusted adapter supplies a validated upper bound; no caller endpoint.

    No refund on unknown usage. A future provider adapter must establish the
    provider-specific bound and current pricing before enabling LIVE.
    """
    if live_enabled is not True:
        raise ResolutionError("LIVE_DISABLED")
    incoming=quantity(input_bound,24000)
    outgoing=quantity(output_bound,6000)
    if not incoming or not outgoing:
        raise ResolutionError("INVALID_BUDGET")
    with engine.begin() as conn:
        _,_,job,stamp=fenced(conn,lease)
        if job["mode"] not in {"AGENT_LIVE","FIXED_LIVE"} or job["campaign_id"] is None:
            raise ResolutionError("LIVE_DISABLED")
        campaign=conn.execute(select(m.campaign_budgets).where(m.campaign_budgets.c.id==job["campaign_id"],
            m.campaign_budgets.c.merchant_id==lease.merchant_id).with_for_update()).mappings().one_or_none()
        if (campaign is None or campaign["status"]!="ACTIVE" or campaign["expires_at"]<=stamp
                or campaign["provider"]!=job["provider"] or campaign["model"]!=job["model"]):
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        authorization=conn.execute(select(m.users).where(m.users.c.id==campaign["authorized_by"],
            m.users.c.merchant_id==lease.merchant_id).with_for_update()).mappings().one_or_none()
        if authorization is None or not authorization["active"] or authorization["role"]!="REVIEWER":
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        caps=campaign["caps_json"]
        rates=campaign["price_assumptions_json"]
        if caps.get("synthetic_only") is not True or rates.get("bounds_verified") is not True:
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        if incoming+outgoing>quantity(rates.get("context_tokens"),1_000_000):
            raise ResolutionError("CONTEXT_LIMIT")
        # Unknown pricing is not zero; require explicit decimal rates.
        cost=(Decimal(incoming)*dollars(rates.get("input_per_million_usd"),12)+
              Decimal(outgoing)*dollars(rates.get("output_per_million_usd"),12))/MILLION
        reserved=dict(campaign["reserved_json"])
        counters=dict(job["counters_json"])
        increments={"models":1,"input_tokens":incoming,"output_tokens":outgoing}
        for key in FIELDS:
            cap=quantity(caps.get(key),1_000_000_000)
            used=quantity(reserved.get(key),1_000_000_000)
            job_cap=quantity(job["limit_json"].get(key),24000)
            job_used=quantity(counters.get(key),24000)
            if used+increments[key]>cap or job_used+increments[key]>job_cap:
                raise ResolutionError("BUDGET_EXHAUSTED")
            if key=="models" and job["mode"]=="FIXED_LIVE" and job_used:
                raise ResolutionError("BUDGET_EXHAUSTED")
            reserved[key]=used+increments[key]
            counters[key]=job_used+increments[key]
        total=dollars(reserved.get("usd"))+cost
        if total>dollars(caps.get("usd")):
            raise ResolutionError("BUDGET_EXHAUSTED")
        # Bound rate precision and token products by exact Decimal arithmetic.
        # Persist enough fractional digits to avoid downward rounding.
        reserved["usd"]=format(total,"f")
        conn.execute(m.campaign_budgets.update().where(m.campaign_budgets.c.id==campaign["id"]).values(reserved_json=reserved))
        conn.execute(m.investigations.update().where(m.investigations.c.id==lease.job_id).values(counters_json=counters))
        audit(conn,lease.merchant_id,None,"INVESTIGATION",lease.job_id,"MODEL_RESERVED",stamp,
              payload={"attempt":lease.attempt,"input_bound":incoming,"output_bound":outgoing,"usd":format(cost,"f")})
        return {"reserved_usd":format(cost,"f"),"campaign_reserved":reserved,"job_counters":counters}
