"""Tests for batch-2 task 5: storage arbitrage + demand-charge management."""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import storage_strategy as ss
from greenflex.safety_boundary import SOC_ECON, SOC_HARD

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="public_data 目录不存在")


def _hump_load(base: float = 100.0, amp: float = 25.0) -> list[float]:
    # 白天高、夜间低的典型数据中心负荷（叠加两个小峰）
    return [round(base + amp * (0.5 if 8 <= h <= 21 else -0.3), 3) for h in range(24)]


def test_defaults_share_safety_bands() -> None:
    d = ss.default_params()
    assert d["soc_hard_band_pct"] == list(SOC_HARD)
    assert d["soc_economic_band_pct"] == list(SOC_ECON)


def test_arbitrage_charges_valley_discharges_peak_and_saves() -> None:
    plan = ss.build_storage_plan(_hump_load(), power_mw=10, capacity_mwh=40, soc_init_pct=50)
    # 用蒙西真实峰谷表：存在充/放动作，且充放时段不重叠
    assert plan["charge_slots"] and plan["discharge_slots"]
    assert not set(plan["charge_slots"]) & set(plan["discharge_slots"])
    assert plan["economics"]["arbitrage_saving_yuan_day"] > 0
    sc = plan["safety_self_check"]
    assert all(v is True for k, v in sc.items() if isinstance(v, bool))
    assert SOC_ECON[0] <= min(plan["soc_pct"]) and max(plan["soc_pct"]) <= SOC_ECON[1]
    assert min(plan["grid_load_mw"]) >= 0  # 防逆流


def test_charging_never_raises_peak() -> None:
    # 不设需量目标时，充电也不允许把并网点最大负荷顶高
    plan = ss.build_storage_plan(_hump_load(), power_mw=20, capacity_mwh=80)
    e = plan["economics"]
    assert e["storage_peak_mw"] <= e["baseline_peak_mw"] + 1e-6


def test_demand_cap_shaves_peak_and_computes_basic_charge() -> None:
    # 100MW 基底 + 晚高峰 18/19 点 120MW 的短时尖峰（真实需量场景）
    load = [100.0] * 24
    load[18] = load[19] = 120.0
    cap = 115.0
    plan = ss.build_storage_plan(
        load,
        power_mw=20,
        capacity_mwh=40,
        soc_init_pct=80,
        demand_cap_mw=cap,
        demand_charge_yuan_per_kw_month=38,
    )
    e = plan["economics"]
    assert e["storage_peak_mw"] <= cap + 1e-6
    assert 4.99 <= e["peak_drop_mw"] <= 5.1
    assert e["demand_charge_saving_yuan_month"] == pytest.approx(e["peak_drop_mw"] * 1000 * 38)
    assert plan["safety_self_check"]["soc_within_economic_band"] is True


def test_demand_money_none_without_tariff() -> None:
    plan = ss.build_storage_plan(_hump_load(), demand_cap_mw=110)
    assert plan["economics"]["demand_charge_saving_yuan_month"] is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"power_mw": 0},
        {"capacity_mwh": -1},
        {"soc_init_pct": 10},  # 低于硬带
        {"rte": 1.2},
    ],
)
def test_invalid_params_raise(kwargs: dict[str, float]) -> None:
    with pytest.raises(ss.StoragePlanError):
        ss.build_storage_plan(_hump_load(), **kwargs)


def test_negative_custom_price_rejected() -> None:
    with pytest.raises(ss.StoragePlanError):
        ss.build_storage_plan(_hump_load(), price_yuan_kwh=[-0.1] * 24)


def test_length_mismatch_rejected() -> None:
    with pytest.raises(ss.StoragePlanError):
        ss.build_storage_plan(_hump_load(), price_yuan_kwh=[0.4] * 12)


def test_96_points() -> None:
    load = [100.0] * 96
    price = [0.3 if h % 24 < 8 else 0.6 for h in range(96)]
    plan = ss.build_storage_plan(load, price_yuan_kwh=price)
    assert plan["points"] == 96 and len(plan["soc_pct"]) == 96


# ------------------------- API -------------------------


async def test_storage_defaults_endpoint(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.get("/api/v1/electricity/storage/defaults")
    assert resp.status_code == 200
    assert resp.json()["soc_hard_band_pct"] == list(SOC_HARD)


@requires_public
async def test_storage_plan_endpoint_from_workload(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/storage/plan",
        json={
            "workload_source": "google",
            "day_index": 200,
            "cluster_it_mw": 100,
            "power_mw": 10,
            "capacity_mwh": 40,
            "demand_cap_mw": 80,
            "demand_charge_yuan_per_kw_month": 38,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["charge_mw"]) == 24
    assert body["safety_self_check"]["no_backfeed"] is True
    assert "公开轨迹" in body["load_lineage"]


async def test_storage_plan_endpoint_requires_load(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post("/api/v1/electricity/storage/plan", json={"power_mw": 10})
    assert resp.status_code == 422


async def test_storage_plan_endpoint_bad_param(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/storage/plan",
        json={"load_mw": [100.0] * 24, "soc_init_pct": 5},
    )
    assert resp.status_code == 422
