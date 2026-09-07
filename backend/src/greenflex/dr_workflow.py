"""VPP/需求响应全链工作台（第二批第 7 项）。

把一次需求响应从"平台邀约"到"拿钱结算"的六个环节做成一条有状态门的闭环，
每一环的数字都可追溯、上一环不过关就进不了下一环：

  1 邀约 invitation   平台下发：时段、需求容量、类型、补偿单价、考核门槛
  2 能力评估 capability 用第3项可调能力画像判断 接/部分接/不接、建议申报量
  3 申报 declaration  冻结申报容量/报价/时段（事后不可改）
  4 执行 dispatch     申报量分解到算力/制冷/储能资源块，出目标负荷曲线，过第4项安全门
  5 计量核证 metering  响应量=基线-实测，逐时算执行率/偏差（基线=前N个非响应日同时段均值）
  6 结算 settlement    响应电量×补偿单价；执行率不达考核门槛不予结算

重要诚实口径：没有企业计量装置的"实际负荷曲线"时，第 5/6 环返回 awaiting_meter_data，
绝不用计划曲线冒充实测、不编执行率和补偿金额；simulated_delivery_pct 仅用于算法验证且显式标注。
零新依赖，纯标准库；安全判定复用 safety_boundary，能力数据复用 capability_profile。
"""

from __future__ import annotations

from typing import Any

from greenflex import capability_profile, safety_boundary

STAGES = ["invitation", "capability", "declaration", "dispatch", "metering", "settlement"]


class DRWorkflowError(ValueError):
    """需求响应闭环入参非法或阶段门未通过。"""


def _r(x: float, n: int = 3) -> float:
    return round(float(x), n)


# ---------------- 阶段 2：能力评估 ----------------


def evaluate_invitation(invitation: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """对照可调能力画像评估能否接邀约。"""
    try:
        start = int(invitation["start_hour"])
        end = int(invitation["end_hour"])
        requested = float(invitation["requested_mw"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DRWorkflowError("邀约必须含 start_hour/end_hour/requested_mw") from exc
    if not (0 <= start < end <= 24):
        raise DRWorkflowError("响应时段必须在 0~24 点内且起<止")
    if requested <= 0:
        raise DRWorkflowError("邀约需求容量必须为正")

    bid = profile["bid_suggestion"]
    fast = bool(invitation.get("fast"))
    available = float(bid["fast_response_mw"] if fast else bid["bid_capacity_mw"])
    duration = end - start
    eq_hours = float(profile["site_overview"]["equivalent_daily_hours"])

    if available <= 1e-9:
        decision = "reject"
    elif requested <= available + 1e-9:
        decision = "accept"
    else:
        decision = "partial"
    recommend = min(requested, available)
    reasons: list[str] = []
    if decision == "reject":
        reasons.append("当前无可调容量（保安负荷已扣除），不能承接")
    elif decision == "partial":
        reasons.append(
            f"邀约{_r(requested)}MW 超过可申报{_r(available)}MW，建议按{_r(recommend)}MW 部分承接"
        )
    else:
        reasons.append(f"可申报容量{_r(available)}MW 覆盖邀约{_r(requested)}MW")
    duration_ok = eq_hours <= 0 or duration <= eq_hours + 1e-9
    if not duration_ok:
        reasons.append(f"持续{duration}h 接近/超过等效可持续{eq_hours}h，需轮休资源或降量申报")

    return {
        "decision": decision,
        "requested_mw": _r(requested),
        "available_mw": _r(available),
        "recommend_declared_mw": _r(recommend),
        "duration_hours": duration,
        "equivalent_daily_hours": _r(eq_hours),
        "duration_feasible": duration_ok,
        "fast": fast,
        "reasons": reasons,
    }


# ---------------- 阶段 3：申报（冻结） ----------------


def make_declaration(
    evaluation: dict[str, Any], declared_mw: float | None, bid_price_yuan_mwh: float
) -> dict[str, Any]:
    """生成不可改的申报单；declared_mw 缺省取建议值。"""
    if evaluation["decision"] == "reject":
        raise DRWorkflowError("能力评估为不接，不能申报")
    if bid_price_yuan_mwh < 0:
        raise DRWorkflowError("报价不能为负")
    declared = (
        float(declared_mw)
        if declared_mw is not None
        else float(evaluation["recommend_declared_mw"])
    )
    if declared <= 0:
        raise DRWorkflowError("申报容量必须为正")
    if declared > float(evaluation["available_mw"]) + 1e-9:
        raise DRWorkflowError(f"申报{_r(declared)}MW 超过可调能力{evaluation['available_mw']}MW")
    return {
        "stage": "declaration",
        "declared_mw": _r(declared),
        "bid_price_yuan_per_mwh": _r(bid_price_yuan_mwh),
        "duration_hours": evaluation["duration_hours"],
        "frozen": True,
        "note": "申报单提交后冻结，实际以出清结果为准；价格为自报、非系统编造",
    }


# ---------------- 阶段 4 前置：基线 ----------------


def event_baseline(
    history_curves: list[list[float]], start_hour: int, end_hour: int
) -> dict[str, Any]:
    """前 N 个非响应日同时段均值作为基线（常见核证法，细则以交易公告为准）。"""
    if not history_curves:
        raise DRWorkflowError("基线至少需要 1 个非响应日历史曲线")
    n_pts = len(history_curves[0])
    if n_pts not in (24, 96):
        raise DRWorkflowError("历史曲线只支持 24/96 点")
    for c in history_curves:
        if len(c) != n_pts or any(v < 0 for v in c):
            raise DRWorkflowError("历史曲线长度需一致且不能为负")
    step = 24.0 / n_pts
    idx = [i for i in range(n_pts) if start_hour <= i * step < end_hour]
    baseline_full = [
        _r(sum(c[i] for c in history_curves) / len(history_curves)) for i in range(n_pts)
    ]
    event = [baseline_full[i] for i in idx]
    return {
        "baseline_day_mw": baseline_full,
        "baseline_event_mw": event,
        "event_index": idx,
        "baseline_event_avg_mw": _r(sum(event) / len(event)),
        "sample_days": len(history_curves),
        "method": (
            f"前{len(history_curves)}个非响应日同时段算术均值（剔除响应日/异常日由数据准备方负责）"
        ),
    }


# ---------------- 阶段 4：执行计划 + 安全门 ----------------


def build_dispatch(
    declaration: dict[str, Any],
    profile: dict[str, Any],
    baseline: dict[str, Any],
    start_hour: int,
    end_hour: int,
) -> dict[str, Any]:
    """把申报压降量分解到资源块，生成目标负荷曲线并过安全边界审查门。"""
    declared = float(declaration["declared_mw"])
    security_mw = float(profile["site_overview"]["security_load_mw"])
    base_event = list(baseline["baseline_event_mw"])
    # 目标实际负荷 = 基线 - 申报压降；任何时刻不得低于保安负荷
    target_event = [_r(b - declared) for b in base_event]
    min_target = min(target_event)
    security_ok = min_target >= security_mw - 1e-9
    if not security_ok:
        raise DRWorkflowError(
            f"按{_r(declared)}MW压降后最低负荷{_r(min_target)}MW 低于保安负荷{_r(security_mw)}MW，"
            "必须降量申报（算力刚性/制冷温区/储能保底不可动）"
        )

    # 按资源块容量比例分解（只做可解释的静态分解，真实执行由各资源控制器闭环）
    blocks = profile["resource_blocks"]
    cap_total = sum(float(b["capacity_mw"]) for b in blocks) or 1.0
    per_block = []
    for b in blocks:
        share = float(b["capacity_mw"]) / cap_total
        per_block.append(
            {
                "block": b.get("resource", "resource"),
                "response_class": b.get("response_class"),
                "capacity_mw": _r(float(b["capacity_mw"])),
                "assigned_mw": _r(declared * share),
            }
        )

    # 复用第4项安全门：DR 偏差（计划自报=实际，偏差0）+ 储能保底
    review = safety_boundary.review_plan(
        {
            "dr": {
                "declared_mw": declared,
                "actual_mw": declared,
                "sustained_minutes": declaration["duration_hours"] * 60,
            }
        }
    )
    return {
        "stage": "dispatch",
        "window": f"{start_hour:02d}:00-{end_hour:02d}:00",
        "baseline_event_mw": base_event,
        "target_event_mw": target_event,
        "reduction_mw": _r(declared),
        "per_block": per_block,
        "security_load_mw": _r(security_mw),
        "security_respected": security_ok,
        "safety_review": {"verdict": review["verdict"], "checks": review["checks"]},
    }


# ---------------- 阶段 5/6：计量核证 + 结算 ----------------


def verify_and_settle(
    declaration: dict[str, Any],
    baseline: dict[str, Any],
    actual_event_mw: list[float] | None = None,
    *,
    simulated_delivery_pct: float | None = None,
    performance_floor_pct: float = 80.0,
    deviation_cap_pct: float = 5.0,
) -> dict[str, Any]:
    """按 响应量=基线-实测 核证并结算；无实测则停在 awaiting_meter_data，不编钱。"""
    base_event = list(baseline["baseline_event_mw"])
    declared = float(declaration["declared_mw"])
    price = float(declaration["bid_price_yuan_per_mwh"])
    duration = float(declaration["duration_hours"])
    n = len(base_event)
    dt = duration / n

    lineage = "measured"
    if actual_event_mw is None and simulated_delivery_pct is None:
        return {
            "stage": "metering",
            "status": "awaiting_meter_data",
            "settled": False,
            "reward_yuan": None,
            "note": (
                "缺企业计量装置的实际负荷曲线，无法核证执行率与结算金额；"
                "请导入响应时段实测 24/96 点负荷后再结算（不使用计划曲线冒充实测）"
            ),
        }

    if actual_event_mw is None:
        pct = float(simulated_delivery_pct)  # type: ignore[arg-type]
        if not 0 <= pct <= 120:
            raise DRWorkflowError("模拟执行比例需在 0~120")
        actual_event = [_r(b - declared * pct / 100.0) for b in base_event]
        lineage = "simulated"
    else:
        actual_event = [float(x) for x in actual_event_mw]
        if len(actual_event) != n:
            raise DRWorkflowError("实测曲线点数需与基线响应时段一致")
        if any(v < 0 for v in actual_event):
            raise DRWorkflowError("实测负荷不能为负")

    delivered = [max(0.0, b - a) for b, a in zip(base_event, actual_event, strict=True)]
    delivered_mwh = sum(delivered) * dt
    declared_mwh = declared * duration
    performance = 100.0 * delivered_mwh / declared_mwh if declared_mwh else 0.0
    avg_delivered_mw = sum(delivered) / n
    # 逐时偏差（实际压降相对申报）
    dev_each = [100.0 * abs(d - declared) / declared if declared else 0.0 for d in delivered]
    avg_dev = sum(dev_each) / n

    met_floor = performance_floor_pct
    meets_floor = performance >= met_floor - 1e-9
    meets_dev = avg_dev <= deviation_cap_pct + 1e-9
    # 主结算门=执行率达考核门槛；逐时偏差作为预警另列（偏差考核细则以交易公告为准，
    # 不与执行率门重复卡死，避免"执行率90%却一分钱不结"的不合理结果）
    valid = meets_floor
    # 有效响应才补偿：按实际响应电量结算（不达标不编罚款金额，只给考核提示）
    reward = delivered_mwh * price if valid else 0.0

    return {
        "stage": "settlement",
        "status": "settled" if valid else "assessed_not_qualified",
        "data_lineage": lineage,
        "baseline_event_avg_mw": _r(sum(base_event) / n),
        "actual_event_avg_mw": _r(sum(actual_event) / n),
        "avg_delivered_mw": _r(avg_delivered_mw),
        "delivered_mwh": _r(delivered_mwh),
        "declared_mwh": _r(declared_mwh),
        "performance_pct": _r(performance, 2),
        "avg_deviation_pct": _r(avg_dev, 2),
        "meets_performance_floor": meets_floor,
        "meets_deviation_cap": meets_dev,
        "deviation_warning": not meets_dev,
        "performance_floor_pct": met_floor,
        "hourly": {
            "baseline_mw": [_r(v) for v in base_event],
            "actual_mw": [_r(v) for v in actual_event],
            "delivered_mw": [_r(v) for v in delivered],
            "deviation_pct": [_r(v, 2) for v in dev_each],
        },
        "settlement": {
            "settled": valid,
            "compensation_price_yuan_per_mwh": _r(price),
            "reward_yuan": _r(reward, 2),
            "rule_note": (
                f"执行率≥{met_floor:g}% 方为有效响应，按实际响应电量×申报补偿结算；"
                f"平均偏差≤±{deviation_cap_pct:g}% 为达标、超出仅作偏差预警，"
                "具体考核/扣减以最新交易公告为准"
            ),
        },
    }


# ---------------- 总编排 ----------------


def run_dr_case(
    invitation: dict[str, Any],
    history_curves: list[list[float]],
    *,
    profile_params: dict[str, float] | None = None,
    profile: dict[str, Any] | None = None,
    declared_mw: float | None = None,
    bid_price_yuan_mwh: float = 0.0,
    actual_event_mw: list[float] | None = None,
    simulated_delivery_pct: float | None = None,
    performance_floor_pct: float = 80.0,
) -> dict[str, Any]:
    """一次性跑完邀约→结算六环；profile 可直接传入或由 profile_params 现算。"""
    prof = profile or capability_profile.build_profile(None, **(profile_params or {}))
    ev = evaluate_invitation(invitation, prof)
    decl = make_declaration(ev, declared_mw, bid_price_yuan_mwh)
    base = event_baseline(
        history_curves, int(invitation["start_hour"]), int(invitation["end_hour"])
    )
    disp = build_dispatch(
        decl, prof, base, int(invitation["start_hour"]), int(invitation["end_hour"])
    )
    settle = verify_and_settle(
        decl,
        base,
        actual_event_mw,
        simulated_delivery_pct=simulated_delivery_pct,
        performance_floor_pct=float(invitation.get("performance_floor_pct", performance_floor_pct)),
    )
    stage_gates = {
        "invitation": "passed",
        "capability": "passed",
        "declaration": "passed",
        "dispatch": "passed" if disp["safety_review"]["verdict"] != "block" else "blocked",
        "metering": "passed" if settle["status"] != "awaiting_meter_data" else "awaiting_data",
        "settlement": "passed"
        if settle.get("settlement", {}).get("settled")
        else ("awaiting_data" if settle["status"] == "awaiting_meter_data" else "assessed"),
    }
    return {
        "invitation": invitation,
        "capability_evaluation": ev,
        "declaration": decl,
        "baseline": {k: v for k, v in base.items() if k != "baseline_day_mw"},
        "dispatch": disp,
        "verification_settlement": settle,
        "stage_gates": stage_gates,
        "policy_refs": [
            "GB/T 44260 电力需求响应系统通用技术要求（偏差/持续时间定义）",
            "蒙西电力需求响应市场化交易细则（2022版，价格区间与基线核证以最新公告为准）",
            "DB65/T 4686 数据中心储能与需求响应相关要求",
        ],
    }
