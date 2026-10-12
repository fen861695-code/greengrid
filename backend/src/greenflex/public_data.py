"""Loaders for the downloaded public datasets under ``public_data/`` (batch-2).

运行时不联网：文件在 2026-09-06 一次性下载（见 public_data/00_README.md）。
所有输出都显式标注假设，前端以"公开数据"徽标区别于"企业真实数据"。

提供三类加载器：
  * green_curve  —— 乌兰察布 Open-Meteo 历史气象 -> 次日 24 点绿电占比曲线；
  * workload_day —— 阿里/Google 真实集群小时 CPU 轨迹 -> 24 点机房负荷曲线；
  * de_price_day —— 德国 2025 日前电价（含负电价）-> 24 点价格，算法极端场景验证。
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PUBLIC_DATA_DIR = Path(__file__).resolve().parents[3] / "public_data"

_WEATHER_ARCHIVE = PUBLIC_DATA_DIR / "weather" / "ulanqab_2025_hourly_archive.json"
_WEATHER_FORECAST = PUBLIC_DATA_DIR / "weather" / "ulanqab_14d_forecast.json"
_DE_PRICE = PUBLIC_DATA_DIR / "prices" / "energy_charts_DE-LU_dayahead_price_2025.json"
# 山东电力现货市场公开运行数据（15分钟级，含日前/实时价格，2024-01~2026-01，元/MWh）
_SHANDONG_SPOT = PUBLIC_DATA_DIR / "prices" / "shandong_spot_price_15min.csv"

# 多园区/多年份再分析气象档案（Open-Meteo，零缺失；用于预测跨年稳健性与多园区对比）
WEATHER_SITES: dict[str, dict[str, Any]] = {
    "ulanqab": {
        "label": "乌兰察布（内蒙古枢纽）",
        "lat": 41.01933,
        "lon": 113.10984,
        "years": {
            2023: "weather/ulanqab_2023_hourly_archive.json",
            2024: "weather/ulanqab_2024_hourly_archive.json",
            2025: "weather/ulanqab_2025_hourly_archive.json",
        },
    },
    "horinger": {
        "label": "和林格尔（内蒙古枢纽·第二园区）",
        "lat": 40.411,
        "lon": 111.671,
        "years": {2025: "weather/horinger_2025_hourly_archive.json"},
    },
}
# 国内电力 CO2 排放因子（生态环境部/国家统计局 公告2024年第33号，2022 数据年）
_CARBON_FACTORS = PUBLIC_DATA_DIR / "carbon" / "china_grid_carbon_factors_2022.json"

WORKLOAD_FILES: dict[str, tuple[str, str]] = {
    "alibaba_1": ("workload/Alibaba_CPU_Data_Hourly_1.csv", "阿里生产集群CPU轨迹(样本1)"),
    "alibaba_2": ("workload/Alibaba_CPU_Data_Hourly_2.csv", "阿里生产集群CPU轨迹(样本2)"),
    "google": ("workload/GoogleCluster_CPU_Data_Hourly_1.csv", "Google Borg集群CPU轨迹"),
}

# 风电功率曲线参数（通用变速风机典型值，m/s）
_WIND_CUT_IN = 3.0
_WIND_RATED = 12.0
_WIND_CUT_OUT = 25.0
_PV_DERATE = 0.85  # 系统效率（逆变/线损/温升/灰尘综合）


class PublicDataMissingError(FileNotFoundError):
    """Raised when a public dataset file is absent from the project."""


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise PublicDataMissingError(
            f"公开数据文件缺失：{path.name}（见 public_data/00_README.md）"
        )
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


def manifest() -> dict[str, Any]:
    """Inventory of public datasets: availability + selectable ranges."""
    weather_ok = _WEATHER_ARCHIVE.exists()
    forecast_ok = _WEATHER_FORECAST.exists()
    de_ok = _DE_PRICE.exists()
    workloads: dict[str, dict[str, Any]] = {}
    for key, (rel, label) in WORKLOAD_FILES.items():
        path = PUBLIC_DATA_DIR / rel
        days = 0
        if path.exists():
            with path.open(encoding="utf-8", newline="") as f:
                rows = max(sum(1 for _ in f) - 1, 0)
            days = rows // 24
        workloads[key] = {"label": label, "available": path.exists(), "days": days}
    de_dates = 0
    if de_ok:
        payload = _load_json(_DE_PRICE)
        stamps = payload.get("unix_seconds", [])
        days_set = {datetime.fromtimestamp(s, tz=UTC).strftime("%Y-%m-%d") for s in stamps}
        de_dates = len(days_set)
    weather_sites: dict[str, dict[str, Any]] = {}
    for key, cfg in WEATHER_SITES.items():
        years_ok = {y: (PUBLIC_DATA_DIR / rel).exists() for y, rel in cfg["years"].items()}
        weather_sites[key] = {
            "label": cfg["label"],
            "lat": cfg["lat"],
            "lon": cfg["lon"],
            "years": years_ok,
        }
    carbon_ok = _CARBON_FACTORS.exists()
    carbon_n = len(china_carbon_factors()) if carbon_ok else 0
    return {
        "weather_archive_available": weather_ok,
        "weather_date_range": ["2025-01-01", "2025-12-31"] if weather_ok else [],
        "weather_forecast_available": forecast_ok,
        "weather_sites": weather_sites,
        "workloads": workloads,
        "de_price_available": de_ok,
        "de_price_days": de_dates,
        "shandong_spot_available": _SHANDONG_SPOT.exists(),
        "shandong_spot_dates": shandong_spot_dates() if _SHANDONG_SPOT.exists() else [],
        "shandong_spot_province": "山东（国网山东电力现货市场公开运行数据聚合）",
        "china_carbon_factors_available": carbon_ok,
        "china_carbon_factor_records": carbon_n,
        "note": "公开数据仅用于算法开发与验证，不代表企业实测；国外电价不得用于国内收益结论。",
    }


def archive_timeseries(
    site: str = "ulanqab", year: int = 2025
) -> tuple[list[str], list[float], list[float]]:
    """历史气象序列：(time, GHI W/m2, 100m 风速 m/s)，供预测模块回测。

    默认乌兰察布 2025（向后兼容）；可指定 site/year 做多园区与跨年验证。
    """
    try:
        rel = WEATHER_SITES[site]["years"][year]
    except KeyError as exc:
        raise PublicDataMissingError(f"无该园区/年份气象档案：{site}/{year}") from exc
    hourly = _load_json(PUBLIC_DATA_DIR / rel)["hourly"]
    return (
        list(hourly["time"]),
        [float(x) for x in hourly["shortwave_radiation"]],
        [float(x) for x in hourly["wind_speed_100m"]],
    )


def china_carbon_factors(level: str | None = None, name: str | None = None) -> list[dict[str, Any]]:
    """国内电力 CO2 排放因子记录（kgCO2/kWh），可按 level 或名称过滤。"""
    records: list[dict[str, Any]] = _load_json(_CARBON_FACTORS)["records"]
    if level:
        records = [r for r in records if r["level"] == level]
    if name:
        records = [r for r in records if r["name"] == name]
    return records


def carbon_factor_meta() -> dict[str, Any]:
    """国内碳因子数据集溯源元信息（发布机关/文号/取值日期）。"""
    meta: dict[str, Any] = _load_json(_CARBON_FACTORS)["meta"]
    return meta


def forecast_timeseries() -> tuple[list[str], list[float], list[float]]:
    """14 天数值天气预报序列（NWP）：(time, GHI, 100m 风速)。"""
    hourly = _load_json(_WEATHER_FORECAST)["hourly"]
    return (
        list(hourly["time"]),
        [float(x) for x in hourly["shortwave_radiation"]],
        [float(x) for x in hourly["wind_speed_100m"]],
    )


def renewable_outputs(
    ghi: list[float], wind_speed: list[float], pv_mw: float, wind_mw: float
) -> tuple[list[float], list[float]]:
    """物理转换：辐照/风速序列 -> (光伏出力 MW 列表, 风电出力 MW 列表)。"""
    pv_out, wind_out = [], []
    for g, ws in zip(ghi, wind_speed, strict=True):
        pv_unit = min(max((g / 1000.0) * _PV_DERATE, 0.0), 1.0)
        if ws < _WIND_CUT_IN or ws >= _WIND_CUT_OUT:
            w_unit = 0.0
        elif ws >= _WIND_RATED:
            w_unit = 1.0
        else:
            w_unit = min(max(((ws - _WIND_CUT_IN) / (_WIND_RATED - _WIND_CUT_IN)) ** 3, 0.0), 1.0)
        pv_out.append(pv_mw * pv_unit)
        wind_out.append(wind_mw * w_unit)
    return pv_out, wind_out


def green_curve(
    date: str,
    pv_mw: float = 60.0,
    wind_mw: float = 120.0,
    local_load_mw: float = 200.0,
) -> dict[str, Any]:
    """Convert one day of Ulanqab weather into a 24h renewable/green-share curve.

    Physical simplifications (declared in ``assumptions``):
      * PV per MW installed = GHI/1000 * derate (W/m² -> 标况折算)；
      * wind follows a cubic curve between cut-in and rated speed, 0 above cut-out；
      * green share = 风光合计出力 / 本地负荷，裁剪到 [0,1]。
    """
    if pv_mw < 0 or wind_mw < 0 or local_load_mw <= 0:
        raise ValueError("装机容量不能为负、本地负荷必须为正")
    payload = _load_json(_WEATHER_ARCHIVE)
    hourly = payload["hourly"]
    times: list[str] = hourly["time"]
    ghi = hourly["shortwave_radiation"]
    wind_speed = hourly["wind_speed_100m"]
    idx = [i for i, t in enumerate(times) if t.startswith(date)]
    if len(idx) != 24:
        raise ValueError(
            f"日期 {date} 在气象档案中应取到 24 小时，实际 {len(idx)}（范围 2025-01-01~2025-12-31）"
        )

    def wind_unit(v: float) -> float:
        if v < _WIND_CUT_IN or v >= _WIND_CUT_OUT:
            return 0.0
        if v >= _WIND_RATED:
            return 1.0
        ratio = (v - _WIND_CUT_IN) / (_WIND_RATED - _WIND_CUT_IN)
        return min(max(ratio**3, 0.0), 1.0)

    pv_out, wind_out, renewable, share, ghi_day, wind_day = [], [], [], [], [], []
    for i in idx:
        pv_unit = min(max((ghi[i] / 1000.0) * _PV_DERATE, 0.0), 1.0)
        pv_mw_h = round(pv_mw * pv_unit, 3)
        w_mw_h = round(wind_mw * wind_unit(float(wind_speed[i])), 3)
        ren = round(pv_mw_h + w_mw_h, 3)
        pv_out.append(pv_mw_h)
        wind_out.append(w_mw_h)
        renewable.append(ren)
        share.append(round(min(ren / local_load_mw, 1.0), 4))
        ghi_day.append(round(float(ghi[i]), 2))
        wind_day.append(round(float(wind_speed[i]), 2))
    avg = round(100 * sum(share) / 24, 2)
    return {
        "date": date,
        "site": "乌兰察布(41.02N,113.11E)",
        "hours": [f"{h:02d}:00" for h in range(24)],
        "ghi_w_m2": ghi_day,
        "wind_speed_100m": wind_day,
        "pv_mw": pv_out,
        "wind_mw": wind_out,
        "renewable_mw": renewable,
        "green_ratio": share,
        "avg_green_share_pct": avg,
        "params": {"pv_mw": pv_mw, "wind_mw": wind_mw, "local_load_mw": local_load_mw},
        "assumptions": (
            f"光伏 {pv_mw}MW（综合效率 {_PV_DERATE}）、风电 {wind_mw}MW（切入 {_WIND_CUT_IN}/"
            f"额定 {_WIND_RATED}/切出 {_WIND_CUT_OUT}m/s）、本地负荷 {local_load_mw}MW 均为演示"
            "假设参数，可按实际装机修改；气象为 Open-Meteo 再分析历史值。"
        ),
    }


def renewable_day(
    date: str,
    pv_mw: float = 60.0,
    wind_mw: float = 120.0,
    site: str = "ulanqab",
    year: int = 2025,
) -> dict[str, Any]:
    """某自然日 24h 的绝对风光出力（MW），供源网荷储平衡使用。"""
    if pv_mw < 0 or wind_mw < 0:
        raise ValueError("装机容量不能为负")
    times, ghi, wind100 = archive_timeseries(site, year)
    idx = [i for i, t in enumerate(times) if t.startswith(date)]
    if len(idx) != 24:
        raise PublicDataMissingError(
            f"日期 {date} 在 {site}/{year} 气象档案中应取到 24 小时，实际 {len(idx)}"
        )
    pv_all, wind_all = renewable_outputs(ghi, wind100, pv_mw, wind_mw)
    pv_day = [round(pv_all[i], 3) for i in idx]
    wind_day = [round(wind_all[i], 3) for i in idx]
    total = [round(pv_day[h] + wind_day[h], 3) for h in range(24)]
    return {
        "date": date,
        "site": site,
        "year": year,
        "hours": [f"{h:02d}:00" for h in range(24)],
        "pv_mw_curve": pv_day,
        "wind_mw_curve": wind_day,
        "renewable_mw": total,
        "pv_capacity_mw": pv_mw,
        "wind_capacity_mw": wind_mw,
    }


def workload_day(
    source: str = "alibaba_1", day_index: int = 0, cluster_it_mw: float = 100.0
) -> dict[str, Any]:
    """Slice 24h from a real cluster CPU trace and scale to an IT load curve."""
    if source not in WORKLOAD_FILES:
        raise ValueError(f"未知任务轨迹来源：{source}（可选 alibaba_1/alibaba_2/google）")
    if cluster_it_mw <= 0:
        raise ValueError("集群 IT 功率必须为正")
    rel, label = WORKLOAD_FILES[source]
    path = PUBLIC_DATA_DIR / rel
    if not path.exists():
        raise PublicDataMissingError(f"公开数据文件缺失：{rel}")
    factors: list[float] = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)  # header: ,cpu_load
        for row in reader:
            if len(row) >= 2 and row[1].strip():
                factors.append(float(row[1]))
    total_days = len(factors) // 24
    if not 0 <= day_index < total_days:
        raise ValueError(f"day_index 超出范围：0~{total_days - 1}")
    day_factors = factors[day_index * 24 : day_index * 24 + 24]
    total_mw = [round(cluster_it_mw * f, 4) for f in day_factors]
    records = [{"timestamp": f"{h:02d}:00", "total_mw": total_mw[h]} for h in range(24)]
    return {
        "source_key": source,
        "source_label": label,
        "day_index": day_index,
        "total_days": total_days,
        "cluster_it_mw": cluster_it_mw,
        "hours": [f"{h:02d}:00" for h in range(24)],
        "cpu_load_factor": [round(f, 4) for f in day_factors],
        "total_mw": total_mw,
        "records_for_registry": records,
        "assumptions": (
            f"把真实集群 CPU 利用率按 {cluster_it_mw}MW 满载 IT 功率线性折算为机房总负荷；"
            "未给 IT 分项时优化器按 80% 刚性/20% 柔性拆分。"
        ),
    }


def de_price_day(date_utc: str, eur_to_cny: float = 7.8) -> dict[str, Any]:
    """24h German day-ahead price for a UTC date (hourly mean if 15-min rows)."""
    if eur_to_cny <= 0:
        raise ValueError("汇率必须为正")
    payload = _load_json(_DE_PRICE)
    stamps: list[int] = payload["unix_seconds"]
    prices: list[float | None] = payload["price"]
    buckets: dict[int, list[float]] = {}
    for stamp, price in zip(stamps, prices, strict=True):
        dt = datetime.fromtimestamp(stamp, tz=UTC)
        day = dt.strftime("%Y-%m-%d")
        if day != date_utc or price is None:
            continue
        buckets.setdefault(dt.hour, []).append(float(price))
    if len(buckets) != 24:
        avail = sorted({datetime.fromtimestamp(s, tz=UTC).strftime("%Y-%m-%d") for s in stamps})
        raise ValueError(
            f"日期 {date_utc} 应有 24 小时，实际 {len(buckets)}；可选范围 {avail[0]}~{avail[-1]}"
        )
    eur_mwh = [round(sum(buckets[h]) / len(buckets[h]), 3) for h in range(24)]
    yuan_kwh = [round(p * eur_to_cny / 1000.0, 6) for p in eur_mwh]
    negative_hours = [h for h, p in enumerate(eur_mwh) if p < 0]
    return {
        "date_utc": date_utc,
        "hours": [f"{h:02d}:00" for h in range(24)],
        "price_eur_mwh": eur_mwh,
        "price_yuan_kwh": yuan_kwh,
        "negative_hours": negative_hours,
        "eur_to_cny": eur_to_cny,
        "assumptions": (
            f"按 1 欧元={eur_to_cny} 元换算，仅用于验证优化器对负电价/尖峰的处理；"
            "德国市场结构与国内不同，禁止用于国内收益结论。"
        ),
    }


# ---- 国内现货日前电价：山东电力现货市场真实公开曲线（替换德国数据做国内验证） ----

_SD_CACHE: dict[str, list[tuple[str, str, str]]] | None = None
_SD_COL_DA = "日前价格"
_SD_COL_RT = "实时价格"


def _shandong_rows() -> dict[str, list[tuple[str, str, str]]]:
    """Parse the Shandong 15-min CSV once and group rows by date (time, DA, RT)."""
    if not _SHANDONG_SPOT.exists():
        raise PublicDataMissingError(
            f"公开数据文件缺失：{_SHANDONG_SPOT.name}（见 public_data/00_README.md）"
        )
    global _SD_CACHE
    if _SD_CACHE is not None:
        return _SD_CACHE
    grouped: dict[str, list[tuple[str, str, str]]] = {}
    with _SHANDONG_SPOT.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            grouped.setdefault(row["日期"], []).append(
                (row["时刻"], row.get(_SD_COL_DA, "") or "", row.get(_SD_COL_RT, "") or "")
            )
    _SD_CACHE = grouped
    return grouped


def shandong_spot_dates() -> list[str]:
    """Dates that carry a complete 24-point hourly day-ahead curve (sorted)."""
    dates: list[str] = []
    for day, rows in _shandong_rows().items():
        da = [(t, v) for t, v, _ in rows if v != ""]
        if len(da) >= 24:
            dates.append(day)
    return sorted(dates)


def shandong_spot_meta() -> dict[str, Any]:
    """Provenance and selectable range for the domestic spot day-ahead series."""
    if not _SHANDONG_SPOT.exists():
        return {"available": False}
    dates = shandong_spot_dates()
    return {
        "available": True,
        "province": "山东",
        "market": "国网山东电力现货市场（日前出清，小时末口径）",
        "unit": "元/MWh",
        "granularity": "日前逐小时24点；实时15分钟96点",
        "date_range": [dates[0], dates[-1]] if dates else [],
        "day_count": len(dates),
        "source_note": (
            "省级电网聚合公开运行数据，非企业结算账单；价格下限-100元/MWh。"
            "用于国内日前优化算法验证，企业实际收益以其市场主体账户结算为准。"
        ),
    }


def shandong_dayahead_day(date: str) -> dict[str, Any]:
    """Return one day's 24h Shandong day-ahead price (元/MWh and 元/kWh).

    日前价落在每小时 :00 行（01:00 表示 00:00-01:00 时段，小时末口径），
    映射到 00:00 起的 24 个小时；同时给实时价按 15 分钟聚合的小时均值作对照。
    """
    rows = _shandong_rows().get(date)
    if rows is None:
        avail = shandong_spot_dates()
        raise ValueError(
            f"山东现货无 {date} 数据；可选 {avail[0]}~{avail[-1]} 共 {len(avail)} 天"
            if avail
            else "山东现货数据无可用日期"
        )
    da: dict[int, float] = {}
    rt_buckets: dict[int, list[float]] = {}
    for time_str, da_v, rt_v in rows:
        hm = time_str.split(":")
        hh, mm = int(hm[0]), int(hm[1])
        if da_v != "" and mm == 0 and 1 <= hh <= 24:
            da[hh - 1] = float(da_v)
        if rt_v != "":
            # 15 分钟点归入其所在小时（00:15/00:30/00:45/01:00 -> 小时 0）
            slot_h = hh - 1 if mm == 0 else hh
            rt_buckets.setdefault(slot_h, []).append(float(rt_v))
    if len(da) != 24:
        raise ValueError(f"山东现货 {date} 日前价不完整：{len(da)}/24")
    price_mwh = [round(da[h], 3) for h in range(24)]
    price_kwh = [round(v / 1000.0, 6) for v in price_mwh]
    rt_hourly = [
        round(sum(rt_buckets[h]) / len(rt_buckets[h]), 3) if rt_buckets.get(h) else None
        for h in range(24)
    ]
    valid = [v for v in price_mwh]
    neg = [h for h, v in enumerate(price_mwh) if v < 0]
    peak_h = max(range(24), key=lambda h: price_mwh[h])
    trough_h = min(range(24), key=lambda h: price_mwh[h])
    return {
        "province": "山东",
        "date": date,
        "hours": [f"{h:02d}:00" for h in range(24)],
        "price_yuan_mwh": price_mwh,
        "price_yuan_kwh": price_kwh,
        "rt_price_yuan_mwh_hourly": rt_hourly,
        "daily_avg_yuan_mwh": round(sum(valid) / len(valid), 3),
        "peak_hour": peak_h,
        "peak_price_yuan_mwh": price_mwh[peak_h],
        "trough_hour": trough_h,
        "trough_price_yuan_mwh": price_mwh[trough_h],
        "negative_hours": neg,
        "unit": "元/MWh",
        "data_lineage": (
            "国网山东电力现货市场公开运行数据聚合（日前出清价，小时末口径），"
            "元/MWh 除以 1000 得元/kWh；为省级公开曲线，非企业实际结算价。"
        ),
    }
