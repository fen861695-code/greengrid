"""算电协同自动驾驶编排器（AutoPilot）。

把原本需要人工逐一点击的「数据接入 → 负荷/绿电联合预测 → 日前优化 →
储能充放 → 安全边界校验 → 生成执行指令 → 飞书协同」串成一条可一键运行、
可定时调度的自动化闭环，并在优化结果之上叠加一层**规则引擎**，把 24 小时
曲线翻译成具体的自动化动作（算力追绿电、算随电动错峰、谷充峰放、需求响应
待命、安全兜底）。

设计依据（全部为公开权威来源，详见 POLICY_BASIS）：
- 国能发电力〔2025〕53 号：算力负荷与新能源功率联合预测、柔性控制、智能调度；
- 2026-05 四部门《关于促进人工智能与能源双向赋能的行动方案》算电协同十方面任务；
- 2025-09《关于推进“人工智能+”能源高质量发展的实施意见》：负荷侧群控优化、
  动态响应、新型储能协同优化调度、源网荷储一体化智能运行；
- 乌兰察布全国首个数据中心绿电直连+源网荷储（2025-07）：绿电足/低价时
  算力加足并充储能；外省广东“算随电动”同机制可参考；
- 和林格尔/伊吾源网荷储实践：风光足→算力加足+储能充电，不足→储能放电、
  电网兜底，非实时任务追着绿电跑；
- Google Carbon-Intelligent Compute（VCC 虚拟容量曲线）：日前按小时给可延迟
  算力设容量上限、保持日内总量不变，把任务挪到更绿时段。

零新依赖：仅用标准库 statistics。所有阈值可由前端调整；所有动作的电量/费用
都由真实 24 小时曲线现算，不使用拍脑袋的固定数字。
"""

from __future__ import annotations

import statistics
import uuid
from datetime import UTC, datetime
from typing import Any

from greenflex import domestic_tariff, forecasting, public_data, scheduler, spot_report
from greenflex.data_sources import registry
from greenflex.safety_boundary import review_plan
from greenflex.storage_strategy import build_storage_plan

# ----- 政策/论文依据（前端“为什么这样自动决策”可直接展示） -----
POLICY_BASIS: list[dict[str, str]] = [
    {
        "key": "doc53",
        "name": "国能发电力〔2025〕53号 新型电力系统第一批试点",
        "point": "算力负荷与新能源功率联合预测、算力负荷柔性控制、智能化调度，提升源荷协同",
    },
    {
        "key": "ai_energy",
        "name": "“人工智能+”能源高质量发展实施意见（2025-09）",
        "point": "提升负荷侧群控优化和动态响应能力，新型储能协同优化调度，源网荷储一体化智能运行",
    },
    {
        "key": "action2026",
        "name": "四部门《人工智能与能源双向赋能行动方案》（2026-05）",
        "point": "部署算电协同十方面任务，推动算力设施绿色用能与动态匹配",
    },
    {
        "key": "wlcb_green_direct",
        "name": "乌兰察布全国首个数据中心绿电直连+源网荷储一体化项目（2025-07）",
        "point": "本地消纳风光、低电价/绿电充足时算力加足并充储能，不足时储能放电、大电网兜底",
    },
    {
        "key": "gd_follow",
        "name": "外省案例：广东首单“算随电动”交易（2026-05，仅作机制参考）",
        "point": "现货电价高时错峰非紧急算力，电价低时统筹放开可延后算力",
    },
    {
        "key": "hlr",
        "name": "和林格尔/伊吾源网荷储一体化实践",
        "point": "风光充足时算力加足并给储能充电，不足时储能放电、大电网兜底",
    },
    {
        "key": "vcc",
        "name": "Google 碳智能计算 VCC（学术/工业界）",
        "point": "日前按小时给可延迟任务设容量曲线，保持日内总量不变、挪到更绿时段",
    },
]

# 规则默认阈值（前端可调）。分位数阈值意味着“相对当天曲线”，避免写死绝对电价。
DEFAULT_RULE_PARAMS: dict[str, Any] = {
    "follow_green": {"enabled": True, "high_quantile": 0.7, "low_quantile": 0.3},
    "follow_price": {"enabled": True, "high_quantile": 0.7, "low_quantile": 0.3},
    "storage_arb": {
        "enabled": True,
        "charge_hours": 4,
        "discharge_hours": 4,
        "power_mw": 10.0,
        "capacity_mwh": 40.0,
        "rte": 0.9,
    },
    "dr_standby": {"enabled": True, "peak_quantile": 0.85, "bid_share": 0.15},
    "safety_guard": {"enabled": True},
}

_RUN_HISTORY_MAX = 50
_RUNS: list[dict[str, Any]] = []


def _quantile(sorted_vals: list[float], q: float) -> float:
    """Nearest-rank quantile for an already-sorted list."""
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, round(q * (len(sorted_vals) - 1))))
    return sorted_vals[idx]


def _windows(hours: list[int]) -> list[dict[str, int]]:
    """Merge a sorted list of hour indexes into contiguous windows."""
    if not hours:
        return []
    hours = sorted(hours)
    windows: list[dict[str, int]] = []
    start = prev = hours[0]
    for h in hours[1:]:
        if h == prev + 1:
            prev = h
            continue
        windows.append({"start_hour": start, "end_hour": prev + 1})
        start = prev = h
    windows.append({"start_hour": start, "end_hour": prev + 1})
    return windows


def _fmt_windows(windows: list[dict[str, int]]) -> str:
    parts = [f"{w['start_hour']:02d}:00-{w['end_hour']:02d}:00" for w in windows]
    return "、".join(parts) if parts else "无"


def evaluate_rules(
    periods: list[dict[str, Any]], params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """把优化后的 24h 曲线翻译成一组可执行的自动化动作（纯函数，便于单测）。

    每个动作都带：触发依据、时间窗、数量（MW/MWh）、预期效果（现算），以及
    对应的政策/论文依据 key，做到“每个自动决策都可解释、可追溯”。
    """
    cfg = {k: dict(v) for k, v in DEFAULT_RULE_PARAMS.items()}
    if params:
        for k, v in params.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    n = len(periods)
    if n == 0:
        return []
    prices = [float(p["price"]) for p in periods]
    greens = [float(p["green_ratio"]) for p in periods]
    base_flex = [float(p["baseline_flex_mw"]) for p in periods]
    opt_flex = [float(p["optimized_flex_mw"]) for p in periods]
    ps = sorted(prices)
    gs = sorted(greens)
    actions: list[dict[str, Any]] = []

    # 1) 算力追绿电：把可延迟算力挪到高绿电占比时段（VCC / 源网荷储实践）
    if cfg["follow_green"].get("enabled", True):
        hi = _quantile(gs, float(cfg["follow_green"]["high_quantile"]))
        lo = _quantile(gs, float(cfg["follow_green"]["low_quantile"]))
        boost = [i for i in range(n) if greens[i] >= hi and opt_flex[i] >= base_flex[i]]
        trim = [i for i in range(n) if greens[i] <= lo and opt_flex[i] <= base_flex[i]]
        moved = sum(max(0.0, opt_flex[i] - base_flex[i]) for i in boost)
        actions.append(
            {
                "rule": "follow_green",
                "title": "算力追绿电：可延迟任务向高绿电时段迁移",
                "basis": ["doc53", "hlr", "vcc"],
                "boost_windows": _windows(boost),
                "trim_windows": _windows(trim),
                "boost_window_text": _fmt_windows(_windows(boost)),
                "trim_window_text": _fmt_windows(_windows(trim)),
                "green_threshold_hi": round(hi, 3),
                "green_threshold_lo": round(lo, 3),
                "added_flex_mwh": round(moved, 2),
                "avg_green_in_boost": round(
                    statistics.mean([greens[i] for i in boost]) if boost else 0.0, 3
                ),
                "instruction": (
                    f"在 {_fmt_windows(_windows(boost))} 放开可延迟算力，"
                    f"{_fmt_windows(_windows(trim))} 收敛，保持日内总算力不变"
                ),
            }
        )

    # 2) 算随电动：高电价错峰、低电价放开（机制同乌兰察布源网荷储/广东算随电动）
    if cfg["follow_price"].get("enabled", True):
        phi = _quantile(ps, float(cfg["follow_price"]["high_quantile"]))
        plo = _quantile(ps, float(cfg["follow_price"]["low_quantile"]))
        out_hours = [i for i in range(n) if prices[i] >= phi and opt_flex[i] < base_flex[i]]
        in_hours = [i for i in range(n) if prices[i] <= plo and opt_flex[i] > base_flex[i]]
        avoided = 0.0
        for i in out_hours:
            avoided += (base_flex[i] - opt_flex[i]) * prices[i]
        for i in in_hours:
            avoided -= (opt_flex[i] - base_flex[i]) * prices[i]
        actions.append(
            {
                "rule": "follow_price",
                "title": "算随电动：高价时段错峰、低价时段补算",
                "basis": ["gd_follow", "ai_energy"],
                "shift_out_windows": _windows(out_hours),
                "shift_in_windows": _windows(in_hours),
                "shift_out_text": _fmt_windows(_windows(out_hours)),
                "shift_in_text": _fmt_windows(_windows(in_hours)),
                "price_hi": round(phi, 4),
                "price_lo": round(plo, 4),
                "avoided_cost_yuan": round(max(0.0, avoided), 2),
                "instruction": (
                    f"{_fmt_windows(_windows(out_hours))} 暂停/后移非紧急任务，"
                    f"{_fmt_windows(_windows(in_hours))} 集中补算"
                ),
            }
        )

    # 3) 谷充峰放：选最便宜/最贵的若干小时（源网荷储 + 峰谷套利）
    if cfg["storage_arb"].get("enabled", True):
        kc = int(cfg["storage_arb"]["charge_hours"])
        kd = int(cfg["storage_arb"]["discharge_hours"])
        power = float(cfg["storage_arb"]["power_mw"])
        rte = float(cfg["storage_arb"]["rte"])
        charge_idx = sorted(range(n), key=lambda i: prices[i])[:kc]
        dearest = sorted(range(n), key=lambda i: prices[i], reverse=True)
        discharge_idx = sorted([i for i in dearest if i not in charge_idx][:kd])
        avg_lo = statistics.mean([prices[i] for i in charge_idx]) if charge_idx else 0.0
        avg_hi = statistics.mean([prices[i] for i in discharge_idx]) if discharge_idx else 0.0
        arb = max(0.0, (avg_hi * rte - avg_lo)) * power * min(kc, kd)
        actions.append(
            {
                "rule": "storage_arb",
                "title": "储能谷充峰放：低价充电、高价放电",
                "basis": ["ai_energy", "hlr"],
                "charge_windows": _windows(sorted(charge_idx)),
                "discharge_windows": _windows(sorted(discharge_idx)),
                "charge_text": _fmt_windows(_windows(sorted(charge_idx))),
                "discharge_text": _fmt_windows(_windows(sorted(discharge_idx))),
                "charge_avg_price": round(avg_lo, 4),
                "discharge_avg_price": round(avg_hi, 4),
                "power_mw": power,
                "arbitrage_yuan": round(arb, 2),
                "instruction": (
                    f"{_fmt_windows(_windows(sorted(charge_idx)))} 充电，"
                    f"{_fmt_windows(_windows(sorted(discharge_idx)))} 放电"
                ),
            }
        )

    # 4) 需求响应待命：取负荷最高的若干小时预留可调容量（避免并列阈值选太宽）
    if cfg["dr_standby"].get("enabled", True):
        top_k = 3
        peak_hours = sorted(
            sorted(range(n), key=lambda i: float(periods[i]["optimized_total_mw"]), reverse=True)[
                :top_k
            ]
        )
        peak_max = max((float(p["optimized_total_mw"]) for p in periods), default=0.0)
        bid_mw = round(peak_max * float(cfg["dr_standby"]["bid_share"]), 2)
        actions.append(
            {
                "rule": "dr_standby",
                "title": "需求响应待命：高峰时段预留可调容量并准备申报",
                "basis": ["doc53", "ai_energy"],
                "peak_windows": _windows(peak_hours),
                "peak_text": _fmt_windows(_windows(peak_hours)),
                "peak_load_mw": round(peak_max, 2),
                "reserve_bid_mw": bid_mw,
                "instruction": (
                    f"{_fmt_windows(_windows(peak_hours))} 保持 {bid_mw} MW 可调容量，"
                    "收到邀约即可申报"
                ),
            }
        )

    # 5) 安全兜底始终作为一条“护栏动作”输出（电网只做兜底、严禁倒送）
    if cfg["safety_guard"].get("enabled", True):
        actions.append(
            {
                "rule": "safety_guard",
                "title": "安全兜底：刚性负荷优先、储能跟进、大电网最终兜底",
                "basis": ["hlr", "doc53"],
                "instruction": (
                    "任何自动动作不得削减刚性负荷、不得向公网倒送；越限自动回退到安全基线"
                ),
            }
        )
    return actions


def _stage(
    key: str, label: str, status: str, metrics: dict[str, Any], detail: str = ""
) -> dict[str, Any]:
    return {"key": key, "label": label, "status": status, "metrics": metrics, "detail": detail}


PRICE_SOURCES = ("mengxi", "shandong", "inbox", "registry")


def _resolve_domestic_price(
    price_source: str, month: int
) -> tuple[list[float] | None, str | None, str | None]:
    """返回 (24点电价元/kWh, 来源说明, 告警)。registry 表示不注入、沿用已载入/模拟。"""
    if price_source == "registry":
        return None, None, None
    if price_source == "inbox":
        series = spot_report.newest_usable()
        if series is None:
            return None, None, "现货收件箱没有可解析日报，回退已载入/模拟电价"
        label = (
            f"公开·国内:{series.province or '未知省份'}现货日报日前价"
            f"({series.date or '日期未知'},{len(series.price_yuan_kwh)}点,文件:{series.filename})"
        )
        warn = None
        prov = series.province or ""
        if prov and prov not in ("蒙西", "内蒙古", "内蒙古西部"):
            warn = (
                f"非本地区电价({prov})与蒙西绿电曲线/内蒙古碳因子跨区搭配，"
                "结果仅作算法验证，不作蒙西落地依据"
            )
        return [float(x) for x in series.price_yuan_kwh], label, warn
    if price_source == "shandong":
        try:
            dates = public_data.shandong_spot_dates()
            if not dates:
                return None, None, "山东现货数据缺失，回退到已载入/模拟电价"
            last = dates[-1]
            day = public_data.shandong_dayahead_day(last)
            prices = [float(x) for x in day["price_yuan_kwh"]]
            return (
                prices,
                f"公开·国内:山东电力现货日前真实出清价({last},{len(prices)}点)",
                "非本地区(山东)电价与蒙西绿电/内蒙古碳因子跨区搭配，结果仅作算法验证，不作蒙西落地依据",
            )
        except Exception as exc:  # pragma: no cover - defensive
            return None, None, f"山东现货载入失败({type(exc).__name__})，回退已载入/模拟电价"
    row, table_month = domestic_tariff.tariff_row_for_month(
        domestic_tariff.DEFAULT_VOLTAGE_KEY, month
    )
    px, _ = domestic_tariff.build_series(row.flat, row.energy_component, month=month, points=24)
    label = (
        f"公开·国内:蒙西工商业峰谷分时电价({row.label},{month}月,取2026年{table_month}月期表,"
        "内发改价费字〔2023〕1630号)"
    )
    return px, label, None


def run_autopilot(
    *,
    green_weight: float = 0.05,
    rule_params: dict[str, Any] | None = None,
    forecast_date: str | None = None,
    forecast_source: str | None = None,
    green_override: list[float] | None = None,
    price_source: str = "mengxi",
) -> dict[str, Any]:
    """一键跑完整条自动化闭环，返回分阶段结果、自动动作清单与 KPI。

    price_source: mengxi=蒙西官方峰谷分时（默认，国内）、shandong=山东现货日前
    真实出清价、inbox=现货收件箱最新一份日报、registry=沿用已载入数据（无则内置模拟）。
    """
    if price_source not in PRICE_SOURCES:
        raise ValueError(f"price_source 只能是 {PRICE_SOURCES}")
    run_id = uuid.uuid4().hex[:12]
    started = datetime.now(UTC).astimezone().isoformat(timespec="seconds")
    stages: list[dict[str, Any]] = []

    # 阶段1：数据接入盘点（真实/公开/模拟各多少）
    snap = registry.snapshot()
    domains = snap.get("domains", [])
    stages.append(
        _stage(
            "ingest",
            "数据接入盘点",
            "ok",
            {
                "live_count": snap.get("live_count", 0),
                "simulated_count": snap.get("simulated_count", 0),
                "domain_count": len(domains),
            },
            "；".join(
                f"{d['label']}={d['mode'].value if hasattr(d['mode'], 'value') else d['mode']}"
                for d in domains
            ),
        )
    )

    # 阶段2：联合预测（可选，缺数据/超范围时如实跳过，不编造准确率）
    fc_metrics: dict[str, Any] = {}
    fc_status = "skipped"
    fc_detail = "未指定预测日期，跳过联合预测"
    if forecast_date:
        try:
            joint = forecasting.joint_day_ahead(
                forecast_date,
                source=forecast_source or "google",
                pv_mw=60,
                wind_mw=120,
                cluster_it_mw=100,
            )
            lb = joint.get("load_backtest") or {}
            fc_metrics = {
                "load_model": joint.get("load_model"),
                "load_nmae_pct": lb.get("nmae_pct"),
                "load_day_oos_mae_mw": joint.get("load_day_oos_mae_mw"),
                "green_mode": joint.get("green_mode"),
                "green_oos_mae": joint.get("green_day_oos_mae"),
            }
            fc_status = "ok"
            fc_detail = (
                f"负荷模型 {joint.get('load_model')}；绿电模式 {joint.get('green_mode')}；"
                "准确率均由真实轨迹 walk-forward 现算"
            )
        except Exception as exc:  # pragma: no cover - defensive
            fc_status = "skipped"
            fc_detail = f"联合预测跳过：{type(exc).__name__}: {exc}"[:200]
    stages.append(_stage("forecast", "负荷-绿电联合预测", fc_status, fc_metrics, fc_detail))

    # 阶段3：日前优化（默认注入国内电价，避免用内置模拟/德国价）
    try:
        price_month = int(str(forecast_date or "")[5:7]) if forecast_date else datetime.now().month
    except ValueError:  # pragma: no cover - defensive
        price_month = datetime.now().month
    if not 1 <= price_month <= 12:
        price_month = datetime.now().month
    dom_price, price_label, price_warn = _resolve_domestic_price(price_source, price_month)
    opt = scheduler.run_day_ahead(
        green_weight=green_weight,
        green_override=green_override,
        price_override=dom_price,
        price_source_label=price_label,
    )
    m = opt["metrics"]
    stages.append(
        _stage(
            "optimize",
            "日前协同优化",
            "ok",
            {
                "baseline_cost_yuan": m["baseline_cost_yuan"],
                "optimized_cost_yuan": m["optimized_cost_yuan"],
                "savings_yuan": m["savings_yuan"],
                "savings_pct": m["savings_pct"],
                "green_share_before_pct": m["green_share_before_pct"],
                "green_share_after_pct": m["green_share_after_pct"],
                "shifted_energy_mwh": m["shifted_energy_mwh"],
            },
            (
                "电价来源："
                + str(opt.get("source"))
                + (f"；提示：{price_warn}" if price_warn else "")
            ),
        )
    )

    # 阶段4：储能充放计划（物理可行校验在 storage_strategy 内）
    periods = opt["periods"]
    load_series = [float(p["optimized_total_mw"]) for p in periods]
    price_series = [float(p["price"]) for p in periods]
    st_status, st_metrics, st_detail = "ok", {}, ""
    storage_plan: dict[str, Any] = {}
    try:
        sp = build_storage_plan(
            load_series,
            price_yuan_kwh=price_series,
            power_mw=float((rule_params or {}).get("storage_arb", {}).get("power_mw", 10.0)),
            capacity_mwh=float(
                (rule_params or {}).get("storage_arb", {}).get("capacity_mwh", 40.0)
            ),
        )
        storage_plan = sp
        st_metrics = {
            k: v for k, v in sp.items() if isinstance(v, (int, float)) and not isinstance(v, bool)
        }
        st_detail = "已生成物理可行的 24h 充放计划（功率/SOC/防逆流逐时段卡约束）"
    except Exception as exc:  # pragma: no cover - defensive
        st_status = "skipped"
        st_detail = f"储能计划跳过：{type(exc).__name__}: {exc}"[:200]
    stages.append(_stage("storage", "储能充放策略", st_status, st_metrics, st_detail))

    # 阶段5：安全边界校验（防倒送 + SLA 守恒 + 储能约束）
    renewable_series = [float(p["green_ratio"]) * float(p["optimized_total_mw"]) for p in periods]
    safety_plan: dict[str, Any] = {
        "storage": {
            "soc_series_pct": storage_plan.get("soc_series_pct"),
            "charge_mw": storage_plan.get("charge_mw"),
            "discharge_mw": storage_plan.get("discharge_mw"),
            "rated_power_mw": storage_plan.get("power_mw"),
            "local_load_mw": load_series,
        },
        "grid": {"renewable_mw": renewable_series, "load_mw": load_series},
        "sla": {
            "baseline_flex_mw": [float(p["baseline_flex_mw"]) for p in periods],
            "optimized_flex_mw": [float(p["optimized_flex_mw"]) for p in periods],
        },
    }
    verdict = review_plan(safety_plan)
    checks = verdict.get("checks", [])
    counts = verdict.get("counts") or {}
    n_pass = int(counts.get("pass", 0)) or sum(1 for c in checks if c.get("level") == "pass")
    n_warn = int(counts.get("warn", 0)) or sum(1 for c in checks if c.get("level") == "warn")
    n_fail = int(counts.get("fail", 0)) or sum(
        1 for c in checks if c.get("level") in ("fail", "block")
    )
    stages.append(
        _stage(
            "safety",
            "安全边界校验",
            "fail" if n_fail else ("warn" if n_warn else "ok"),
            {"pass": n_pass, "warn": n_warn, "fail": n_fail, "verdict": verdict.get("verdict")},
            "刚性负荷不倒减、储能 SoC 区间、防倒送、SLA 截止时间",
        )
    )

    # 阶段6：规则引擎生成自动动作
    actions = evaluate_rules(periods, rule_params)
    stages.append(
        _stage(
            "rules",
            "规则引擎生成自动指令",
            "ok",
            {"action_count": len(actions)},
            "算力追绿电/算随电动/谷充峰放/需求响应待命/安全兜底",
        )
    )

    kpis = {
        "savings_yuan": m["savings_yuan"],
        "savings_pct": m["savings_pct"],
        "green_share_after_pct": m["green_share_after_pct"],
        "green_share_lift_pp": round(m["green_share_after_pct"] - m["green_share_before_pct"], 2),
        "shifted_energy_mwh": m["shifted_energy_mwh"],
        "action_count": len(actions),
        "safety_verdict": verdict.get("verdict"),
    }
    run = {
        "run_id": run_id,
        "started_at": started,
        "price_source": price_source,
        "price_source_zh": price_label or "沿用已载入数据/内置模拟",
        "stages": stages,
        "actions": actions,
        "kpis": kpis,
        "policy_basis": POLICY_BASIS,
        "rule_params": {
            k: (dict(v) if isinstance(v, dict) else v) for k, v in (rule_params or {}).items()
        },
        "periods": periods,
    }
    _RUNS.insert(0, run)
    del _RUNS[_RUN_HISTORY_MAX:]
    return run


def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Return recent runs without the heavy hourly periods payload."""
    out: list[dict[str, Any]] = []
    for r in _RUNS[: max(1, min(limit, _RUN_HISTORY_MAX))]:
        out.append({k: v for k, v in r.items() if k != "periods"})
    return out


def get_run(run_id: str) -> dict[str, Any] | None:
    for r in _RUNS:
        if r["run_id"] == run_id:
            return r
    return None


def run_to_markdown(run: dict[str, Any]) -> str:
    """Render a run as a Feishu-friendly Markdown brief."""
    k = run["kpis"]
    lines = [
        f"# GreenGrid 自动驾驶运行报告 {run['run_id']}",
        f"时间：{run['started_at']}",
        "",
        f"- 优化日省：{k['savings_yuan']:.0f} 元（{k['savings_pct']}%）",
        f"- 优化后绿电消纳：{k['green_share_after_pct']}%（提升 "
        f"{k['green_share_lift_pp']} 个百分点）",
        f"- 跨时迁移电量：{k['shifted_energy_mwh']} MWh",
        f"- 安全结论：{k['safety_verdict']}；生成自动动作 {k['action_count']} 条",
        "",
        "## 自动执行指令",
    ]
    for a in run["actions"]:
        lines.append(f"- **{a['title']}**：{a['instruction']}")
    return "\n".join(lines)
