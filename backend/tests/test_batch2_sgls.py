"""Tests for batch-2 task 6: source-grid-load-storage balance dashboard."""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import microgrid_balance as mb
from greenflex import public_data

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="public_data 目录不存在")


def test_green_first_dispatch_and_conservation() -> None:
    # 白天绿电>负荷：直供+充储能，不网购；夜间绿电=0：储能放/网购
    load = [50.0] * 24
    ren = [0.0] * 12 + [100.0] * 12
    r = mb.build_balance(load, ren, power_mw=50, capacity_mwh=200, soc_init_pct=20)
    e = r["energy_mwh"]
    # 能量守恒两条账都必须平
    assert r["conservation_check"]["balanced"] is True
    # 白天 12h 绿电直供 50MW，余 50MW 中一部分充进储能
    assert e["direct_green"] == pytest.approx(600.0)  # 12h*50
    assert e["to_storage"] > 0
    # 夜间负荷由储能放电+网购覆盖，总负荷守恒
    assert e["load"] == pytest.approx(
        e["direct_green"] + e["from_storage"] + e["grid_import"], abs=1e-6
    )


def test_no_storage_no_export_curtails_surplus() -> None:
    load = [40.0] * 24
    ren = [100.0] * 24
    r = mb.build_balance(load, ren, use_storage=False, allow_export=False)
    e = r["energy_mwh"]
    assert e["direct_green"] == pytest.approx(960.0)
    assert e["export_or_curtail"] == pytest.approx(1440.0)  # 余 60MW*24
    assert e["grid_import"] == 0
    assert r["curtailment_pct"] == pytest.approx(60.0)
    assert r["green_share_of_load_pct"] == pytest.approx(100.0)


def test_export_allowed_no_curtailment() -> None:
    load = [40.0] * 24
    ren = [100.0] * 24
    r = mb.build_balance(load, ren, use_storage=False, allow_export=True)
    assert r["curtailment_pct"] == 0
    assert r["energy_mwh"]["export_or_curtail"] == pytest.approx(1440.0)


def test_s1_buys_everything() -> None:
    load = [50.0, 60.0] * 12
    ren = [80.0] * 24
    cmp = mb.compare_scenarios(load, ren, capacity_mwh=10)
    s1 = next(r for r in cmp["scenarios"] if r["key"] == "grid_only")
    assert s1["grid_import_mwh"] == pytest.approx(sum(load))
    assert s1["green_share_of_load_pct"] == 0


def test_s2_beats_s1_on_grid_purchase_and_co2() -> None:
    load = [50.0, 80.0] * 12
    ren = [60.0] * 24
    cmp = mb.compare_scenarios(
        load, ren, power_mw=20, capacity_mwh=80, grid_carbon_factor_kg_per_kwh=0.5
    )
    s1 = next(r for r in cmp["scenarios"] if r["key"] == "grid_only")
    s2 = next(r for r in cmp["scenarios"] if r["key"] == "self_consume")
    assert s2["grid_import_mwh"] < s1["grid_import_mwh"]
    assert s2["green_share_of_load_pct"] > 0
    assert s2["grid_co2_kg"] < (s1["grid_co2_kg"] or 0)


def test_soc_stays_in_band() -> None:
    load = [30.0] * 24
    ren = [0.0] * 8 + [90.0] * 8 + [30.0] * 8
    r = mb.build_balance(load, ren, power_mw=40, capacity_mwh=100, soc_init_pct=50)
    assert min(r["soc_pct"]) >= 20 - 1e-6 and max(r["soc_pct"]) <= 80 + 1e-6


@pytest.mark.parametrize(
    "kw",
    [{"soc_init_pct": 10}, {"rte": 1.5}, {"grid_carbon_factor_kg_per_kwh": -0.1}],
)
def test_invalid_params(kw: dict[str, float]) -> None:
    with pytest.raises(mb.BalanceError):
        mb.build_balance([50.0] * 24, [40.0] * 24, **kw)


def test_length_mismatch() -> None:
    with pytest.raises(mb.BalanceError):
        mb.build_balance([50.0] * 24, [40.0] * 12)


@requires_public
def test_real_data_balance_metrics_consistent() -> None:
    load = public_data.workload_day("google", 200, 100)["total_mw"]
    ren = public_data.renewable_day("2025-06-21", 60, 120)["renewable_mw"]
    r = mb.build_balance(
        load, ren, power_mw=10, capacity_mwh=40, grid_carbon_factor_kg_per_kwh=0.5857
    )
    assert r["conservation_check"]["balanced"] is True
    assert 0 <= r["green_share_of_load_pct"] <= 100
    assert r["grid_co2_kg"] is not None and r["grid_co2_kg"] > 0


# ---------------- API ----------------


@requires_public
async def test_sgls_endpoint(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/sgls/balance",
        json={
            "workload_source": "google",
            "day_index": 200,
            "date": "2025-06-21",
            "power_mw": 10,
            "capacity_mwh": 40,
            "grid_carbon_factor_kg_per_kwh": 0.5857,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["scenarios"]) == 3
    assert body["balance"]["conservation_check"]["balanced"] is True


async def test_sgls_endpoint_requires_inputs(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post("/api/v1/electricity/sgls/balance", json={"power_mw": 10})
    assert resp.status_code == 422


async def test_sgls_endpoint_bad_soc(api_client) -> None:  # type: ignore[no-untyped-def]
    resp = await api_client.post(
        "/api/v1/electricity/sgls/balance",
        json={"load_mw": [50] * 24, "renewable_mw": [40] * 24, "soc_init_pct": 5},
    )
    assert resp.status_code == 422
