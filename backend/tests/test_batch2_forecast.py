"""Tests for batch-2 task 2: data-grounded load/green day-ahead forecasting."""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import forecasting as fc

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="public_data 目录不存在")


# ---------------------------------------------------------------------------
# HourlyForecaster mechanics (synthetic series, no public files needed)
# ---------------------------------------------------------------------------


def test_forecaster_rejects_short_series() -> None:
    with pytest.raises(ValueError):
        fc.HourlyForecaster([0.1] * 48)


def test_forecaster_bands_and_clipping() -> None:
    # 强 24h 周期序列：lag/混合模型应近乎完美，且输出被裁剪到 [0,1]
    day = [0.2, 0.2, 0.3, 0.5, 0.8, 0.9, 1.0, 0.9] * 3
    series = day * 14  # 14 天
    model = fc.HourlyForecaster(series, lower=0.0, upper=1.0)
    out = model.forecast_next_24()
    assert len(out["point"]) == 24
    assert len(out["p10_band"]) == 24 and len(out["p90_band"]) == 24
    assert all(0.0 <= p <= 1.0 for p in out["point"])
    # 残差区间下界不高于上界
    for lo, p, hi in zip(out["p10_band"], out["point"], out["p90_band"], strict=True):
        assert lo <= p <= hi
    bt = out["backtest"]
    assert bt["eval_points"] > 0
    assert out["model_selected"] in bt["mae_by_model"]
    # 选中模型必须确实是回测 MAE 最小者
    assert bt["mae_by_model"][out["model_selected"]] == min(bt["mae_by_model"].values())


def test_weekly_pattern_selects_lag168() -> None:
    # 构造严格 168 小时周期的序列（模拟阿里轨迹的周模板特征）
    week = [(i % 168) / 168.0 for i in range(168)]
    series = week * 4
    model = fc.HourlyForecaster(series)
    out = model.forecast_next_24()
    assert out["model_selected"] == "lag168_last_week"
    assert out["backtest"]["mae"] < 1e-9


# ---------------------------------------------------------------------------
# Real public-data driven forecasts
# ---------------------------------------------------------------------------


@requires_public
def test_google_load_picks_blend_and_scales_mw() -> None:
    out = fc.load_forecast("google", day_index=200, cluster_it_mw=100)
    # EDA 实测：Google 日前最佳为 lag24 25% 混合，nMAE 约 9.6%
    assert out["model_selected"] == "blend_lag24_25"
    assert len(out["forecast_mw"]) == 24
    assert len(out["realized_mw"]) == 24
    assert all(mw >= 0 for mw in out["forecast_mw"])
    assert out["backtest"]["nmae_pct"] < 15
    assert out["day_out_of_sample_mae_mw"] >= 0


@requires_public
def test_alibaba_load_weekly_template() -> None:
    out = fc.load_forecast("alibaba_1", day_index=100, cluster_it_mw=50)
    assert out["model_selected"] == "lag168_last_week"
    assert out["backtest"]["nmae_pct"] < 1.0  # EDA：该数据集严格周周期


@requires_public
def test_load_forecast_bad_inputs() -> None:
    with pytest.raises(ValueError, match="未知任务轨迹来源"):
        fc.load_forecast("nonexistent")
    with pytest.raises(ValueError):
        fc.load_forecast("google", day_index=3)  # 训练段不足 7 天
    with pytest.raises(ValueError):
        fc.load_forecast("google", cluster_it_mw=0)


@requires_public
def test_green_statistical_walk_forward() -> None:
    out = fc.green_forecast("2025-06-21")
    assert out["mode"] == "statistical_walk_forward"
    assert len(out["forecast"]) == 24
    assert out["realized"] is not None and len(out["realized"]) == 24
    assert out["backtest"] is not None
    assert 0 <= out["backtest"]["mae"] <= 0.4  # EDA 实测约 0.27
    assert out["day_out_of_sample_mae"] is not None
    for lo, hi in zip(out["p10_band"], out["p90_band"], strict=True):
        assert lo <= hi


@requires_public
def test_green_nwp_mode_has_no_fake_accuracy() -> None:
    out = fc.green_forecast("2026-09-10")
    assert out["mode"] == "nwp_openmeteo_14d"
    assert out["backtest"] is None  # 没有历史预报存档，禁止编造准确率
    assert "校验" in out["accuracy_note"]
    assert len(out["forecast"]) == 24


@requires_public
def test_green_early_date_rejected() -> None:
    with pytest.raises(ValueError):
        fc.green_forecast("2025-01-02")  # 前面不足 7 天训练段


def test_green_bad_capacity() -> None:
    with pytest.raises(ValueError):
        fc.green_forecast("2025-06-21", local_load_mw=0)


@requires_public
def test_joint_aligned_axes() -> None:
    out = fc.joint_day_ahead("2025-06-21", "google", day_index=180)
    assert len(out["hours"]) == 24
    assert len(out["load_forecast_mw"]) == 24
    assert len(out["green_forecast"]) == 24
    assert out["load_backtest"]["nmae_pct"] < 15
    assert "lineage" in out["data_lineage"].lower() or "真实" in out["data_lineage"]


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------


@requires_public
async def test_forecast_api_endpoints(api_client) -> None:  # type: ignore[no-untyped-def]
    r = await api_client.get("/api/v1/electricity/forecast/load?source=google&day_index=200")
    assert r.status_code == 200
    body = r.json()
    assert len(body["forecast_mw"]) == 24

    r = await api_client.get("/api/v1/electricity/forecast/green?date=2025-06-21")
    assert r.status_code == 200
    assert r.json()["mode"] == "statistical_walk_forward"

    r = await api_client.get("/api/v1/electricity/forecast/joint?date=2025-06-21&day_index=180")
    assert r.status_code == 200
    assert len(r.json()["green_forecast"]) == 24


@requires_public
async def test_forecast_api_error_mapping(api_client) -> None:  # type: ignore[no-untyped-def]
    r = await api_client.get("/api/v1/electricity/forecast/load?source=ghost")
    assert r.status_code == 422  # 未知来源属参数错误（2026-09-09 全功能测试修正）
    r = await api_client.get("/api/v1/electricity/forecast/green?date=2025-01-02")
    assert r.status_code == 422


@requires_public
async def test_forecast_apply_load_writes_registry(api_client) -> None:  # type: ignore[no-untyped-def]
    r = await api_client.post(
        "/api/v1/electricity/forecast/apply-load",
        json={"source": "google", "day_index": 200, "cluster_it_mw": 100},
    )
    assert r.status_code == 200
    body = r.json()
    load_domain = next(d for d in body["status"]["domains"] if d["key"] == "load_curve")
    assert load_domain["mode"] == "live" and load_domain["source"] == "public"
    assert "预测值" in load_domain["note"]
