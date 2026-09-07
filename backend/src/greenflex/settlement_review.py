"""真实结算复盘（第二批第 8 项）。

把"系统事前算的账"和"企业电费结算单/计量装置事后给的真账"逐月对一遍，回答三个问题：

1. 账单对账：每个电费科目（峰平谷电量电费、基本电费、力调电费、绿电/绿证、
   需求响应补偿、基金附加）系统预估多少、账单实收多少、差多少、是否超阈值；
2. 优化复盘：优化器事前承诺省多少钱，用计量曲线事后重算实际省了多少，兑现率多少；
3. DR 复盘：第 7 项核证应得补偿与账单实际到账补偿是否一致。

诚实原则（与全项目一致）：
* 企业账单/计量数据缺失时，对应部分状态为 awaiting_*，绝不编造实收金额；
* 只有 demo_review() 会用公开数据造一份**明确标注 simulated_demo** 的示例账单，
  仅用于演示流程，不能当企业战绩；
* 阈值、科目口径以企业供用电合同与最新电价/交易规则为准，本模块只给结构化对账框架。
"""

from __future__ import annotations

from typing import Any

# 两部制工商业用户电费结算单的标准科目分类
CATEGORIES: list[tuple[str, str]] = [
    ("energy_charge", "电量电费（尖/峰/平/谷分时）"),
    ("demand_charge", "基本电费（按变压器容量或最大需量）"),
    ("power_factor_charge", "功率因数调整电费（力调电费，可正可负）"),
    ("green_trade", "绿电/绿证交易"),
    ("dr_compensation", "需求响应补偿"),
    ("surcharge", "政府基金及附加"),
    ("other", "其他"),
]
CATEGORY_ZH: dict[str, str] = dict(CATEGORIES)

TEMPLATE_HEADERS = [
    "category",
    "category_zh",
    "item",
    "system_estimate_yuan",
    "bill_amount_yuan",
    "note",
]
# 给企业的空白结算单模板科目（金额留空，企业按当月账单抄录）
TEMPLATE_ITEMS: list[tuple[str, str]] = [
    ("energy_charge", "尖峰电量电费"),
    ("energy_charge", "高峰电量电费"),
    ("energy_charge", "平段电量电费"),
    ("energy_charge", "低谷电量电费"),
    ("demand_charge", "基本电费"),
    ("power_factor_charge", "力调电费（奖励为负、惩罚为正）"),
    ("green_trade", "绿电交易电费"),
    ("green_trade", "绿证费用"),
    ("dr_compensation", "需求响应补偿"),
    ("surcharge", "政府基金及附加"),
    ("other", "其他"),
]


class SettlementReviewError(ValueError):
    """结算复盘输入不合法。"""


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise SettlementReviewError(f"金额必须是数字，收到：{value!r}") from exc


def template_csv() -> str:
    """生成给企业填的结算单 CSV 文本（UTF-8）。"""
    lines = [",".join(TEMPLATE_HEADERS)]
    for cat, item in TEMPLATE_ITEMS:
        lines.append(f"{cat},{CATEGORY_ZH[cat]},{item},,,")
    return "\n".join(lines) + "\n"


def template_payload() -> dict[str, Any]:
    return {
        "headers": TEMPLATE_HEADERS,
        "categories": [{"key": k, "name_zh": v} for k, v in CATEGORIES],
        "template_items": [
            {"category": c, "category_zh": CATEGORY_ZH[c], "item": i} for c, i in TEMPLATE_ITEMS
        ],
        "template_csv": template_csv(),
        "instructions": [
            "按企业当月《电费结算单》逐科目抄录 bill_amount_yuan（账单实收，元）；",
            "system_estimate_yuan 可留空由系统事前账回填，也可手填对比值；",
            "力调电费为奖励时填负数；没有发生的科目整行留空即可；",
            "CSV 请用 UTF-8 编码（Excel：另存为 → CSV UTF-8）。",
        ],
    }


def _line_status(est: float | None, bill: float | None, tol: float) -> str:
    if est is None and bill is None:
        return "empty"
    if bill is None:
        return "awaiting_bill"  # 系统有预估、企业账单未到
    if est is None:
        return "unestimated"  # 账单有、系统事前没预估到（漏项）
    if est == 0:
        return "matched" if bill == 0 else "watch"
    pct = abs(100 * (bill - est) / est)
    if pct <= tol:
        return "matched"
    if pct <= 2 * tol:
        return "watch"
    return "mismatch"


def reconcile_statement(rows: list[dict[str, Any]], tolerance_pct: float = 3.0) -> dict[str, Any]:
    """逐科目把系统预估与账单实收对上。

    rows 每项至少含 category/item，金额键 system_estimate_yuan / bill_amount_yuan 可缺。
    """
    if tolerance_pct <= 0:
        raise SettlementReviewError("tolerance_pct 必须为正数")
    lines: list[dict[str, Any]] = []
    est_total = 0.0
    bill_total = 0.0
    common_total = 0.0  # 两边都有数、可直接相减的部分
    counts = {
        "matched": 0,
        "watch": 0,
        "mismatch": 0,
        "awaiting_bill": 0,
        "unestimated": 0,
        "empty": 0,
    }
    for raw in rows:
        cat = str(raw.get("category", "")).strip()
        item = str(raw.get("item", "")).strip()
        if not cat and not item:
            continue
        if cat not in CATEGORY_ZH:
            raise SettlementReviewError(f"未知账单科目分类：{cat!r}（{item}）")
        if not item:
            raise SettlementReviewError("账单行缺少 item 科目名称")
        est = _to_float(raw.get("system_estimate_yuan"))
        bill = _to_float(raw.get("bill_amount_yuan"))
        status = _line_status(est, bill, tolerance_pct)
        diff = None if (est is None or bill is None) else round(bill - est, 2)
        diff_pct = None
        if est is not None and bill is not None and est != 0:
            diff_pct = round(100 * (bill - est) / est, 2)
        line = {
            "category": cat,
            "category_zh": CATEGORY_ZH[cat],
            "item": item,
            "system_estimate_yuan": est,
            "bill_amount_yuan": bill,
            "diff_yuan": diff,
            "diff_pct": diff_pct,
            "status": status,
            "note": str(raw.get("note", "") or ""),
        }
        lines.append(line)
        counts[status] += 1
        if est is not None:
            est_total += est
        if bill is not None:
            bill_total += bill
        if est is not None and bill is not None:
            common_total += bill - est
    return {
        "lines": lines,
        "totals": {
            "system_estimate_yuan": round(est_total, 2),
            "bill_amount_yuan": round(bill_total, 2),
            # 只在两边都有值的科目上算净差，避免"拿预估合计跟部分账单比"的假差异
            "common_diff_yuan": round(common_total, 2),
            "line_count": len(lines),
        },
        "counts": counts,
        "tolerance_pct": tolerance_pct,
    }


def review_optimization(
    planned_savings_yuan: float | None,
    realized_savings_yuan: float | None,
    planned_energy_mwh: float | None = None,
    actual_energy_mwh: float | None = None,
    energy_tol_pct: float = 2.0,
) -> dict[str, Any]:
    """优化兑现复盘：事前承诺节省 vs 计量曲线事后重算的实际节省。

    时移类优化不改变总用电量，因此另校验总电量守恒（偏差超阈值说明模型或计量有问题）。
    """
    if planned_savings_yuan is None or realized_savings_yuan is None:
        return {"status": "awaiting_meter", "note": "缺计量曲线重算的实际节省，无法复盘兑现率"}
    if planned_savings_yuan < 0 or realized_savings_yuan < 0:
        raise SettlementReviewError("节省金额不能为负")
    rate = 100 * realized_savings_yuan / planned_savings_yuan if planned_savings_yuan else 0.0
    if rate >= 90:
        status = "realized"
    elif rate >= 60:
        status = "partial"
    else:
        status = "poor"
    energy: dict[str, Any] | None = None
    if planned_energy_mwh is not None and actual_energy_mwh is not None and planned_energy_mwh:
        e_pct = 100 * (actual_energy_mwh - planned_energy_mwh) / planned_energy_mwh
        energy = {
            "planned_mwh": round(planned_energy_mwh, 3),
            "actual_mwh": round(actual_energy_mwh, 3),
            "diff_pct": round(e_pct, 2),
            "conserved": abs(e_pct) <= energy_tol_pct,
            "tolerance_pct": energy_tol_pct,
        }
    return {
        "status": status,
        "planned_savings_yuan": round(planned_savings_yuan, 2),
        "realized_savings_yuan": round(realized_savings_yuan, 2),
        "realization_pct": round(rate, 2),
        "energy_check": energy,
        "note": {
            "realized": "实际兑现≥90%，优化策略与执行基本一致",
            "partial": "兑现60%~90%，需排查任务实际可挪比例与执行偏差",
            "poor": "兑现不足60%，事前模型显著高估，需回测修正",
        }[status],
    }


def review_dr(
    expected_reward_yuan: float | None,
    bill_reward_yuan: float | None,
    tol_pct: float = 1.0,
) -> dict[str, Any]:
    """需求响应补偿复盘：第7项核证应得 vs 账单实际到账。"""
    if expected_reward_yuan is None or bill_reward_yuan is None:
        return {"status": "awaiting_bill", "note": "缺 DR 核证金额或账单补偿行，无法对账"}
    diff = round(bill_reward_yuan - expected_reward_yuan, 2)
    pct = 100 * diff / expected_reward_yuan if expected_reward_yuan else 0.0
    status = "matched" if abs(pct) <= tol_pct else ("short" if diff < 0 else "over")
    return {
        "status": status,
        "expected_yuan": round(expected_reward_yuan, 2),
        "bill_yuan": round(bill_reward_yuan, 2),
        "diff_yuan": diff,
        "diff_pct": round(pct, 2),
        "note": {
            "matched": "到账补偿与核证一致",
            "short": "到账少于核证，核对考核扣减与出清结果",
            "over": "到账多于核证，核对是否含其他事件补偿",
        }[status],
    }


def build_review(
    statement: list[dict[str, Any]],
    *,
    optimization: dict[str, Any] | None = None,
    dr: dict[str, Any] | None = None,
    period: str | None = None,
    tolerance_pct: float = 3.0,
    lineage: str = "enterprise",
) -> dict[str, Any]:
    """汇总账单对账 + 优化兑现 + DR 到账，给出整月复盘总评。

    optimization: {planned_savings_yuan, realized_savings_yuan,
                   planned_energy_mwh?, actual_energy_mwh?}（缺键即视为待计量）
    dr: {expected_reward_yuan, bill_reward_yuan}（缺键即视为待账单）
    """
    stmt = reconcile_statement(statement, tolerance_pct=tolerance_pct)
    opt = None
    if optimization is not None:
        opt = review_optimization(
            _to_float(optimization.get("planned_savings_yuan")),
            _to_float(optimization.get("realized_savings_yuan")),
            _to_float(optimization.get("planned_energy_mwh")),
            _to_float(optimization.get("actual_energy_mwh")),
        )
    drv = None
    if dr is not None:
        drv = review_dr(
            _to_float(dr.get("expected_reward_yuan")),
            _to_float(dr.get("bill_reward_yuan")),
        )

    c = stmt["counts"]
    awaiting = (
        c["awaiting_bill"] > 0
        or (opt and opt["status"] == "awaiting_meter")
        or (drv and drv["status"] == "awaiting_bill")
    )
    has_problem = (
        c["mismatch"] > 0 or (opt and opt["status"] == "poor") or (drv and drv["status"] == "short")
    )
    if has_problem:
        verdict = "mismatch_found"
        verdict_zh = "发现需核查的差异"
    elif awaiting:
        verdict = "partial_awaiting"
        verdict_zh = "部分待企业账单/计量数据"
    else:
        verdict = "fully_reconciled"
        verdict_zh = "账账相符、全部对上"

    return {
        "period": period,
        "lineage": lineage,
        "verdict": verdict,
        "verdict_zh": verdict_zh,
        "statement": stmt,
        "optimization_review": opt,
        "dr_review": drv,
        "data_note": (
            "示例数据，仅演示复盘流程，不代表企业真实账单"
            if lineage == "simulated_demo"
            else "基于企业账单与计量数据；科目口径以供用电合同及最新规则为准"
        ),
    }


def demo_review() -> dict[str, Any]:
    """用项目已有公开数据跑通一遍月度复盘（明确标注 simulated_demo）。

    流程：Google 集群第201天负荷 × 蒙西220kV 4月峰谷电价 → 优化器算事前节省；
    按30天折算月度科目，再造一份带小额差异的"模拟账单"演示对账。
    """
    from greenflex import domestic_tariff, dr_workflow, public_data, scheduler

    load = [float(x) for x in public_data.workload_day("google", 200, 100)["total_mw"]]
    prices, _ = domestic_tariff.build_series(0.451125, month=4, points=24)
    rigid = [round(v * 0.85, 4) for v in load]
    flex = [round(v * 0.15, 4) for v in load]
    green = list(
        public_data.green_curve("2025-06-21", pv_mw=60, wind_mw=120, local_load_mw=200)[
            "green_ratio"
        ]
    )
    opt = scheduler.optimize_day_ahead(
        scheduler.OptimizationInput(
            prices=prices,
            rigid_mw=rigid,
            baseline_flex_mw=flex,
            green_ratio=green,
            period_minutes=60.0,
            labels=[f"{h:02d}:00" for h in range(24)],
        )
    )
    m = opt["metrics"]
    days = 30
    energy_est = round(m["optimized_cost_yuan"] * days, 2)  # 月度电量电费（优化后）
    energy_bill = round(energy_est * 1.011, 2)  # 模拟账单比预估高 1.1%（阈值内）
    demand_est = round(m["peak_after_mw"] * 1000 * 38, 2)  # 38 元/kW·月
    demand_bill = round(demand_est * 0.985, 2)  # 模拟 -1.5%
    # DR：18-20 点 5MW、模拟执行95%，单次核证补偿，按当月4次事件
    hist = [public_data.workload_day("google", d, 100)["total_mw"] for d in range(195, 200)]
    dr_case = dr_workflow.run_dr_case(
        {"start_hour": 18, "end_hour": 20, "requested_mw": 5},
        hist,
        profile_params={"it_mw": 100},
        bid_price_yuan_mwh=300,
        simulated_delivery_pct=95,
    )
    per_event = dr_case["verification_settlement"]["settlement"]["reward_yuan"]
    dr_expected = round(per_event * 4, 2)
    # 月度总电量（优化后）用于政府附加估算 0.02 元/kWh
    month_energy_mwh = sum(p["optimized_total_mw"] for p in opt["periods"]) * days
    surcharge_est = round(month_energy_mwh * 1000 * 0.02, 2)
    statement = [
        {
            "category": "energy_charge",
            "item": "电量电费合计（分时）",
            "system_estimate_yuan": energy_est,
            "bill_amount_yuan": energy_bill,
        },
        {
            "category": "demand_charge",
            "item": "基本电费（最大需量）",
            "system_estimate_yuan": demand_est,
            "bill_amount_yuan": demand_bill,
        },
        {
            "category": "power_factor_charge",
            "item": "力调电费（功率因数奖励）",
            "system_estimate_yuan": 0,
            "bill_amount_yuan": -3150.0,
        },
        {
            "category": "dr_compensation",
            "item": "需求响应补偿（4次事件）",
            "system_estimate_yuan": dr_expected,
            "bill_amount_yuan": dr_expected,
        },
        {
            "category": "surcharge",
            "item": "政府基金及附加",
            "system_estimate_yuan": surcharge_est,
            "bill_amount_yuan": surcharge_est,
        },
        {
            "category": "green_trade",
            "item": "绿电/绿证交易",
            "system_estimate_yuan": None,
            "bill_amount_yuan": None,
        },
    ]
    planned_save = round(m["savings_yuan"] * days, 2)
    realized_save = round(planned_save * 0.94, 2)  # 计量重算兑现 94%
    planned_energy = round(sum(load) * days, 3)
    actual_energy = round(planned_energy * 1.003, 3)  # 总电量偏差 0.3%（守恒）
    return build_review(
        statement,
        optimization={
            "planned_savings_yuan": planned_save,
            "realized_savings_yuan": realized_save,
            "planned_energy_mwh": planned_energy,
            "actual_energy_mwh": actual_energy,
        },
        dr={"expected_reward_yuan": dr_expected, "bill_reward_yuan": dr_expected},
        period="模拟账期（Google轨迹+蒙西电价，30天折算）",
        lineage="simulated_demo",
    )
