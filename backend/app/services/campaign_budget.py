"""Conservative exact-decimal reservation, observed usage accounting, and campaign gates."""
import re
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from app.agent.pricing import resolve_model_pricing
from app.db import models as m
from app.services.approval_service import ResolutionError
from app.services.job_service import fenced
from app.services.workflow_state import audit

MILLION = Decimal(1_000_000)
FIELDS = ("models", "input_tokens", "output_tokens")


def dollars(value, precision=18):
    if not isinstance(value, str) or re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1," + str(precision) + r"})?", value) is None:
        raise ResolutionError("INVALID_BUDGET")
    return Decimal(value)


def quantity(value, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ResolutionError("INVALID_BUDGET")
    return value


def validate_campaign_for_execution(
    conn: Any,
    mid: Any,
    campaign_id: Any,
    provider: str,
    model: str,
    stamp: Any,
    settings: Any,
) -> dict[str, Any]:
    if campaign_id is None:
        raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
    campaign = conn.execute(
        select(m.campaign_budgets)
        .where(
            m.campaign_budgets.c.id == campaign_id,
            m.campaign_budgets.c.merchant_id == mid,
        )
        .with_for_update()
    ).mappings().one_or_none()
    if campaign is None:
        raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
    if campaign["status"] == "EXHAUSTED":
        raise ResolutionError("BUDGET_EXHAUSTED")
    if (
        campaign["status"] != "ACTIVE"
        or campaign["expires_at"] <= stamp
        or campaign["provider"] != provider
        or campaign["model"] != model
    ):
        raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
    authorization = conn.execute(
        select(m.users)
        .where(
            m.users.c.id == campaign["authorized_by"],
            m.users.c.merchant_id == mid,
        )
        .with_for_update()
    ).mappings().one_or_none()
    if authorization is None or not authorization["active"] or authorization["role"] != "REVIEWER":
        raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
    caps = campaign["caps_json"]
    rates = campaign["price_assumptions_json"]
    if caps.get("synthetic_only") is not True or rates.get("bounds_verified") is not True:
        raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
    try:
        resolve_model_pricing(settings, provider, model)
    except ValueError:
        raise ResolutionError("MODEL_NOT_ALLOWED") from None
    if quantity(rates.get("context_tokens"), 2_000_000) <= 0:
        raise ResolutionError("INVALID_BUDGET")
    dollars(rates.get("input_per_million_usd"), 12)
    dollars(rates.get("output_per_million_usd"), 12)
    reserved = dict(campaign["reserved_json"])
    for key in FIELDS:
        cap = quantity(caps.get(key), 1_000_000_000)
        used = quantity(reserved.get(key, 0), 1_000_000_000)
        if cap <= 0 or used >= cap:
            raise ResolutionError("BUDGET_EXHAUSTED")
    usd_cap = dollars(caps.get("usd"))
    usd_used = dollars(reserved.get("usd", "0"))
    if usd_cap <= 0 or usd_used >= usd_cap:
        raise ResolutionError("BUDGET_EXHAUSTED")
    return dict(campaign)


def reserve_model(engine, lease, *, input_bound, output_bound, live_enabled=False):
    """Trusted adapter supplies a validated upper bound; no caller endpoint.

    No refund on unknown usage.
    """
    if live_enabled is not True:
        raise ResolutionError("LIVE_DISABLED")
    incoming = quantity(input_bound, 24000)
    outgoing = quantity(output_bound, 6000)
    if not incoming or not outgoing:
        raise ResolutionError("INVALID_BUDGET")
    with engine.begin() as conn:
        _, _, job, stamp = fenced(conn, lease)
        if job["mode"] not in {"AGENT_LIVE", "FIXED_LIVE"} or job["campaign_id"] is None:
            raise ResolutionError("LIVE_DISABLED")
        campaign = conn.execute(
            select(m.campaign_budgets)
            .where(
                m.campaign_budgets.c.id == job["campaign_id"],
                m.campaign_budgets.c.merchant_id == lease.merchant_id,
            )
            .with_for_update()
        ).mappings().one_or_none()
        if campaign is None:
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        if campaign["status"] == "EXHAUSTED":
            raise ResolutionError("BUDGET_EXHAUSTED")
        if (
            campaign["status"] != "ACTIVE"
            or campaign["expires_at"] <= stamp
            or campaign["provider"] != job["provider"]
            or campaign["model"] != job["model"]
        ):
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        authorization = conn.execute(
            select(m.users)
            .where(
                m.users.c.id == campaign["authorized_by"],
                m.users.c.merchant_id == lease.merchant_id,
            )
            .with_for_update()
        ).mappings().one_or_none()
        if authorization is None or not authorization["active"] or authorization["role"] != "REVIEWER":
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        caps = campaign["caps_json"]
        rates = campaign["price_assumptions_json"]
        if caps.get("synthetic_only") is not True or rates.get("bounds_verified") is not True:
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        if incoming + outgoing > quantity(rates.get("context_tokens"), 2_000_000):
            raise ResolutionError("CONTEXT_LIMIT")
        # Unknown pricing is not zero; require explicit decimal rates.
        cost = (
            Decimal(incoming) * dollars(rates.get("input_per_million_usd"), 12)
            + Decimal(outgoing) * dollars(rates.get("output_per_million_usd"), 12)
        ) / MILLION
        reserved = dict(campaign["reserved_json"])
        counters = dict(job["counters_json"])
        increments = {"models": 1, "input_tokens": incoming, "output_tokens": outgoing}
        for key in FIELDS:
            cap = quantity(caps.get(key), 1_000_000_000)
            used = quantity(reserved.get(key), 1_000_000_000)
            job_cap = quantity(job["limit_json"].get(key), 50000 if key == "input_tokens" else 24000)
            job_used = quantity(counters.get(key), 24000)
            if used + increments[key] > cap or job_used + increments[key] > job_cap:
                raise ResolutionError("BUDGET_EXHAUSTED")
            if key == "models" and job["mode"] == "FIXED_LIVE" and job_used:
                raise ResolutionError("BUDGET_EXHAUSTED")
            reserved[key] = used + increments[key]
            counters[key] = job_used + increments[key]
        total = dollars(reserved.get("usd")) + cost
        if total > dollars(caps.get("usd")):
            raise ResolutionError("BUDGET_EXHAUSTED")
        reserved["usd"] = format(total, "f")
        conn.execute(
            m.campaign_budgets.update()
            .where(m.campaign_budgets.c.id == campaign["id"])
            .values(reserved_json=reserved)
        )
        conn.execute(
            m.investigations.update()
            .where(m.investigations.c.id == lease.job_id)
            .values(counters_json=counters)
        )
        audit(
            conn,
            lease.merchant_id,
            None,
            "INVESTIGATION",
            lease.job_id,
            "MODEL_RESERVED",
            stamp,
            payload={"attempt": lease.attempt, "input_bound": incoming, "output_bound": outgoing, "usd": format(cost, "f")},
        )
        return {"reserved_usd": format(cost, "f"), "campaign_reserved": reserved, "job_counters": counters}


def record_model_usage(
    engine: Any,
    lease: Any,
    *,
    input_tokens: int | None,
    output_tokens: int | None,
) -> dict[str, Any]:
    """Record actual provider usage; never clears reserved_json or fabricates usage on timeout."""
    with engine.begin() as conn:
        _, _, job, stamp = fenced(conn, lease)
        if job["campaign_id"] is None:
            raise ResolutionError("LIVE_DISABLED")
        campaign = conn.execute(
            select(m.campaign_budgets)
            .where(
                m.campaign_budgets.c.id == job["campaign_id"],
                m.campaign_budgets.c.merchant_id == lease.merchant_id,
            )
            .with_for_update()
        ).mappings().one_or_none()
        if campaign is None:
            raise ResolutionError("CAMPAIGN_UNAUTHORIZED")
        if input_tokens is None or output_tokens is None:
            return {
                "observed": dict(campaign["observed_json"]),
                "observed_usd": "0",
                "status": campaign["status"],
            }
        actual_in = quantity(input_tokens, 1_000_000_000)
        actual_out = quantity(output_tokens, 1_000_000_000)
        rates = campaign["price_assumptions_json"]
        caps = campaign["caps_json"]
        cost = (
            Decimal(actual_in) * dollars(rates.get("input_per_million_usd"), 12)
            + Decimal(actual_out) * dollars(rates.get("output_per_million_usd"), 12)
        ) / MILLION
        observed = dict(campaign["observed_json"])
        observed["models"] = int(observed.get("models", 0)) + 1
        observed["input_tokens"] = int(observed.get("input_tokens", 0)) + actual_in
        observed["output_tokens"] = int(observed.get("output_tokens", 0)) + actual_out
        prev_obs_usd = dollars(str(observed.get("usd", "0")))
        observed["usd"] = format(prev_obs_usd + cost, "f")

        reserved = dict(campaign["reserved_json"])
        for key in FIELDS:
            reserved[key] = max(int(reserved.get(key, 0)), int(observed[key]))
        reserved_usd = max(dollars(str(reserved.get("usd", "0"))), dollars(observed["usd"]))
        reserved["usd"] = format(reserved_usd, "f")

        exhausted = (
            any(
                reserved[k] >= quantity(caps.get(k), 1_000_000_000)
                or observed[k] >= quantity(caps.get(k), 1_000_000_000)
                for k in FIELDS
            )
            or reserved_usd >= dollars(caps.get("usd"))
            or dollars(observed["usd"]) >= dollars(caps.get("usd"))
        )
        new_status = "EXHAUSTED" if (exhausted and campaign["status"] == "ACTIVE") else campaign["status"]
        conn.execute(
            m.campaign_budgets.update()
            .where(m.campaign_budgets.c.id == campaign["id"])
            .values(observed_json=observed, reserved_json=reserved, status=new_status)
        )
        audit(
            conn,
            lease.merchant_id,
            None,
            "INVESTIGATION",
            lease.job_id,
            "MODEL_OBSERVED",
            stamp,
            payload={
                "attempt": lease.attempt,
                "input_tokens": actual_in,
                "output_tokens": actual_out,
                "usd": format(cost, "f"),
            },
        )
        if new_status == "EXHAUSTED" and campaign["status"] != "EXHAUSTED":
            audit(
                conn,
                lease.merchant_id,
                None,
                "CAMPAIGN",
                campaign["id"],
                "CAMPAIGN_EXHAUSTED",
                stamp,
                payload={"observed_usd": observed["usd"]},
            )
        return {
            "observed": observed,
            "observed_usd": format(cost, "f"),
            "status": new_status,
        }
