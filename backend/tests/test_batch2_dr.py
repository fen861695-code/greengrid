"""Tests for batch-2 task 7: VPP / demand-response full-chain workbench."""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import capability_profile, dr_workflow, public_data

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="public_data 目录不存在")

PROFILE = capability_profile.build_profile(it_mw=100)


def test_evaluate_accept_partial_reject() -> None:
    ok = dr_workflow.evaluate_invitation(
        {"start_hour": 18, "end_hour": 20, "requested_mw": 3}, PROFILE
    )
    assert ok["decision"] == "accept"
    big = dr_workflow.evaluate_invitation(
        {"start_hour": 18, "end_hour": 20, "requested_mw": 999}, PROFILE
    )
    assert big["decision"] == "partial"
    assert big["recommend_declared_mw"] == big["available_mw"]
    empty = capability_profile.build_profile(it_mw=0.0001)
    rej = dr_workflow.evaluate_invitation(
        {"start_hour": 18, "end_hour": 20, "requested_mw": 1}, empty
    )
    assert rej["decision"] == "reject"


def test_declaration_over_capacity_rejected() -> None:
    ev = dr_workflow.evaluate_invitation(
        {"start_hour": 18, "end_hour": 20, "requested_mw": 3}, PROFILE
    )
    with pytest.raises(dr_workflow.DRWorkflowError):
        dr_workflow.make_declaration(ev, ev["available_mw"] + 5, 300)


def test_baseline_averages_history() -> None:
    hist = [[0.0] * 24, [10.0] * 24, [20.0] * 24]
    base = dr_workflow.event_baseline(hist, 18, 20)
    assert base["baseline_event_mw"] == [10.0, 10.0]
    assert base["sample_days"] == 3


def test_dispatch_respects_security_load() -> None:
    hist = [[22.0] * 24]  # 22-5=17MW 低于保安负荷 20.25MW，必须拦
    base = dr_workflow.event_baseline(hist, 0, 24)
    ev = dr_workflow.evaluate_invitation(
        {"start_hour": 0, "end_hour": 24, "requested_mw": 5}, PROFILE
    )
    decl = dr_workflow.make_declaration(ev, None, 300)
    with pytest.raises(dr_workflow.DRWorkflowError):
        dr_workflow.build_dispatch(decl, PROFILE, base, 0, 24)  # 30-5 < 保安负荷


def test_settlement_awaits_measured_data() -> None:
    base = dr_workflow.event_baseline([[50.0] * 24], 18, 20)
    decl = {"declared_mw": 5.0, "bid_price_yuan_per_mwh": 300.0, "duration_hours": 2}
    out = dr_workflow.verify_and_settle(decl, base)
    assert out["status"] == "awaiting_meter_data"
    assert out["reward_yuan"] is None


def test_simulated_settlement_math() -> None:
    # 基线 60MW，申报压降 5MW，模拟执行 90% -> 实压 4.5MW × 2h = 9MWh × 300 = 2700
    base = dr_workflow.event_baseline([[60.0] * 24], 18, 20)
    decl = {"declared_mw": 5.0, "bid_price_yuan_per_mwh": 300.0, "duration_hours": 2}
    out = dr_workflow.verify_and_settle(decl, base, simulated_delivery_pct=90)
    assert out["delivered_mwh"] == pytest.approx(9.0)
    assert out["performance_pct"] == pytest.approx(90.0)
    assert out["settlement"]["reward_yuan"] == pytest.approx(2700.0)
    assert out["data_lineage"] == "simulated"


def test_underperformance_not_settled() -> None:
    base = dr_workflow.event_baseline([[60.0] * 24], 18, 20)
    decl = {"declared_mw": 5.0, "bid_price_yuan_per_mwh": 300.0, "duration_hours": 2}
    out = dr_workflow.verify_and_settle(
        decl, base, simulated_delivery_pct=50, performance_floor_pct=80
    )
    assert out["settlement"]["settled"] is False
    assert out["settlement"]["reward_yuan"] == 0.0


def test_invalid_invitation_window() -> None:
    with pytest.raises(dr_workflow.DRWorkflowError):
        dr_workflow.evaluate_invitation(
            {"start_hour": 20, "end_hour": 18, "requested_mw": 3}, PROFILE
        )


@requires_public
def test_run_case_real_public_baseline() -> None:
    hist = [public_data.workload_day("google", d, 100)["total_mw"] for d in range(195, 200)]
    inv = {"start_hour": 18, "end_hour": 20, "requested_mw": 5.0}
    case = dr_workflow.run_dr_case(
        inv,
        hist,
        profile_params={"it_mw": 100},
        bid_price_yuan_mwh=300,
        simulated_delivery_pct=95,
    )
    assert case["stage_gates"]["dispatch"] == "passed"
    s = case["verification_settlement"]
    assert s["settlement"]["settled"] is True
    assert s["delivered_mwh"] > 0


# ---------------- API ----------------


async def test_dr_stages(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.get("/api/v1/electricity/dr/stages")
    assert resp.status_code == 200
    assert len(resp.json()["stages"]) == 6


@requires_public
async def test_dr_run_simulated(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/dr/run",
        json={
            "start_hour": 18,
            "end_hour": 20,
            "requested_mw": 5,
            "event_day_index": 200,
            "simulated_delivery_pct": 95,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["capability_evaluation"]["decision"] in ("accept", "partial")
    assert body["verification_settlement"]["status"] == "settled"


@requires_public
async def test_dr_run_awaiting_without_actual(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/dr/run",
        json={"requested_mw": 5, "event_day_index": 200},
    )
    assert resp.status_code == 200
    assert resp.json()["verification_settlement"]["status"] == "awaiting_meter_data"


async def test_dr_run_bad_window_422(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/dr/run",
        json={"start_hour": 22, "end_hour": 20, "requested_mw": 5, "history_curves": [[50.0] * 24]},
    )
    assert resp.status_code == 422
