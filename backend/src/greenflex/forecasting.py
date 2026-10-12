"""Day-ahead 24h forecasting for IT load and renewable share (batch-2 item 2).

硬原则（用户要求：一切功能从真实数据出发）：
  * 只用可解释基线模型，不引入 numpy/pandas/sklearn 等任何新依赖；
  * 用哪一个模型不是拍脑袋，而是在**训练段自身的滚动一步前推回测**中选 MAE 最小者，
    候选：小时气候态、24h 前值（昨日同时）、两者 25/50/75% 混合、168h 前值（上周同时，
    需 ≥2 周数据）；
  * 每次预测都回传真实回测指标（MAE / nMAE / 样本数）与残差经验分位区间（P10/P90），
    不报告没在数据上测过的"准确率"；
  * 绿电统计模型在乌兰察布 2025 全年 8760 小时真实再分析气象上回测；NWP 模式把官方
    14 天数值预报经同一物理功率曲线转换，因本地没有历史预报存档，其准确率标注为
    "上线后滚动校验"，绝不虚构数字。
"""

from __future__ import annotations

import statistics as st
from dataclasses import dataclass
from typing import Any

from greenflex import public_data

# 候选模型权重键：(模型名, lag24 混合权重)；climo 权重=1-w；None 表示纯气候态/纯滞后
_BLEND_WEIGHTS: dict[str, float | None] = {
    "hour_climatology": 0.0,
    "blend_lag24_25": 0.25,
    "blend_lag24_50": 0.50,
    "blend_lag24_75": 0.75,
    "lag24_yesterday": 1.0,
}
_MIN_DAYS_FOR_BACKTEST = 7
_WEEKLY_HOURS = 168


def _mae(actual: list[float], pred: list[float]) -> float:
    return sum(abs(a - b) for a, b in zip(actual, pred, strict=True)) / len(actual)


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(q * len(sorted_vals)))
    return sorted_vals[idx]


@dataclass
class _Backtest:
    best_model: str
    mae_by_model: dict[str, float]
    residuals_best: list[float]
    eval_points: int
    mean_actual: float


def _backtest(values: list[float]) -> _Backtest:
    """Walk-forward backtest on one training series; predictions only use past data."""
    weekly_ok = len(values) >= 2 * _WEEKLY_HOURS
    by_hour: dict[int, list[float]] = {}
    errors: dict[str, list[float]] = {k: [] for k in _BLEND_WEIGHTS}
    if weekly_ok:
        errors["lag168_last_week"] = []
    start = _MIN_DAYS_FOR_BACKTEST * 24
    for i in range(start, len(values)):
        hour = i % 24
        pool = by_hour.setdefault(hour, [])
        climo = st.mean(pool) if pool else values[i - 24]
        lag24 = values[i - 24]
        for name, w in _BLEND_WEIGHTS.items():
            pred = (w or 0.0) * lag24 + (1 - (w or 0.0)) * climo
            errors[name].append(values[i] - pred)
        if weekly_ok:
            errors["lag168_last_week"].append(values[i] - values[i - _WEEKLY_HOURS])
        pool.append(values[i])
    mae_by = {name: st.mean([abs(e) for e in errs]) for name, errs in errors.items() if errs}
    best = min(mae_by, key=lambda k: mae_by[k])
    mean_actual = st.mean(values[start:]) if len(values) > start else st.mean(values)
    return _Backtest(best, mae_by, errors[best], len(values) - start, mean_actual)


class HourlyForecaster:
    """Fit candidate baselines on an hourly series and emit 24h point + interval forecasts."""

    def __init__(
        self, values: list[float], *, lower: float = 0.0, upper: float | None = None
    ) -> None:
        if len(values) < _MIN_DAYS_FOR_BACKTEST * 24:
            min_hours = _MIN_DAYS_FOR_BACKTEST * 24
            raise ValueError(f"训练序列至少需要 {_MIN_DAYS_FOR_BACKTEST} 天（{min_hours} 小时）")
        self.values = list(values)
        self.lower = lower
        self.upper = upper
        self.bt = _backtest(self.values)
        self._climo = {
            h: st.mean(v for i, v in enumerate(self.values) if i % 24 == h) for h in range(24)
        }
        resid_sorted = sorted(self.bt.residuals_best)
        self.q10 = _quantile(resid_sorted, 0.10)
        self.q90 = _quantile(resid_sorted, 0.90)

    def _clip(self, v: float) -> float:
        v = max(self.lower, v)
        if self.upper is not None:
            v = min(self.upper, v)
        return v

    def _point_for_hour(self, k: int) -> float:
        hour = (len(self.values) + k) % 24
        climo = self._climo[hour]
        model = self.bt.best_model
        if model == "hour_climatology":
            raw = climo
        elif model == "lag168_last_week" and len(self.values) >= _WEEKLY_HOURS + 24:
            raw = self.values[-_WEEKLY_HOURS + k]
        elif model == "lag24_yesterday":
            raw = self.values[-24 + k]
        else:
            w = _BLEND_WEIGHTS.get(model, 0.0) or 0.0
            raw = w * self.values[-24 + k] + (1 - w) * climo
        return self._clip(raw)

    def forecast_next_24(self) -> dict[str, Any]:
        point = [round(self._point_for_hour(k), 4) for k in range(24)]
        lower = [round(self._clip(p + self.q10), 4) for p in point]
        upper = [round(self._clip(p + self.q90), 4) for p in point]
        nmae = 100 * self.bt.mae_by_model[self.bt.best_model] / self.bt.mean_actual
        return {
            "hours": [f"{h:02d}:00" for h in range(24)],
            "point": point,
            "p10_band": lower,
            "p90_band": upper,
            "model_selected": self.bt.best_model,
            "backtest": {
                "mae": round(self.bt.mae_by_model[self.bt.best_model], 4),
                "nmae_pct": round(nmae, 1),
                "eval_points": self.bt.eval_points,
                "mae_by_model": {k: round(v, 4) for k, v in self.bt.mae_by_model.items()},
                "interval": "P10/P90 为回测残差经验分位，约 80% 经验覆盖，非高斯假设",
            },
        }


def _workload_factors(source: str) -> list[float]:
    rel = public_data.WORKLOAD_FILES[source][0]
    path = public_data.PUBLIC_DATA_DIR / rel
    if not path.exists():
        raise public_data.PublicDataMissingError(f"公开数据文件缺失：{rel}")
    factors: list[float] = []
    with path.open(encoding="utf-8", newline="") as f:
        import csv

        reader = csv.reader(f)
        next(reader, None)
        for row in reader:
            if len(row) >= 2 and row[1].strip():
                factors.append(float(row[1]))
    return factors


def load_forecast(
    source: str = "google", day_index: int | None = None, cluster_it_mw: float = 100.0
) -> dict[str, Any]:
    """Forecast one day of IT load from a real public cluster trace (walk-forward).

    训练段只允许用目标日之前的数据；目标日真实值一并返回，便于当场验证预测准不准。
    """
    if source not in public_data.WORKLOAD_FILES:
        raise ValueError(f"未知任务轨迹来源：{source}（可选 alibaba_1/alibaba_2/google）")
    if cluster_it_mw <= 0:
        raise ValueError("集群 IT 功率必须为正")
    factors = _workload_factors(source)
    total_days = len(factors) // 24
    if day_index is None:
        day_index = total_days - 1
    if not _MIN_DAYS_FOR_BACKTEST <= day_index < total_days:
        raise ValueError(f"day_index 需在 {_MIN_DAYS_FOR_BACKTEST}~{total_days - 1}（留出训练段）")
    train = factors[: day_index * 24]
    actual = factors[day_index * 24 : day_index * 24 + 24]
    fc = HourlyForecaster(train, lower=0.0, upper=1.0).forecast_next_24()
    scale = cluster_it_mw
    out: dict[str, Any] = {
        "target": "load",
        "source_key": source,
        "source_label": public_data.WORKLOAD_FILES[source][1],
        "day_index": day_index,
        "total_days": total_days,
        "cluster_it_mw": cluster_it_mw,
        "hours": fc["hours"],
        "forecast_mw": [round(p * scale, 3) for p in fc["point"]],
        "p10_mw": [round(p * scale, 3) for p in fc["p10_band"]],
        "p90_mw": [round(p * scale, 3) for p in fc["p90_band"]],
        "realized_mw": [round(a * scale, 3) for a in actual],
        "model_selected": fc["model_selected"],
        "backtest": fc["backtest"],
        "day_out_of_sample_mae_mw": round(_mae(actual, fc["point"]) * scale, 3),
        "assumptions": (
            f"真实集群 CPU 利用率轨迹按 {cluster_it_mw}MW 满载线性折算；模型由训练段回测自动选择；"
            "日前视角不允许使用目标日数据。"
        ),
    }
    return out


def _green_ratio_series(
    pv_mw: float, wind_mw: float, local_load_mw: float
) -> tuple[list[str], list[float]]:
    times, ghi, wspeed = public_data.archive_timeseries()
    pv_out, wind_out = public_data.renewable_outputs(ghi, wspeed, pv_mw, wind_mw)
    ratio = [
        round(min(1.0, max(0.0, (p + w) / local_load_mw)), 4)
        for p, w in zip(pv_out, wind_out, strict=True)
    ]
    return times, ratio


def green_forecast(
    date: str, pv_mw: float = 60.0, wind_mw: float = 120.0, local_load_mw: float = 200.0
) -> dict[str, Any]:
    """Forecast next-day renewable share for Ulanqab.

    优先 NWP（14 天数值预报物理转换，覆盖未来日期）；历史日期走统计模型并返回当日真实值，
    可当场验证。统计模型选择与误差区间全部来自 2025 全年真实气象回测。
    """
    if pv_mw < 0 or wind_mw < 0 or local_load_mw <= 0:
        raise ValueError("装机不能为负、本地负荷必须为正")

    # 1) NWP 模式：日期落在 14 天预报窗内
    try:
        ftimes, fghi, fwind = public_data.forecast_timeseries()
        idx = [i for i, t in enumerate(ftimes) if t.startswith(date)]
        if len(idx) == 24:
            pv_out, wind_out = public_data.renewable_outputs(
                fghi[idx[0] : idx[-1] + 1], fwind[idx[0] : idx[-1] + 1], pv_mw, wind_mw
            )
            ratio = [
                round(min(1.0, (p + w) / local_load_mw), 4)
                for p, w in zip(pv_out, wind_out, strict=True)
            ]
            return {
                "target": "green_ratio",
                "mode": "nwp_openmeteo_14d",
                "date": date,
                "hours": [f"{h:02d}:00" for h in range(24)],
                "forecast": ratio,
                "avg_share_pct": round(100 * st.mean(ratio), 2),
                "model_selected": "数值天气预报+物理功率曲线",
                "backtest": None,
                "accuracy_note": (
                    "NWP 直接物理转换，本机无历史预报存档可回测；其误差来自天气预报本身，"
                    "需上线后滚动对比实际气象校验，当前不提供准确率数字。"
                ),
                "assumptions": "光伏/风电装机为可调假设参数，功率曲线与历史模式一致。",
            }
    except public_data.PublicDataMissingError:
        pass

    # 2) 统计模式（历史日期：walk-forward；超范围日期：全样本训练后外推）
    times, series = _green_ratio_series(pv_mw, wind_mw, local_load_mw)
    starts = [i for i, t in enumerate(times) if t.startswith(date)]
    in_archive = len(starts) == 24
    if in_archive:
        start = starts[0]
        if start < _MIN_DAYS_FOR_BACKTEST * 24:
            raise ValueError("该日期太早，前面不足 7 天训练数据")
        train = series[:start]
        actual = series[start : start + 24]
    else:
        train = series
        actual = []
    fc = HourlyForecaster(train, lower=0.0, upper=1.0).forecast_next_24()
    out: dict[str, Any] = {
        "target": "green_ratio",
        "mode": "statistical_walk_forward" if in_archive else "statistical_extrapolation",
        "date": date if in_archive else f"{date}（超出历史档案，按气候态外推）",
        "hours": fc["hours"],
        "forecast": fc["point"],
        "p10_band": fc["p10_band"],
        "p90_band": fc["p90_band"],
        "avg_share_pct": round(100 * st.mean(fc["point"]), 2),
        "realized": actual if in_archive else None,
        "day_out_of_sample_mae": round(_mae(actual, fc["point"]), 4) if in_archive else None,
        "model_selected": fc["model_selected"],
        "backtest": fc["backtest"],
        "assumptions": (
            f"光伏 {pv_mw}MW、风电 {wind_mw}MW、本地负荷 {local_load_mw}MW 为假设参数；"
            "统计模型只使用历史规律，天气剧变日误差会放大，故同时提供 P10/P90 区间。"
        ),
    }
    return out


def joint_day_ahead(
    date: str,
    source: str = "google",
    day_index: int | None = None,
    pv_mw: float = 60.0,
    wind_mw: float = 120.0,
    cluster_it_mw: float = 100.0,
) -> dict[str, Any]:
    """联合日前预测：24h 负荷（MW）+ 24h 绿电占比，时间轴对齐，可直接喂优化器。"""
    load = load_forecast(source, day_index, cluster_it_mw)
    green = green_forecast(date, pv_mw, wind_mw, cluster_it_mw * 2.0)
    return {
        "date": date,
        "hours": load["hours"],
        "load_forecast_mw": load["forecast_mw"],
        "load_p10_mw": load["p10_mw"],
        "load_p90_mw": load["p90_mw"],
        "load_realized_mw": load.get("realized_mw"),
        "load_day_oos_mae_mw": load.get("day_out_of_sample_mae_mw"),
        "green_forecast": green["forecast"],
        "green_p10": green.get("p10_band"),
        "green_p90": green.get("p90_band"),
        "green_realized": green.get("realized"),
        "green_day_oos_mae": green.get("day_out_of_sample_mae"),
        "load_model": load["model_selected"],
        "green_mode": green["mode"],
        "green_model": green["model_selected"],
        "load_backtest": load["backtest"],
        "green_backtest": green.get("backtest"),
        "data_lineage": (
            "负荷：公开集群真实轨迹 walk-forward；绿电：NWP 或 2025 全年真实气象回测；"
            "所有准确率数字均由真实数据现算，未使用厂商宣传值。"
        ),
    }
