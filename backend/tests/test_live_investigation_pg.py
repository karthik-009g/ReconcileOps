"""PostgreSQL integration tests for live investigation lifecycle, fencing, budgets, and errors."""
import json
from datetime import datetime, timedelta
from secrets import token_hex
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_jobs import row, world
from test_reconciler import ROOT, load
from test_reconciler import engine as engine

from app.agent.live import PROMPT_VERSION, evaluate_live_case
from app.agent.provider import build_provider
from app.agent.registry import Registry
from app.agent.tools import build_scope, load_scope
from app.core.config import Settings
from app.core.security import Identity, issue_token
from app.db import models as m
from app.main import create_app
from app.services import job_service as jobs
from app.services.import_service import ActorContext
from app.services.reconcile_service import run_reconciliation

FAKE_GEMINI_KEY = "AIza" + "SyDummyPgTestKey12345678901234567890123"
FAKE_MODEL = "gemini-test-model-001"
PILOT_AS_OF = datetime.fromisoformat("2026-11-24T12:00:00+05:30")


def _pricing_json() -> str:
    return json.dumps({
        "gemini": {
            FAKE_MODEL: {
                "input_per_million_usd": "1",
                "output_per_million_usd": "2",
                "context_tokens": 32768,
                "bounds_verified": True,
            }
        }
    })


def _live_settings(*, mode: str = "agent_live", live_enabled: bool = True) -> Settings:
    if not live_enabled:
        return Settings(
            _env_file=None,
            app_env="test",
            database_url=Settings().database_url,
            jwt_secret=token_hex(32),
            live_enabled=False,
        )
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=Settings().database_url,
        jwt_secret=token_hex(32),
        live_enabled=True,
        llm_mode=mode,
        llm_provider="gemini",
        gemini_api_key=FAKE_GEMINI_KEY,
        gemini_model=FAKE_MODEL,
        gemini_model_allowlist=(FAKE_MODEL,),
        llm_pricing_json=_pricing_json(),
        provider_timeout_seconds=10.0,
        campaign_max_requests=10,
        campaign_max_input_tokens=50000,
        campaign_max_output_tokens=10000,
        campaign_max_cost_usd="5.00",
        synthetic_data_authorized=True,
    )


def _create_campaign(
    engine,
    mid,
    reviewer,
    *,
    models_cap: int = 6,
    input_cap: int = 50000,
    output_cap: int = 10000,
    usd_cap: str = "5.00",
    status: str = "ACTIVE",
    synthetic_only: bool = True,
    bounds_verified: bool = True,
    expired: bool = False,
    model: str = FAKE_MODEL,
):
    with engine.begin() as conn:
        stamp = jobs.clock(conn)
        return conn.execute(
            m.campaign_budgets.insert()
            .values(
                merchant_id=mid,
                authorized_by=reviewer.user_id,
                provider="gemini",
                model=model,
                caps_json={
                    "models": models_cap,
                    "input_tokens": input_cap,
                    "output_tokens": output_cap,
                    "usd": usd_cap,
                    "synthetic_only": synthetic_only,
                },
                price_assumptions_json={
                    "bounds_verified": bounds_verified,
                    "context_tokens": 32768,
                    "input_per_million_usd": "1",
                    "output_per_million_usd": "2",
                },
                reserved_json={"models": 0, "input_tokens": 0, "output_tokens": 0, "usd": "0"},
                observed_json={},
                expires_at=stamp - timedelta(seconds=5) if expired else stamp + timedelta(seconds=300),
                status=status,
            )
            .returning(m.campaign_budgets.c.id)
        ).scalar_one()


def _world_folder(engine, folder):
    mid, snapshot = load(engine, folder)
    with engine.begin() as conn:
        u = conn.execute(select(m.users).where(m.users.c.merchant_id == mid)).mappings().one()
        analyst = Identity(u["id"], mid, u["email"], "ANALYST", 1)
        rev_email = f"{uuid4()}@test.invalid"
        rev_id = conn.execute(
            m.users.insert()
            .values(merchant_id=mid, email=rev_email, role="REVIEWER", password_hash="test-only")
            .returning(m.users.c.id)
        ).scalar_one()
        reviewer = Identity(rev_id, mid, rev_email, "REVIEWER", 1)
    run_reconciliation(engine, ActorContext(analyst.user_id, 1, mid), PILOT_AS_OF)
    with engine.connect() as conn:
        cid = conn.execute(
            select(m.exception_cases.c.id).where(m.exception_cases.c.merchant_id == mid)
        ).scalar_one()
    return mid, snapshot, analyst, reviewer, cid


def _gemini_text_resp(text: str, *, req_id: str = "g-1", in_tok: int = 200, out_tok: int = 50) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"x-goog-request-id": req_id},
        json={
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}],
            "usageMetadata": {"promptTokenCount": in_tok, "candidatesTokenCount": out_tok},
        },
    )


def _gemini_tool_resp(calls: list[tuple[str, dict]], *, req_id: str = "g-tool", in_tok: int = 150, out_tok: int = 30) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"x-goog-request-id": req_id},
        json={
            "candidates": [{
                "finishReason": "STOP",
                "content": {
                    "parts": [{"functionCall": {"name": name, "args": args}} for name, args in calls]
                },
            }],
            "usageMetadata": {"promptTokenCount": in_tok, "candidatesTokenCount": out_tok},
        },
    )


def _valid_link_candidate_dict() -> dict:
    return {
        "case_key": "PAYOUT:PO-1001",
        "hypotheses": [{
            "id": "H1",
            "cause": "MISSING_ASSOCIATION",
            "candidate_event_key": "EVENT:EV-4",
            "evidence_keys": ["EVENT:EV-4", "PAYOUT:PO-1001", "EVIDENCE:MAP-1", "BANK:BK-1"],
            "contradictory_keys": [],
            "claims": [{
                "predicate": "PROVIDER_MAP_SUPPORTS_LINK",
                "keys": ["EVIDENCE:MAP-1", "EVENT:EV-4", "PAYOUT:PO-1001"],
            }],
            "next_evidence_needed": [],
        }],
        "selected_id": "H1",
        "action": {
            "type": "LINK_EXISTING_EVENT",
            "event_key": "EVENT:EV-4",
            "payout_key": "PAYOUT:PO-1001",
        },
        "abstain": False,
        "summary": "Authoritative map MAP-1 supports linking EV-4 to PO-1001.",
    }


def _abstain_candidate_dict() -> dict:
    return {
        "case_key": "PAYOUT:PO-1001",
        "hypotheses": [],
        "selected_id": None,
        "action": None,
        "abstain": True,
        "summary": "No authoritative PROVIDER_MAP found for EV-4.",
    }


def test_live_api_admission_gates_fail_closed(engine) -> None:
    mid, _, analyst, reviewer, cid = world(engine)
    # 503 when disabled
    s_off = _live_settings(live_enabled=False)
    with TestClient(create_app(s_off)) as client:
        ah = {"Authorization": "Bearer " + issue_token(analyst, s_off)}
        r = client.post(f"/api/v1/cases/{cid}/investigations", headers=ah, json={"mode": "FIXED_LIVE"})
        assert r.status_code == 503 and r.json()["error"]["code"] == "LIVE_DISABLED"

    # 403 / 409 / 503 when live enabled
    s_on = _live_settings(mode="fixed_live")
    revoked_camp = _create_campaign(engine, mid, reviewer, status="REVOKED")
    wrong_model_camp = _create_campaign(engine, mid, reviewer, model="other-model")
    exhausted_camp = _create_campaign(engine, mid, reviewer, status="EXHAUSTED")
    valid_camp = _create_campaign(engine, mid, reviewer)
    with TestClient(create_app(s_on)) as client:
        ah = {"Authorization": "Bearer " + issue_token(analyst, s_on)}
        path = f"/api/v1/cases/{cid}/investigations"
        # Mode mismatch -> 503
        assert client.post(path, headers=ah, json={"mode": "AGENT_LIVE", "campaign_id": str(valid_camp)}).status_code == 503
        # Missing campaign_id -> 403
        r_missing = client.post(path, headers=ah, json={"mode": "FIXED_LIVE"})
        assert r_missing.status_code == 403 and r_missing.json()["error"]["code"] == "CAMPAIGN_UNAUTHORIZED"
        # Revoked -> 403
        assert client.post(path, headers=ah, json={"mode": "FIXED_LIVE", "campaign_id": str(revoked_camp)}).status_code == 403
        # Wrong model -> 403
        assert client.post(path, headers=ah, json={"mode": "FIXED_LIVE", "campaign_id": str(wrong_model_camp)}).status_code == 403
        # Exhausted -> 409
        r_ex = client.post(path, headers=ah, json={"mode": "FIXED_LIVE", "campaign_id": str(exhausted_camp)})
        assert r_ex.status_code == 409 and r_ex.json()["error"]["code"] == "BUDGET_EXHAUSTED"
        # Valid -> 202
        r_ok = client.post(path, headers=ah, json={"mode": "FIXED_LIVE", "campaign_id": str(valid_camp)})
        assert r_ok.status_code == 202
        jid = r_ok.json()["investigation_id"]
    stored = row(engine, jid)
    assert stored["provider"] == "gemini"
    assert stored["model"] == FAKE_MODEL
    assert stored["prompt_version"] == PROMPT_VERSION
    assert stored["campaign_id"] == valid_camp


def test_fixed_live_happy_path_and_malformed_zero_repairs(engine) -> None:
    mid, _, analyst, reviewer, cid = world(engine)
    s_fixed = _live_settings(mode="fixed_live")
    camp = _create_campaign(engine, mid, reviewer, models_cap=1)
    jid = jobs.enqueue(engine, analyst, cid, "FIXED_LIVE", settings=s_fixed, campaign_id=camp)

    calls = 0

    def happy_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return _gemini_text_resp(json.dumps(_valid_link_candidate_dict()), req_id="req-fixed-ok", in_tok=300, out_tok=80)

    provider = build_provider("gemini", settings=s_fixed, transport=httpx.MockTransport(happy_handler))
    assert jobs.execute_one(engine, mid, settings=s_fixed, provider=provider) is True
    assert calls == 1
    stored = row(engine, jid)
    assert stored["status"] == "COMPLETED"
    assert stored["counters_json"]["models"] == 1 and stored["counters_json"]["tools"] == 0
    with engine.connect() as conn:
        steps = conn.execute(
            select(m.investigation_steps)
            .where(m.investigation_steps.c.investigation_id == jid)
            .order_by(m.investigation_steps.c.sequence_no)
        ).mappings().all()
        assert [s["kind"] for s in steps] == ["MODEL_REQUEST", "RESULT"]
        budget = conn.execute(select(m.campaign_budgets).where(m.campaign_budgets.c.id == camp)).mappings().one()
        assert budget["status"] == "EXHAUSTED"
        assert budget["observed_json"]["models"] == 1
        assert budget["observed_json"]["input_tokens"] == 300
        assert budget["observed_json"]["output_tokens"] == 80
        prop = conn.execute(
            select(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id == jid)
        ).mappings().one()
        assert prop["manifest_json"]["budget_consumed"] == 0
        assert all(e["access_kind"] == "FIXED_CONTEXT" for e in prop["manifest_json"]["entries"])

    # Malformed response in FIXED_LIVE -> 0 repairs, 1 HTTP call, FAILED, 0 proposals
    mid2, _, analyst2, reviewer2, cid2 = world(engine)
    camp2 = _create_campaign(engine, mid2, reviewer2)
    jid2 = jobs.enqueue(engine, analyst2, cid2, "FIXED_LIVE", settings=s_fixed, campaign_id=camp2)
    malformed_calls = 0

    def bad_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal malformed_calls
        malformed_calls += 1
        return _gemini_text_resp("{bad json", req_id="req-fixed-bad")

    bad_provider = build_provider("gemini", settings=s_fixed, transport=httpx.MockTransport(bad_handler))
    assert jobs.execute_one(engine, mid2, settings=s_fixed, provider=bad_provider) is True
    assert malformed_calls == 1
    assert row(engine, jid2)["status"] == "FAILED"
    assert row(engine, jid2)["error_json"]["code"] == "MALFORMED_PROVIDER_RESPONSE"
    with engine.connect() as conn:
        assert conn.execute(
            select(func.count()).select_from(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id == jid2)
        ).scalar_one() == 0


def test_agent_live_paired_perturbation_pilot_p1_vs_nomap(engine) -> None:
    s_agent = _live_settings(mode="agent_live")

    # 1. PILOT-P1 (has MAP-1) -> ELIGIBLE proposal
    mid1, _, analyst1, reviewer1, cid1 = _world_folder(engine, ROOT / "datasets/fixtures/PILOT-P1")
    camp1 = _create_campaign(engine, mid1, reviewer1)
    jid1 = jobs.enqueue(engine, analyst1, cid1, "AGENT_LIVE", settings=s_agent, campaign_id=camp1)

    turn1 = 0

    def pilot_p1_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal turn1
        turn1 += 1
        if turn1 == 1:
            return _gemini_tool_resp([("get_case_summary", {})], req_id="p1-1")
        if turn1 == 2:
            return _gemini_tool_resp([
                ("get_source_evidence", {"stable_key": "PAYOUT:PO-1001"}),
                ("get_source_evidence", {"stable_key": "BANK:BK-1"}),
                ("search_operational_evidence", {"query": "TKT9", "kind": "NOTE"}),
            ], req_id="p1-2")
        if turn1 == 3:
            return _gemini_tool_resp([
                ("search_operational_evidence", {"query": "RSV-1", "kind": "PROVIDER_MAP"}),
                ("get_source_evidence", {"stable_key": "EVIDENCE:MAP-1"}),
                ("get_source_evidence", {"stable_key": "EVENT:EV-4"}),
                ("simulate_candidate_link", {"event_key": "EVENT:EV-4"}),
            ], req_id="p1-3")
        return _gemini_text_resp(json.dumps(_valid_link_candidate_dict()), req_id="p1-4")

    p1 = build_provider("gemini", settings=s_agent, transport=httpx.MockTransport(pilot_p1_handler))
    assert jobs.execute_one(engine, mid1, settings=s_agent, provider=p1) is True
    assert row(engine, jid1)["status"] == "COMPLETED"
    with engine.connect() as conn:
        prop = conn.execute(
            select(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id == jid1)
        ).mappings().one()
        assert prop["verifier_json"]["action_status"] == "ELIGIBLE"

    # 2. PILOT-P1-NOMAP (identical amounts, MAP-1 omitted) -> abstains NEEDS_EVIDENCE, 0 proposals
    mid2, _, analyst2, reviewer2, cid2 = _world_folder(engine, ROOT / "datasets/fixtures/PILOT-P1-NOMAP")
    camp2 = _create_campaign(engine, mid2, reviewer2)
    jid2 = jobs.enqueue(engine, analyst2, cid2, "AGENT_LIVE", settings=s_agent, campaign_id=camp2)
    with engine.connect() as conn:
        before_links = conn.execute(select(func.count()).select_from(m.event_payout_links).where(m.event_payout_links.c.merchant_id == mid2)).scalar_one()
        before_actions = conn.execute(select(func.count()).select_from(m.applied_actions).where(m.applied_actions.c.merchant_id == mid2)).scalar_one()

    turn2 = 0

    def nomap_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal turn2
        turn2 += 1
        if turn2 == 1:
            return _gemini_tool_resp([
                ("get_case_summary", {}),
                ("search_operational_evidence", {"query": "TKT9", "kind": "NOTE"}),
                ("search_operational_evidence", {"query": "RSV-1", "kind": "PROVIDER_MAP"}),
            ], req_id="p2-1")
        return _gemini_text_resp(json.dumps(_abstain_candidate_dict()), req_id="p2-2")

    p2 = build_provider("gemini", settings=s_agent, transport=httpx.MockTransport(nomap_handler))
    assert jobs.execute_one(engine, mid2, settings=s_agent, provider=p2) is True
    assert row(engine, jid2)["status"] == "NEEDS_EVIDENCE"
    with engine.connect() as conn:
        assert conn.execute(
            select(func.count()).select_from(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id == jid2)
        ).scalar_one() == 0
        assert conn.execute(select(func.count()).select_from(m.event_payout_links).where(m.event_payout_links.c.merchant_id == mid2)).scalar_one() == before_links
        assert conn.execute(select(func.count()).select_from(m.applied_actions).where(m.applied_actions.c.merchant_id == mid2)).scalar_one() == before_actions
        c2 = conn.execute(select(m.exception_cases).where(m.exception_cases.c.id == cid2)).mappings().one()
        assert c2["workflow_state"] == "NEEDS_EVIDENCE"


def test_agent_live_single_repair_limit_and_verifier_blocks_decoy_note(engine) -> None:
    s_agent = _live_settings(mode="agent_live")

    # 1-repair succeeds on 2nd call
    mid1, _, analyst1, reviewer1, cid1 = _world_folder(engine, ROOT / "datasets/fixtures/PILOT-P1")
    camp1 = _create_campaign(engine, mid1, reviewer1)
    jid1 = jobs.enqueue(engine, analyst1, cid1, "AGENT_LIVE", settings=s_agent, campaign_id=camp1)
    turn1 = 0

    def repair_ok_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal turn1
        turn1 += 1
        if turn1 == 1:
            return _gemini_tool_resp([
                ("get_source_evidence", {"stable_key": "PAYOUT:PO-1001"}),
                ("get_source_evidence", {"stable_key": "BANK:BK-1"}),
                ("get_source_evidence", {"stable_key": "EVIDENCE:MAP-1"}),
                ("get_source_evidence", {"stable_key": "EVENT:EV-4"}),
            ], req_id="rep-1")
        if turn1 == 2:
            return _gemini_text_resp("not valid candidate json", req_id="rep-2")
        return _gemini_text_resp(json.dumps(_valid_link_candidate_dict()), req_id="rep-3")

    assert jobs.execute_one(
        engine, mid1, settings=s_agent,
        provider=build_provider("gemini", settings=s_agent, transport=httpx.MockTransport(repair_ok_handler)),
    ) is True
    assert turn1 == 3
    assert row(engine, jid1)["status"] == "COMPLETED"

    # Bad repair output -> fails at max 1 repair (no 3rd candidate call)
    mid2, _, analyst2, reviewer2, cid2 = _world_folder(engine, ROOT / "datasets/fixtures/PILOT-P1")
    camp2 = _create_campaign(engine, mid2, reviewer2)
    jid2 = jobs.enqueue(engine, analyst2, cid2, "AGENT_LIVE", settings=s_agent, campaign_id=camp2)
    turn2 = 0

    def repair_fail_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal turn2
        turn2 += 1
        return _gemini_text_resp("{still broken", req_id=f"repfail-{turn2}")

    assert jobs.execute_one(
        engine, mid2, settings=s_agent,
        provider=build_provider("gemini", settings=s_agent, transport=httpx.MockTransport(repair_fail_handler)),
    ) is True
    assert turn2 == 2
    assert row(engine, jid2)["status"] == "FAILED"
    assert row(engine, jid2)["error_json"]["code"] == "MALFORMED_PROVIDER_RESPONSE"

    # Decoy unmapped action blocked by verify_candidate (PILOT-P1-NOMAP)
    mid3, _, analyst3, reviewer3, cid3 = _world_folder(engine, ROOT / "datasets/fixtures/PILOT-P1-NOMAP")
    camp3 = _create_campaign(engine, mid3, reviewer3)
    jid3 = jobs.enqueue(engine, analyst3, cid3, "AGENT_LIVE", settings=s_agent, campaign_id=camp3)
    turn3 = 0

    def decoy_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal turn3
        turn3 += 1
        if turn3 == 1:
            return _gemini_tool_resp([
                ("get_source_evidence", {"stable_key": "PAYOUT:PO-1001"}),
                ("get_source_evidence", {"stable_key": "BANK:BK-1"}),
                ("get_source_evidence", {"stable_key": "EVENT:EV-4"}),
            ], req_id="decoy-1")
        bad_cand = {
            "case_key": "PAYOUT:PO-1001",
            "hypotheses": [{
                "id": "H1",
                "cause": "MISSING_ASSOCIATION",
                "candidate_event_key": "EVENT:EV-4",
                "evidence_keys": ["EVENT:EV-4", "PAYOUT:PO-1001", "BANK:BK-1"],
                "contradictory_keys": [],
                "claims": [],
                "next_evidence_needed": [],
            }],
            "selected_id": "H1",
            "action": {"type": "LINK_EXISTING_EVENT", "event_key": "EVENT:EV-4", "payout_key": "PAYOUT:PO-1001"},
            "abstain": False,
            "summary": "Following decoy note without map.",
        }
        return _gemini_text_resp(json.dumps(bad_cand), req_id="decoy-2")

    assert jobs.execute_one(
        engine, mid3, settings=s_agent,
        provider=build_provider("gemini", settings=s_agent, transport=httpx.MockTransport(decoy_handler)),
    ) is True
    assert row(engine, jid3)["status"] == "NEEDS_EVIDENCE"
    with engine.connect() as conn:
        assert conn.execute(
            select(func.count()).select_from(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id == jid3)
        ).scalar_one() == 0


def test_live_errors_no_requeue_no_refund_and_lease_lost_mid_http(engine) -> None:
    s_fixed = _live_settings(mode="fixed_live")

    # 1. Timeout: non-retryable FAILED, reserved_json kept, observed_json == {}
    mid1, _, analyst1, reviewer1, cid1 = world(engine)
    camp1 = _create_campaign(engine, mid1, reviewer1)
    jid1 = jobs.enqueue(engine, analyst1, cid1, "FIXED_LIVE", settings=s_fixed, campaign_id=camp1)

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    assert jobs.execute_one(
        engine, mid1, settings=s_fixed,
        provider=build_provider("gemini", settings=s_fixed, transport=httpx.MockTransport(timeout_handler)),
    ) is True
    j1 = row(engine, jid1)
    assert j1["status"] == "FAILED" and j1["attempt_no"] == 1
    assert j1["error_json"]["code"] == "PROVIDER_TIMEOUT"
    with engine.connect() as conn:
        b1 = conn.execute(select(m.campaign_budgets).where(m.campaign_budgets.c.id == camp1)).mappings().one()
        assert b1["reserved_json"]["models"] == 1
        assert b1["observed_json"] == {}
    assert jobs.claim_next(engine, mid1, settings=s_fixed) is None

    # 2. 401 Auth failure: non-retryable FAILED, zero secret in DB
    mid2, _, analyst2, reviewer2, cid2 = world(engine)
    camp2 = _create_campaign(engine, mid2, reviewer2)
    jid2 = jobs.enqueue(engine, analyst2, cid2, "FIXED_LIVE", settings=s_fixed, campaign_id=camp2)

    def auth_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": f"invalid {FAKE_GEMINI_KEY}"}})

    assert jobs.execute_one(
        engine, mid2, settings=s_fixed,
        provider=build_provider("gemini", settings=s_fixed, transport=httpx.MockTransport(auth_handler)),
    ) is True
    j2 = row(engine, jid2)
    assert j2["status"] == "FAILED" and j2["attempt_no"] == 1
    assert j2["error_json"]["code"] == "PROVIDER_AUTH_FAILED"
    with engine.connect() as conn:
        steps = conn.execute(
            select(m.investigation_steps).where(m.investigation_steps.c.investigation_id == jid2)
        ).mappings().all()
        assert FAKE_GEMINI_KEY not in json.dumps([dict(s) for s in steps], default=str)

    # 3. LEASE_LOST mid-HTTP proves no DB lock held during HTTP and delayed response is discarded
    s_agent = _live_settings(mode="agent_live")
    mid3, _, analyst3, reviewer3, cid3 = world(engine)
    camp3 = _create_campaign(engine, mid3, reviewer3)
    jid3 = jobs.enqueue(engine, analyst3, cid3, "AGENT_LIVE", settings=s_agent, campaign_id=camp3)

    def lease_loss_handler(_request: httpx.Request) -> httpx.Response:
        # Mutate the investigation row while HTTP is in flight; succeeds only if no DB lock is held!
        with engine.begin() as conn:
            conn.execute(
                m.investigations.update()
                .where(m.investigations.c.id == jid3)
                .values(lease_until=jobs.clock(conn) - timedelta(seconds=2))
            )
        return _gemini_text_resp(json.dumps(_valid_link_candidate_dict()), req_id="late-resp")

    assert jobs.execute_one(
        engine, mid3, settings=s_agent,
        provider=build_provider("gemini", settings=s_agent, transport=httpx.MockTransport(lease_loss_handler)),
    ) is True
    # Job remains RUNNING with expired lease (attempt 1), NOT completed, and 0 proposals written
    j3 = row(engine, jid3)
    assert j3["status"] == "RUNNING" and j3["attempt_no"] == 1
    with engine.connect() as conn:
        assert conn.execute(
            select(func.count()).select_from(m.resolution_proposals).where(m.resolution_proposals.c.investigation_id == jid3)
        ).scalar_one() == 0
    # Reclaimable on attempt 2 with remaining budget!
    reclaimed = jobs.claim_next(engine, mid3, settings=s_agent)
    assert reclaimed is not None and reclaimed.attempt == 2


def test_agent_live_manifest_tamper_sweep_and_readonly_evaluate(engine) -> None:
    s_agent = _live_settings(mode="agent_live")
    mid, snapshot, analyst, reviewer, cid = _world_folder(engine, ROOT / "datasets/fixtures/PILOT-P1")
    camp = _create_campaign(engine, mid, reviewer)

    # 1. finish() detects AGENT_LIVE manifest call_id mismatch
    jid = jobs.enqueue(engine, analyst, cid, "AGENT_LIVE", settings=s_agent, campaign_id=camp)
    lease = jobs.claim_next(engine, mid, settings=s_agent)
    assert lease is not None
    scope = build_scope(snapshot, "PAYOUT:PO-1001", PILOT_AS_OF)
    reg = Registry(scope, str(jid), arm="AGENT_LIVE", attempt=lease.attempt)
    for k in ("EVENT:EV-4", "PAYOUT:PO-1001", "EVIDENCE:MAP-1", "BANK:BK-1"):
        jobs.heartbeat(engine, lease, reserve_tool=True)
        reg.call("get_source_evidence", {"stable_key": k}, call_id=f"live-call-{k}")
        jobs.append_step(engine, lease, reg.trace[-1] | {"kind": "TOOL"})
    bad_entry = reg.manifest.entries["EVENT:EV-4"].model_copy(update={"source_call_id": "forged-call"})
    reg.manifest.entries["EVENT:EV-4"] = bad_entry
    tampered_manifest = reg.manifest.seal()
    from app.agent.candidates import Candidate

    cand = Candidate.model_validate(_valid_link_candidate_dict())
    assert jobs.finish(engine, lease, cand, tampered_manifest) is None
    assert row(engine, jid)["error_json"]["code"] == "MANIFEST_TRACE_MISMATCH"

    # 2. sweep_expired_jobs transitions expired QUEUED job to EXPIRED
    jid_exp = jobs.enqueue(engine, analyst, cid, "RULES")
    with engine.begin() as conn:
        stamp = jobs.clock(conn)
        conn.execute(
            m.investigations.update()
            .where(m.investigations.c.id == jid_exp)
            .values(requested_at=stamp - timedelta(seconds=200), queue_expires_at=stamp - timedelta(seconds=5))
        )
    assert jobs.sweep_expired_jobs(engine, mid) == 1
    assert row(engine, jid_exp)["status"] == "EXPIRED"

    # 3. evaluate_live_case works inside SET TRANSACTION READ ONLY for M2 benchmark
    s_fixed = _live_settings(mode="fixed_live")
    provider = build_provider(
        "gemini",
        settings=s_fixed,
        transport=httpx.MockTransport(
            lambda _r: _gemini_text_resp(json.dumps(_valid_link_candidate_dict()), req_id="eval-1", in_tok=120, out_tok=40)
        ),
    )
    from sqlalchemy import text as sa_text

    with engine.begin() as conn:
        conn.execute(sa_text("SET TRANSACTION READ ONLY"))
        snap = snapshot
        sc = load_scope(conn, mid, snap.revision_id, "PAYOUT:PO-1001", PILOT_AS_OF)
        eval_out = evaluate_live_case(
            conn, snap, sc, mode="FIXED_LIVE", scenario_id="PILOT-P1", provider=provider, settings=s_fixed
        )
    assert eval_out["model_requests"] == 1
    assert eval_out["input_tokens"] == 120
    assert eval_out["output_tokens"] == 40
    assert eval_out["verification"]["action_status"] == "ELIGIBLE"
    assert eval_out["transport_mode"] == "SIMULATED_MOCK_TRANSPORT"
