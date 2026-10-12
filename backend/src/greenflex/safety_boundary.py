"""Safety-boundary gate for compute-power coordination plans.

Batch-2 item 4. Before *any* flexible action (day-ahead shifting, cooling
set-point drift, storage charge/discharge, green-direct supply, a DR bid) is
executed, the plan passes through this gate. The gate is deliberately a pure,
dependency-free reviewer: it never moves load itself, it only returns
pass / warn / block verdicts with a citable rule for every red line.

Every threshold is grounded in real, citable sources rather than invented:

* GB 50174-2017《数据中心设计规范》: running cold-aisle / rack air-intake
  temperature 18-27 °C, dew point 5.5-15 °C, RH ≤ 60 %, no condensation.
* ASHRAE TC 9.9 (A1 class): recommended 18-27 °C, allowable envelope
  15-32 °C for short excursions only.
* Operating discipline observed in DC AI-cooling practice: set-point step
  ≤ 0.5 °C per adjustment, ≥ 2 h between adjustments, ramp ≤ 5 °C/h;
  pre-cooling lowers the set-point by 1-2 °C in cheap hours; DR temperature
  drift is bounded (aligned with capability_profile cooling_max_hours=2);
  liquid secondary-side supply stays ≥ 2 °C above dew point (anti-condense).
* DB65/T 4686-2023 (storage configuration spec): battery SOC safe band
  15 %-95 %; 20 %-80 % is the cycle-life economic band (soft); |power| may
  not exceed the PCS rating; discharge must not exceed local load
  (anti-backfeed at the point of common coupling).
* 发改能源〔2025〕650号《关于有序推动绿电直连发展有关事项的通知》(六):
  grid-tied direct-supply projects follow "以荷定源"; in regions without a
  continuous spot market, feeding power BACK into the public grid is not
  allowed (net load ≥ 0 hard constraint); annual self-consumption ≥ 60 %.
* GB/T 44260-2024: DR regulating deviation target ≤ ±5 %, declared
  capacity / ramp / sustained-duration must be respected.
* Internal alignment: security load is never shed (capability_profile
  security_ratio); rigid/online tasks are never moved (workload_model);
  flexible energy is conserved by the day-ahead optimizer.

Verdict semantics:
  pass  - inside the safe / recommended envelope
  warn  - a SOFT guideline exceeded (economic / life / comfort), human noted
  block - a HARD red line crossed; the plan must NOT execute as-is and needs
          rollback / redesign + duty-manager approval (Feishu approval hook)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

# --- Envelope constants (all citable; change only when the source changes) --

# Cooling (°C)
COOL_RECOMMENDED = (18.0, 27.0)  # GB 50174-2017 running cold-aisle band
COOL_A1_ALLOWABLE = (15.0, 32.0)  # ASHRAE TC9.9 A1 short-excursion envelope
DEWPOINT_BAND = (5.5, 15.0)  # GB 50174 recommended dew point °C
RH_MAX_PCT = 60.0
MAX_SETPOINT_STEP_C = 0.5  # engineering: max set-point change per adjustment
MAX_RAMP_C_PER_HOUR = 5.0  # engineering: temperature change rate
MAX_DRIFT_HOURS = 2.0  # max continuous DR set-point drift (aligns capability)
LIQUID_DEW_MARGIN_C = 2.0  # liquid supply must stay ≥ dewpoint + margin

# Storage (%)
SOC_HARD = (15.0, 95.0)  # DB65/T 4686-2023 hard protection band
SOC_ECON = (20.0, 80.0)  # cycle-life economic band (soft)

# Green direct-supply
SELF_CONSUMPTION_MIN_PCT = 60.0  # 650号文(六) annual self-consumption floor

# Demand response
DR_DEVIATION_MAX_PCT = 5.0  # GB/T 44260-2024 ±5 % regulating deviation

# SLA / optimizer
ENERGY_CONSERVATION_TOL = 1e-6

CATEGORY_ZH = {
    "cooling": "制冷与热安全",
    "storage": "储能安全",
    "grid": "电网/绿电直连",
    "electrical": "配电与保安负荷",
    "sla": "算力任务SLA",
    "dr": "需求响应执行",
}

# Feishu agent keys (match electricity.FEISHU_AGENTS) suggested per category.
CATEGORY_AGENTS = {
    "cooling": ["efficiency"],
    "storage": ["efficiency", "trading"],
    "grid": ["green", "trading"],
    "electrical": ["efficiency", "compute"],
    "sla": ["compute"],
    "dr": ["trading", "compute"],
}


@dataclass(frozen=True)
class BoundaryRule:
    key: str
    category: str
    name_zh: str
    severity: str  # "hard" | "soft"
    threshold_desc: str
    source: str


BOUNDARY_RULES: tuple[BoundaryRule, ...] = (
    BoundaryRule(
        "cool_recommended",
        "cooling",
        "冷通道/机柜进风温度推荐区",
        "soft",
        "18~27°C（超出进入短时允许区需告警）",
        "GB 50174-2017；ASHRAE TC9.9 A1",
    ),
    BoundaryRule(
        "cool_allowable",
        "cooling",
        "温度短时允许包络（硬上限）",
        "hard",
        "15~32°C，超出禁止执行",
        "ASHRAE TC9.9 A1 允许范围",
    ),
    BoundaryRule(
        "cool_drift_duration",
        "cooling",
        "需求响应温度回调最长持续",
        "hard",
        f"单次≤{MAX_DRIFT_HOURS:g}小时，到时必须回恢复设定点",
        "数据中心制冷DR工程实践；与能力画像cooling_max_hours一致",
    ),
    BoundaryRule(
        "cool_step",
        "cooling",
        "设定点单次调整步长/变化率",
        "soft",
        f"步长≤{MAX_SETPOINT_STEP_C:g}°C，变化率≤{MAX_RAMP_C_PER_HOUR:g}°C/h",
        "数据中心AI节能群控工程纪律（防震荡）",
    ),
    BoundaryRule(
        "cool_condense",
        "cooling",
        "液冷防结露裕度",
        "hard",
        f"二次侧供温≥露点+{LIQUID_DEW_MARGIN_C:g}°C",
        "液冷CDU运行防结露工程规则",
    ),
    BoundaryRule(
        "storage_soc_hard",
        "storage",
        "储能SOC硬保护带",
        "hard",
        f"{SOC_HARD[0]:g}%~{SOC_HARD[1]:g}%，禁止过充过放",
        "DB65/T 4686-2023 第5.10节",
    ),
    BoundaryRule(
        "storage_soc_econ",
        "storage",
        "储能SOC经济循环带",
        "soft",
        f"{SOC_ECON[0]:g}%~{SOC_ECON[1]:g}%（延长循环寿命）",
        "锂电池循环寿命工程经验（DOD越深寿命越短）",
    ),
    BoundaryRule(
        "storage_power",
        "storage",
        "储能PCS额定功率",
        "hard",
        "充/放功率不超过PCS额定值",
        "储能变流器运行约束",
    ),
    BoundaryRule(
        "storage_backfeed",
        "storage",
        "储能放电防逆流",
        "hard",
        "放电功率不超过同时刻本地负荷（PCC不反送）",
        "用户侧储能防逆流控制；650号文(六)",
    ),
    BoundaryRule(
        "grid_no_backfeed",
        "grid",
        "绿电直连禁止向公网反送",
        "hard",
        "非连续现货区：负荷-新能源-储放≥0（余电必须削减/储存）",
        "发改能源〔2025〕650号 (六)",
    ),
    BoundaryRule(
        "grid_self_consumption",
        "grid",
        "绿电直连年自发自用比例",
        "soft",
        f"≥{SELF_CONSUMPTION_MIN_PCT:g}%",
        "发改能源〔2025〕650号 (六)",
    ),
    BoundaryRule(
        "electrical_capacity",
        "electrical",
        "配电/变压器容量上限",
        "hard",
        "任一时段总负荷不超过供电容量",
        "供配电系统额定容量约束",
    ),
    BoundaryRule(
        "electrical_security",
        "electrical",
        "保安负荷不可削减",
        "hard",
        "调节后负荷不低于保安负荷；UPS/柴发只保安全不卖调节",
        "数据中心供配电安全；能力画像excluded_resources",
    ),
    BoundaryRule(
        "sla_rigid",
        "sla",
        "刚性/在线任务不可时移",
        "hard",
        "在线推理等刚性任务不得被调度移动",
        "workload_model.classify_task RIGID",
    ),
    BoundaryRule(
        "sla_deadline",
        "sla",
        "可推迟任务截止期",
        "hard",
        "计划完成时刻不晚于deadline",
        "业务SLA硬约束",
    ),
    BoundaryRule(
        "sla_conservation",
        "sla",
        "柔性电量守恒",
        "hard",
        "时移前后柔性电量总量一致（只挪不减）",
        "scheduler.optimize_day_ahead 守恒约束",
    ),
    BoundaryRule(
        "dr_deviation",
        "dr",
        "需求响应调节偏差率",
        "hard",
        f"|实际-申报|/申报 ≤±{DR_DEVIATION_MAX_PCT:g}%",
        "GB/T 44260-2024",
    ),
    BoundaryRule(
        "dr_duration",
        "dr",
        "需求响应持续时长",
        "hard",
        "实际响应时长不超过资源声明的最大持续时长",
        "GB/T 44260-2024；蒙西需求侧响应细则",
    ),
)

POLICY_REFS = [
    "GB 50174-2017《数据中心设计规范》（冷通道18~27°C、露点5.5~15°C、RH≤60%）",
    "ASHRAE TC9.9 热指南（A1推荐18~27°C、允许15~32°C短时）",
    "DB65/T 4686-2023《光伏电站储能系统配置技术规范》（SOC 15%~95%）",
    "发改能源〔2025〕650号《关于有序推动绿电直连发展有关事项的通知》(六)",
    "GB/T 44260-2024《虚拟电厂资源配置与评估技术规范》（偏差≤±5%）",
]


def _f(value: Any) -> float | None:
    """Best-effort float; None / '' / unparseable -> None."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _verdict(rule: BoundaryRule, ok: bool) -> str:
    if ok:
        return "pass"
    return "block" if rule.severity == "hard" else "warn"


def _result(
    rule: BoundaryRule,
    ok: bool,
    actual: str,
    advice: str = "",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "key": rule.key,
        "category": rule.category,
        "category_zh": CATEGORY_ZH[rule.category],
        "name_zh": rule.name_zh,
        "severity": rule.severity,
        "level": _verdict(rule, ok),
        "limit": rule.threshold_desc,
        "actual": actual,
        "source": rule.source,
        "advice": advice if not ok else "",
    }
    if extra:
        out.update(extra)
    return out


def _rule(key: str) -> BoundaryRule:
    for r in BOUNDARY_RULES:
        if r.key == key:
            return r
    raise KeyError(f"unknown boundary rule {key}")


# --- 1. Cooling -------------------------------------------------------------


def review_cooling(
    *,
    setpoint_c: float | None = None,
    drift_hours: float | None = None,
    step_c: float | None = None,
    ramp_c_per_hour: float | None = None,
    liquid_supply_c: float | None = None,
    dewpoint_c: float | None = None,
) -> list[dict[str, Any]]:
    """Review a cooling set-point / DR drift plan against thermal red lines."""
    checks: list[dict[str, Any]] = []
    sp = _f(setpoint_c)
    if sp is not None:
        rec_lo, rec_hi = COOL_RECOMMENDED
        allow_lo, allow_hi = COOL_A1_ALLOWABLE
        if allow_lo <= sp <= allow_hi and not (rec_lo <= sp <= rec_hi):
            checks.append(
                _result(
                    _rule("cool_recommended"),
                    False,
                    f"设定点{sp:g}°C，超出推荐区{rec_lo:g}~{rec_hi:g}°C但在短时允许区内",
                    "仅可短时停留，需加密监测回风温度并设定恢复时间",
                )
            )
        else:
            ok = allow_lo <= sp <= allow_hi
            checks.append(
                _result(
                    _rule("cool_allowable"),
                    ok,
                    f"设定点{sp:g}°C",
                    "超出A1允许包络，存在过热宕机风险，必须立即回降设定点",
                )
                if not ok
                else _result(_rule("cool_recommended"), True, f"设定点{sp:g}°C，位于推荐区")
            )
    dh = _f(drift_hours)
    if dh is not None:
        checks.append(
            _result(
                _rule("cool_drift_duration"),
                dh <= MAX_DRIFT_HOURS,
                f"计划回调持续{dh:g}小时",
                f"超过{MAX_DRIFT_HOURS:g}小时上限，缩短回调窗口或分批执行",
            )
        )
    step = _f(step_c)
    if step is not None:
        checks.append(
            _result(
                _rule("cool_step"),
                step <= MAX_SETPOINT_STEP_C + 1e-9,
                f"单次调整步长{step:g}°C",
                f"步长应≤{MAX_SETPOINT_STEP_C:g}°C，分多次缓慢调整防止群控震荡",
            )
        )
    ramp = _f(ramp_c_per_hour)
    if ramp is not None:
        checks.append(
            _result(
                _rule("cool_step"),
                ramp <= MAX_RAMP_C_PER_HOUR + 1e-9,
                f"温度变化率{ramp:g}°C/h",
                f"变化率应≤{MAX_RAMP_C_PER_HOUR:g}°C/h",
            )
        )
    ls, dp = _f(liquid_supply_c), _f(dewpoint_c)
    if ls is not None and dp is not None:
        checks.append(
            _result(
                _rule("cool_condense"),
                ls >= dp + LIQUID_DEW_MARGIN_C - 1e-9,
                f"供温{ls:g}°C / 露点{dp:g}°C，裕度{round(ls - dp, 2):g}°C",
                f"供温须高于露点至少{LIQUID_DEW_MARGIN_C:g}°C以防结露",
            )
        )
    return checks


# --- 2. Storage -------------------------------------------------------------


def review_storage(
    *,
    soc_series_pct: list[float] | None = None,
    charge_mw: list[float] | None = None,
    discharge_mw: list[float] | None = None,
    rated_power_mw: float | None = None,
    local_load_mw: list[float] | None = None,
) -> list[dict[str, Any]]:
    """Review a storage trajectory: SOC band, PCS rating, anti-backfeed."""
    checks: list[dict[str, Any]] = []
    soc = [float(x) for x in (soc_series_pct or [])]
    if soc:
        lo_h, hi_h = SOC_HARD
        lo_e, hi_e = SOC_ECON
        hard_bad = [round(x, 2) for x in soc if x < lo_h - 1e-9 or x > hi_h + 1e-9]
        if hard_bad:
            checks.append(
                _result(
                    _rule("storage_soc_hard"),
                    False,
                    f"{len(hard_bad)}个时段SOC越过硬保护带{lo_h:g}%~{hi_h:g}%"
                    f"（如{'、'.join(f'{x:g}%' for x in hard_bad[:3])}）",
                    "过充过放损伤电池且触发BMS保护，调整充放计划",
                )
            )
        else:
            soft_bad = [round(x, 2) for x in soc if x < lo_e - 1e-9 or x > hi_e + 1e-9]
            checks.append(
                _result(
                    _rule("storage_soc_econ"),
                    not soft_bad,
                    "全部位于经济循环带20%~80%"
                    if not soft_bad
                    else f"{len(soft_bad)}个时段超出经济带（仍在硬保护内）",
                    "长期深充深放缩短循环寿命，非必要时回收至20%~80%",
                )
            )
    rated = _f(rated_power_mw)
    ch = [float(x) for x in (charge_mw or [])]
    dis = [float(x) for x in (discharge_mw or [])]
    if rated is not None and (ch or dis):
        worst_charge = max(ch, default=0.0)
        worst_discharge = max(dis, default=0.0)
        worst = max(worst_charge, worst_discharge)
        checks.append(
            _result(
                _rule("storage_power"),
                worst <= rated + 1e-9,
                f"最大充{worst_charge:g}MW / 最大放{worst_discharge:g}MW，额定{rated:g}MW",
                "功率超PCS额定值，按额定功率限幅",
            )
        )
    load = [float(x) for x in (local_load_mw or [])]
    if dis and load and len(dis) == len(load):
        viol = [
            {"period": i, "discharge_mw": round(dis[i], 3), "load_mw": round(load[i], 3)}
            for i in range(len(dis))
            if dis[i] > load[i] + 1e-9
        ]
        checks.append(
            _result(
                _rule("storage_backfeed"),
                not viol,
                "各时段放电均不超过本地负荷"
                if not viol
                else (
                    f"{len(viol)}个时段放电超过本地负荷（如"
                    + "；".join(
                        f"第{v['period']}时段放{v['discharge_mw']:g}MW>负荷{v['load_mw']:g}MW"
                        for v in viol[:2]
                    )
                    + "）"
                ),
                "PCC点将反送，按同时刻负荷限制放电功率或改为充电",
                extra={"violations": viol[:8]} if viol else None,
            )
        )
    return checks


# --- 3. Grid / green direct supply ------------------------------------------


def review_grid_backfeed(
    *,
    renewable_mw: list[float],
    load_mw: list[float],
    storage_discharge_mw: list[float] | None = None,
    spot_market_continuous: bool = False,
    annual_self_consumption_pct: float | None = None,
) -> list[dict[str, Any]]:
    """Net-load anti-backfeed check for a green-direct-supply site."""
    ren = [float(x) for x in renewable_mw]
    load = [float(x) for x in load_mw]
    dis = [float(x) for x in (storage_discharge_mw or [0.0] * len(ren))]
    if not (len(ren) == len(load) == len(dis)):
        raise ValueError("新能源/负荷/储放曲线长度必须一致")
    checks: list[dict[str, Any]] = []
    surplus = [round(load[i] - ren[i] - dis[i], 4) for i in range(len(ren))]
    back = [
        {"period": i, "net_load_mw": surplus[i], "curtail_or_store_mw": round(-surplus[i], 4)}
        for i, net in enumerate(surplus)
        if net < -1e-9
    ]
    if spot_market_continuous:
        # Continuous spot regions may sell surplus (余电上网) -> soft note.
        checks.append(
            _result(
                _rule("grid_no_backfeed"),
                True,
                f"连续现货区，余电可上网；{len(back)}个时段有富余",
            )
        )
    else:
        checks.append(
            _result(
                _rule("grid_no_backfeed"),
                not back,
                "各时段净负荷≥0，不向公网反送"
                if not back
                else (
                    f"{len(back)}个时段新能源+储放大于负荷（如"
                    + "；".join(
                        f"第{v['period']}时段净负荷{v['net_load_mw']:g}MW，"
                        f"需削减或储存{v['curtail_or_store_mw']:g}MW"
                        for v in back[:2]
                    )
                    + "）"
                ),
                "非连续现货区禁止反送：削减新能源出力、增加储能充电或时移算力来消纳",
                extra={"violations": back[:8]} if back else None,
            )
        )
    sc = _f(annual_self_consumption_pct)
    if sc is not None:
        checks.append(
            _result(
                _rule("grid_self_consumption"),
                sc >= SELF_CONSUMPTION_MIN_PCT,
                f"年自发自用比例{sc:g}%",
                f"低于{SELF_CONSUMPTION_MIN_PCT:g}%下限，按以荷定源扩大负荷或缩减装机",
            )
        )
    return checks


# --- 4. Electrical capacity & security load ---------------------------------


def review_electrical(
    *,
    total_load_mw: list[float],
    supply_capacity_mw: float | None = None,
    post_action_load_mw: list[float] | None = None,
    security_load_mw: float | None = None,
) -> list[dict[str, Any]]:
    """Capacity ceiling and never-shed-security-load checks."""
    load = [float(x) for x in total_load_mw]
    checks: list[dict[str, Any]] = []
    cap = _f(supply_capacity_mw)
    if cap is not None and load:
        peak = max(load)
        checks.append(
            _result(
                _rule("electrical_capacity"),
                peak <= cap + 1e-9,
                f"峰值负荷{peak:g}MW / 供电容量{cap:g}MW",
                "超过配电/变压器容量，错峰或扩容，禁止满载越限",
            )
        )
    sec = _f(security_load_mw)
    post = [float(x) for x in (post_action_load_mw or [])]
    if sec is not None and post:
        floor = min(post)
        checks.append(
            _result(
                _rule("electrical_security"),
                floor >= sec - 1e-9,
                f"调节后最低负荷{floor:g}MW / 保安负荷{sec:g}MW",
                "调节后跌破保安负荷，削减调节量（UPS/柴发只保安全不参与调节）",
            )
        )
    return checks


# --- 5. Compute task SLA -----------------------------------------------------


def review_sla(
    *,
    baseline_flex_mw: list[float] | None = None,
    optimized_flex_mw: list[float] | None = None,
    moved_tasks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Energy conservation + per-task deadline / rigid-move checks."""
    checks: list[dict[str, Any]] = []
    base = [float(x) for x in (baseline_flex_mw or [])]
    opt = [float(x) for x in (optimized_flex_mw or [])]
    if base and opt and len(base) == len(opt):
        diff = abs(sum(opt) - sum(base))
        checks.append(
            _result(
                _rule("sla_conservation"),
                diff <= ENERGY_CONSERVATION_TOL + 1e-9,
                f"时移前柔性电量{round(sum(base), 4)}，后{round(sum(opt), 4)}，差{round(diff, 6)}",
                "时移只能挪时间不能减少算力任务量，需守恒",
            )
        )
    for t in moved_tasks or []:
        if str(t.get("flex_class", "")) == "rigid" or bool(t.get("moved") and t.get("is_rigid")):
            checks.append(
                _result(
                    _rule("sla_rigid"),
                    False,
                    f"刚性任务{t.get('task_id')}被移动",
                    "在线/推理刚性任务禁止时移，移出调度集合",
                )
            )
        finish, deadline = _f(t.get("scheduled_finish_hours")), _f(t.get("deadline_hours"))
        if finish is not None and deadline is not None:
            checks.append(
                _result(
                    _rule("sla_deadline"),
                    finish <= deadline + 1e-9,
                    f"任务{t.get('task_id')}计划{finish:g}h完成 / 截止{deadline:g}h",
                    "晚于截止期，提前该任务或减小错峰幅度",
                )
            )
    return checks


# --- 6. Demand-response execution -------------------------------------------


def review_dr(
    *,
    declared_mw: float | None = None,
    actual_mw: float | None = None,
    sustained_minutes: float | None = None,
    max_minutes: float | None = None,
) -> list[dict[str, Any]]:
    """GB/T 44260 deviation and sustained-duration checks."""
    checks: list[dict[str, Any]] = []
    dec, act = _f(declared_mw), _f(actual_mw)
    if dec is not None and act is not None and dec > 0:
        dev = 100.0 * abs(act - dec) / dec
        checks.append(
            _result(
                _rule("dr_deviation"),
                dev <= DR_DEVIATION_MAX_PCT + 1e-9,
                f"申报{dec:g}MW / 实际{act:g}MW，偏差率{round(dev, 2)}%",
                f"偏差率超过±{DR_DEVIATION_MAX_PCT:g}%将被考核扣分/扣减补偿",
                extra={"deviation_pct": round(dev, 3)},
            )
        )
    sus, mx = _f(sustained_minutes), _f(max_minutes)
    if sus is not None and mx is not None:
        checks.append(
            _result(
                _rule("dr_duration"),
                sus <= mx + 1e-9,
                f"持续{sus:g}分钟 / 资源上限{mx:g}分钟",
                "超过资源最大持续时长，到时退出或轮换资源",
            )
        )
    return checks


# --- Aggregator --------------------------------------------------------------


def _feishu_alert(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """Map verdicts to a Feishu alert / approval hook payload (data only)."""
    blocked = [c for c in checks if c["level"] == "block"]
    warned = [c for c in checks if c["level"] == "warn"]
    if blocked:
        cats = sorted({c["category"] for c in blocked})
        agents: list[str] = []
        for c in cats:
            for a in CATEGORY_AGENTS.get(c, []):
                if a not in agents:
                    agents.append(a)
        return {
            "level": "urgent",
            "needs_approval": True,
            "title": f"安全边界拦截：{len(blocked)}条硬红线未通过，计划禁止执行",
            "text": "；".join(f"{c['category_zh']}·{c['name_zh']}" for c in blocked[:4]),
            "suggested_agents": agents,
            "approval_note": "硬红线必须回退/整改并经值班经理在飞书审批通过后方可执行",
        }
    if warned:
        return {
            "level": "warning",
            "needs_approval": False,
            "title": f"安全提示：{len(warned)}条软约束越限，可执行但需知会",
            "text": "；".join(f"{c['category_zh']}·{c['name_zh']}" for c in warned[:4]),
            "suggested_agents": sorted(
                {a for c in warned for a in CATEGORY_AGENTS.get(c["category"], [])}
            ),
            "approval_note": "软约束不阻断执行，结果以消息卡片知会责任人",
        }
    return {
        "level": "info",
        "needs_approval": False,
        "title": "安全边界审查通过",
        "text": "全部检查项位于安全区间",
        "suggested_agents": [],
        "approval_note": "",
    }


def review_plan(plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run every applicable review on a plan dict and aggregate the verdict.

    Expected optional keys (each block omitted -> that review is skipped):
      cooling:   dict of review_cooling kwargs
      storage:   dict of review_storage kwargs
      grid:      dict of review_grid_backfeed kwargs
      electrical:dict of review_electrical kwargs
      sla:       dict of review_sla kwargs
      dr:        dict of review_dr kwargs
    """
    plan = plan or {}
    checks: list[dict[str, Any]] = []
    dispatch: dict[str, Callable[..., list[dict[str, Any]]]] = {
        "cooling": review_cooling,
        "storage": review_storage,
        "grid": review_grid_backfeed,
        "electrical": review_electrical,
        "sla": review_sla,
        "dr": review_dr,
    }
    for key, fn in dispatch.items():
        block = plan.get(key)
        if isinstance(block, dict):
            checks.extend(fn(**block))

    n_block = sum(1 for c in checks if c["level"] == "block")
    n_warn = sum(1 for c in checks if c["level"] == "warn")
    n_pass = sum(1 for c in checks if c["level"] == "pass")
    verdict = "block" if n_block else ("warn" if n_warn else "pass")

    by_category: dict[str, dict[str, int]] = {}
    for c in checks:
        slot = by_category.setdefault(c["category"], {"pass": 0, "warn": 0, "block": 0})
        slot[c["level"]] += 1

    return {
        "verdict": verdict,
        "verdict_zh": {"pass": "通过", "warn": "告警（可执行需知会）", "block": "拦截（禁止执行）"}[
            verdict
        ],
        "counts": {"pass": n_pass, "warn": n_warn, "block": n_block, "total": len(checks)},
        "by_category": by_category,
        "checks": checks,
        "feishu_alert": _feishu_alert(checks),
        "rules_version": "batch2-item4-v1",
        "policy_refs": POLICY_REFS,
    }


def rules_catalog() -> dict[str, Any]:
    """Serializable rule book for the GET /safety/rules endpoint."""
    return {
        "rules": [
            {
                "key": r.key,
                "category": r.category,
                "category_zh": CATEGORY_ZH[r.category],
                "name_zh": r.name_zh,
                "severity": r.severity,
                "threshold_desc": r.threshold_desc,
                "source": r.source,
            }
            for r in BOUNDARY_RULES
        ],
        "envelopes": {
            "cooling_recommended_c": COOL_RECOMMENDED,
            "cooling_a1_allowable_c": COOL_A1_ALLOWABLE,
            "dewpoint_c": DEWPOINT_BAND,
            "rh_max_pct": RH_MAX_PCT,
            "max_drift_hours": MAX_DRIFT_HOURS,
            "max_setpoint_step_c": MAX_SETPOINT_STEP_C,
            "max_ramp_c_per_hour": MAX_RAMP_C_PER_HOUR,
            "soc_hard_pct": SOC_HARD,
            "soc_economic_pct": SOC_ECON,
            "self_consumption_min_pct": SELF_CONSUMPTION_MIN_PCT,
            "dr_deviation_max_pct": DR_DEVIATION_MAX_PCT,
        },
        "policy_refs": POLICY_REFS,
    }
