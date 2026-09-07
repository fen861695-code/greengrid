"""储能充放策略（第二批第 5 项）：峰谷套利 + 需量（最大负荷）管理。

设计原则（用户要求：从真实数据/真实业务流程出发，不拍脑袋）：
  * 价格默认取蒙西真实工商业峰谷表（domestic_tariff），负荷取公开轨迹回放或企业曲线；
  * SOC 硬保护带/经济带直接复用 safety_boundary 的同一组常量，全项目只有一套红线数字；
  * 输出的计划**天然物理可行**：单向时序仿真，逐时段卡 功率≤PCS、SOC 在带内、
    放电不超本地负荷（PCC 防逆流，对齐 650 号文非连续现货区），不做事后不可行的纸面优化；
  * 收益分两笔算清楚：①电量电费（峰谷套利，可直接现算）；②基本电费（需量管理，
    取决于企业两部制需量电价，用户不填就只报削峰 kW、不编钱数）；
  * 零新依赖，纯标准库。
"""

from __future__ import annotations

import statistics as st
from typing import Any, cast

from greenflex import domestic_tariff
from greenflex.safety_boundary import SOC_ECON, SOC_HARD

# 锂电池系统典型综合效率（含 PCS/变压器/辅助），企业实测前为显式假设
DEFAULT_RTE = 0.88
# 充/放单侧效率 = 综合效率开方（两侧对称假设）
_CHARGE_WINDOW_Q = 0.30  # 通用价格序列：最低 30% 时段为充电窗
_DISCHARGE_WINDOW_Q = 0.70  # 最高 30% 时段为放电窗
_PEAK_LEVELS = {"峰", "尖"}
_VALLEY_LEVELS = {"谷"}


class StoragePlanError(ValueError):
    """储能入参非法。"""


def _percentile_sorted(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(q * len(sorted_vals)))
    return sorted_vals[idx]


def default_params() -> dict[str, Any]:
    """前端默认值与口径说明（SOC 带与安全门同源）。"""
    return {
        "soc_hard_band_pct": list(SOC_HARD),
        "soc_economic_band_pct": list(SOC_ECON),
        "default_rte": DEFAULT_RTE,
        "power_mw": 10.0,
        "capacity_mwh": 40.0,
        "soc_init_pct": 50.0,
        "use_economic_band": True,
        "demand_cap_mw": None,
        "demand_charge_yuan_per_kw_month": None,
        "tou_charge_levels": sorted(_VALLEY_LEVELS),
        "tou_discharge_levels": sorted(_PEAK_LEVELS),
        "note": (
            "SOC 硬带 15%~95% 来自 DB65/T 4686-2023，经济带 20%~80% 为循环寿命软约束；"
            "综合效率默认 0.88 为锂电系统典型值，企业实测后替换；需量电价不填则只报削峰量。"
        ),
    }


def _resolve_price(
    price: list[float] | None, levels: list[str] | None, month: int, n: int
) -> tuple[list[float], list[str] | None]:
    if price is not None:
        if len(price) != n:
            raise StoragePlanError("电价序列长度必须与负荷一致")
        if any(p < 0 for p in price):
            raise StoragePlanError("储能套利模型不接受负电价输入")
        return [float(p) for p in price], levels
    curve = domestic_tariff.tariff_curve("two_220kv", month=month, points=n)
    prices = cast(list[float], curve["price_yuan_kwh"])
    labels = cast(list[str], curve["level_labels_zh"])
    return list(prices), list(labels)


def build_storage_plan(
    load_mw: list[float],
    *,
    price_yuan_kwh: list[float] | None = None,
    tou_levels: list[str] | None = None,
    month: int = 4,
    power_mw: float = 10.0,
    capacity_mwh: float = 40.0,
    soc_init_pct: float = 50.0,
    rte: float = DEFAULT_RTE,
    use_economic_band: bool = True,
    demand_cap_mw: float | None = None,
    demand_charge_yuan_per_kw_month: float | None = None,
) -> dict[str, Any]:
    """生成一套物理可行的 24h（或 96 点）储能充放计划与收益测算。

    返回逐时充/放/SOC/上网负荷，以及电量套利、削峰、循环次数、安全自检与溯源。
    """
    # ---------- 入参校验 ----------
    n = len(load_mw)
    if n not in (24, 96):
        raise StoragePlanError("负荷曲线只支持 24 或 96 点")
    if any(v < 0 for v in load_mw):
        raise StoragePlanError("负荷不能为负")
    if power_mw <= 0 or capacity_mwh <= 0:
        raise StoragePlanError("储能功率与容量必须为正")
    if not (0 < rte <= 1):
        raise StoragePlanError("综合效率需在 (0,1]")
    if not SOC_HARD[0] <= soc_init_pct <= SOC_HARD[1]:
        raise StoragePlanError(f"初始 SOC 必须在硬保护带 {SOC_HARD[0]}~{SOC_HARD[1]}% 内")
    if demand_cap_mw is not None and demand_cap_mw < 0:
        raise StoragePlanError("需量目标不能为负")
    if demand_charge_yuan_per_kw_month is not None and demand_charge_yuan_per_kw_month < 0:
        raise StoragePlanError("需量电价不能为负")

    dt = 24.0 / n
    price, levels = _resolve_price(price_yuan_kwh, tou_levels, month, n)
    eta_one = rte**0.5

    band = SOC_ECON if use_economic_band else SOC_HARD
    e_min = capacity_mwh * band[0] / 100.0
    e_max = capacity_mwh * band[1] / 100.0
    e_hard_min = capacity_mwh * SOC_HARD[0] / 100.0
    e_hard_max = capacity_mwh * SOC_HARD[1] / 100.0
    e = capacity_mwh * soc_init_pct / 100.0

    # ---------- 决定每时段"角色意愿" ----------
    sorted_price = sorted(price)
    lo_thr = _percentile_sorted(sorted_price, _CHARGE_WINDOW_Q)
    hi_thr = _percentile_sorted(sorted_price, _DISCHARGE_WINDOW_Q)
    want_charge = [False] * n
    want_discharge = [False] * n
    for t in range(n):
        if levels is not None:
            want_charge[t] = levels[t] in _VALLEY_LEVELS
            want_discharge[t] = levels[t] in _PEAK_LEVELS
        else:
            want_charge[t] = price[t] <= lo_thr
            want_discharge[t] = price[t] >= hi_thr

    # ---------- 单向时序仿真（保证物理可行） ----------
    baseline_peak = max(load_mw)
    # 充电不允许抬高并网点最大需量：有需量目标就不越目标，否则不越原始峰值
    charge_ceiling = demand_cap_mw if demand_cap_mw is not None else baseline_peak

    # 需量保障优先：反向计算每个时段之后必须留存的电量（保守，不指望未来充电补回），
    # 套利放电不得动用这笔"保命电"。
    forced_need = [0.0] * n
    if demand_cap_mw is not None:
        reserve_after = [0.0] * (n + 1)
        for t in range(n - 1, -1, -1):
            gap = max(0.0, load_mw[t] - demand_cap_mw)
            need_batt = gap * dt / eta_one  # 交流侧缺口折算到电池侧
            reserve_after[t] = reserve_after[t + 1] + need_batt
            forced_need[t] = gap
    else:
        reserve_after = [0.0] * (n + 1)

    charge = [0.0] * n
    discharge = [0.0] * n
    soc_series: list[float] = []
    grid: list[float] = []
    e_init = e
    for t in range(n):
        forced = forced_need[t]
        # 1) 充电：只在充电窗，且该时段没有放电需求（不同时充放），且不顶高需量
        c = 0.0
        if want_charge[t] and not (want_discharge[t] or forced > 0):
            room = (e_max - e) / eta_one  # 折算到电网侧可充电量
            c = min(power_mw, room / dt)
            c = min(c, max(0.0, charge_ceiling - load_mw[t]))
        e = e + c * eta_one * dt  # 先入账充电，便于评估本时段可放电量
        # 2) 放电：先保需量缺口，剩余功率/电量才用于峰时套利（不得动用预留保命电）
        d_forced = min(forced, power_mw, (e - e_min) * eta_one / dt)
        e_after_forced = e - (d_forced / eta_one) * dt
        d_arb = 0.0
        if want_discharge[t]:
            arb_headroom_energy = max(0.0, e_after_forced - e_min - reserve_after[t + 1])
            d_arb = min(power_mw - d_forced, arb_headroom_energy * eta_one / dt)
        d = d_forced + d_arb
        # PCC 防逆流：放电不超过同时段本地负荷（650 号文非连续现货区）
        d = min(d, load_mw[t])
        g = load_mw[t] + c - d
        if g < 0:  # 双保险：净上网负荷不为负
            d = max(0.0, d + g)
            g = 0.0
        e = e_after_forced - (d_arb / eta_one) * dt
        # 数值钳制（硬带兜底）
        e = min(max(e, e_hard_min), e_hard_max)
        charge[t] = round(c, 4)
        discharge[t] = round(d, 4)
        soc_series.append(round(100 * e / capacity_mwh, 2))
        grid.append(round(g, 4))

    # ---------- 经济性测算 ----------
    def energy_cost(series: list[float]) -> float:
        return sum(v * dt * 1000.0 * p for v, p in zip(series, price, strict=True))

    base_cost = energy_cost(load_mw)
    new_cost = energy_cost(grid)
    arbitrage_saving = base_cost - new_cost
    new_peak = max(grid)
    peak_drop_mw = baseline_peak - new_peak

    charge_mwh = sum(charge) * dt
    discharge_mwh = sum(discharge) * dt
    usable_mwh = e_max - e_min
    cycles = discharge_mwh / usable_mwh if usable_mwh > 0 else 0.0
    e_final = e
    # 只有"日末 SOC ≈ 日初 SOC"（完整闭环循环）时，放出/充入才是真实循环效率；
    # 动用了初始储能时不硬算效率，如实报告净动用电量。
    initial_draw_mwh = max(0.0, (e_init - e_final))
    balanced = abs(e_init - e_final) < 0.02 * capacity_mwh
    realized_rte = discharge_mwh / charge_mwh if (charge_mwh > 0 and balanced) else None

    demand_month_saving = None
    demand_day_saving = None
    if demand_charge_yuan_per_kw_month is not None and peak_drop_mw > 0:
        demand_month_saving = peak_drop_mw * 1000.0 * demand_charge_yuan_per_kw_month
        demand_day_saving = demand_month_saving / 30.0

    period_minutes = 60 if n == 24 else 15
    labels = [f"{t * period_minutes // 60:02d}:{(t * period_minutes) % 60:02d}" for t in range(n)]
    charge_slots = [labels[t] for t in range(n) if charge[t] > 1e-6]
    discharge_slots = [labels[t] for t in range(n) if discharge[t] > 1e-6]

    # ---------- 安全自检（与 safety_boundary 同口径） ----------
    min_soc, max_soc = min(soc_series), max(soc_series)
    safety_self_check = {
        "soc_within_hard_band": SOC_HARD[0] <= min_soc and max_soc <= SOC_HARD[1],
        "soc_within_economic_band": band[0] <= min_soc and max_soc <= band[1],
        "power_within_pcs": max(max(charge), max(discharge)) <= power_mw + 1e-6,
        "no_backfeed": min(grid) >= -1e-6,
        "min_soc_pct": round(min_soc, 2),
        "max_soc_pct": round(max_soc, 2),
    }

    price_mean = st.mean(price)
    return {
        "points": n,
        "period_minutes": period_minutes,
        "labels": labels,
        "price_yuan_kwh": [round(p, 6) for p in price],
        "tou_levels": levels,
        "load_mw": [round(v, 4) for v in load_mw],
        "charge_mw": charge,
        "discharge_mw": discharge,
        "soc_pct": soc_series,
        "grid_load_mw": grid,
        "config": {
            "power_mw": power_mw,
            "capacity_mwh": capacity_mwh,
            "soc_init_pct": soc_init_pct,
            "rte": rte,
            "soc_band_used_pct": list(band),
            "demand_cap_mw": demand_cap_mw,
            "demand_charge_yuan_per_kw_month": demand_charge_yuan_per_kw_month,
        },
        "economics": {
            "baseline_energy_cost_yuan": round(base_cost, 2),
            "storage_energy_cost_yuan": round(new_cost, 2),
            "arbitrage_saving_yuan_day": round(arbitrage_saving, 2),
            "baseline_peak_mw": round(baseline_peak, 4),
            "storage_peak_mw": round(new_peak, 4),
            "peak_drop_mw": round(peak_drop_mw, 4),
            "demand_charge_saving_yuan_month": (
                round(demand_month_saving, 2) if demand_month_saving is not None else None
            ),
            "demand_charge_saving_yuan_day": (
                round(demand_day_saving, 2) if demand_day_saving is not None else None
            ),
            "mean_price_yuan_kwh": round(price_mean, 6),
        },
        "throughput": {
            "charge_mwh": round(charge_mwh, 3),
            "discharge_mwh": round(discharge_mwh, 3),
            "equivalent_cycles_day": round(cycles, 3),
            "realized_rte": round(realized_rte, 4) if realized_rte is not None else None,
            "closed_cycle_balanced": balanced,
            "initial_storage_draw_mwh": round(initial_draw_mwh, 3),
            "init_soc_pct": round(100 * e_init / capacity_mwh, 2),
            "final_soc_pct": soc_series[-1],
        },
        "charge_slots": charge_slots,
        "discharge_slots": discharge_slots,
        "safety_self_check": safety_self_check,
        "policy_refs": [
            "DB65/T 4686-2023（储能 SOC 硬保护带 15%~95%）",
            "发改能源〔2025〕650号(六)（非连续现货区不向公网反送）",
            "蒙西工商业代理购电电价表（峰谷价差，内发改价费字〔2023〕1630号）",
        ],
        "assumptions": (
            f"综合效率 {rte}（两侧各 {eta_one:.3f}）为锂电系统典型假设，企业实测后替换；"
            "时序仿真逐时段卡功率/SOC/防逆流，结果物理可行；基本电费按最大需量法估算，"
            "未填需量电价时只给削峰 MW 不给钱。"
        ),
        "data_lineage": (
            "价格：蒙西公开峰谷表"
            if price_yuan_kwh is None
            else "价格：调用方传入（企业/其他来源）"
        )
        + "；负荷：调用方传入（公开轨迹回放或企业实测）。",
    }
