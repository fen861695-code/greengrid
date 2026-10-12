"""日内滚动优化（第二批第 11 项）——触发式，不做定时盲目重算。

设计结论来自真实回测（脚本 analysis/backtest_rolling.py，Google 集群 41 天）：
在固定分时电价、负荷可预测性较好的数据中心场景，**每隔几小时无条件重排反而
跑不赢日前计划（0 胜率、平均更差）**。原因有两个，都是结构性的：
1. 分时电价日前已知，日前优化器已经把柔性负荷搬到全天最便宜的时段，重排没有
   新信息可用；
2. 日前优化是"跨全天"搬移电量，上午时段一旦执行就冻结，剩余时段无法再把电量
   搬过冻结边界，重排可行域只会变小。

所以本模块的策略是 **hold-on-no-trigger**：只在出现日前不知道的新信息时才重算
剩余时段，且哪类信息触发才修正哪类预测：
* price_trigger  剩余时段最新电价相对日前偏差超过阈值（现货/实时市场更新）；
* load_trigger   已发生时段实际负荷偏差超过 MW 阈值。
（41天回测中绿电nowcast偏差修正无正收益，故不做自动修正；待实时超短期
预报馈线接入后以显式新序列方式引入。）
重算时冻结已执行柔性负荷、保留全局安全约束、逐轮过第 4 项电气安全边界。
最后用"实际刚性负荷 + 最新电价"这把真尺同时结算：不优化 / 死守日前 / 触发滚动。
"""

from __future__ import annotations

from typing import Any

from greenflex import domestic_tariff, forecasting
from greenflex.safety_boundary import review_electrical
from greenflex.scheduler import OptimizationInput, optimize_day_ahead

# 41 天真实回测结论（analysis/backtest_rolling.py 可复现）
BACKTEST_EVIDENCE = {
    "days": 41,
    "source": "GoogleCluster 公开轨迹 day160-200，蒙西220kV分时电价",
    "scheduled_replan_winrate_pct": 0,
    "scheduled_replan_mean_result": "无条件4小时重排（无修正/2/4/8/12点偏差窗）平均跑输日前",
    "conclusion": "固定分时电价下默认 hold 日前计划；只有价格/负荷出现超阈新信息才触发重算",
    "repro_script": "analysis/backtest_rolling.py",
}


class RollingDispatchError(ValueError):
    """滚动优化输入不合法。"""


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _bias(real: list[float], forecast: list[float], t: int, window: int) -> float:
    lo = max(0, t - window)
    return _mean([real[i] - forecast[i] for i in range(lo, t)])


def _cost(prices: list[float], rigid: list[float], flex: list[float], hours: float) -> float:
    return sum(p * (r + f) * hours * 1000 for p, r, f in zip(prices, rigid, flex, strict=True))


def _green_share(green: list[float], rigid: list[float], flex: list[float]) -> float:
    total = sum(r + f for r, f in zip(rigid, flex, strict=True))
    if total <= 0:
        return 0.0
    return sum(g * (r + f) for g, r, f in zip(green, rigid, flex, strict=True)) / total * 100


def rolling_replay(
    *,
    prices_da: list[float],
    rigid_fc: list[float],
    flex_fc: list[float],
    green_fc: list[float],
    rigid_real: list[float],
    flex_real: list[float],
    green_real: list[float],
    prices_now: list[float] | None = None,
    roll_at: tuple[int, ...] = (4, 8, 12, 16, 20),
    bias_window: int = 4,
    price_trigger_pct: float = 0.10,
    load_trigger_mw: float = 5.0,
    period_minutes: float = 60.0,
    green_weight: float = 0.05,
    peak_headroom: float = 0.0,
    supply_capacity_mw: float | None = None,
    security_load_mw: float | None = None,
) -> dict[str, Any]:
    """触发式日内滚动回放。prices_now 为最新电价视图（缺省=日前价，即无新信息）。"""
    prices_now = prices_da if prices_now is None else prices_now
    series = [prices_da, prices_now, rigid_fc, flex_fc, green_fc, rigid_real, flex_real, green_real]
    n = len(prices_da)
    if any(len(x) != n for x in series):
        raise RollingDispatchError("所有序列长度必须一致（24 或 96 点）")
    if n not in (24, 96):
        raise RollingDispatchError("只支持 24 点（小时）或 96 点（15 分钟）")
    if any(x < 0 for x in prices_da + prices_now + rigid_fc + flex_fc + rigid_real + flex_real):
        raise RollingDispatchError("价格/功率不能为负")
    if any(not 0 <= g <= 1 for g in green_fc + green_real):
        raise RollingDispatchError("绿电占比必须在 0-1 之间")
    if any(t <= 0 or t >= n for t in roll_at):
        raise RollingDispatchError("滚动时点必须落在 1..点数-1")
    hours = period_minutes / 60

    da = optimize_day_ahead(
        OptimizationInput(
            prices=prices_da,
            rigid_mw=rigid_fc,
            baseline_flex_mw=flex_fc,
            green_ratio=green_fc,
            period_minutes=period_minutes,
            green_weight=green_weight,
            peak_headroom=peak_headroom,
        )
    )
    da_flex = [p["optimized_flex_mw"] for p in da["periods"]]
    executed = list(da_flex)
    log: list[dict[str, Any]] = []

    for t in roll_at:
        b_rigid = _bias(rigid_real, rigid_fc, t, bias_window)
        price_dev = (
            max(
                abs(prices_now[i] - prices_da[i]) / prices_da[i]
                for i in range(t, n)
                if prices_da[i] > 0
            )
            if prices_now is not prices_da
            else 0.0
        )
        t_price = price_dev >= price_trigger_pct
        t_load = abs(b_rigid) >= load_trigger_mw
        triggers = []
        if t_price:
            triggers.append(f"price:{price_dev * 100:.1f}%")
        if t_load:
            triggers.append(f"load:{b_rigid:+.2f}MW")
        if not triggers:
            log.append(
                {
                    "at_hour": round(t * hours, 2),
                    "action": "hold",
                    "triggers": [],
                    "adjustment_mwh": 0.0,
                    "safety_verdict": "pass",
                    "violations": [],
                }
            )
            continue

        # 哪类触发才改哪类：负荷触发才做偏差修正，绿电序列沿用日前预测
        rigid_c = [max(0.0, rigid_fc[i] + (b_rigid if t_load else 0.0)) for i in range(t, n)]
        flex_c = [max(0.0, flex_fc[i] + (b_rigid * 0.15 if t_load else 0.0)) for i in range(t, n)]
        green_c = list(green_fc[t:])
        sub = optimize_day_ahead(
            OptimizationInput(
                prices=prices_now[t:],
                rigid_mw=rigid_c,
                baseline_flex_mw=flex_c,
                green_ratio=green_c,
                period_minutes=period_minutes,
                green_weight=green_weight,
                peak_headroom=peak_headroom,
            )
        )
        candidate = executed[:t] + [p["optimized_flex_mw"] for p in sub["periods"]]
        adjustment = sum(abs(candidate[i] - executed[i]) for i in range(t, n)) * hours
        check_total = [rigid_real[i] + candidate[i] for i in range(t)] + [
            rigid_c[i - t] + candidate[i] for i in range(t, n)
        ]
        checks = review_electrical(
            total_load_mw=check_total,
            supply_capacity_mw=supply_capacity_mw,
            security_load_mw=security_load_mw,
        )
        violations = [c.get("key") for c in checks if c.get("level") == "block"]
        log.append(
            {
                "at_hour": round(t * hours, 2),
                "action": "replan",
                "triggers": triggers,
                "price_dev_pct": round(price_dev * 100, 2),
                "bias_rigid_mw": round(b_rigid, 3),
                "adjustment_mwh": round(adjustment, 3),
                "safety_verdict": "fail" if violations else "pass",
                "violations": violations,
            }
        )
        executed = candidate

    cost_noopt = _cost(prices_now, rigid_real, flex_real, hours)
    cost_da = _cost(prices_now, rigid_real, da_flex, hours)
    cost_roll = _cost(prices_now, rigid_real, executed, hours)

    def peak(flex: list[float]) -> float:
        return max(r + f for r, f in zip(rigid_real, flex, strict=True))

    replans = [x for x in log if x["action"] == "replan"]
    return {
        "lineage": "historical_replay",
        "policy": "hold-on-no-trigger",
        "backtest_evidence": BACKTEST_EVIDENCE,
        "points": n,
        "roll_log": log,
        "replan_count": len(replans),
        "hold_count": sum(1 for x in log if x["action"] == "hold"),
        "costs_yuan": {
            "no_optimization": round(cost_noopt, 2),
            "day_ahead_only": round(cost_da, 2),
            "intraday_rolling": round(cost_roll, 2),
        },
        "savings_yuan": {
            "day_ahead_vs_noopt": round(cost_noopt - cost_da, 2),
            "rolling_vs_noopt": round(cost_noopt - cost_roll, 2),
            "rolling_beats_dayahead": round(cost_da - cost_roll, 2),
        },
        "savings_pct": {
            "day_ahead": round((cost_noopt - cost_da) / cost_noopt * 100, 2) if cost_noopt else 0,
            "rolling": round((cost_noopt - cost_roll) / cost_noopt * 100, 2) if cost_noopt else 0,
        },
        "peak_real_mw": {
            "no_optimization": round(peak(flex_real), 3),
            "day_ahead_only": round(peak(da_flex), 3),
            "intraday_rolling": round(peak(executed), 3),
        },
        "green_share_pct": {
            "no_optimization": round(_green_share(green_real, rigid_real, flex_real), 2),
            "day_ahead_only": round(_green_share(green_real, rigid_real, da_flex), 2),
            "intraday_rolling": round(_green_share(green_real, rigid_real, executed), 2),
        },
        "rigid_forecast_mae_mw": round(
            _mean([abs(a - b) for a, b in zip(rigid_real, rigid_fc, strict=True)]), 3
        ),
        "total_adjustment_mwh": round(sum(x["adjustment_mwh"] for x in replans), 3),
        "safety_violation_count": sum(len(x["violations"]) for x in replans),
        "series": {
            "hours": [round(i * hours, 2) for i in range(n)],
            "prices_da": [round(x, 5) for x in prices_da],
            "prices_now": [round(x, 5) for x in prices_now],
            "rigid_real_mw": [round(x, 3) for x in rigid_real],
            "flex_baseline_mw": [round(x, 3) for x in flex_real],
            "flex_dayahead_mw": [round(x, 3) for x in da_flex],
            "flex_rolling_mw": [round(x, 3) for x in executed],
            "green_real": [round(x, 3) for x in green_real],
        },
        "note": (
            "历史回放：日前预测来自 forecasting 样本外预测，结算以实际负荷和最新电价为准；"
            "无触发时严格持有日前计划"
        ),
    }


def demo_rolling() -> dict[str, Any]:
    """公开数据演练：真实负荷/绿电轨迹 + 蒙西电价，叠加一个价格排序反转压力情景。

    压力情景为机制演示（非真实行情）：12 点收到现货更新，13-15 点供应紧张×3、
    20-22 点绿电洪峰×0.3，剩余时段价格排序反转，触发滚动重排。
    """
    load = forecasting.load_forecast(source="google", day_index=200, cluster_it_mw=100)
    green = forecasting.green_forecast("2025-06-21")
    prices_da, _ = domestic_tariff.build_series(flat_price=0.451125, month=4, points=24)
    prices_now = list(prices_da)
    for h in (13, 14, 15):
        prices_now[h] *= 3
    for h in (20, 21, 22):
        prices_now[h] *= 0.3
    rigid_fc, rigid_real = load["forecast_mw"], load["realized_mw"]
    green_fc, green_real = green["forecast"], green["realized"]
    flex_ratio = 0.15
    out = rolling_replay(
        prices_da=prices_da,
        prices_now=prices_now,
        rigid_fc=rigid_fc,
        flex_fc=[x * flex_ratio for x in rigid_fc],
        green_fc=green_fc,
        rigid_real=rigid_real,
        flex_real=[x * flex_ratio for x in rigid_real],
        green_real=green_real,
        supply_capacity_mw=120.0,
        security_load_mw=8.0,
    )
    out["demo_inputs"] = {
        "load_source": load["source_label"],
        "load_day_index": load["day_index"],
        "load_model_selected": load["model_selected"],
        "green_date": "2025-06-21",
        "tariff": "蒙西两部制工商业220kV 2026年4月（内发改价费字〔2023〕1630号）",
        "price_scenario": "13-15点×3、20-22点×0.3 的价格排序反转压力情景（机制演示，非真实行情）",
        "flex_pool_assumption": "可调节负荷池=刚性负荷×15%（演示假设）",
    }
    return out
