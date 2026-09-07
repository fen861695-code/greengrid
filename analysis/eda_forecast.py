"""第二批第2项 EDA：在真实公开数据上摸清可预测性，不引入任何第三方依赖。

输出：
1) 乌兰察布气象（辐照/风速）缺失、分布、日/季节规律
2) 由真实气象+假设装机推算的绿电占比序列特征
3) 阿里/Google 集群 CPU 负荷序列：日型稳定性、persistence/24h/168h 朴素基线误差
4) 绿电占比的同类基线误差（气象尺度，日前预测最相关）
所有数字均由 public_data 真实文件现算。
"""
from __future__ import annotations

import csv
import json
import math
import statistics as st
from pathlib import Path

ROOT = Path(r"D:\GreenGrid\public_data")


def load_weather() -> list[dict[str, float]]:
    rows = []
    with (ROOT / "weather" / "ulanqab_2025_hourly_archive.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "t": r["time"],
                "temp": float(r["temperature_2m"]),
                "ghi": float(r["shortwave_radiation"]),
                "w10": float(r["wind_speed_10m"]),
                "w100": float(r["wind_speed_100m"]),
                "gust": float(r["wind_gusts_10m"]),
            })
    return rows


def wind_power(v: float, cut_in: float = 3.0, rated: float = 12.0,
               cut_out: float = 25.0) -> float:
    if v < cut_in or v >= cut_out:
        return 0.0
    if v >= rated:
        return 1.0
    return ((v - cut_in) / (rated - cut_in)) ** 3


def pv_power(ghi: float, derate: float = 0.85) -> float:
    # 标准辐照 1000 W/m2 对应额定
    return max(0.0, min(1.0, ghi / 1000.0)) * derate


def mae(a: list[float], b: list[float]) -> float:
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def rmse(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / len(a))


def describe(name: str, xs: list[float]) -> None:
    xs2 = sorted(xs)
    n = len(xs2)
    print(f"{name}: n={n} min={xs2[0]:.3f} p25={xs2[n//4]:.3f} "
          f"median={st.median(xs2):.3f} mean={st.mean(xs2):.3f} "
          f"p75={xs2[3*n//4]:.3f} max={xs2[-1]:.3f} std={st.pstdev(xs2):.3f} "
          f"zero%={100*sum(1 for x in xs2 if x==0)/n:.1f}")


def main() -> None:
    w = load_weather()
    print(f"气象行数={len(w)} 起={w[0]['t']} 止={w[-1]['t']}")
    miss = sum(1 for r in w for k in ("ghi", "w100", "temp") if r[k] is None)
    print(f"缺失值={miss}")
    describe("辐照 GHI W/m2", [r["ghi"] for r in w])
    describe("风速100m m/s", [r["w100"] for r in w])

    # 绿电占比序列（与 public_data.green_curve 同参数：PV60/Wind120/Load200）
    pv_mw, wind_mw, load_mw = 60.0, 120.0, 200.0
    green = []
    for r in w:
        out = pv_mw * pv_power(r["ghi"]) + wind_mw * wind_power(r["w100"])
        green.append(min(1.0, out / load_mw))
    describe("绿电占比(0-1)", green)

    # 按月看绿电占比均值（季节性强弱）
    by_month: dict[str, list[float]] = {}
    for r, g in zip(w, green):
        by_month.setdefault(r["t"][:7], []).append(g)
    print("逐月绿电占比均值:", {m: round(st.mean(v), 3) for m, v in sorted(by_month.items())})

    # ---- 绿电日前预测基线回测：用 lag-24h / lag-168h / 同期月内小时气候态 ----
    # 只在有完整 lag 的点上评估
    n = len(green)
    hour_of_day = [int(r["t"][11:13]) for r in w]
    month_of = [r["t"][:7] for r in w]

    def backtest(lag: int | None, climatology: bool = False) -> tuple[float, float, float]:
        actual, pred = [], []
        # 气候态：用"该月该小时"的历史均值（滚动，不含当天及以后——简化为全月统计会轻微乐观，
        # 这里用 leave-one-day-out：当天之前同星期类型不现实，故采用"上月及更早同月小时均值"近似）
        hist: dict[tuple[str, int], list[float]] = {}
        for i in range(n):
            key = (month_of[i], hour_of_day[i])
            if lag is not None and i >= lag:
                actual.append(green[i]); pred.append(green[i - lag])
            if climatology:
                pool = hist.get(key, [])
                if len(pool) >= 7:
                    actual.append(green[i]); pred.append(st.mean(pool[-30:]))
                hist.setdefault(key, []).append(green[i])
        return mae(actual, pred), rmse(actual, pred), st.mean(actual)

    for lag, tag in [(1, "持续(1h前)"), (24, "昨日同时(24h)"), (168, "上周同时(168h)")]:
        m, r_, mean = backtest(lag)
        print(f"绿电 {tag}: MAE={m:.4f} RMSE={r_:.4f} nMAE={100*m/mean:.1f}%")
    m, r_, mean = backtest(None, climatology=True)
    print(f"绿电 月内小时气候态: MAE={m:.4f} RMSE={r_:.4f} nMAE={100*m/mean:.1f}%")

    # ---- 集群负荷回测 ----
    for fname, tag in [("Alibaba_CPU_Data_Hourly_1.csv", "阿里样本1"),
                       ("Alibaba_CPU_Data_Hourly_2.csv", "阿里样本2"),
                       ("GoogleCluster_CPU_Data_Hourly_1.csv", "Google样本1")]:
        with (ROOT / "workload" / fname).open(encoding="utf-8") as f:
            vals = [float(row["cpu_load"]) for row in csv.DictReader(f)]
        days = len(vals) // 24
        vals = vals[:days * 24]
        print(f"\n== {tag}: {days}天 x24, 均值={st.mean(vals):.3f}")
        # 日型：按小时聚合看日内波动幅度
        hod = [[] for _ in range(24)]
        for i, v in enumerate(vals):
            hod[i % 24].append(v)
        hod_mean = [st.mean(x) for x in hod]
        print("  小时均值曲线:", [round(x, 2) for x in hod_mean])
        for lag, lab in [(1, "持续1h"), (24, "昨日同时"), (168, "上周同时")]:
            a, p = vals[lag:], vals[:-lag]
            print(f"  {lab}: MAE={mae(a,p):.4f} RMSE={rmse(a,p):.4f} "
                  f"nMAE(对均值)={100*mae(a,p)/st.mean(vals):.1f}%")
        # 小时气候态（全部历史的该小时均值，作为日前预报）
        a, p = [], []
        for i in range(24, len(vals)):
            a.append(vals[i]); p.append(hod_mean[i % 24])
        print(f"  全局小时气候态: MAE={mae(a,p):.4f} nMAE={100*mae(a,p)/st.mean(vals):.1f}%")


if __name__ == "__main__":
    main()
