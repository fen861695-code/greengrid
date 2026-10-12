"""国内现货日前电价（山东电力现货市场真实公开曲线）加载器与端点测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import public_data

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
HAS_SD = (PUBLIC_ROOT / "prices" / "shandong_spot_price_15min.csv").exists()
requires_sd = pytest.mark.skipif(not HAS_SD, reason="山东现货公开数据缺失")

GOOD_DATE = "2025-06-21"  # 夏季典型日，午间光伏大发出现负电价


@requires_sd
def test_meta_range_and_count() -> None:
    meta = public_data.shandong_spot_meta()
    assert meta["available"] is True
    assert meta["unit"] == "元/MWh"
    assert meta["day_count"] >= 700
    dates = public_data.shandong_spot_dates()
    assert dates[0] == "2024-01-01"
    assert meta["date_range"][0] == dates[0]


@requires_sd
def test_day_curve_24_and_unit_conversion() -> None:
    day = public_data.shandong_dayahead_day(GOOD_DATE)
    assert len(day["price_yuan_mwh"]) == 24
    assert len(day["price_yuan_kwh"]) == 24
    assert day["hours"][0] == "00:00" and day["hours"][-1] == "23:00"
    for mwh, kwh in zip(day["price_yuan_mwh"], day["price_yuan_kwh"], strict=True):
        assert abs(kwh - mwh / 1000.0) < 1e-6
    assert day["price_yuan_mwh"][day["peak_hour"]] == day["peak_price_yuan_mwh"]
    assert day["price_yuan_mwh"][day["trough_hour"]] == day["trough_price_yuan_mwh"]


@requires_sd
def test_summer_noon_has_negative_price_solar_belly() -> None:
    # 真实山东现货：夏季午间光伏大发，日前价在中午时段出现负价
    day = public_data.shandong_dayahead_day(GOOD_DATE)
    assert day["trough_price_yuan_mwh"] < 0
    assert any(8 <= h <= 14 for h in day["negative_hours"])


@requires_sd
def test_bad_date_raises() -> None:
    with pytest.raises(ValueError):
        public_data.shandong_dayahead_day("2099-01-01")


@requires_sd
def test_manifest_exposes_shandong() -> None:
    m = public_data.manifest()
    assert m["shandong_spot_available"] is True
    assert len(m["shandong_spot_dates"]) >= 700


@requires_sd
async def test_api_meta_get_apply_and_optimize(api_client) -> None:
    meta = await api_client.get("/api/v1/electricity/public-data/shandong-spot/meta")
    assert meta.status_code == 200
    assert meta.json()["day_count"] >= 700

    preview = await api_client.get(
        "/api/v1/electricity/public-data/shandong-spot", params={"date": GOOD_DATE}
    )
    assert preview.status_code == 200
    assert len(preview.json()["price_yuan_kwh"]) == 24

    bad = await api_client.get(
        "/api/v1/electricity/public-data/shandong-spot", params={"date": "2099-01-01"}
    )
    assert bad.status_code == 422

    applied = await api_client.post(
        "/api/v1/electricity/public-data/shandong-spot-apply", json={"date": GOOD_DATE}
    )
    assert applied.status_code == 200
    price_domain = next(d for d in applied.json()["status"]["domains"] if d["key"] == "price_curve")
    assert price_domain["mode"] == "live"
    assert price_domain["source"] == "public"
    assert "山东" in price_domain["source_file"]
    assert price_domain["rows"] == 24

    # 优化器应能直接跑在真实国内日前现货曲线上
    opt = await api_client.post(
        "/api/v1/electricity/coordination/optimize", json={"green_weight": 0.05}
    )
    assert opt.status_code == 200
    assert opt.json()["source"] == "live+sample"  # 电价 live + 负荷示例兜底
    assert opt.json()["period_count"] == 24
