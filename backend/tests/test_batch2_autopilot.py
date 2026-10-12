"""AutoPilot 自动化闭环编排器测试（第二批·自动化主线）。"""

from __future__ import annotations

import pytest

from greenflex import autopilot
from greenflex.scheduler import run_day_ahead


@pytest.fixture
def periods() -> list[dict]:
    return run_day_ahead()["periods"]


def test_evaluate_rules_emits_five_actions(periods: list[dict]) -> None:
    actions = autopilot.evaluate_rules(periods)
    keys = [a["rule"] for a in actions]
    assert keys == [
        "follow_green",
        "follow_price",
        "storage_arb",
        "dr_standby",
        "safety_guard",
    ]
    for a in actions:
        assert a["title"] and a["instruction"] and a["basis"]


def test_follow_price_avoided_cost_nonnegative(periods: list[dict]) -> None:
    actions = {a["rule"]: a for a in autopilot.evaluate_rules(periods)}
    assert actions["follow_price"]["avoided_cost_yuan"] >= 0
    # 充放窗口不重叠
    charge = {tuple(w.values()) for w in actions["storage_arb"]["charge_windows"]}
    discharge = {tuple(w.values()) for w in actions["storage_arb"]["discharge_windows"]}
    assert charge.isdisjoint(discharge)


def test_dr_standby_picks_top_three_hours(periods: list[dict]) -> None:
    actions = {a["rule"]: a for a in autopilot.evaluate_rules(periods)}
    peak = actions["dr_standby"]
    total_hours = sum(w["end_hour"] - w["start_hour"] for w in peak["peak_windows"])
    assert total_hours == 3
    assert peak["reserve_bid_mw"] > 0


def test_disabling_rules_reduces_actions(periods: list[dict]) -> None:
    params = {
        "follow_green": {"enabled": False},
        "storage_arb": {"enabled": False},
    }
    actions = autopilot.evaluate_rules(periods, params)
    assert [a["rule"] for a in actions] == [
        "follow_price",
        "dr_standby",
        "safety_guard",
    ]


def test_empty_periods_returns_no_actions() -> None:
    assert autopilot.evaluate_rules([]) == []


def test_run_autopilot_full_loop_with_forecast() -> None:
    run = autopilot.run_autopilot(forecast_date="2025-06-21")
    keys = [s["key"] for s in run["stages"]]
    assert keys == ["ingest", "forecast", "optimize", "storage", "safety", "rules"]
    stage = {s["key"]: s for s in run["stages"]}
    assert stage["forecast"]["status"] == "ok"
    assert stage["forecast"]["metrics"]["load_model"]
    assert stage["safety"]["status"] in {"ok", "warn"}
    k = run["kpis"]
    assert k["savings_yuan"] > 0
    assert k["action_count"] == 5
    assert run["policy_basis"]  # 必须带政策/论文依据


def test_run_history_get_and_list() -> None:
    run = autopilot.run_autopilot()
    assert autopilot.get_run(run["run_id"]) is run
    listing = autopilot.list_runs()
    assert all("periods" not in r for r in listing)
    assert autopilot.get_run("nonexistent") is None


def test_markdown_brief_contains_kpis() -> None:
    run = autopilot.run_autopilot()
    md = autopilot.run_to_markdown(run)
    assert "自动驾驶运行报告" in md
    assert "自动执行指令" in md


# --------------------------- HTTP 端点 ---------------------------


async def test_rules_endpoint(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/autopilot/rules")
    assert resp.status_code == 200
    body = resp.json()
    assert "follow_green" in body["defaults"]
    assert len(body["policy_basis"]) >= 5


async def test_run_endpoint_and_history(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/autopilot/run",
        json={"forecast_date": "2025-06-21"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["stages"]) == 6
    assert body["pushed"] is None
    hist = await api_client.get("/api/v1/electricity/autopilot/runs")
    assert hist.status_code == 200
    assert hist.json()["runs"]


async def test_run_bad_weight_422(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/autopilot/run", json={"green_weight": 5})
    assert resp.status_code == 422


async def test_notify_unknown_run_404(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/autopilot/notify", json={"run_id": "nope"})
    assert resp.status_code == 404


def test_default_price_is_domestic_mengxi() -> None:
    """不指定电价来源时，自动驾驶默认用国内蒙西官方峰谷电价，而非模拟/德国价。"""
    run = autopilot.run_autopilot(forecast_date="2025-06-21")
    opt = next(s for s in run["stages"] if s["key"] == "optimize")
    assert run["price_source"] == "mengxi"
    assert "蒙西" in opt["detail"]
    assert "simulated" not in opt["detail"]


def test_shandong_spot_price_source() -> None:
    run = autopilot.run_autopilot(forecast_date="2025-06-21", price_source="shandong")
    opt = next(s for s in run["stages"] if s["key"] == "optimize")
    assert "山东" in opt["detail"]


def test_registry_price_falls_back_to_sample() -> None:
    run = autopilot.run_autopilot(price_source="registry")
    opt = next(s for s in run["stages"] if s["key"] == "optimize")
    assert "simulated" in opt["detail"]


def test_bad_price_source_rejected() -> None:
    with pytest.raises(ValueError):
        autopilot.run_autopilot(price_source="german")


async def test_run_price_source_param(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/autopilot/run",
        json={"forecast_date": "2025-06-21", "price_source": "mengxi"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["price_source"] == "mengxi"
    opt = next(s for s in body["stages"] if s["key"] == "optimize")
    assert "蒙西" in opt["detail"]
