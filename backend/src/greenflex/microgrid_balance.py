"""源网荷储平衡看板（第二批第 6 项）。

把四类对象在一天 24 小时里的能量流算清楚、并保证能量守恒：
  源（风光）→ 优先就地供荷 → 余电给储能充电 → 再多余按规则上网或弃掉；
  负荷缺口 → 先由储能放（放的都是之前存的绿电）→ 不够再从电网买。
同时给三种典型供电方案做同口径对比（对齐 34 号文绿电直连/PPA 路径讨论）：
  S1 全部网购（无绿电无储）；
  S2 绿电自发自用 + 配储、非连续现货区不向公网反送（余电弃掉）；
  S3 绿电 + 配储 + 余电规范上网（绿电直连/PPA 情景）。
零新依赖，纯标准库；SOC 红线与 safety_boundary 同源。
"""

from __future__ import annotations

from typing import Any

from greenflex.safety_boundary import SOC_ECON, SOC_HARD
from greenflex.storage_strategy import DEFAULT_RTE

_SCENARIO_LABELS = {
    "grid_only": "S1 全部网购（无绿电无储）",
    "self_consume": "S2 绿电+储能自发自用（不反送，余电弃掉）",
    "export_allowed": "S3 绿电+储能+余电规范上网（绿电直连/PPA）",
}


class BalanceError(ValueError):
    """平衡计算入参非法。"""


def _simulate(
    load: list[float],
    renewable: list[float],
    *,
    power_mw: float,
    capacity_mwh: float,
    soc_init_pct: float,
    rte: float,
    allow_export: bool,
    use_storage: bool,
    grid_carbon_factor: float | None,
) -> dict[str, Any]:
    n = len(load)
    dt = 24.0 / n
    eta_one = rte**0.5
    if use_storage and capacity_mwh > 0:
        e_min = capacity_mwh * SOC_ECON[0] / 100.0
        e_max = capacity_mwh * SOC_ECON[1] / 100.0
        e_hard_min = capacity_mwh * SOC_HARD[0] / 100.0
        e_hard_max = capacity_mwh * SOC_HARD[1] / 100.0
        e = capacity_mwh * soc_init_pct / 100.0
    else:
        e_min = e_max = e = 0.0
        e_hard_min = e_hard_max = 0.0
        power_mw = 0.0

    direct, charge, discharge = [], [], []
    grid_import, surplus_out, soc_series = [], [], []
    for t in range(n):
        ld, ren = load[t], renewable[t]
        d_use = min(ld, ren)  # 绿电就地直供
        sur = ren - d_use
        gap = ld - d_use
        c = 0.0
        d = 0.0
        if use_storage and capacity_mwh > 0:
            if sur > 1e-9:  # 余电优先充储能（全绿电充电）
                room = (e_max - e) / eta_one
                c = min(power_mw, sur, room / dt)
                e += c * eta_one * dt
            elif gap > 1e-9:  # 缺口优先放储能
                avail = e - e_min
                d = min(power_mw, gap, avail * eta_one / dt)
                e -= (d / eta_one) * dt
            e = min(max(e, e_hard_min), e_hard_max)
        remaining_gap = gap - d
        remaining_sur = sur - c
        imp = max(0.0, remaining_gap)
        out = max(0.0, remaining_sur)  # 余电：允许则上网，否则弃掉
        direct.append(round(d_use, 4))
        charge.append(round(c, 4))
        discharge.append(round(d, 4))
        grid_import.append(round(imp, 4))
        surplus_out.append(round(out, 4))
        soc_series.append(round(100 * e / capacity_mwh, 2) if capacity_mwh > 0 else 0.0)

    def mwh(seq: list[float]) -> float:
        return sum(seq) * dt

    load_e = mwh(load)
    ren_e = mwh(renewable)
    direct_e = mwh(direct)
    charge_e = mwh(charge)
    discharge_e = mwh(discharge)
    import_e = mwh(grid_import)
    out_e = mwh(surplus_out)
    # 自发自用 = 绿电直供 + 绿电存入储能（之后放出仍在园区内消纳）
    self_consumed_e = direct_e + charge_e
    self_consumption_rate = self_consumed_e / ren_e if ren_e > 0 else 0.0
    # 绿电供能占比 = 绿电直供 + 储能放出（储能只由绿电充）/ 总负荷
    green_share = (direct_e + discharge_e) / load_e if load_e > 0 else 0.0
    curtail_rate = (out_e / ren_e) if (ren_e > 0 and not allow_export) else 0.0
    usable = (e_max - e_min) if capacity_mwh > 0 else 0.0
    cycles = discharge_e / usable if usable > 0 else 0.0
    # 能量守恒校验：负荷 = 直供 + 储放 + 网购；绿电 = 直供 + 充储 + 外送/弃
    balance_residual = abs(load_e - (direct_e + discharge_e + import_e))
    ren_residual = abs(ren_e - (direct_e + charge_e + out_e))

    co2 = None
    if grid_carbon_factor is not None:  # kgCO2/kWh × MWh×1000
        co2 = round(import_e * 1000.0 * grid_carbon_factor, 2)

    return {
        "load_mw": [round(v, 4) for v in load],
        "renewable_mw": [round(v, 4) for v in renewable],
        "direct_green_mw": direct,
        "charge_mw": charge,
        "discharge_mw": discharge,
        "grid_import_mw": grid_import,
        "surplus_mw": surplus_out,
        "soc_pct": soc_series,
        "energy_mwh": {
            "load": round(load_e, 3),
            "renewable_generated": round(ren_e, 3),
            "direct_green": round(direct_e, 3),
            "to_storage": round(charge_e, 3),
            "from_storage": round(discharge_e, 3),
            "grid_import": round(import_e, 3),
            "export_or_curtail": round(out_e, 3),
        },
        "grid_import_peak_mw": round(max(grid_import), 4),
        "renewable_self_consumption_pct": round(100 * self_consumption_rate, 2),
        "green_share_of_load_pct": round(100 * green_share, 2),
        "curtailment_pct": round(100 * curtail_rate, 2),
        "storage_cycles": round(cycles, 3),
        "allow_export": allow_export,
        "grid_co2_kg": co2,
        "conservation_check": {
            "load_balance_residual_mwh": round(balance_residual, 6),
            "renewable_balance_residual_mwh": round(ren_residual, 6),
            "balanced": balance_residual < 1e-6 and ren_residual < 1e-6,
        },
    }


def build_balance(
    load_mw: list[float],
    renewable_mw: list[float],
    *,
    power_mw: float = 10.0,
    capacity_mwh: float = 40.0,
    soc_init_pct: float = 50.0,
    rte: float = DEFAULT_RTE,
    allow_export: bool = False,
    use_storage: bool = True,
    grid_carbon_factor_kg_per_kwh: float | None = None,
) -> dict[str, Any]:
    """单方案 24h 源网荷储平衡（默认 S2：绿电+储能、不反送）。"""
    if len(load_mw) != len(renewable_mw):
        raise BalanceError("负荷与绿电序列长度必须一致")
    if len(load_mw) not in (24, 96):
        raise BalanceError("只支持 24 或 96 点")
    if any(v < 0 for v in load_mw) or any(v < 0 for v in renewable_mw):
        raise BalanceError("功率不能为负")
    if use_storage and (power_mw < 0 or capacity_mwh < 0):
        raise BalanceError("储能功率/容量不能为负")
    if not SOC_HARD[0] <= soc_init_pct <= SOC_HARD[1]:
        raise BalanceError(f"初始 SOC 必须在硬保护带 {SOC_HARD[0]}~{SOC_HARD[1]}% 内")
    if not 0 < rte <= 1:
        raise BalanceError("综合效率需在 (0,1]")
    if grid_carbon_factor_kg_per_kwh is not None and grid_carbon_factor_kg_per_kwh < 0:
        raise BalanceError("电网碳因子不能为负")
    return _simulate(
        list(load_mw),
        list(renewable_mw),
        power_mw=power_mw,
        capacity_mwh=capacity_mwh,
        soc_init_pct=soc_init_pct,
        rte=rte,
        allow_export=allow_export,
        use_storage=use_storage,
        grid_carbon_factor=grid_carbon_factor_kg_per_kwh,
    )


def compare_scenarios(
    load_mw: list[float],
    renewable_mw: list[float],
    *,
    power_mw: float = 10.0,
    capacity_mwh: float = 40.0,
    soc_init_pct: float = 50.0,
    rte: float = DEFAULT_RTE,
    grid_carbon_factor_kg_per_kwh: float | None = None,
) -> dict[str, Any]:
    """同口径对比 S1/S2/S3 三种供电方案（34号文绿电直连/PPA 讨论的量化底座）。"""
    common: dict[str, Any] = dict(
        power_mw=power_mw,
        capacity_mwh=capacity_mwh,
        soc_init_pct=soc_init_pct,
        rte=rte,
        grid_carbon_factor=grid_carbon_factor_kg_per_kwh,
    )
    s1 = _simulate(
        list(load_mw), [0.0] * len(load_mw), allow_export=False, use_storage=False, **common
    )
    s2 = _simulate(
        list(load_mw), list(renewable_mw), allow_export=False, use_storage=True, **common
    )
    s3 = _simulate(list(load_mw), list(renewable_mw), allow_export=True, use_storage=True, **common)
    rows = []
    for key, sim in [("grid_only", s1), ("self_consume", s2), ("export_allowed", s3)]:
        rows.append(
            {
                "key": key,
                "label": _SCENARIO_LABELS[key],
                "grid_import_mwh": sim["energy_mwh"]["grid_import"],
                "grid_import_peak_mw": sim["grid_import_peak_mw"],
                "green_share_of_load_pct": sim["green_share_of_load_pct"],
                "renewable_self_consumption_pct": sim["renewable_self_consumption_pct"],
                "export_or_curtail_mwh": sim["energy_mwh"]["export_or_curtail"],
                "curtailment_pct": sim["curtailment_pct"],
                "grid_co2_kg": sim["grid_co2_kg"],
            }
        )
    return {
        "scenarios": rows,
        "self_consume_detail": s2,
        "note": (
            "S2 非连续现货区余电不反送、就地消纳或弃掉（对齐650号文）；S3 需具备并网点反向计量"
            "与绿电直连/PPA 合规通道后方可余电上网。三方案负荷与资源相同，差异只在配置与并网名分。"
        ),
    }
