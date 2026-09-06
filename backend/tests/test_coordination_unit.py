"""Unit tests for the batch-1 compute-power coordination modules."""

from __future__ import annotations

import pytest

from greenflex import scheduler
from greenflex.data_import import parse_csv
from greenflex.data_sources import DataMode, DataSourceRegistry, registry
from greenflex.workload_model import FlexClass, assess_portfolio, classify_task

# ---------------------------------------------------------------------------
# data_sources registry
# ---------------------------------------------------------------------------


def test_registry_starts_simulated_and_marks_live() -> None:
    reg = DataSourceRegistry()
    snap = reg.snapshot()
    assert snap["overall"] == DataMode.SIMULATED
    assert snap["live_count"] == 0
    reg.mark_imported("price_curve", [{"a": 1}], "p.csv", "2026-09-06T10:00:00+00:00")
    snap = reg.snapshot()
    assert snap["overall"] == DataMode.LIVE
    assert snap["live_count"] == 1
    price = next(d for d in snap["domains"] if d["key"] == "price_curve")
    assert price["rows"] == 1 and price["source_file"] == "p.csv"


def test_registry_reset_returns_to_simulated() -> None:
    reg = DataSourceRegistry()
    reg.mark_imported("workload", [{"x": 1}], "w.csv", "t")
    assert reg.is_live("workload")
    reg.reset_domain("workload")
    assert not reg.is_live("workload")
    assert reg.get_dataset("workload") == []


def test_registry_rejects_unknown_domain() -> None:
    reg = DataSourceRegistry()
    with pytest.raises(KeyError):
        reg.mark_imported("nope", [], "x.csv", "t")


# ---------------------------------------------------------------------------
# data_import CSV parser
# ---------------------------------------------------------------------------


def test_parse_csv_accepts_chinese_headers() -> None:
    text = "时间,总负荷,IT负荷,PUE\n00:00,12.5,9.8,1.24\n00:15,12.8,10.0,1.23\n"
    result = parse_csv("load_curve", text)
    assert result.ok
    assert result.accepted == 2
    assert result.records[0]["total_mw"] == 12.5
    assert result.records[0]["it_mw"] == 9.8
    assert result.records[0]["pue"] == 1.24


def test_parse_csv_missing_required_column() -> None:
    result = parse_csv("price_curve", "时间,绿电占比\n00:00,0.6\n")
    assert not result.ok
    assert any("price_yuan_kwh" in e for e in result.errors)


def test_parse_csv_skips_bad_rows_but_keeps_good() -> None:
    text = "timestamp,total_mw\n00:00,10\n00:15,abc\n00:30,11\n"
    result = parse_csv("load_curve", text)
    assert result.accepted == 2
    assert result.skipped == 1
    assert any("不是数字" in e for e in result.errors)


def test_parse_csv_percent_and_bool() -> None:
    text = (
        "task_id,task_type,power_mw,deadline_hours,interruptible\n"
        "T1,离线训练,2,12,是\nT2,在线推理,1,1,否\n"
    )
    result = parse_csv("workload", text)
    assert result.ok
    assert result.records[0]["interruptible"] is True
    assert result.records[1]["interruptible"] is False


def test_parse_csv_rejects_unknown_domain_and_empty() -> None:
    with pytest.raises(KeyError):
        parse_csv("zzz", "a,b\n1,2\n")
    result = parse_csv("load_curve", "")
    assert not result.ok


# ---------------------------------------------------------------------------
# workload_model
# ---------------------------------------------------------------------------


def test_classify_task_four_classes() -> None:
    assert classify_task({"task_type": "在线推理", "deadline_hours": 0.1})[0] == FlexClass.RIGID
    assert (
        classify_task({"task_type": "离线训练", "duration_hours": 6, "interruptible": True})[0]
        == FlexClass.INTERRUPTIBLE_LONG
    )
    assert (
        classify_task({"task_type": "模型训练", "duration_hours": 8, "deadline_hours": 20})[0]
        == FlexClass.CONTINUOUS_LONG
    )
    assert (
        classify_task({"task_type": "批处理", "duration_hours": 0.5, "deadline_hours": 6})[0]
        == FlexClass.DEFERRABLE_SHORT
    )


def test_classify_task_tight_deadline_is_rigid() -> None:
    flex, _ = classify_task({"task_type": "batch", "duration_hours": 0.2, "deadline_hours": 0.5})
    assert flex == FlexClass.RIGID


def test_assess_portfolio_aggregates_and_estimates_gpu_power() -> None:
    tasks = [
        {"task_id": "a", "task_type": "在线推理", "gpu_count": 100},
        {
            "task_id": "b",
            "task_type": "离线训练",
            "duration_hours": 5,
            "deadline_hours": 12,
            "power_mw": 2.0,
        },
    ]
    out = assess_portfolio(tasks)
    assert out["task_count"] == 2
    assert out["flexible_mw"] == 2.0
    assert 0 < out["flexible_pct"] < 100
    # GPU fallback: 100 GPUs * 0.65kW = 0.065 MW
    assert out["rigid_mw"] == pytest.approx(0.065)


def test_assess_portfolio_empty() -> None:
    out = assess_portfolio([])
    assert out["total_mw"] == 0 and out["flexible_pct"] == 0


# ---------------------------------------------------------------------------
# scheduler
# ---------------------------------------------------------------------------


def _tiny_input(**overrides: object) -> scheduler.OptimizationInput:
    prices = [0.4, 0.2, 0.5, 0.3]
    rigid = [8.0, 8.0, 8.0, 8.0]
    flex = [2.0, 2.0, 2.0, 2.0]
    green = [0.3, 0.8, 0.2, 0.6]
    kwargs: dict[str, object] = {
        "prices": prices,
        "rigid_mw": rigid,
        "baseline_flex_mw": flex,
        "green_ratio": green,
        "period_minutes": 60.0,
    }
    kwargs.update(overrides)
    return scheduler.OptimizationInput(**kwargs)  # type: ignore[arg-type]


def test_optimize_conserves_flexible_energy_and_saves_money() -> None:
    out = scheduler.optimize_day_ahead(_tiny_input())
    before = sum(p["baseline_flex_mw"] for p in out["periods"])
    after = sum(p["optimized_flex_mw"] for p in out["periods"])
    assert after == pytest.approx(before, abs=1e-6)
    assert out["metrics"]["savings_yuan"] >= 0
    # cheapest+greenest period (index 1, price 0.2/green 0.8) gets the most
    by_period = {p["period"]: p["optimized_flex_mw"] for p in out["periods"]}
    assert by_period[1] == max(by_period.values())


def test_optimize_keeps_rigid_load_untouched() -> None:
    out = scheduler.optimize_day_ahead(_tiny_input())
    assert all(p["rigid_mw"] == 8.0 for p in out["periods"])


def test_optimize_respects_peak_cap() -> None:
    out = scheduler.optimize_day_ahead(_tiny_input(peak_headroom=0.1))
    cap = 10.0 * 1.1
    assert all(p["optimized_total_mw"] <= cap + 1e-6 for p in out["periods"])


def test_optimize_default_never_creates_new_peak() -> None:
    out = scheduler.optimize_day_ahead(_tiny_input())
    baseline_peak = max(p["baseline_total_mw"] for p in out["periods"])
    assert max(p["optimized_total_mw"] for p in out["periods"]) <= baseline_peak + 1e-9
    assert out["metrics"]["peak_shaving_mw"] >= 0


def test_optimize_validates_inputs() -> None:
    with pytest.raises(ValueError):
        scheduler.optimize_day_ahead(_tiny_input(prices=[0.1, 0.2]))
    with pytest.raises(ValueError):
        scheduler.optimize_day_ahead(_tiny_input(rigid_mw=[-1, 8, 8, 8]))
    with pytest.raises(ValueError):
        scheduler.optimize_day_ahead(_tiny_input(period_minutes=0))


def test_run_day_ahead_sample_is_simulated() -> None:
    # global singleton must be clean for this assertion
    registry.reset_domain("price_curve")
    registry.reset_domain("load_curve")
    out = scheduler.run_day_ahead()
    assert out["source"] == "simulated"
    assert out["period_count"] == 24
    assert out["metrics"]["savings_yuan"] >= 0


def test_run_day_ahead_uses_imported_live_data() -> None:
    reg_registry = registry
    reg_registry.mark_imported(
        "price_curve",
        [
            {"timestamp": "00:00", "price_yuan_kwh": 0.5, "green_ratio": 0.2},
            {"timestamp": "01:00", "price_yuan_kwh": 0.1, "green_ratio": 0.9},
        ],
        "p.csv",
        "t",
    )
    reg_registry.mark_imported(
        "load_curve",
        [
            {"timestamp": "00:00", "total_mw": 10, "it_mw": 7},
            {"timestamp": "01:00", "total_mw": 10, "it_mw": 7},
        ],
        "l.csv",
        "t",
    )
    try:
        out = scheduler.run_day_ahead()
        assert out["source"] == "live"
        assert out["period_count"] == 2
    finally:
        reg_registry.reset_domain("price_curve")
        reg_registry.reset_domain("load_curve")
