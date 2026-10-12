"""Tests for batch-2 task 1: domestic TOU tariff + public-data adapters."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from greenflex import domestic_tariff, public_data, scheduler
from greenflex.data_sources import registry

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
HAS_PUBLIC = PUBLIC_ROOT.exists()
requires_public = pytest.mark.skipif(not HAS_PUBLIC, reason="public_data 目录不存在")


# ---------------------------------------------------------------------------
# domestic_tariff: Mengxi TOU rules
# ---------------------------------------------------------------------------


def test_big_wind_season_slot_counts() -> None:
    curve = domestic_tariff.tariff_curve("two_220kv", month=4, points=24)
    counts = curve["level_slot_counts"]
    assert counts["峰"] == 6 and counts["平"] == 9 and counts["谷"] == 9
    assert "尖峰" not in counts and "深谷" not in counts
    assert curve["season"] == "大风季"


def test_april_values_match_published_table_exactly() -> None:
    curve = domestic_tariff.tariff_curve("two_220kv", month=4, points=24)
    assert curve["april_table_crosscheck_ok"] is True
    # 06:00 峰段、02:00 谷段，与官方表登载值逐分一致
    by_hour = dict(zip(curve["labels"], curve["price_yuan_kwh"], strict=True))
    assert by_hour["06:00"] == pytest.approx(0.669881, abs=1e-6)
    assert by_hour["02:00"] == pytest.approx(0.283841, abs=1e-6)


def test_small_wind_season_with_jianfeng_shengu() -> None:
    curve = domestic_tariff.tariff_curve("two_220kv", month=7, points=24)
    counts = curve["level_slot_counts"]
    assert counts["峰"] == 4 and counts["平"] == 13 and counts["谷"] == 3
    assert counts["尖峰"] == 2 and counts["深谷"] == 2
    levels = curve["levels"]
    assert levels[19] == "jianfeng" and levels[13] == "shengu"
    # 尖峰必须比普通峰贵，深谷必须比普通谷便宜
    peak_normal = curve["price_yuan_kwh"][6]
    assert curve["price_yuan_kwh"][19] > peak_normal
    valley_normal = curve["price_yuan_kwh"][11]
    assert curve["price_yuan_kwh"][13] < valley_normal


def test_july_2026_table_matches_published_exactly() -> None:
    # 2026-07 期（小风季，最新完整月表）逐分对齐官方公告
    curve = domestic_tariff.tariff_curve("two_220kv", month=7, points=24)
    by_hour = dict(zip(curve["labels"], curve["price_yuan_kwh"], strict=True))
    assert by_hour["06:00"] == pytest.approx(0.602641, abs=1e-6)  # 普通峰
    assert by_hour["19:00"] == pytest.approx(0.699784, abs=1e-6)  # 尖峰
    assert by_hour["11:00"] == pytest.approx(0.255701, abs=1e-6)  # 普通谷
    assert by_hour["13:00"] == pytest.approx(0.227946, abs=1e-6)  # 深谷
    assert curve["july_table_crosscheck_ok"] is True
    assert curve["table_month"] == 7
    assert curve["energy_component_yuan_kwh"] == pytest.approx(0.3154, abs=1e-9)


def test_jianfeng_shengu_only_float_energy_component() -> None:
    # 回归：尖峰/深谷只浮动代理购电电量分量，固定分量不乘 1.2/0.8
    prices, levels = domestic_tariff.build_series(0.432325, 0.3154, month=7, points=24)
    fixed = 0.432325 - 0.3154
    assert levels[19] == "jianfeng" and levels[13] == "shengu"
    assert prices[19] == pytest.approx(fixed + 0.3154 * 1.54 * 1.2, abs=1e-6)
    assert prices[13] == pytest.approx(fixed + 0.3154 * 0.44 * 0.8, abs=1e-6)


def test_period_table_selection_by_month() -> None:
    # 期表按风季选：小风季 6-8 月用 7 月期，大风季（含 9 月）用 4 月期
    _, tm_apr = domestic_tariff.tariff_row_for_month("two_220kv", 4)
    _, tm_sep = domestic_tariff.tariff_row_for_month("two_220kv", 9)
    _, tm_dec = domestic_tariff.tariff_row_for_month("two_220kv", 12)
    _, tm_jun = domestic_tariff.tariff_row_for_month("two_220kv", 6)
    _, tm_jul = domestic_tariff.tariff_row_for_month("two_220kv", 7)
    _, tm_aug = domestic_tariff.tariff_row_for_month("two_220kv", 8)
    assert tm_apr == 4 and tm_sep == 4 and tm_dec == 4
    assert tm_jun == 7 and tm_jul == 7 and tm_aug == 7


def test_96_point_curve() -> None:
    curve = domestic_tariff.tariff_curve("two_110kv", month=1, points=96)
    assert len(curve["price_yuan_kwh"]) == 96
    assert len(curve["levels"]) == 96
    assert curve["period_minutes"] == 15


def test_tariff_rejects_bad_inputs() -> None:
    with pytest.raises(KeyError):
        domestic_tariff.tariff_curve("nope", 4, 24)
    with pytest.raises(ValueError):
        domestic_tariff.tariff_curve("two_220kv", 13, 24)
    with pytest.raises(ValueError):
        domestic_tariff.build_series(0.45, month=4, points=48)


def test_level_for_hour_boundaries() -> None:
    assert domestic_tariff.level_for_hour(0, 4) == "valley"
    assert domestic_tariff.level_for_hour(5, 4) == "flat"
    assert domestic_tariff.level_for_hour(7, 4) == "peak"
    assert domestic_tariff.level_for_hour(15, 4) == "valley"
    assert domestic_tariff.level_for_hour(15, 7) == "valley"
    assert domestic_tariff.level_for_hour(13, 7) == "shengu"


# ---------------------------------------------------------------------------
# public_data loaders (files committed in public_data/)
# ---------------------------------------------------------------------------


@requires_public
def test_manifest_lists_available_sources() -> None:
    m = public_data.manifest()
    assert m["weather_archive_available"] is True
    assert m["weather_date_range"] == ["2025-01-01", "2025-12-31"]
    assert m["workloads"]["alibaba_1"]["available"] is True
    assert m["workloads"]["alibaba_1"]["days"] >= 365
    assert m["de_price_days"] > 300


@requires_public
def test_green_curve_summer_day_shape() -> None:
    day = public_data.green_curve("2025-06-21")
    assert len(day["green_ratio"]) == 24
    assert all(0 <= x <= 1 for x in day["green_ratio"])
    # 正午光伏出力应高于午夜
    assert day["pv_mw"][12] > day["pv_mw"][0]
    assert 0 <= day["avg_green_share_pct"] <= 100


@requires_public
def test_green_curve_rejects_bad_date_and_params() -> None:
    with pytest.raises(ValueError):
        public_data.green_curve("2024-01-01")
    with pytest.raises(ValueError):
        public_data.green_curve("2025-06-21", local_load_mw=0)


@requires_public
def test_workload_day_slice() -> None:
    day = public_data.workload_day("alibaba_1", 0, 100.0)
    assert len(day["records_for_registry"]) == 24
    assert all(0 <= r["total_mw"] <= 100.0001 for r in day["records_for_registry"])
    with pytest.raises(ValueError):
        public_data.workload_day("alibaba_1", 99999)
    with pytest.raises(ValueError, match="未知任务轨迹来源"):
        public_data.workload_day("unknown")


@requires_public
def test_de_price_day_has_24_hours() -> None:
    import json
    from collections import Counter

    payload = json.loads(public_data._DE_PRICE.read_text(encoding="utf-8"))
    day_hours = Counter(
        datetime.fromtimestamp(s, tz=UTC).strftime("%Y-%m-%d") for s in payload["unix_seconds"]
    )
    # 序列首尾日可能不完整，选第一个覆盖 24 小时的日期
    full_date = next(day for day, count in day_hours.items() if count >= 24)
    day = public_data.de_price_day(full_date)
    assert len(day["price_eur_mwh"]) == 24
    assert len(day["price_yuan_kwh"]) == 24
    assert isinstance(day["negative_hours"], list)


# ---------------------------------------------------------------------------
# scheduler green override
# ---------------------------------------------------------------------------


def test_run_day_ahead_accepts_green_override() -> None:
    result = scheduler.run_day_ahead(green_override=[0.3] * 24)
    assert result["period_count"] == 24
    assert all(p["green_ratio"] == 0.3 for p in result["periods"])


def test_run_day_ahead_rejects_wrong_length_override() -> None:
    with pytest.raises(ValueError):
        scheduler.optimize_day_ahead(
            scheduler.OptimizationInput(
                prices=[0.3] * 24,
                rigid_mw=[80.0] * 24,
                baseline_flex_mw=[20.0] * 24,
                green_ratio=[0.5] * 23,
            )
        )


# ---------------------------------------------------------------------------
# API wiring
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_registry() -> None:
    for domain in ("price_curve", "load_curve", "workload"):
        registry.reset_domain(domain)
    yield
    for domain in ("price_curve", "load_curve", "workload"):
        registry.reset_domain(domain)


async def test_tariff_options_and_curve_api(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/domestic-tariff/options")
    assert resp.status_code == 200
    assert len(resp.json()["options"]) == 7

    resp = await api_client.get(
        "/api/v1/electricity/domestic-tariff/curve",
        params={"voltage": "two_220kv", "month": 4, "points": 24},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["april_table_crosscheck_ok"] is True


async def test_tariff_apply_loads_public_price_into_registry(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/domestic-tariff/apply",
        json={"voltage": "two_220kv", "month": 4, "points": 24},
    )
    assert resp.status_code == 200
    price_domain = next(d for d in resp.json()["status"]["domains"] if d["key"] == "price_curve")
    assert price_domain["mode"] == "live"
    assert price_domain["source"] == "public"
    assert price_domain["rows"] == 24

    # Optimizer now runs on the domestic TOU curve (source=live, 24 periods)
    opt = await api_client.post(
        "/api/v1/electricity/coordination/optimize", json={"green_weight": 0.05}
    )
    assert opt.status_code == 200
    result = opt.json()
    assert result["source"] == "live+sample"  # 电价 live + 负荷示例兜底
    assert result["period_count"] == 24


@requires_public
async def test_public_workload_apply_api(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/public-data/workload-apply",
        json={"source": "alibaba_1", "day_index": 0, "cluster_it_mw": 100},
    )
    assert resp.status_code == 200
    load_domain = next(d for d in resp.json()["status"]["domains"] if d["key"] == "load_curve")
    assert load_domain["mode"] == "live" and load_domain["source"] == "public"


@requires_public
async def test_public_manifest_api(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/public-data/manifest")
    assert resp.status_code == 200
    assert resp.json()["weather_archive_available"] is True


async def test_tariff_unknown_voltage_returns_404(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/domestic-tariff/apply", json={"voltage": "nope"}
    )
    assert resp.status_code == 404
