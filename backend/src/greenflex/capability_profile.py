"""Adjustable-capability profile for demand response / VPP market access.

Batch-2 item 3. Every field and threshold here is grounded in real, citable
rules rather than invented numbers:

* T/CES 《电力用户负荷资源排查技术导则》: circuit-level census fields
  (security load, adjustable ratio, advance-notice classes T1-T6, maximum
  continuous adjustment time, resume time, control priority, adjustment
  direction down-only / up-down).
* GB/T 44260-2024《虚拟电厂资源配置与评估技术规范》(2025-02-01 实施):
  technical evaluation metrics — regulating capacity, response time, ramp
  rate (per-minute change as % of regulating capacity), deviation rate,
  sustained duration; peak-shaving VPP regulating capacity宜≥1MW.
* 蒙西《需求侧响应实施细则(1.0版)》: large industrial user down-regulation
  ≥1MW (non-industrial ≥0.4MW), single response ≥1h; aggregator/VPP
  ≥20MW and daily cumulative ≥2h; D-1 12:00 invitation; bid = capacity(MW)
  + duration(h) + price (100-3000 元/MWh in the 2022 rule — verify against
  the latest notice before real bidding); evaluation by participation /
  execution rate / max response.
* 发改能源〔2025〕357号《关于加快推进虚拟电厂发展的指导意见》、
  国能发电力〔2025〕53号 (first-batch new power-system pilots).

A data center's real adjustable resource pool:
  1. compute time-shifting (offline/interruptible jobs) — day-ahead class
  2. cooling flexibility (pre-cooling + setpoint drift) — intra-day class
  3. battery storage (if any) — minute class, two-way
  4. UPS/backup — NEVER sold for commercial DR (safety floor, listed only)

Numbers derived from the actual task portfolio are marked basis="data";
numbers that need site measurement are explicit assumptions marked
basis="assumption" so the UI/enterprise can replace them.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Any

from greenflex.workload_model import _as_float, assess_portfolio

# --- T/CES advance-notice (response) classes --------------------------------
RESPONSE_CLASSES: dict[str, dict[str, Any]] = {
    "T1": {"range_min": (0, 1), "label_zh": "实时型 T1（≤1分钟）"},
    "T2": {"range_min": (1, 15), "label_zh": "实时型 T2（1-15分钟）"},
    "T3": {"range_min": (15, 30), "label_zh": "日内型 T3（15-30分钟）"},
    "T4": {"range_min": (30, 240), "label_zh": "日内型 T4（30分钟-4小时）"},
    "T5": {"range_min": (240, 1440), "label_zh": "日前型 T5（4-24小时）"},
    "T6": {"range_min": (1440, None), "label_zh": "日前型 T6（>24小时）"},
}


# --- Access thresholds (cite rule version; display alongside the verdict) --
@dataclass(frozen=True)
class AccessRule:
    key: str
    scene: str
    metric: str
    threshold: str
    limit_value: float
    unit: str
    source: str


ACCESS_RULES: tuple[AccessRule, ...] = (
    AccessRule(
        "mengxi_large_user_cap",
        "蒙西·电力大用户（工业）",
        "向下调节能力",
        "≥1MW，单次≥1小时",
        1.0,
        "MW",
        "蒙西需求侧响应实施细则1.0 第五条",
    ),
    AccessRule(
        "mengxi_aggregator_cap",
        "蒙西·负荷聚合商/虚拟电厂",
        "总调节能力",
        "≥20MW，单日累计≥2小时",
        20.0,
        "MW",
        "蒙西需求侧响应实施细则1.0 第五条",
    ),
    AccessRule(
        "gbt_peakshaving_cap",
        "GB/T 44260·调峰资源",
        "调节容量",
        "宜不低于1MW",
        1.0,
        "MW",
        "GB/T 44260-2024 第2.2节",
    ),
)

# Planning defaults — ALL are explicit assumptions, replaceable by site data.
DEFAULTS: dict[str, float] = {
    "it_mw": 100.0,  # IT 负荷 MW（可由负荷曲线/任务清单覆盖）
    "cooling_ratio": 0.35,  # 制冷/IT（对应 PUE≈1.35；世纪互联目标 PUE1.2 即 0.20）
    "security_ratio": 0.15,  # 保安负荷占总负荷比例（必须保留、不可调）
    "cooling_release_pct": 0.15,  # 制冷侧可释放比例（预冷+温区回调，假设值）
    "cooling_max_hours": 2.0,  # 制冷最长连续回调（受机房温升约束，假设值）
    "storage_power_mw": 0.0,  # 储能功率 MW（默认未配）
    "storage_capacity_mwh": 0.0,  # 储能容量 MWh
    "compute_max_hours": 4.0,  # 算力时移单次最长（任务宽限不足时的兜底假设）
}


def _round(x: float, n: int = 3) -> float:
    return round(float(x), n)


def response_class_for(minutes: float) -> str:
    """Map an advance-notice/response time (minutes) to T/CES class T1-T6."""
    for key, info in RESPONSE_CLASSES.items():
        lo, hi = info["range_min"]
        if minutes > lo and (hi is None or minutes <= hi):
            return key
    return "T6"


def _compute_block(tasks: list[dict[str, Any]], max_hours_fallback: float) -> dict[str, Any]:
    """Compute time-shift block from the REAL task portfolio (data-driven)."""
    assessment = assess_portfolio(tasks)
    flex_mw = float(assessment["flexible_mw"])
    # Data-driven sustained window: median slack (deadline - duration) of
    # flexible tasks; falls back to the planning assumption when missing.
    slacks: list[float] = []
    for t in tasks:
        deadline = _as_float(t.get("deadline_hours"))
        duration = _as_float(t.get("duration_hours"))
        if deadline is not None and duration is not None:
            slack = deadline - duration
            if slack > 0:
                slacks.append(slack)
    sustained_h = _round(median(slacks)) if slacks else max_hours_fallback
    return {
        "resource": "算力任务时移",
        "capacity_mw": _round(flex_mw),
        "direction": "只减不增（削峰；电量追补、总用电量不变）",
        "response_class": "T5",
        "response_label": RESPONSE_CLASSES["T5"]["label_zh"],
        "ramp_pct_per_min": 10.0,  # 规划假设：调度排空约10分钟
        "max_continuous_hours": sustained_h,
        "resume_hours": 0.5,  # 恢复很快
        "daily_calls_limit": 2,  # 假设：日计划两次时移
        "sla_risk": "在线推理不可动；离线任务必须在截止期前完成，违约=客户SLA赔付",
        "control_need": "任务编排系统可暂停/迁移/排队，需要任务级元数据（截止期、可中断标记）",
        "basis": "data" if tasks else "assumption",
        "basis_note": (
            "容量来自任务清单四分类实测" if tasks else "尚未导入任务清单，容量为0；导入后自动计算"
        ),
        "portfolio": {
            "task_count": assessment["task_count"],
            "flexible_pct": assessment["flexible_pct"],
            "breakdown": assessment["breakdown"],
        },
    }


def _cooling_block(p: dict[str, float]) -> dict[str, Any]:
    cooling_mw = p["it_mw"] * p["cooling_ratio"]
    releasable = cooling_mw * p["cooling_release_pct"]
    return {
        "resource": "制冷系统柔性（预冷+温度回调）",
        "capacity_mw": _round(releasable),
        "direction": "只减不增（削峰；预冷阶段短时增荷可作填谷）",
        "response_class": "T4",
        "response_label": RESPONSE_CLASSES["T4"]["label_zh"],
        "ramp_pct_per_min": 20.0,
        "max_continuous_hours": p["cooling_max_hours"],
        "resume_hours": 1.0,
        "daily_calls_limit": 3,
        "sla_risk": (
            "机房温度/湿度必须落在企业内控温区（参照 ASHRAE 建议但以客户合同与机房设计为准），"
            "热点风险需列架级温度监测兜底"
        ),
        "control_need": "冷机群控/BA 系统支持远程温度设定与预冷策略",
        "basis": "assumption",
        "basis_note": (
            f"按 IT={p['it_mw']}MW、制冷占比{p['cooling_ratio']:.0%}、"
            f"可释放{p['cooling_release_pct']:.0%}估算；需企业提供制冷功率与允许温区后替换"
        ),
    }


def _storage_block(p: dict[str, float]) -> dict[str, Any] | None:
    if p["storage_power_mw"] <= 0:
        return None
    power = p["storage_power_mw"]
    duration = (
        _round(p["storage_capacity_mwh"] / power, 2)
        if power > 0 and p["storage_capacity_mwh"] > 0
        else None
    )
    return {
        "resource": "用户侧储能",
        "capacity_mw": _round(power),
        "direction": "可增可减（削峰+填谷，受 SOC 约束）",
        "response_class": "T2",
        "response_label": RESPONSE_CLASSES["T2"]["label_zh"],
        "ramp_pct_per_min": 100.0,
        "max_continuous_hours": duration if duration is not None else "需填容量",
        "resume_hours": 0.0,
        "daily_calls_limit": 2,
        "sla_risk": "须保留保底 SOC，禁止过充过放；循环寿命折损计入成本",
        "control_need": "EMS 可接受远方充放指令并回传 SOC",
        "basis": "data" if p["storage_capacity_mwh"] > 0 else "assumption",
        "basis_note": (
            f"功率{power}MW、容量{p['storage_capacity_mwh']}MWh，满功率时长{duration}h"
            if duration is not None
            else "只给了功率未给容量，持续时长无法计算"
        ),
    }


def _ups_notice() -> dict[str, Any]:
    return {
        "resource": "UPS/柴油备用电源",
        "capacity_mw": 0.0,
        "decision": "不参与商业调节（安全红线）",
        "reason": "备用资源的法定职责是断电保供，卖调节能力会牺牲供电安全，仅登记不申报",
    }


def build_profile(
    tasks: list[dict[str, Any]] | None = None,
    **params: float,
) -> dict[str, Any]:
    """Build the full adjustable-capability profile.

    ``tasks`` is the workload registry records; unknown params fall back to
    DEFAULTS and are listed in ``assumptions``.
    """
    p = dict(DEFAULTS)
    overridden = [k for k in params if k in DEFAULTS]
    p.update({k: float(v) for k, v in params.items() if k in DEFAULTS and v is not None})
    tasks = tasks or []

    total_mw = p["it_mw"] * (1 + p["cooling_ratio"])
    security_mw = total_mw * p["security_ratio"]

    blocks = [_compute_block(tasks, p["compute_max_hours"]), _cooling_block(p)]
    storage = _storage_block(p)
    if storage:
        blocks.append(storage)
    # Aggregate adjustable capacity (down-regulation / peak shaving).
    adjustable_mw = sum(float(b["capacity_mw"]) for b in blocks)
    after_security = max(0.0, total_mw - security_mw)
    # Never claim more than non-security load.
    adjustable_mw = min(adjustable_mw, after_security)
    depth_pct = _round(100 * adjustable_mw / total_mw, 1) if total_mw else 0.0

    # Daily cumulative sustained hours (Mengxi aggregator rule uses 累计≥2h):
    # sum each block's capacity-weighted contribution, capped by calls limit.
    cum_energy = 0.0
    for b in blocks:
        calls = int(b["daily_calls_limit"])
        dur = b["max_continuous_hours"]
        if isinstance(dur, (int, float)):
            cum_energy += float(b["capacity_mw"]) * float(dur) * calls
    # equivalent full-capacity hours
    eq_hours = _round(cum_energy / adjustable_mw, 2) if adjustable_mw else 0.0

    # Access checklist.
    checks = []
    for rule in ACCESS_RULES:
        if rule.key == "mengxi_aggregator_cap":
            ok = adjustable_mw >= rule.limit_value and eq_hours >= 2.0
            actual = f"{_round(adjustable_mw)}MW / 等效累计{eq_hours}h"
        else:
            ok = adjustable_mw >= rule.limit_value
            actual = f"{_round(adjustable_mw)}MW"
        checks.append(
            {
                "key": rule.key,
                "scene": rule.scene,
                "metric": rule.metric,
                "threshold": rule.threshold,
                "actual": actual,
                "passed": ok,
                "source": rule.source,
                "hint": "" if ok else "单园区不足时可由负荷聚合商聚合多园区/多主体打包达标",
            }
        )

    # Day-ahead bid suggestion (Mengxi-style invitation response).
    # Conservative bid = resources available on day-ahead/intra-day notice.
    day_ahead_mw = sum(
        float(b["capacity_mw"]) for b in blocks if b["response_class"] in ("T4", "T5")
    )
    day_ahead_mw = min(day_ahead_mw, adjustable_mw)
    fast_mw = adjustable_mw  # 含储能的分钟级可响应容量
    bid = {
        "bid_capacity_mw": _round(day_ahead_mw),
        "fast_response_mw": _round(fast_mw),
        "bid_duration_hours": 2,
        "price_band_note": (
            "蒙西2022版细则价格区间100-3000元/MWh，实际报价以最新交易公告与成本测算为准"
        ),
        "timeline": [
            "D-1 12:00前：平台发布邀约（需求容量/1小时粒度时段/地区）",
            "D-1 午后：按本画像申报 响应容量(MW)+响应时长(h)+报价",
            "D日：按出清结果执行，计量装置记录实际负荷曲线",
            "D+1：按基线负荷-实际负荷核算响应量，评价执行率并结算",
        ],
        "baseline_method": (
            "响应量=基线负荷-实际负荷；基线通常取响应日前若干个非响应工作日同时段均值"
            "（剔除异常日），具体以蒙西最新考核细则为准"
        ),
        "target_deviation_pct": 5.0,
        "target_deviation_note": (
            "调节偏差率目标≤±5%（规划目标，能力测试实测为准，GB/T 44260 定义）"
        ),
    }

    assumptions_used = [
        f"{k}={p[k]}"
        for k in (
            "cooling_ratio",
            "security_ratio",
            "cooling_release_pct",
            "cooling_max_hours",
            "compute_max_hours",
        )
        if k not in overridden
    ]

    return {
        "site_overview": {
            "total_load_mw": _round(total_mw),
            "it_mw": p["it_mw"],
            "security_load_mw": _round(security_mw),
            "adjustable_mw": _round(adjustable_mw),
            "adjustable_depth_pct": depth_pct,
            "equivalent_daily_hours": eq_hours,
        },
        "resource_blocks": blocks,
        "excluded_resources": [_ups_notice()],
        "access_checklist": checks,
        "bid_suggestion": bid,
        "sla_safeguards": [
            "保安负荷（消防、监控、应急照明、关键供电）任何情况下不纳入调节",
            "在线推理/交易类刚性负载不参与时移；离线任务截止期为硬约束",
            "制冷回调不得突破机房温区，需架级温度监测与自动回退策略",
            "储能保留保底 SOC；UPS/柴发只保安全不卖调节",
            "申报容量必须留安全裕度，按能力测试实测值滚动修正，避免执行率考核失分",
        ],
        "response_class_legend": {k: v["label_zh"] for k, v in RESPONSE_CLASSES.items()},
        "assumptions": assumptions_used,
        "overridden_params": overridden,
        "data_lineage": (
            "算力块来自任务清单实测（data）；制冷/响应速度等在企业实测前为显式假设（assumption），"
            "企业提供回路排查表与能力测试报告后逐项替换"
        ),
        "policy_refs": [
            "T/CES 电力用户负荷资源排查技术导则（回路字段/T1-T6/连续与恢复时间）",
            "GB/T 44260-2024 虚拟电厂资源配置与评估技术规范",
            "内蒙古蒙西电网需求侧响应实施细则(1.0版)",
            "发改能源〔2025〕357号 关于加快推进虚拟电厂发展的指导意见",
            "国能发电力〔2025〕53号 新型电力系统建设第一批试点",
        ],
    }
