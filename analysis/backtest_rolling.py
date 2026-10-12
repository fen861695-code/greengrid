"""第二批第11项证据脚本：日内"定时盲目重算"到底有没有用？（41天真实回测）

结论（rolling_dispatch.BACKTEST_EVIDENCE 引用）：
固定分时电价下，无论是否做偏差修正，每4小时无条件重排都跑不赢日前计划（0胜率）。
因此生产策略采用 hold-on-no-trigger：只有价格/负荷出现超阈新信息才重算。

运行：backend 目录下  $env:PYTHONPATH="src"; python -X utf8 ..\analysis\backtest_rolling.py
"""

from __future__ import annotations

from greenflex import domestic_tariff, forecasting
from greenflex.scheduler import OptimizationInput, optimize_day_ahead

PRICES, _ = domestic_tariff.build_series(flat_price=0.451125, month=4, points=24)
GREEN_FC = forecasting.green_forecast("2025-06-21")["forecast"]
DAYS = list(range(160, 201))


def _cost(rigid_real: list[float], flex: list[float]) -> float:
    return sum(p * (r + f) * 1000 for p, r, f in zip(PRICES, rigid_real, flex))


def _opt(rigid: list[float], flex: list[float], green: list[float]) -> list[float]:
    r = optimize_day_ahead(OptimizationInput(PRICES, rigid, flex, green, 60, 0.05))
    return [p["optimized_flex_mw"] for p in r["periods"]]


def one_day(day_index: int, mode: str) -> tuple[float, float]:
    lf = forecasting.load_forecast(source="google", day_index=day_index, cluster_it_mw=100)
    rfc, rre = lf["forecast_mw"], lf["realized_mw"]
    ffc = [x * 0.15 for x in rfc]
    fre = [x * 0.15 for x in rre]
    da = _opt(rfc, ffc, GREEN_FC)
    da_cost = _cost(rre, da)
    if mode == "dayahead":
        return da_cost, da_cost
    exe = list(da)
    for t in range(4, 24, 4):
        if mode == "none":
            br = 0.0
        else:
            w = int(mode[4:])
            lo = max(0, t - w)
            br = sum(rre[i] - rfc[i] for i in range(lo, t)) / (t - lo)
        rc = [max(0.0, rfc[i] + br) for i in range(t, 24)]
        fc_ = [max(0.0, ffc[i] + br * 0.15) for i in range(t, 24)]
        exe = exe[:t] + _opt_slice(t, rc, fc_)
    return da_cost, _cost(rre, exe)


def _opt_slice(t: int, rigid: list[float], flex: list[float]) -> list[float]:
    r = optimize_day_ahead(OptimizationInput(PRICES[t:], rigid, flex, list(GREEN_FC[t:]), 60, 0.05))
    return [p["optimized_flex_mw"] for p in r["periods"]]


def main() -> None:
    modes = ["dayahead", "none", "bias2", "bias4", "bias8"]
    totals = {m: 0.0 for m in modes}
    wins = {m: 0 for m in modes}
    for di in DAYS:
        da_cost = None
        for m in modes:
            da, ro = one_day(di, m)
            da_cost = da
            totals[m] += ro
            if m != "dayahead" and ro < da_cost - 1:
                wins[m] += 1
    print(f"41天总电费对比（万元），基准 dayahead={totals['dayahead'] / 1e4:.2f}")
    for m in modes:
        delta = (totals["dayahead"] - totals[m]) / 1e4
        wr = wins[m] / len(DAYS) * 100
        print(f"  {m:8s} 总费用={totals[m] / 1e4:8.2f}  相对日前={delta:+7.2f}万  胜率={wr:.0f}%")


if __name__ == "__main__":
    main()
