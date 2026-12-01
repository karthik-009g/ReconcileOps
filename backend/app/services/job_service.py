"""Durable investigations with DB-clock leases, fenced writes, and live job orchestration."""
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.agent.evidence_verifier import verify_candidate
from app.agent.offline import investigate
from app.agent.tools import load_scope
from app.core.logging import bind_log_context, clear_log_context, get_logger, redact_value
from app.db import models as m
from app.domain.canonical import canonical_digest, canonical_value
from app.domain.workflow import transition
from app.services.approval_service import (
    ResolutionError,
    current_context,
    lock_identity,
    locked,
    publish_verified,
)
from app.services.revision_service import load_snapshot
from app.services.workflow_state import POLICY, audit

ACTIVE = ("QUEUED", "RUNNING")
LIMITS = {"models": 6, "tools": 12, "input_tokens": 24000, "output_tokens": 6000}
ZERO = {k: 0 for k in LIMITS}
_LOG = get_logger("reconcileops.worker")
_ORIGINAL_INVESTIGATE = investigate


@dataclass(frozen=True)
class Lease:
    merchant_id: UUID
    case_id: UUID
    job_id: UUID
    attempt: int
    token: UUID


def clock(conn):
    return conn.execute(select(func.clock_timestamp())).scalar_one()


def enqueue(engine, user, case_id, mode, *, settings=None, campaign_id=None):
    is_live = mode in {"FIXED_LIVE", "AGENT_LIVE"}
    if not is_live and mode not in {"RULES", "FIXTURE"}:
        raise ResolutionError("LIVE_DISABLED")
    if is_live:
        if settings is None or not settings.live_enabled or settings.llm_mode != mode.lower():
            raise ResolutionError("LIVE_DISABLED")
    with engine.begin() as conn:
        merchant = lock_identity(conn, user, "ANALYST")
        mid = merchant["id"]
        case = locked(conn, m.exception_cases, mid, case_id)
        run, obs = current_context(conn, merchant, case)
        stamp = clock(conn)
        campaign = None
        if is_live:
            from app.services.campaign_budget import validate_campaign_for_execution

            campaign = validate_campaign_for_execution(
                conn,
                mid,
                campaign_id,
                settings.llm_provider,
                settings.active_llm_model,
                stamp,
                settings,
            )
        prior = (
            conn.execute(
                select(m.investigations).where(
                    m.investigations.c.merchant_id == mid,
                    m.investigations.c.case_id == case_id,
                    m.investigations.c.status.in_(ACTIVE),
                )
            )
            .mappings()
            .one_or_none()
        )
        if prior:
            if (
                prior["mode"] == mode
                and prior["initiator_id"] == user.user_id
                and (not is_live or prior["campaign_id"] == campaign["id"])
            ):
                return prior["id"]
            raise ResolutionError("ACTIVE_JOB_CONFLICT")
        try:
            state, version = transition(case["workflow_state"], "START", "ANALYST", case["workflow_version"])
        except ValueError:
            raise ResolutionError("ILLEGAL_WORKFLOW") from None
        if mode == "FIXED_LIVE":
            job_limits = LIMITS | {"models": 1, "tools": 0, "auth_version": user.auth_version}
        elif mode == "AGENT_LIVE":
            job_limits = LIMITS | {"input_tokens": 50000, "auth_version": user.auth_version}
        else:
            job_limits = LIMITS | {"auth_version": user.auth_version}
        jid = (
            conn.execute(
                m.investigations.insert()
                .values(
                    merchant_id=mid,
                    case_id=case_id,
                    initiator_id=user.user_id,
                    revision_id=run["revision_id"],
                    observation_hash=obs["relevant_hash"],
                    case_evidence_version=case["evidence_version"],
                    as_of=run["as_of"],
                    rules_digest=run["rules_digest"],
                    policy_version=POLICY,
                    mode=mode,
                    status="QUEUED",
                    provider=campaign["provider"] if campaign else None,
                    model=campaign["model"] if campaign else None,
                    prompt_version=settings.prompt_version if is_live else None,
                    campaign_id=campaign["id"] if campaign else None,
                    requested_at=stamp,
                    queue_expires_at=stamp + timedelta(seconds=120),
                    deadline_at=stamp + timedelta(seconds=210),
                    counters_json=ZERO,
                    limit_json=job_limits,
                )
                .returning(m.investigations.c.id)
            )
            .scalar_one()
        )
        conn.execute(
            m.exception_cases.update()
            .where(m.exception_cases.c.id == case_id)
            .values(workflow_state=state, workflow_version=version, updated_at=stamp)
        )
        audit(conn, mid, user.user_id, "INVESTIGATION", jid, "QUEUED", stamp)
        return jid


def terminate(conn, job, case, status, code, stamp, finding=None):
    mid = job["merchant_id"]
    conn.execute(
        m.investigations.update()
        .where(m.investigations.c.id == job["id"])
        .values(
            status=status,
            lease_token=None,
            lease_until=None,
            finished_at=stamp,
            error_json={"code": code} if code else None,
            finding_json=canonical_value(finding) if finding else None,
        )
    )
    if case["workflow_state"] == "INVESTIGATING" and case["evidence_version"] == job["case_evidence_version"]:
        state, version = transition(
            case["workflow_state"],
            "ABSTAIN" if status in {"NEEDS_EVIDENCE", "COMPLETED"} else "FAIL",
            "SYSTEM",
            case["workflow_version"],
        )
        conn.execute(
            m.exception_cases.update()
            .where(m.exception_cases.c.id == case["id"])
            .values(workflow_state=state, workflow_version=version, updated_at=stamp)
        )
    audit(conn, mid, None, "INVESTIGATION", job["id"], status, stamp, payload={"code": code})


def _resolve_settings(settings):
    if settings is not None:
        return settings
    from app.core.config import Settings

    try:
        return Settings()
    except Exception:
        return None


def sweep_expired_jobs(engine, merchant_id=None) -> int:
    swept = 0
    with engine.begin() as conn:
        stamp = clock(conn)
        query = (
            select(m.investigations.c.id, m.investigations.c.merchant_id, m.investigations.c.case_id)
            .where(
                ((m.investigations.c.status == "QUEUED") & (
                    (m.investigations.c.queue_expires_at <= stamp)
                    | (m.investigations.c.deadline_at <= stamp)
                ))
                | ((m.investigations.c.status == "RUNNING") & (
                    (m.investigations.c.deadline_at <= stamp)
                    | (
                        (m.investigations.c.lease_until <= stamp)
                        & (m.investigations.c.attempt_no >= 2)
                    )
                    | (
                        m.investigations.c.first_claim_at.is_not(None)
                        & (m.investigations.c.first_claim_at + timedelta(seconds=90) <= stamp)
                    )
                ))
            )
            .order_by(m.investigations.c.requested_at, m.investigations.c.id)
            .limit(64)
        )
        if merchant_id is not None:
            query = query.where(m.investigations.c.merchant_id == merchant_id)
        candidates = conn.execute(query).all()
        for jid, mid, cid in candidates:
            merchant = (
                conn.execute(
                    select(m.merchants)
                    .where(m.merchants.c.id == mid)
                    .with_for_update(skip_locked=True)
                )
                .mappings()
                .one_or_none()
            )
            if merchant is None:
                continue
            case = locked(conn, m.exception_cases, mid, cid)
            job = (
                conn.execute(
                    select(m.investigations)
                    .where(m.investigations.c.id == jid, m.investigations.c.merchant_id == mid)
                    .with_for_update(skip_locked=True)
                )
                .mappings()
                .one_or_none()
            )
            if job is None or job["status"] not in ACTIVE:
                continue
            stamp = clock(conn)
            first = job["first_claim_at"]
            deadline = min(job["deadline_at"], first + timedelta(seconds=90)) if first is not None else job["deadline_at"]
            if stamp >= deadline or (job["status"] == "QUEUED" and stamp >= job["queue_expires_at"]):
                terminate(conn, job, case, "EXPIRED", "DEADLINE", stamp)
                swept += 1
            elif job["status"] == "RUNNING" and job["lease_until"] <= stamp and job["attempt_no"] >= 2:
                terminate(conn, job, case, "FAILED", "RETRY_OR_BUDGET_EXHAUSTED", stamp)
                swept += 1
    if swept:
        _LOG.info("expired_jobs_swept", swept_count=swept)
    return swept


def claim_next(engine, merchant_id=None, *, settings=None):
    # Candidate read is nonlocking. Lock merchant first, then case and job
    # in consistent order; competing workers skip locked merchant/job rows.
    with engine.begin() as conn:
        stamp = clock(conn)
        query = (
            select(m.investigations.c.id, m.investigations.c.merchant_id, m.investigations.c.case_id)
            .where(
                (m.investigations.c.status == "QUEUED")
                | ((m.investigations.c.status == "RUNNING") & (m.investigations.c.lease_until <= stamp))
            )
            .order_by(m.investigations.c.requested_at, m.investigations.c.id)
            .limit(64)
        )
        if merchant_id is not None:
            query = query.where(m.investigations.c.merchant_id == merchant_id)
        candidates = conn.execute(query).all()
        for jid, mid, cid in candidates:
            merchant = (
                conn.execute(
                    select(m.merchants)
                    .where(m.merchants.c.id == mid)
                    .with_for_update(skip_locked=True)
                )
                .mappings()
                .one_or_none()
            )
            if merchant is None:
                continue
            case = locked(conn, m.exception_cases, mid, cid)
            job = (
                conn.execute(
                    select(m.investigations)
                    .where(m.investigations.c.id == jid, m.investigations.c.merchant_id == mid)
                    .with_for_update(skip_locked=True)
                )
                .mappings()
                .one_or_none()
            )
            if job is None or job["status"] not in ACTIVE:
                continue
            stamp = clock(conn)
            if job["status"] == "RUNNING" and job["lease_until"] > stamp:
                continue
            first = job["first_claim_at"] or stamp
            deadline = min(job["deadline_at"], first + timedelta(seconds=90))
            if stamp >= deadline or (job["first_claim_at"] is None and stamp >= job["queue_expires_at"]):
                terminate(conn, job, case, "EXPIRED", "DEADLINE", stamp)
                continue
            if (
                job["attempt_no"] >= 2
                or job["counters_json"]["models"] >= job["limit_json"]["models"]
                or (job["limit_json"]["tools"] > 0 and job["counters_json"]["tools"] >= job["limit_json"]["tools"])
            ):
                terminate(conn, job, case, "FAILED", "RETRY_OR_BUDGET_EXHAUSTED", stamp)
                continue
            if job["mode"] in {"FIXED_LIVE", "AGENT_LIVE"}:
                active_settings = _resolve_settings(settings)
                if (
                    active_settings is None
                    or not active_settings.live_enabled
                    or active_settings.llm_mode != job["mode"].lower()
                ):
                    terminate(conn, job, case, "FAILED", "LIVE_DISABLED", stamp)
                    continue
                if not active_settings.has_provider_key(job["provider"]):
                    terminate(conn, job, case, "FAILED", "PROVIDER_AUTH_FAILED", stamp)
                    continue
                from app.services.campaign_budget import validate_campaign_for_execution

                try:
                    validate_campaign_for_execution(
                        conn,
                        mid,
                        job["campaign_id"],
                        job["provider"],
                        job["model"],
                        stamp,
                        active_settings,
                    )
                except ResolutionError as exc:
                    terminate(conn, job, case, "FAILED", exc.code, stamp)
                    continue
            elif job["mode"] not in {"RULES", "FIXTURE"}:
                terminate(conn, job, case, "FAILED", "LIVE_DISABLED", stamp)
                continue
            token = uuid4()
            attempt = job["attempt_no"] + 1
            conn.execute(
                m.investigations.update()
                .where(m.investigations.c.id == jid)
                .values(
                    status="RUNNING",
                    attempt_no=attempt,
                    lease_token=token,
                    first_claim_at=first,
                    deadline_at=deadline,
                    queue_expires_at=min(job["queue_expires_at"], deadline),
                    lease_until=min(deadline, stamp + timedelta(seconds=30)),
                )
            )
            audit(conn, mid, None, "INVESTIGATION", jid, "CLAIMED", stamp, payload={"attempt": attempt})
            return Lease(mid, cid, jid, attempt, token)
    return None


def fenced(conn, lease):
    merchant = (
        conn.execute(select(m.merchants).where(m.merchants.c.id == lease.merchant_id).with_for_update())
        .mappings()
        .one()
    )
    case = locked(conn, m.exception_cases, lease.merchant_id, lease.case_id)
    job = locked(conn, m.investigations, lease.merchant_id, lease.job_id)
    stamp = clock(conn)
    if (
        job["case_id"] != lease.case_id
        or job["status"] != "RUNNING"
        or job["attempt_no"] != lease.attempt
        or job["lease_token"] != lease.token
        or min(job["lease_until"], job["deadline_at"]) <= stamp
    ):
        raise ResolutionError("LEASE_LOST")
    return merchant, case, job, stamp


def heartbeat(engine, lease, reserve_tool=False):
    with engine.begin() as conn:
        _, _, job, stamp = fenced(conn, lease)
        counters = dict(job["counters_json"])
        if reserve_tool:
            if counters["tools"] >= job["limit_json"]["tools"]:
                raise ResolutionError("BUDGET_EXHAUSTED")
            counters["tools"] += 1
        conn.execute(
            m.investigations.update()
            .where(m.investigations.c.id == lease.job_id)
            .values(counters_json=counters, lease_until=min(job["deadline_at"], stamp + timedelta(seconds=30)))
        )


def append_step(engine, lease, trace):
    kind = trace.get("kind", "TOOL")
    if kind not in {"MODEL_REQUEST", "TOOL", "RESULT", "ERROR"}:
        raise ResolutionError("INVALID_STEP_KIND")
    with engine.begin() as conn:
        _, _, job, stamp = fenced(conn, lease)
        sequence = 1 + (
            conn.execute(
                select(func.coalesce(func.max(m.investigation_steps.c.sequence_no), 0)).where(
                    m.investigation_steps.c.investigation_id == lease.job_id,
                    m.investigation_steps.c.attempt_no == lease.attempt,
                )
            ).scalar_one()
        )
        if kind == "TOOL":
            total = conn.execute(
                select(func.count())
                .select_from(m.investigation_steps)
                .where(
                    m.investigation_steps.c.investigation_id == lease.job_id,
                    m.investigation_steps.c.kind == "TOOL",
                )
            ).scalar_one()
            if total >= job["counters_json"]["tools"]:
                raise ResolutionError("TOOL_TRACE_NOT_RESERVED")
            if job["mode"] == "FIXTURE" and trace.get("call_id") != f"call-{sequence}":
                raise ResolutionError("TOOL_TRACE_SEQUENCE_MISMATCH")
            payload = {"tool": trace["tool"], "ranking": trace.get("ranking")}
            if trace.get("call_id") is not None:
                payload["call_id"] = trace["call_id"]
            conn.execute(
                m.investigation_steps.insert().values(
                    merchant_id=lease.merchant_id,
                    investigation_id=lease.job_id,
                    attempt_no=lease.attempt,
                    sequence_no=sequence,
                    kind="TOOL",
                    request_digest=trace["request_digest"] or canonical_digest({"status": trace["status"]}),
                    redacted_payload_json=payload,
                    result_digest=trace["result_digest"],
                    evidence_keys_json=trace["evidence_keys"],
                    elapsed_ms=trace["elapsed_ms"],
                    reserved_tokens_json={},
                    status=trace["status"],
                )
            )
        else:
            if kind in {"MODEL_REQUEST", "RESULT"} and job["counters_json"]["models"] < 1:
                raise ResolutionError("MODEL_TRACE_NOT_RESERVED")
            raw_payload = trace.get("redacted_payload") or {}
            safe_payload = canonical_value(redact_value(raw_payload))
            req_digest = trace.get("request_digest") or canonical_digest({"kind": kind, "status": trace["status"]})
            conn.execute(
                m.investigation_steps.insert().values(
                    merchant_id=lease.merchant_id,
                    investigation_id=lease.job_id,
                    attempt_no=lease.attempt,
                    sequence_no=sequence,
                    kind=kind,
                    provider_request_id=trace.get("provider_request_id"),
                    request_digest=req_digest,
                    redacted_payload_json=safe_payload,
                    result_digest=trace.get("result_digest"),
                    evidence_keys_json=trace.get("evidence_keys") or [],
                    elapsed_ms=int(trace.get("elapsed_ms") or 0),
                    reserved_tokens_json=canonical_value(trace.get("reserved_tokens") or {}),
                    observed_tokens_json=(
                        canonical_value(trace["observed_tokens"])
                        if trace.get("observed_tokens") is not None
                        else None
                    ),
                    status=trace["status"],
                )
            )
        conn.execute(
            m.investigations.update()
            .where(m.investigations.c.id == lease.job_id)
            .values(lease_until=min(job["deadline_at"], stamp + timedelta(seconds=30)))
        )


def finish(engine, lease, candidate, manifest):
    with engine.begin() as conn:
        merchant, case, job, stamp = fenced(conn, lease)
        initiator = locked(conn, m.users, lease.merchant_id, job["initiator_id"])
        if (
            not initiator["active"]
            or initiator["role"] != "ANALYST"
            or initiator["auth_version"] != job["limit_json"]["auth_version"]
        ):
            terminate(conn, job, case, "FAILED", "INITIATOR_REVOKED", stamp)
            return None
        try:
            run, obs = current_context(conn, merchant, case)
            if (
                run["revision_id"] != job["revision_id"]
                or obs["relevant_hash"] != job["observation_hash"]
                or run["as_of"] != job["as_of"]
                or case["evidence_version"] != job["case_evidence_version"]
            ):
                raise ResolutionError("STALE_CONTEXT")
        except ResolutionError:
            terminate(conn, job, case, "STALE", "STALE_CONTEXT", stamp)
            return None
        if (
            manifest.scenario_or_job_id != str(job["id"])
            or manifest.attempt != lease.attempt
            or manifest.arm != job["mode"]
        ):
            terminate(conn, job, case, "FAILED", "MANIFEST_ATTEMPT_MISMATCH", stamp)
            return None
        snapshot = load_snapshot(conn, lease.merchant_id, job["revision_id"])
        scope = load_scope(
            conn,
            lease.merchant_id,
            job["revision_id"],
            case["entity_type"] + ":" + case["stable_entity_key"],
            job["as_of"],
        )
        if job["mode"] == "FIXTURE":
            steps = conn.execute(
                select(
                    m.investigation_steps.c.sequence_no,
                    m.investigation_steps.c.evidence_keys_json,
                    m.investigation_steps.c.status,
                )
                .where(
                    m.investigation_steps.c.investigation_id == job["id"],
                    m.investigation_steps.c.attempt_no == lease.attempt,
                    m.investigation_steps.c.kind == "TOOL",
                )
                .order_by(m.investigation_steps.c.sequence_no)
            ).all()
            # ManifestBuilder records the first actual delivery of each key.
            delivered = {}
            for sequence, keys, status in steps:
                if status == "OK":
                    for key in keys:
                        delivered.setdefault(key, f"call-{sequence}")
            claimed = {entry.stable_key: entry.source_call_id for entry in manifest.entries}
            if (
                delivered != claimed
                or len(steps) != manifest.budget_consumed
                or [step.sequence_no for step in steps] != list(range(1, len(steps) + 1))
                or manifest.budget_consumed > job["counters_json"]["tools"]
            ):
                terminate(conn, job, case, "FAILED", "MANIFEST_TRACE_MISMATCH", stamp)
                return None
        elif job["mode"] == "FIXED_LIVE":
            tool_count = conn.execute(
                select(func.count())
                .select_from(m.investigation_steps)
                .where(
                    m.investigation_steps.c.investigation_id == job["id"],
                    m.investigation_steps.c.attempt_no == lease.attempt,
                    m.investigation_steps.c.kind == "TOOL",
                )
            ).scalar_one()
            model_req_count = conn.execute(
                select(func.count())
                .select_from(m.investigation_steps)
                .where(
                    m.investigation_steps.c.investigation_id == job["id"],
                    m.investigation_steps.c.attempt_no == lease.attempt,
                    m.investigation_steps.c.kind == "MODEL_REQUEST",
                )
            ).scalar_one()
            if (
                manifest.budget_consumed != 0
                or tool_count != 0
                or model_req_count > 1
                or job["counters_json"]["models"] > 1
                or job["counters_json"]["tools"] != 0
                or any(entry.source_call_id != "fixed-context" for entry in manifest.entries)
            ):
                terminate(conn, job, case, "FAILED", "MANIFEST_TRACE_MISMATCH", stamp)
                return None
        elif job["mode"] == "AGENT_LIVE":
            steps = conn.execute(
                select(
                    m.investigation_steps.c.sequence_no,
                    m.investigation_steps.c.evidence_keys_json,
                    m.investigation_steps.c.status,
                    m.investigation_steps.c.redacted_payload_json,
                )
                .where(
                    m.investigation_steps.c.investigation_id == job["id"],
                    m.investigation_steps.c.attempt_no == lease.attempt,
                    m.investigation_steps.c.kind == "TOOL",
                )
                .order_by(m.investigation_steps.c.sequence_no)
            ).all()
            model_req_count = conn.execute(
                select(func.count())
                .select_from(m.investigation_steps)
                .where(
                    m.investigation_steps.c.investigation_id == job["id"],
                    m.investigation_steps.c.attempt_no == lease.attempt,
                    m.investigation_steps.c.kind == "MODEL_REQUEST",
                )
            ).scalar_one()
            delivered = {}
            for sequence, keys, status, payload in steps:
                if status == "OK":
                    cid = (payload or {}).get("call_id") or f"call-{sequence}"
                    for key in keys:
                        delivered.setdefault(key, cid)
            claimed = {entry.stable_key: entry.source_call_id for entry in manifest.entries}
            if (
                delivered != claimed
                or len(steps) != manifest.budget_consumed
                or manifest.budget_consumed > job["counters_json"]["tools"]
                or model_req_count > job["counters_json"]["models"]
            ):
                terminate(conn, job, case, "FAILED", "MANIFEST_TRACE_MISMATCH", stamp)
                return None
        result = verify_candidate(snapshot, scope, manifest, candidate)
        if result["action_status"] == "ELIGIBLE":
            return publish_verified(conn, merchant, case, job, candidate, manifest)
        # A supported non-action diagnosis may complete the investigation, but
        # the unresolved financial case must remain NEEDS_EVIDENCE, never MATCHED.
        status = "COMPLETED" if result["diagnosis_status"] == "SUPPORTED" and result["action_status"] == "NONE" else "NEEDS_EVIDENCE"
        terminate(
            conn,
            job,
            case,
            status,
            None,
            stamp,
            finding=result | {"candidate": candidate.model_dump(), "access_manifest": manifest.model_dump()},
        )
        return None


def execute_one(engine, merchant_id=None, *, settings=None, provider=None):
    lease = claim_next(engine, merchant_id) if settings is None else claim_next(engine, merchant_id, settings=settings)
    if lease is None:
        return False
    clear_log_context()
    bind_log_context(
        correlation_id=str(lease.job_id),
        job_id=str(lease.job_id),
        case_id=str(lease.case_id),
        merchant_id=str(lease.merchant_id),
        attempt=lease.attempt,
    )
    try:
        with engine.connect() as conn:
            job = dict(
                conn.execute(
                    select(m.investigations).where(
                        m.investigations.c.id == lease.job_id,
                        m.investigations.c.merchant_id == lease.merchant_id,
                    )
                )
                .mappings()
                .one()
            )
            case = (
                conn.execute(
                    select(m.exception_cases).where(
                        m.exception_cases.c.id == lease.case_id,
                        m.exception_cases.c.merchant_id == lease.merchant_id,
                    )
                )
                .mappings()
                .one()
            )
            bind_log_context(mode=job["mode"], provider=job["provider"], model=job["model"])
            _LOG.info("job_claimed", status="RUNNING")
            use_offline_dispatch = job["mode"] in {"RULES", "FIXTURE"} or (
                investigate is not _ORIGINAL_INVESTIGATE
            )
            if use_offline_dispatch:
                snapshot = load_snapshot(conn, lease.merchant_id, job["revision_id"])
                scope = load_scope(
                    conn,
                    lease.merchant_id,
                    job["revision_id"],
                    case["entity_type"] + ":" + case["stable_entity_key"],
                    job["as_of"],
                )
        if use_offline_dispatch:
            heartbeat(engine, lease)
            candidate, manifest, _ = investigate(
                snapshot,
                scope,
                lease.job_id,
                job["mode"],
                lease.attempt,
                before_tool=lambda: heartbeat(engine, lease, reserve_tool=True),
                after_tool=lambda trace: append_step(engine, lease, trace),
            )
            heartbeat(engine, lease)
            finish(engine, lease, candidate, manifest)
        else:
            from app.agent.live import execute_live_job
            from app.agent.provider import build_provider

            active_settings = _resolve_settings(settings)
            if active_settings is None or not active_settings.live_enabled:
                raise ResolutionError("LIVE_DISABLED")
            active_provider = provider or build_provider(
                job["provider"], settings=active_settings, model=job["model"]
            )
            execute_live_job(engine, lease, job, provider=active_provider, settings=active_settings)
        _LOG.info("job_finished", status="DONE")
    except Exception as exc:
        from app.agent.live import LiveExecutionError
        from app.agent.provider import ProviderError

        if isinstance(exc, (ResolutionError, LiveExecutionError, ProviderError)):
            code = exc.code
        elif isinstance(exc, TimeoutError):
            code = "TOOL_TIMEOUT"
        else:
            code = "OFFLINE_EXECUTION_FAILED"
        _LOG.warning("job_failed", status="FAILED", error_code=code)
        try:
            with engine.begin() as conn:
                _, case, job, stamp = fenced(conn, lease)
                terminate(conn, job, case, "FAILED", code, stamp)
        except ResolutionError:
            # Delayed/stale attempt may not write any further rows.
            pass
    finally:
        clear_log_context()
    return True
