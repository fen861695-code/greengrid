"""固定资产投资项目节能审查 + 碳排放评价自查（第二批第 10 项）。

面向数据中心新建/改扩建项目，在申报节能审查前做一次结构化自查：
该哪一级审、PUE 达不达强制能效标准、绿电占比达不达枢纽节点目标、要交哪些材料、
要不要同步做碳排放评价。所有门槛都带文号出处，阈值更新时只改本模块常量。

政策依据（均为现行有效，已核对原文）：
* 《固定资产投资项目节能审查和碳排放评价办法》（国家发展改革委令第31号，
  2025-07-17 公布、2025-09-01 施行，同时废止 2023 年第2号令）；
* 《数据中心能效限定值及能效等级》GB 40879-2021（2022-11-01 强制实施）：
  PUE 1级≤1.20、2级≤1.30、3级（能效限定值/准入）≤1.50；
* 《数据中心绿色低碳发展专项行动计划》（发改环资〔2024〕970号，四部门）：
  2025年底全国数据中心平均 PUE 降到 1.5 以下、整体上架率不低于 60%，
  国家枢纽节点新建数据中心绿电占比超过 80%；
* 电力折标准煤当量值系数 0.1229 kgce/kWh（GB/T 2589 综合能耗计算通则，
  31号令第八条明确审查门槛按当量值折算）。
"""

from __future__ import annotations

from typing import Any

# 电力当量值折标系数（kgce/kWh）
ELEC_TCE_PER_KWH_EQUIVALENT = 0.1229 / 1000  # kgce → tce

# 审查权限门槛（吨标准煤）
TCE_NATIONAL = 500_000
TCE_PROVINCIAL = 10_000
TCE_EXEMPT = 1_000
COAL_EXEMPT_T = 1_000

# PUE 能效等级（GB 40879-2021）
PUE_GRADE_1 = 1.20
PUE_GRADE_2 = 1.30
PUE_LIMIT = 1.50

# 970 号文目标
HUB_GREEN_SHARE_TARGET_PCT = 80.0
NATIONAL_AVG_PUE_TARGET = 1.5
RACK_RATE_TARGET_PCT = 60.0

POLICY_REFS = {
    "order31": (
        "《固定资产投资项目节能审查和碳排放评价办法》（国家发展改革委令第31号，2025-09-01施行）"
    ),
    "gb40879": "《数据中心能效限定值及能效等级》GB 40879-2021",
    "plan970": "《数据中心绿色低碳发展专项行动计划》（发改环资〔2024〕970号）",
    "gbt2589": "《综合能耗计算通则》GB/T 2589（电力当量值0.1229 kgce/kWh）",
}


class EnergyReviewError(ValueError):
    """节能审查自查输入不合法。"""


def annual_tce_from_electricity(annual_electricity_kwh: float) -> float:
    """年用电量（kWh）按当量值折算年综合能源消费量（吨标准煤）。"""
    if annual_electricity_kwh < 0:
        raise EnergyReviewError("年用电量不能为负")
    return annual_electricity_kwh * ELEC_TCE_PER_KWH_EQUIVALENT


def review_authority(annual_tce: float, annual_coal_t: float = 0.0) -> dict[str, Any]:
    """按 31 号令第八/九条判定审查层级。"""
    if annual_tce < 0 or annual_coal_t < 0:
        raise EnergyReviewError("能耗/煤炭消费量不能为负")
    if annual_tce >= TCE_NATIONAL:
        return {
            "level": "national",
            "level_zh": "国家发展改革委（重点领域动态审查机制）",
            "carbon_evaluation_required": True,
            "basis": (
                "31号令第九条：重点领域年综合能源消费量50万吨标准煤及以上由国家发展改革委实施审查"
            ),
        }
    if annual_tce >= TCE_PROVINCIAL or annual_coal_t >= TCE_PROVINCIAL:
        return {
            "level": "provincial",
            "level_zh": "省级节能审查机关",
            "carbon_evaluation_required": True,
            "basis": (
                "31号令第八条：年综合能源消费量1万吨标准煤及以上"
                "（或年煤炭1万吨及以上）由省级负责；"
                "碳排放较大项目同步开展碳排放评价"
            ),
        }
    if annual_tce < TCE_EXEMPT and annual_coal_t < COAL_EXEMPT_T:
        return {
            "level": "exempt",
            "level_zh": (
                "可不单独编制节能报告、不再单独审查（仍须按节能标准建设并在线平台报送能耗）"
            ),
            "carbon_evaluation_required": False,
            "basis": "31号令第八条：不满1000吨标准煤且年煤炭不满1000吨的项目可不单独编节能报告",
        }
    return {
        "level": "sub_provincial",
        "level_zh": "省级以下节能审查机关（具体权限由省级确定，两高项目不得下放县级）",
        "carbon_evaluation_required": False,
        "basis": "31号令第八条：其他项目权限由省级自行决定；禁止高耗能高排放项目审查权限下放至县级",
    }


def pue_grade(pue: float) -> dict[str, Any]:
    """GB 40879-2021 PUE 能效等级判定。"""
    if pue <= 0:
        raise EnergyReviewError("PUE 必须为正数")
    if pue <= PUE_GRADE_1:
        grade, verdict = "grade_1", "pass"
        zh = "能效1级（先进，PUE≤1.20）"
    elif pue <= PUE_GRADE_2:
        grade, verdict = "grade_2", "pass"
        zh = "能效2级（节能评价值，PUE≤1.30）"
    elif pue <= PUE_LIMIT:
        grade, verdict = "grade_3", "warn"
        zh = "能效3级（仅达限定值，PUE≤1.50，建议提效）"
    else:
        grade, verdict = "below_limit", "fail"
        zh = "低于强制性能效限定值（PUE>1.50），不得新建/投产"
    return {
        "grade": grade,
        "verdict": verdict,
        "grade_zh": zh,
        "basis": "GB 40879-2021：1级≤1.20、2级≤1.30、3级（限定值）≤1.50，2022-11-01强制",
    }


REPORT_MATERIALS = [
    "项目概况与分析评价依据（31号令第十二条）",
    "建设及运营方案节能降碳分析：总平面、工艺、用能设备、能源计量器具",
    "能源消费情况：年综合能耗、化石能源、煤炭、可再生能源消费量与供给保障、能源结构",
    "单位产品/增加值能耗、能效水平对标（数据中心为 PUE、单位算力能效）",
    "节能降碳措施与能源管理体系",
    "碳排放评价报告（应同步开展碳评时，结果纳入节能审查意见）",
    "投产后节能审查验收自查报告（试运行之日起6个月内验收，第二十一条）",
]


def self_check(
    *,
    annual_electricity_kwh: float,
    pue: float,
    green_share_pct: float | None = None,
    in_national_hub: bool = False,
    is_new_build: bool = True,
    rack_rate_pct: float | None = None,
    annual_coal_t: float = 0.0,
) -> dict[str, Any]:
    """节能审查+碳评一站式自查，返回逐项结论、总评、审查层级与材料清单。"""
    if annual_electricity_kwh < 0:
        raise EnergyReviewError("年用电量不能为负")
    if not 0 <= annual_coal_t:
        raise EnergyReviewError("年煤炭消费量不能为负")
    tce = annual_tce_from_electricity(annual_electricity_kwh)
    authority = review_authority(tce, annual_coal_t)
    pue_res = pue_grade(pue)

    checks: list[dict[str, Any]] = [
        {
            "key": "authority",
            "name": "审查层级",
            "value": authority["level_zh"],
            "verdict": "pass",
            "policy_ref": POLICY_REFS["order31"],
            "detail": authority["basis"],
        },
        {
            "key": "annual_tce",
            "name": "年综合能源消费量（电力当量值折标）",
            "value": f"{tce:,.1f} 吨标准煤（年用电 {annual_electricity_kwh:,.0f} kWh）",
            "verdict": "pass",
            "policy_ref": POLICY_REFS["gbt2589"],
            "detail": "审查门槛按当量值折算",
        },
        {
            "key": "pue",
            "name": "PUE 强制能效等级",
            "value": f"PUE={pue}，{pue_res['grade_zh']}",
            "verdict": pue_res["verdict"],
            "policy_ref": POLICY_REFS["gb40879"],
            "detail": pue_res["basis"],
        },
        {
            "key": "national_avg_pue",
            "name": "全国平均 PUE 目标对照",
            "value": f"PUE={pue}，目标 2025 年底全国平均降到 {NATIONAL_AVG_PUE_TARGET} 以下",
            "verdict": "pass" if pue < NATIONAL_AVG_PUE_TARGET else "warn",
            "policy_ref": POLICY_REFS["plan970"],
            "detail": "低于1.5为达标方向，枢纽节点建议按更严的地方要求执行",
        },
    ]

    if green_share_pct is not None:
        if not 0 <= green_share_pct <= 100:
            raise EnergyReviewError("绿电占比必须在 0-100 之间")
        if in_national_hub and is_new_build:
            ok = green_share_pct >= HUB_GREEN_SHARE_TARGET_PCT
            checks.append(
                {
                    "key": "hub_green",
                    "name": "国家枢纽节点新建绿电占比",
                    "value": f"{green_share_pct}%（目标 >{HUB_GREEN_SHARE_TARGET_PCT:g}%）",
                    "verdict": "pass" if ok else "warn",
                    "policy_ref": POLICY_REFS["plan970"],
                    "detail": "2025年底国家枢纽节点新建数据中心绿电占比超过80%",
                }
            )
        else:
            checks.append(
                {
                    "key": "green_growth",
                    "name": "可再生能源利用率",
                    "value": f"{green_share_pct}%（要求逐年提升、年均增长约10%）",
                    "verdict": "pass",
                    "policy_ref": POLICY_REFS["plan970"],
                    "detail": "非枢纽节点新建项目要求可再生能源利用率逐年提升",
                }
            )

    if rack_rate_pct is not None:
        checks.append(
            {
                "key": "rack_rate",
                "name": "整体上架率",
                "value": f"{rack_rate_pct}%（2025年底目标不低于{RACK_RATE_TARGET_PCT:g}%）",
                "verdict": "pass" if rack_rate_pct >= RACK_RATE_TARGET_PCT else "warn",
                "policy_ref": POLICY_REFS["plan970"],
                "detail": "全国数据中心整体上架率不低于60%",
            }
        )

    if authority["carbon_evaluation_required"]:
        checks.append(
            {
                "key": "carbon_eval",
                "name": "同步碳排放评价",
                "value": "必须同步开展碳排放评价，结果纳入节能审查意见",
                "verdict": "pass",
                "policy_ref": POLICY_REFS["order31"],
                "detail": "第十/十六条：评价项目对区域碳达峰、碳强度目标的影响及降碳措施",
            }
        )

    fail = [c for c in checks if c["verdict"] == "fail"]
    warn = [c for c in checks if c["verdict"] == "warn"]
    overall = "fail" if fail else ("warn" if warn else "pass")
    overall_zh = {
        "fail": "存在不达标硬项，不得开工/投产",
        "warn": "无硬伤但有弱项，建议补强后申报",
        "pass": "各项均满足现行要求，可按层级准备申报",
    }[overall]

    return {
        "overall": overall,
        "overall_zh": overall_zh,
        "annual_tce": round(tce, 2),
        "authority": authority,
        "checks": checks,
        "required_materials": REPORT_MATERIALS,
        "policy_refs": list(POLICY_REFS.values()),
        "reminders": [
            "节能审查意见自出具之日起2年内未开工自动失效（31号令第十九条）",
            "投产前（试运行6个月内）须节能审查验收；实际能耗或碳排高于批复10%要限期整改（第二十一/二十六条）",
            "重大变动（地点/规模/工艺/产品）须申请变更（第十八条）",
        ],
    }
