"""Three-arm §8.3 benchmark tests using mock HTTP transport and PostgreSQL."""
import json
from pathlib import Path

import httpx
from test_reconciler import ROOT
from test_reconciler import engine as engine

from app.agent.provider import build_provider
from app.core.config import Settings
from app.evaluation.benchmark import run as run_benchmark
from app.evaluation.metrics import summarize

FAKE_GEMINI_KEY = "AIza" + "SyDummyBenchKey123456789012345678901234"
FAKE_MODEL = "gemini-test-model-001"


def _bench_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=Settings().database_url,
        jwt_secret="0" * 64,
        live_enabled=True,
        llm_mode="agent_live",
        llm_provider="gemini",
        gemini_api_key=FAKE_GEMINI_KEY,
        gemini_model=FAKE_MODEL,
        gemini_model_allowlist=(FAKE_MODEL,),
        llm_pricing_json=json.dumps({
            "gemini": {
                FAKE_MODEL: {
                    "input_per_million_usd": "1",
                    "output_per_million_usd": "2",
                    "context_tokens": 32768,
                    "bounds_verified": True,
                }
            }
        }),
        provider_timeout_seconds=10.0,
        campaign_max_requests=50,
        campaign_max_input_tokens=200000,
        campaign_max_output_tokens=50000,
        campaign_max_cost_usd="5.00",
        synthetic_data_authorized=True,
    )


def _gemini_text(payload: dict, *, req_id: str) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"x-goog-request-id": req_id},
        json={
            "candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 40},
        },
    )


def _gemini_tools(calls: list[tuple[str, dict]], *, req_id: str) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"x-goog-request-id": req_id},
        json={
            "candidates": [{
                "content": {
                    "parts": [{"functionCall": {"name": n, "args": a}} for n, a in calls]
                }
            }],
            "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 25},
        },
    )


def test_three_arm_benchmark_mock_transport_and_recomputation(engine, tmp_path: Path) -> None:
    oracle = json.loads((ROOT / "datasets/manifests/heldout-reference-v1.json").read_text())
    subset = tmp_path / "heldout-subset.json"
    # Select one eligible link case and one abstention/missing-authority case from frozen held-out.
    chosen = []
    for s in oracle["scenarios"]:
        if s["valid_action"] is not None and not any(c["valid_action"] is not None for c in chosen):
            chosen.append(s)
        elif s["should_abstain"] and not any(c["should_abstain"] for c in chosen):
            chosen.append(s)
        if len(chosen) == 2:
            break
    assert len(chosen) == 2
    subset.write_text(json.dumps({"scenarios": chosen}), encoding="utf-8")

    settings = _bench_settings()
    turn_by_sid: dict[str, int] = {}

    def _factory(arm: str, scenario: dict):
        sid = scenario["scenario_id"]
        valid_action = scenario["valid_action"]
        req_keys = scenario["expected_required_evidence_keys"]
        case_key = f"PAYOUT:{valid_action['payout_id']}" if valid_action else next(
            (k for k in req_keys if k.startswith("PAYOUT:")),
            "PAYOUT:PO-1",
        )

        def _handler(_request: httpx.Request) -> httpx.Response:
            if arm == "FIXED_LIVE":
                if valid_action is not None:
                    ev_key = f"EVENT:{valid_action['event_id']}"
                    return _gemini_text({
                        "case_key": case_key,
                        "hypotheses": [{
                            "id": "H1",
                            "cause": (scenario["expected_cause_set"] or ["MISSING_ASSOCIATION"])[0],
                            "candidate_event_key": ev_key,
                            "evidence_keys": req_keys,
                            "contradictory_keys": [],
                            "claims": [{"predicate": "PROVIDER_MAP_SUPPORTS_LINK", "keys": req_keys}],
                            "next_evidence_needed": [],
                        }],
                        "selected_id": "H1",
                        "action": {
                            "type": "LINK_EXISTING_EVENT",
                            "event_key": ev_key,
                            "payout_key": case_key,
                        },
                        "abstain": False,
                        "summary": "Mock FIXED_LIVE candidate.",
                    }, req_id=f"{sid}-fixed")
                return _gemini_text({
                    "case_key": case_key,
                    "hypotheses": [],
                    "selected_id": None,
                    "action": None,
                    "abstain": True,
                    "summary": "Mock FIXED_LIVE abstention.",
                }, req_id=f"{sid}-fixed-abs")

            # AGENT_LIVE: turn 1 inspects case, turn 2 returns final typed Candidate
            turn_by_sid[sid] = turn_by_sid.get(sid, 0) + 1
            if turn_by_sid[sid] == 1:
                calls = [("get_case_summary", {})]
                for rk in req_keys[:3]:
                    calls.append(("get_source_evidence", {"stable_key": rk}))
                return _gemini_tools(calls, req_id=f"{sid}-agent-1")
            if valid_action is not None:
                ev_key = f"EVENT:{valid_action['event_id']}"
                return _gemini_text({
                    "case_key": case_key,
                    "hypotheses": [{
                        "id": "H1",
                        "cause": (scenario["expected_cause_set"] or ["MISSING_ASSOCIATION"])[0],
                        "candidate_event_key": ev_key,
                        "evidence_keys": req_keys,
                        "contradictory_keys": [],
                        "claims": [{"predicate": "PROVIDER_MAP_SUPPORTS_LINK", "keys": req_keys}],
                        "next_evidence_needed": [],
                    }],
                    "selected_id": "H1",
                    "action": {
                        "type": "LINK_EXISTING_EVENT",
                        "event_key": ev_key,
                        "payout_key": case_key,
                    },
                    "abstain": False,
                    "summary": "Mock AGENT_LIVE candidate.",
                }, req_id=f"{sid}-agent-2")
            return _gemini_text({
                "case_key": case_key,
                "hypotheses": [],
                "selected_id": None,
                "action": None,
                "abstain": True,
                "summary": "Mock AGENT_LIVE abstention.",
            }, req_id=f"{sid}-agent-abs")

        return build_provider("gemini", settings=settings, transport=httpx.MockTransport(_handler))

    out_dir = tmp_path / "bench-out"
    report = run_benchmark(
        engine,
        out_dir,
        ["RULES", "FIXED_LIVE", "AGENT_LIVE"],
        settings=settings,
        live_provider_factory=_factory,
        oracle_path=subset,
    )
    assert report["mode"] == "SIMULATED_MOCK_TRANSPORT_HELDOUT"
    assert set(report["arms"].keys()) == {"RULES", "FIXED_LIVE", "AGENT_LIVE"}
    for arm in ("FIXED_LIVE", "AGENT_LIVE"):
        assert report["arms"][arm]["ok"] == 2
        assert report["arms"][arm]["model_requests"] >= 2
        assert report["arms"][arm]["input_tokens"] > 0
        assert report["arms"][arm]["output_tokens"] > 0
        assert report["arms"][arm]["billed_usd"] != "0"

    reloaded = [json.loads(line) for line in (out_dir / "raw.jsonl").read_text(encoding="utf-8").splitlines()]
    assert summarize(reloaded) == report["arms"]
    assert all(r["transport_mode"] == "SIMULATED_MOCK_TRANSPORT" for r in reloaded if r["arm"] != "RULES")


def test_three_arm_benchmark_blocks_live_when_disabled(engine, tmp_path: Path) -> None:
    oracle = json.loads((ROOT / "datasets/manifests/heldout-reference-v1.json").read_text())
    subset = tmp_path / "heldout-one.json"
    subset.write_text(json.dumps({"scenarios": [oracle["scenarios"][0]]}), encoding="utf-8")
    out_dir = tmp_path / "bench-blocked"
    report = run_benchmark(engine, out_dir, ["RULES", "FIXED_LIVE", "AGENT_LIVE"], oracle_path=subset)
    assert report["mode"] == "AI_ASSISTED_SYNTHETIC_HELDOUT_OFFLINE"
    assert report["arms"]["FIXED_LIVE"]["blocked"] == 1
    assert report["arms"]["AGENT_LIVE"]["blocked"] == 1
    assert report["arms"]["RULES"]["ok"] == 1
