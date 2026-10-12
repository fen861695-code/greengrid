"""Electricity market data and trading analytics for AI data centers.

Region-locked to 蒙西（内蒙古西部电网，乌兰察布/和林格尔数据中心集群）。
默认电价曲线直接由 domestic_tariff 官方峰谷分时引擎生成，保证"市场看板/
优化器/自动驾驶"三处电价同一口径；外省仅出现在省间对照中。权威口径见
public_data/prices/蒙西权威数据与政策口径基线_2026-09.md。
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from greenflex import domestic_tariff

_HOURS = [f"{h:02d}:00" for h in range(24)]

# 默认电价曲线直接取官方蒙西峰谷分时引擎（220kV，大风季9月规则 + 对应大风季期表），
# 与协同优化/自动驾驶的默认电价同一来源；看板全部峰/谷/均价统计都由这条曲线现算，
# 从根上避免"曲线一个价、统计另一个价"。
_MX_ROW, _MX_TABLE_MONTH = domestic_tariff.tariff_row_for_month(
    domestic_tariff.DEFAULT_VOLTAGE_KEY, 9
)
_MX_TARIFF_CURVE, _MX_LEVELS = domestic_tariff.build_series(
    _MX_ROW.flat, _MX_ROW.energy_component, month=9, points=24
)
_MX_AVG = round(sum(_MX_TARIFF_CURVE) / len(_MX_TARIFF_CURVE), 4)
_MX_PEAK = round(max(_MX_TARIFF_CURVE), 4)
_MX_VALLEY = round(min(_MX_TARIFF_CURVE), 4)
_MX_FLAT = round(_MX_ROW.flat, 4)
_MX_SPREAD = round(_MX_PEAK - _MX_VALLEY, 4)
_MX_PEAK_HOUR = _HOURS[_MX_TARIFF_CURVE.index(max(_MX_TARIFF_CURVE))]
_MX_VALLEY_HOUR = _HOURS[_MX_TARIFF_CURVE.index(min(_MX_TARIFF_CURVE))]
_MX_SPREAD_RATE = round(_MX_SPREAD / _MX_VALLEY * 100, 1)

# ---------------------------------------------------------------------------
# Market overview
# ---------------------------------------------------------------------------

MARKET_OVERVIEW = {
    "date": "2026-09-11",
    "province": "蒙西",
    "region_full": "内蒙古西部电网（乌兰察布/和林格尔数据中心集群）",
    # 下列分时价为工商业代理购电峰谷电价（220kV，官方表口径），非现货出清价
    "price_basis": "工商业代理购电峰谷分时(220kV,官方表口径,非现货出清价)",
    "day_ahead_avg": _MX_AVG,
    "day_ahead_change": 0.0,
    "peak_price": _MX_PEAK,
    "valley_price": _MX_VALLEY,
    "spread": _MX_SPREAD,
    "green_cert_price": 7.76,
    "green_cert_change": 0.0,
    "green_premium": 0.0277,
    "long_term_price": 0.350,
    "annual_contract_price": 0.2829,
    "data_center_delivered": "0.33-0.36",
    "spot_settlement_2025": "火电0.3585/风电0.1624/光伏0.1848 元/kWh",
}

# 蒙西为主地区（置顶）；其余省份仅作省间对照，不与蒙西绿电/碳/优化混用
PROVINCES = [
    {
        "name": "蒙西",
        "da_max": _MX_PEAK,
        "da_min": _MX_VALLEY,
        "rt_max": _MX_PEAK,
        "rt_min": _MX_VALLEY,
        "avg": _MX_AVG,
    },
    {
        "name": "广东",
        "da_max": 0.438,
        "da_min": 0.338,
        "rt_max": 0.458,
        "rt_min": 0.349,
        "avg": 0.388,
    },
    {
        "name": "山东",
        "da_max": 0.523,
        "da_min": 0.194,
        "rt_max": 0.510,
        "rt_min": 0.176,
        "avg": 0.358,
    },
    {
        "name": "山西",
        "da_max": 0.399,
        "da_min": 0.248,
        "rt_max": 0.497,
        "rt_min": 0.261,
        "avg": 0.324,
    },
    {
        "name": "陕西",
        "da_max": 0.343,
        "da_min": 0.079,
        "rt_max": 0.296,
        "rt_min": 0.088,
        "avg": 0.210,
    },
    {
        "name": "辽宁",
        "da_max": 0.403,
        "da_min": -0.016,
        "rt_max": 0.463,
        "rt_min": -0.067,
        "avg": 0.195,
    },
    {
        "name": "江苏",
        "da_max": 0.388,
        "da_min": 0.284,
        "rt_max": 0.385,
        "rt_min": 0.293,
        "avg": 0.336,
    },
    {
        "name": "安徽",
        "da_max": 0.311,
        "da_min": 0.198,
        "rt_max": 0.336,
        "rt_min": 0.220,
        "avg": 0.254,
    },
]

POLICIES = [
    {
        "tag": "42号令",
        "tag_color": "#ef4444",
        "title": "《可再生能源消费最低比重目标和可再生能源电力消纳责任权重制度实施办法》正式施行",
        "desc": "2026年8月1日起，数据中心等五大重点用能行业须完成可再生能源消费最低比重，绿证为唯一核算凭证，未达标将被约谈通报并纳入信用记录。",
        "date": "2026-08-01",
    },
    {
        "tag": "绿电直连",
        "tag_color": "#10b981",
        "title": "688号文：多用户绿电直连政策落地",
        "desc": "国家发改委、能源局印发通知，绿电直连从一对一拓展至一对多，多个数据中心可共享专线直连新能源电站，降低用电成本并实现绿电溯源。",
        "date": "2026-05-20",
    },
    {
        "tag": "需求响应",
        "tag_color": "#f59e0b",
        "title": "蒙西需求侧响应细则：日前0.10-1.50元/kWh、紧急容量最高3元",
        "desc": "内蒙古电力多边交易市场需求侧响应：日前DR申报100-1500元/MWh(0.10-1.50元/kWh)；次月紧急容量DR最低申报3MW、100-3000元/MWh(上限3元/kWh)，与现货顺序衔接、独立出清。",
        "date": "2026-06-30",
    },
]

# ---------------------------------------------------------------------------
# Price data
# ---------------------------------------------------------------------------

PRICE_DAILY = {
    "hours": _HOURS,
    "price": _MX_TARIFF_CURVE,
    "levels": _MX_LEVELS,
    "contract_price": 0.350,
    "price_cap": 1.5,
    "price_floor": 0.0,
    "price_basis": "蒙西工商业代理购电峰谷分时(220kV,大风季,官方表口径;非现货出清价)",
}

PRICE_WEEKLY = {
    "dates": ["9/05", "9/06", "9/07", "9/08", "9/09", "9/10", "9/11"],
    # 同一官方峰谷分时口径下的周内示意：未接入日级现货前各日取相同官方值
    "avg_price": [_MX_AVG] * 7,
    "peak_price": [_MX_PEAK] * 7,
    "valley_price": [_MX_VALLEY] * 7,
}

PRICE_PROVINCE_COMPARE = {
    # 蒙西为官方峰谷分时(220kV)；其余为省间对照示意，不参与本地优化
    "provinces": ["蒙西", "广东", "山东", "山西"],
    "peak": [_MX_PEAK, 0.823, 0.950, 0.780],
    "flat": [round(_MX_ROW.flat, 4), 0.410, 0.380, 0.350],
    "valley": [_MX_VALLEY, 0.200, 0.175, 0.220],
}

PRICE_STATS = {
    "avg": _MX_AVG,
    "max": _MX_PEAK,
    "max_time": _MX_PEAK_HOUR,
    "min": _MX_VALLEY,
    "min_time": _MX_VALLEY_HOUR,
    "spread": _MX_SPREAD,
    "spread_rate": _MX_SPREAD_RATE,
    "negative_prob": 0.0,
    "contract_vs_spot": round(0.350 - _MX_AVG, 4),
    "note": "代理购电峰谷分时口径；现货负电价概率需接入蒙西日级现货后另行统计",
}

# ---------------------------------------------------------------------------
# Load & compute scheduling (100MW AI data center)
# ---------------------------------------------------------------------------

LOAD_STRUCTURE = [
    {"name": "在线推理（刚性）", "value": 45, "color": "#00d4ff", "desc": "不可调节，必须保电"},
    {"name": "模型训练（弹性）", "value": 30, "color": "#ff6b35", "desc": "可延迟0-8小时"},
    {"name": "数据备份/批处理", "value": 10, "color": "#f59e0b", "desc": "可延迟0-24小时"},
    {"name": "制冷系统", "value": 12, "color": "#8b5cf6", "desc": "可短时调节±30%"},
    {"name": "辅助设施", "value": 3, "color": "#64748b", "desc": "不可调节"},
]

LOAD_CURVES = {
    "hours": _HOURS,
    "original": [
        90,
        90,
        90,
        90,
        90,
        90,
        92,
        95,
        98,
        100,
        102,
        103,
        103,
        102,
        100,
        98,
        95,
        93,
        92,
        92,
        91,
        90,
        90,
        90,
    ],
    "optimized": [
        85,
        82,
        80,
        78,
        78,
        80,
        75,
        72,
        75,
        82,
        100,
        105,
        108,
        105,
        100,
        85,
        72,
        68,
        63,
        62,
        65,
        78,
        85,
        88,
    ],
    "price": PRICE_DAILY["price"],
}

LOAD_CAPACITY = {
    "max_reduction": 37,
    "reduction_duration": "2-4小时",
    "response_speed": "5分钟",
    "fill_increase": 18,
    "flexible_ratio": 43,
}

LOAD_SCHEDULE = [
    {
        "period": "00:00-06:00",
        "type": "valley",
        "price": f"{_MX_VALLEY:.3f}-{_MX_FLAT:.3f}",
        "action": "00-03谷段保持训练任务，储能充电",
        "color": "#10b981",
    },
    {
        "period": "07:00-09:00",
        "type": "flat",
        "price": f"{_MX_FLAT:.3f}-{_MX_PEAK:.3f}",
        "action": "06-07早峰逐步减少训练负荷",
        "color": "#f59e0b",
    },
    {
        "period": "10:00-14:00",
        "type": "solar",
        "price": f"{_MX_VALLEY:.3f}-{_MX_FLAT:.3f}",
        "action": "11-15谷段叠加风光大发，训练+批处理满负荷",
        "color": "#00d4ff",
    },
    {
        "period": "15:00-17:00",
        "type": "ramp",
        "price": f"{_MX_VALLEY:.3f}-{_MX_FLAT:.3f}",
        "action": "晚峰前压减训练，储能放电准备",
        "color": "#f59e0b",
    },
    {
        "period": "18:00-20:00",
        "type": "peak",
        "price": f"{_MX_PEAK:.3f}",
        "action": "晚峰时段仅保留刚性负荷+最小制冷",
        "color": "#ef4444",
    },
    {
        "period": "21:00-23:00",
        "type": "decline",
        "price": f"{_MX_FLAT:.3f}-{_MX_PEAK:.3f}",
        "action": "21点后电价回落，逐步恢复训练任务",
        "color": "#10b981",
    },
]

# ---------------------------------------------------------------------------
# Trading strategy
# ---------------------------------------------------------------------------

STRATEGY_MIX = [
    {
        "name": "年度中长期合约",
        "value": 55,
        "price": 0.350,
        "color": "#00d4ff",
        "desc": "锁定基础负荷，到户约0.33-0.36",
    },
    {"name": "月度集中竞价", "value": 20, "price": 0.340, "color": "#ff6b35", "desc": "月度调整"},
    {
        "name": "现货市场",
        "value": 15,
        "price": 0.310,
        "color": "#f59e0b",
        "desc": "灵活购电(2025出清区间)",
    },
    {
        "name": "绿电交易/直供",
        "value": 10,
        "price": 0.360,
        "color": "#10b981",
        "desc": "绿电直供约0.36元/度",
    },
]

STRATEGY_BIDDING = {
    "hours": _HOURS,
    "rigid": [
        60,
        60,
        60,
        60,
        60,
        60,
        62,
        65,
        68,
        70,
        72,
        73,
        73,
        72,
        70,
        68,
        65,
        63,
        62,
        62,
        61,
        60,
        60,
        60,
    ],
    "flexible": [
        25,
        22,
        20,
        18,
        18,
        20,
        13,
        7,
        7,
        12,
        28,
        32,
        35,
        33,
        30,
        17,
        7,
        5,
        1,
        0,
        4,
        18,
        25,
        28,
    ],
    "price": PRICE_DAILY["price"],
}

STRATEGY_REVENUE = {
    "arbitrage_daily": 52800,
    "arbitrage_desc": "37MW弹性负荷峰谷迁移",
    "dr_monthly": 444000,
    "dr_desc": "按每月4次×2h×37MW×1.5元/kWh(蒙西日前DR上限)估算",
    "green_cost_monthly": 49860,
    "green_desc": "10%绿电量×绿色电力环境价值0.0277元/kWh",
    "total_cost_per_kwh": 0.386,
    "baseline_cost_per_kwh": 0.425,
    "saving_rate": 9.2,
    "monthly_saving": 1980000,
}

# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

CONTRACTS = [
    {
        "name": "2026年度双边协商",
        "volume": 33700,
        "price": 0.350,
        "progress": 68,
        "type": "年度",
        "status": "执行中",
    },
    {
        "name": "8月集中竞价",
        "volume": 6200,
        "price": 0.340,
        "progress": 100,
        "type": "月度",
        "status": "已成交",
    },
    {
        "name": "9月集中竞价（申报中）",
        "volume": 12200,
        "price": 0.340,
        "progress": 20,
        "type": "月度",
        "status": "申报中",
    },
    {
        "name": "绿电月度挂牌",
        "volume": 1380,
        "price": 0.360,
        "progress": 100,
        "type": "绿电",
        "status": "已成交",
    },
]

CONTRACT_PROGRESS = {"signed": 75, "target": 80, "policy_floor": 45}

CONTRACT_TREND = {
    "months": ["3月", "4月", "5月", "6月", "7月", "8月"],
    "signed": [62, 65, 68, 70, 73, 75],
    "target": [70, 70, 72, 75, 78, 80],
}

# ---------------------------------------------------------------------------
# Green power compliance
# ---------------------------------------------------------------------------

GREEN_COMPLIANCE = {
    "target": 30,
    "current": 22.5,
    "gap": 7.5,
    "days_remaining": 138,
    "status": "预警",
    "annual_consumption": 61300,
    "green_volume": 13800,
    "target_volume": 18390,
}

GREEN_CHANNELS = [
    {
        "name": "绿电直连",
        "energy_price": 0.35,
        "premium": 0.03,
        "cert": "按需",
        "advantage": "价格低、可溯源",
        "scenario": "新建数据中心",
        "color": "#10b981",
    },
    {
        "name": "绿电交易",
        "energy_price": 0.360,
        "premium": 0.0277,
        "cert": "1张/千度",
        "advantage": "灵活、市场化",
        "scenario": "月度常态化采购",
        "color": "#00d4ff",
    },
    {
        "name": "绿证购买",
        "energy_price": None,
        "premium": 7.76,
        "cert": "单独购买",
        "advantage": "最快补缺口",
        "scenario": "紧急合规",
        "color": "#f59e0b",
    },
    {
        "name": "分布式光伏自发自用",
        "energy_price": 0.25,
        "premium": 0,
        "cert": "全部绿电",
        "advantage": "长期最省",
        "scenario": "有屋顶/土地",
        "color": "#8b5cf6",
    },
]

GREEN_HOLDINGS = {
    "months": [
        "1月",
        "2月",
        "3月",
        "4月",
        "5月",
        "6月",
        "7月",
        "8月",
        "9月",
        "10月",
        "11月",
        "12月",
    ],
    "signed": [820, 780, 910, 850, 980, 1020, 1150, 1200, 1250, 1280, 1300, 1350],
    "target": [1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080],
}

GREEN_ADVICE = [
    {
        "priority": "high",
        "text": "当前缺口7.5个百分点，建议8月紧急采购绿证约2.7万张（约14.7万元），确保月度合规。",
    },
    {"priority": "medium", "text": "9月起增加绿电交易月度签约比例至15%，逐步减少对绿证的依赖。"},
    {
        "priority": "low",
        "text": "长期建议推进绿电直连项目（688号文政策支持），可降低绿电采购成本约20%。",
    },
    {
        "priority": "medium",
        "text": "注意：绿证必须为考核年度内生产电量的绿证，跨年绿证不计入合规核算。",
    },
]

# ---------------------------------------------------------------------------
# Demand response
# ---------------------------------------------------------------------------

DR_CAPABILITY = {
    "capacity": 37,
    "speed": "5分钟",
    "duration": "2-4小时",
    "markets": ["蒙西需求响应", "虚拟电厂", "辅助服务调频"],
    "flexible_load": "训练任务30MW + 批处理10MW + 制冷调节3.6MW",
}

DR_PROVINCES = [
    {
        "province": "蒙西",
        "peak_comp": 1.5,
        "valley_comp": None,
        "speed": "5-30分钟",
        "status": "日前0.10-1.50元/kWh、紧急容量最高3元",
    },
    {
        "province": "广东",
        "peak_comp": 2.7,
        "valley_comp": 0.298,
        "speed": "5-30分钟",
        "status": "省间对照",
    },
    {
        "province": "上海",
        "peak_comp": 9.0,
        "valley_comp": None,
        "speed": "分钟级",
        "status": "16家数据中心已参与",
    },
    {
        "province": "广州",
        "peak_comp": 3.5,
        "valley_comp": None,
        "speed": "分钟级",
        "status": "虚拟电厂聚合",
    },
    {
        "province": "山东",
        "peak_comp": 4.0,
        "valley_comp": 0.3,
        "speed": "15分钟",
        "status": "算电协同验证完成",
    },
]

DR_HISTORY = [
    {
        "date": "2026-08-12",
        "type": "削峰",
        "period": "14:00-16:00",
        "capacity": 35,
        "price": 1.5,
        "revenue": 105000,
    },
    {
        "date": "2026-08-05",
        "type": "削峰",
        "period": "15:00-17:00",
        "capacity": 32,
        "price": 1.4,
        "revenue": 89600,
    },
    {
        "date": "2026-07-28",
        "type": "填谷",
        "period": "01:00-05:00",
        "capacity": 18,
        "price": 0.3,
        "revenue": 21600,
    },
    {
        "date": "2026-07-20",
        "type": "削峰",
        "period": "14:00-16:00",
        "capacity": 30,
        "price": 1.3,
        "revenue": 78000,
    },
    {
        "date": "2026-07-15",
        "type": "削峰",
        "period": "15:00-17:00",
        "capacity": 28,
        "price": 1.2,
        "revenue": 67200,
    },
]

# ---------------------------------------------------------------------------
# Settlement
# ---------------------------------------------------------------------------

SETTLEMENT_SUMMARY = {
    "total_cost": 26780000,
    "total_volume": 51080000,
    "cost_per_kwh": 0.524,
    "last_month_cost": 0.513,
    "change": -3.2,
}

SETTLEMENT_COMPOSITION = [
    {"name": "中长期合约电费", "value": 1467, "color": "#00d4ff"},
    {"name": "日前现货电费", "value": 297, "color": "#ff6b35"},
    {"name": "实时偏差电费", "value": 36, "color": "#f59e0b"},
    {"name": "绿电环境溢价", "value": 24, "color": "#10b981"},
    {"name": "输配电费", "value": 766, "color": "#8b5cf6"},
    {"name": "政府性基金", "value": 128, "color": "#64748b"},
    {"name": "需求响应抵扣", "value": -40, "color": "#10b981"},
]

SETTLEMENT_DAILY = {
    "dates": [
        "8/1",
        "8/2",
        "8/3",
        "8/4",
        "8/5",
        "8/6",
        "8/7",
        "8/8",
        "8/9",
        "8/10",
        "8/11",
        "8/12",
        "8/13",
        "8/14",
        "8/15",
    ],
    "cost": [82, 85, 91, 78, 76, 73, 70, 88, 95, 102, 108, 96, 88, 84, 80],
    "spot_price": [
        0.365,
        0.372,
        0.412,
        0.358,
        0.342,
        0.335,
        0.328,
        0.398,
        0.425,
        0.455,
        0.485,
        0.410,
        0.385,
        0.372,
        0.358,
    ],
}

SETTLEMENT_DETAIL = [
    {
        "date": "8/9",
        "volume": 168,
        "lt_cost": 48.2,
        "spot_cost": 9.8,
        "dev_cost": 1.2,
        "total": 80.0,
        "unit_cost": 0.476,
    },
    {
        "date": "8/10",
        "volume": 172,
        "lt_cost": 49.4,
        "spot_cost": 12.5,
        "dev_cost": 2.1,
        "total": 84.0,
        "unit_cost": 0.488,
    },
    {
        "date": "8/11",
        "volume": 175,
        "lt_cost": 50.2,
        "spot_cost": 14.8,
        "dev_cost": 3.5,
        "total": 88.0,
        "unit_cost": 0.503,
    },
    {
        "date": "8/12",
        "volume": 170,
        "lt_cost": 48.8,
        "spot_cost": 18.2,
        "dev_cost": 5.8,
        "total": 96.0,
        "unit_cost": 0.565,
    },
    {
        "date": "8/13",
        "volume": 178,
        "lt_cost": 51.0,
        "spot_cost": 22.5,
        "dev_cost": 8.2,
        "total": 108.0,
        "unit_cost": 0.607,
    },
    {
        "date": "8/14",
        "volume": 175,
        "lt_cost": 50.2,
        "spot_cost": 19.8,
        "dev_cost": 6.5,
        "total": 102.0,
        "unit_cost": 0.583,
    },
    {
        "date": "8/15",
        "volume": 170,
        "lt_cost": 48.8,
        "spot_cost": 16.5,
        "dev_cost": 4.2,
        "total": 95.0,
        "unit_cost": 0.559,
    },
]

SETTLEMENT_DEVIATION = {
    "volume": 1020000,
    "cost": 360000,
    "rate": 2.0,
    "threshold": 3.0,
    "max_daily_rate": 5.2,
    "max_daily_date": "8/13",
    "reason": "8/13突发在线推理流量增长12%，导致刚性负荷超预期",
    "suggestion": "优化负荷预测模型，引入业务流量预测因子",
}

SETTLEMENT_PNL = [
    {
        "name": "中长期合约对冲收益",
        "value": 3400000,
        "positive": True,
        "desc": "现货高于合约价时段锁定低价",
    },
    {"name": "峰谷套利收益", "value": 528000, "positive": True, "desc": "弹性负荷迁移至低价时段"},
    {"name": "需求响应净收益", "value": 400000, "positive": True, "desc": "2次削峰+1次填谷"},
    {"name": "实时偏差损失", "value": -360000, "positive": False, "desc": "实际用电超申报2%"},
    {
        "name": "绿电溢价成本",
        "value": -240000,
        "positive": False,
        "desc": "绿色电力环境价值0.0277元/kWh",
    },
]

SETTLEMENT_NET_BENEFIT = 3728000

# ---------------------------------------------------------------------------
# Workbench (trading desk)
# ---------------------------------------------------------------------------

WORKBENCH_TASKS = [
    {
        "id": "T001",
        "title": "提交8月17日日前现货申报",
        "deadline": "2026-08-16 12:00",
        "status": "urgent",
        "priority": "high",
        "category": "现货申报",
        "description": "需提交96点负荷曲线，当前为草稿状态，待主管审核",
        "assignee": "交易员-张明",
        "progress": 60,
    },
    {
        "id": "T002",
        "title": "9月月度集中竞价申报",
        "deadline": "2026-08-20 17:00",
        "status": "pending",
        "priority": "high",
        "category": "中长期",
        "description": "申报9月月度合约电量1.22亿kWh，需确认价格区间",
        "assignee": "交易主管-李华",
        "progress": 20,
    },
    {
        "id": "T003",
        "title": "8月绿电挂牌交易补购",
        "deadline": "2026-08-18 10:00",
        "status": "pending",
        "priority": "high",
        "category": "绿电交易",
        "description": "当前绿电消纳缺口7.5个百分点，需紧急补购绿证2.7万张",
        "assignee": "合规专员-王芳",
        "progress": 0,
    },
    {
        "id": "T004",
        "title": "核对8月14日日清分单",
        "deadline": "2026-08-16 18:00",
        "status": "pending",
        "priority": "medium",
        "category": "结算对账",
        "description": "D+1日核对日前与实时市场偏差费用，确认中长期合约分解电量",
        "assignee": "结算专员-赵强",
        "progress": 0,
    },
    {
        "id": "T005",
        "title": "需求响应邀约确认（8月17日）",
        "deadline": "2026-08-16 12:00",
        "status": "pending",
        "priority": "medium",
        "category": "需求响应",
        "description": "蒙西调度发布日前削峰邀约37MW/2h，补偿上限1.5元/kWh，需确认是否参与",
        "assignee": "交易员-张明",
        "progress": 0,
    },
    {
        "id": "T006",
        "title": "编写8月15日交易日报",
        "deadline": "2026-08-16 17:30",
        "status": "pending",
        "priority": "low",
        "category": "日报",
        "description": "汇总日前出清结果、实时偏差、收益情况，发送飞书群",
        "assignee": "交易员-张明",
        "progress": 0,
    },
]

WORKBENCH_MARKET_STATUS = {
    "date": "2026-08-16",
    "day_ahead_published": True,
    "day_ahead_publish_time": "14:00",
    "realtime_running": True,
    "current_hour": 20,
    "current_price": 0.612,
    "current_load": 65,
    "renewable_share": 30.0,
}

WORKBENCH_ALERTS = [
    {
        "level": "danger",
        "title": "绿电消纳缺口预警",
        "message": "当前绿电消纳比重22.5%，距30%目标缺口7.5个百分点，距年底仅剩138天",
        "time": "08:30",
    },
    {
        "level": "warning",
        "title": "日前申报截止提醒",
        "message": "8月17日日前现货申报将于12:00截止，当前申报进度60%",
        "time": "09:00",
    },
    {
        "level": "info",
        "title": "需求响应邀约",
        "message": "收到蒙西日前削峰邀约37MW/2h，补偿上限1.5元/kWh，请于12:00前确认",
        "time": "09:15",
    },
]

WORKBENCH_DEVIATION = {
    "declared": 65,
    "actual": 66.3,
    "rate": 2.0,
    "threshold": 3.0,
    "period": "19:00-20:00",
    "status": "safe",
}

WORKBENCH_SUMMARY = {
    "today_cost": 800000,
    "today_volume": 1700000,
    "today_unit_cost": 0.471,
    "month_cost": 26780000,
    "month_saving": 3728000,
    "green_ratio": 22.5,
    "dr_revenue_month": 620000,
}

WORKBENCH_DECLARATION_STATUS = {
    "date": "2026-08-17",
    "volume": 1860,
    "avg_price": 0.386,
    "estimated_cost": 718000,
    "estimated_saving": 53000,
    "status": "draft",
    "approver": "李华",
}

WORKBENCH_DAILY_REPORT = {
    "date": "2026-09-11",
    "day_ahead_avg": _MX_AVG,
    "peak_price": _MX_PEAK,
    "valley_price": _MX_VALLEY,
    "total_volume": 1700000,
    "total_cost": 800000,
    "unit_cost": 0.471,
    "arbitrage_gain": 52800,
    "deviation_cost": 42000,
    "dr_revenue": 0,
    "net_benefit": 10800,
    "green_ratio": 22.5,
    "summary": (
        f"9月11日蒙西工商业代理购电分时(220kV)：峰{_MX_PEAK:.3f}、谷{_MX_VALLEY:.3f}元/kWh，"
        f"峰谷价差{_MX_SPREAD:.3f}元。弹性负荷向谷段(00-03、11-15)迁移套利，晚峰(18-21)"
        "偏差2%产生偏差费用，净收益以优化器实际计算为准。"
    ),
}

WORKBENCH_LOGS = [
    {
        "time": "09:32:15",
        "operator": "张明",
        "action": "提交日前申报草稿",
        "detail": "申报电量1860MWh，均价0.424元/kWh(蒙西分时口径)",
        "type": "submit",
    },
    {
        "time": "09:15:03",
        "operator": "系统",
        "action": "收到需求响应邀约",
        "detail": "蒙西日前削峰邀约37MW/2h，补偿上限1.5元/kWh",
        "type": "alert",
    },
    {
        "time": "08:45:22",
        "operator": "王芳",
        "action": "更新绿电采购计划",
        "detail": "8月18日挂牌采购绿证2.7万张",
        "type": "update",
    },
    {
        "time": "08:30:00",
        "operator": "系统",
        "action": "生成日报",
        "detail": "8月15日交易日报已生成",
        "type": "system",
    },
    {
        "time": "08:00:00",
        "operator": "赵强",
        "action": "完成日清分核对",
        "detail": "8月14日偏差费用4.2万元已确认",
        "type": "check",
    },
]

# ---------------------------------------------------------------------------
# Feishu integration — 7 professional agents
# ---------------------------------------------------------------------------

FEISHU_AGENTS: list[dict[str, Any]] = [
    {
        "key": "policy",
        "name": "政策研究与试点申报专员",
        "role": "政策雷达",
        "icon": "📋",
        "desc": "政策跟踪、试点申报、补贴争取",
        "color": "#a78bfa",
        "expertise": ["42号令/688号文解读", "绿电直连政策", "试点项目申报", "补贴政策跟踪"],
    },
    {
        "key": "green",
        "name": "绿电资源开发经理",
        "role": "资源找矿人",
        "icon": "🌿",
        "desc": "绿电直连、PPA谈判、项目开发",
        "color": "#34d399",
        "expertise": ["绿电直连项目", "PPA合同谈判", "分布式光伏", "绿证采购"],
    },
    {
        "key": "efficiency",
        "name": "能效与液冷技术主管",
        "role": "技术总工",
        "icon": "❄️",
        "desc": "PUE优化、液冷选型、节能改造",
        "color": "#22d3ee",
        "expertise": ["PUE优化", "液冷技术选型", "节能改造", "制冷调度"],
    },
    {
        "key": "trading",
        "name": "电力市场交易专员",
        "role": "交易操盘手",
        "icon": "⚡",
        "desc": "现货套利、中长期、辅助服务",
        "color": "#fbbf24",
        "expertise": ["日前现货申报", "峰谷套利", "中长期合约", "需求响应竞价"],
    },
    {
        "key": "finance",
        "name": "资产证券化与融资经理",
        "role": "资本架构师",
        "icon": "💼",
        "desc": "REITs、绿色债券、项目贷款",
        "color": "#f472b6",
        "expertise": ["绿色债券", "REITs", "碳金融", "项目融资"],
    },
    {
        "key": "compute",
        "name": "算力调度与AI优化工程师",
        "role": "技术大脑",
        "icon": "🧠",
        "desc": "算电协同、AI制冷、需求响应",
        "color": "#60a5fa",
        "expertise": ["算电协同调度", "AI负荷预测", "弹性任务编排", "需求响应执行"],
    },
    {
        "key": "compliance",
        "name": "合规与ESG认证专员",
        "role": "合规守门人",
        "icon": "✅",
        "desc": "碳核算、绿证核销、ESG报告",
        "color": "#4ade80",
        "expertise": ["绿电消纳核算", "绿证核销", "碳足迹核算", "ESG报告"],
    },
]

# In-memory message stream (simulated Feishu group chat)
_feishu_lock = threading.Lock()
_feishu_messages: list[dict[str, Any]] = [
    {
        "id": "m001",
        "sender": "系统",
        "sender_type": "system",
        "content": "欢迎使用 GreenGrid 算电协同平台，7大专业智能体已就位。@对应智能体可发起提问。",
        "time": "08:00:00",
        "agent_key": None,
    },
    {
        "id": "m002",
        "sender": "电力市场交易专员",
        "sender_type": "agent",
        "content": f"今日蒙西工商业分时(220kV)：峰{_MX_PEAK:.3f}、平{_MX_FLAT:.3f}、谷{_MX_VALLEY:.3f}元/kWh，峰谷价差{_MX_SPREAD:.3f}元。11:00-15:00谷段叠加风光大发建议满跑训练，18:00-21:00峰段压减弹性负荷。",
        "time": "08:05:12",
        "agent_key": "trading",
    },
    {
        "id": "m003",
        "sender": "合规与ESG认证专员",
        "sender_type": "agent",
        "content": "⚠️ 绿电消纳预警：当前22.5%，距30%目标缺口7.5pp，距年底138天。建议8月18日挂牌补购绿证2.7万张。",
        "time": "08:10:33",
        "agent_key": "compliance",
    },
    {
        "id": "m004",
        "sender": "算力调度与AI优化工程师",
        "sender_type": "agent",
        "content": "今日可调度弹性容量37MW（训练30MW+批处理10MW+制冷调节3.6MW），响应速度5分钟。需求响应邀约已收到，建议参与。",
        "time": "08:15:20",
        "agent_key": "compute",
    },
]
_msg_counter = [4]

# Simulated agent replies based on keywords
_AGENT_REPLIES: dict[str, list[tuple[list[str], str]]] = {
    "policy": [
        (
            ["42号", "消纳", "权重", "合规"],
            "42号令要求数据中心等五大重点用能行业完成可再生能源消费最低比重，绿证为唯一核算凭证。当前贵司消纳比重22.5%，需在年底前达到30%。建议：1) 8月紧急采购绿证2.7万张；2) 9月起绿电签约比例提至15%；3) 长期推进绿电直连（688号文支持一对多）。",
        ),
        (
            ["688", "直连", "专线"],
            "688号文允许多用户绿电直连，多个数据中心可共享专线直连新能源电站。对贵司而言，可与周边数据中心联合申请，降低专线分摊成本约30-40%。绿电直连价格约0.35元/kWh+0.03元溢价，比绿电交易便宜约0.06元/度。",
        ),
        (
            ["补贴", "试点", "奖励"],
            "内蒙古准入口径：新建大型数据中心PUE严格≤1.2、有序腾退年均PUE>1.5；和林格尔集群双准入要求PUE≤1.2且绿电占比≥80%。合作方世纪互联乌兰察布示范项目PUE<1.2、绿电100%。需要我对照做准入差距评估吗？",
        ),
    ],
    "green": [
        (
            ["绿电", "采购", "买", "补购", "渠道", "划算"],
            "蒙西绿电采购渠道对比：1) 绿电直供约0.36元/度（长期最优，2026年单一/多用户绿电直连方案已落地）；2) 绿电交易/月度挂牌约0.36元/度；3) 绿证约7.76元/张(2026Q1均价，1张=1MWh，紧急补缺口)。当前缺口7.5pp，可先用绿证补购，再逐步提高绿电直供签约比例。",
        ),
        (
            ["光伏", "分布式", "自发自用"],
            "贵司100MW数据中心屋顶+空地可建约5MW分布式光伏，年发电量约600万kWh，度电成本约0.25元，投资回收期约6-7年。自发自用部分全部计为绿电，可提升消纳比重约1个百分点。需要我做详细可研吗？",
        ),
        (
            ["ppa", "合同", "签约"],
            "建议PPA签约策略（蒙西口径）：年度长协锁定55%基础负荷（到户约0.35元），月度竞价20%灵活调整（约0.34元），绿电直供/交易10%（约0.36元），现货敞口控制在15%以内。煤电基准/机制电价0.2829元可作长协锚点。",
        ),
    ],
    "efficiency": [
        (
            ["pue", "能效", "节能"],
            "贵司当前PUE约1.35，行业先进水平1.15-1.25。优化建议：1) 引入AI制冷控制可降PUE 0.05-0.08；2) 冷板式液冷改造训练集群可降PUE 0.10；3) 峰谷时段预冷储能，高峰减少冷机运行。综合改造投资约2000万，年节电约1200万kWh。",
        ),
        (
            ["液冷", "冷板", "浸没"],
            "训练集群（30MW）建议采用冷板式液冷，单机柜功率密度可从15kW提升至40kW，PUE可降至1.15-1.20。初投资增加约15%，但年节电约800万kWh，投资回收期2.5年。浸没式液冷PUE更低（1.08）但改造成本高，建议二期考虑。",
        ),
        (
            ["制冷", "空调", "温度"],
            f"制冷调度建议（蒙西分时）：11:00-15:00谷段{_MX_VALLEY:.3f}元，冷水机组满负荷蓄冷；18:00-21:00峰段{_MX_PEAK:.3f}元，靠蓄冷供冷减少冷机用电。可转移制冷负荷约3.6MW，单次峰谷节省以优化器实际结果为准。",
        ),
    ],
    "trading": [
        (
            ["购电", "比例", "结构", "长协"],
            "建议购电结构（蒙西）：年度长协锁定55%基础负荷（到户约0.35元/kWh），月度竞价20%（约0.34元），绿电直供/交易10%（约0.36元），现货敞口控制在15%以内。新负荷上线按同比例扩容，新增20MW训练负荷需相应增加年长协电量。",
        ),
        (
            ["套利", "峰谷", "赚"],
            "37MW弹性负荷峰谷迁移：日套利约5.28万元，月套利约132万元（按25个交易日）。加上需求响应月收益约21.6万元，月度合计约153.6万元。注意控制偏差率在3%以内，当前偏差率2.0%处于安全区间。",
        ),
        (
            ["申报", "策略", "明天", "日前", "96点", "曲线"],
            f"明日申报建议（蒙西分时）：谷段00-03与11-15（{_MX_VALLEY:.3f}元）满额安排弹性训练负荷；峰段18-21（{_MX_PEAK:.3f}元）仅保留刚性62-63MW暂停训练；平段（{_MX_FLAT:.3f}元）安排50%弹性。96点曲线按此分段填报，偏差控制在±3%以内，节省金额以优化器实际结果为准。",
        ),
        (
            ["电价", "价格", "行情"],
            f"今日蒙西工商业代理购电分时(220kV)：峰{_MX_PEAK:.3f}元(18-21、06-07)、平{_MX_FLAT:.3f}元、谷{_MX_VALLEY:.3f}元(00-03、11-15)，峰谷价差{_MX_SPREAD:.3f}元；数据中心综合到户0.33-0.36元。现货方面2025年出清均价火电0.3585、风电0.1624元，申报上限1.5元。11-15谷段适合跑训练，18-21峰段压减负荷。",
        ),
    ],
    "finance": [
        (
            ["绿色债券", "融资", "贷款"],
            "绿色债券利率较普通贷款低50-80bp，贵司年电费2.68亿元，绿电+节能改造投资约5000万，可发行绿色债券融资，票面利率约2.8-3.2%，年节省利息约150-200万元。需要我对接券商吗？",
        ),
        (
            ["reits", "证券化"],
            "数据中心REITs要求：运营满3年、年化分派率≥4%、PUE≤1.3。贵司PUE 1.35暂不满足，建议先做节能改造降至1.25以下。绿电占比提升也可提高ESG评级，有利于REITs估值溢价5-10%。",
        ),
        (
            ["碳交易", "碳市场", "ccer"],
            "全国碳市场当前碳价约85-95元/吨。贵司年用电量约6.1亿kWh，对应碳排放约30.5万吨。绿电消纳每提升1pp可减少约1万tCO2，对应碳资产约90万元。CCER重启后可开发分布式光伏减排项目。",
        ),
    ],
    "compute": [
        (
            ["负荷", "调度", "训练", "弹性"],
            "当前负荷结构：刚性推理45MW（不可调）、弹性训练30MW（可延迟0-8h）、批处理10MW（可延迟0-24h）、制冷12MW（可短时±30%）、辅助3MW。最大可压减37MW，填谷可增18MW。建议训练任务安排在10:00-14:00光伏窗口。",
        ),
        (
            ["需求响应", "削峰", "邀约"],
            "今日收到蒙西日前削峰邀约37MW/2h，补偿上限1.5元/kWh，单次收益上限=37×2000×1.5=11.1万元（紧急容量最高3元/kWh、最低3MW起报）。建议参与：峰段前迁移训练任务，18:00-21:00仅保留刚性负荷+最小制冷，峰段后逐步恢复。",
        ),
        (
            ["ai", "预测", "模型"],
            "建议引入业务流量预测模型优化负荷预测精度。8/13偏差率5.2%超标，原因是突发推理流量增长12%。接入业务侧QPS预测后，偏差率可控制在1.5%以内，年节省偏差费用约200万元。",
        ),
        (
            ["新增", "集群", "20mw", "扩容", "上线"],
            "新增20MW训练集群调度方案：总负荷升至120MW，其中弹性训练50MW（可延迟0-8h）。建议：1) 训练任务集中在10:00-14:00光伏低谷窗口满负荷运行；2) 18:00-20:00尖峰时段仅保留刚性45MW+最小制冷；3) 批处理10MW安排在夜间00:00-06:00（谷段0.20-0.25元）；4) 通过虚拟电厂聚合参与需求响应，新增容量可提升响应收益约60%。",
        ),
    ],
    "compliance": [
        (
            ["绿电", "消纳", "缺口", "合规"],
            "当前绿电消纳22.5%，目标30%，缺口7.5pp，距年底138天。年度用电6.13亿kWh，需绿电1.84亿kWh，已签约1.38亿kWh，缺口约4590万kWh。紧急方案：绿证2.7万张（14.7万元）；中期：9月起绿电签约提至15%。",
        ),
        (
            ["绿证", "核销", "核算"],
            "绿证核算注意：1) 必须为考核年度内生产电量的绿证，跨年绿证不计入；2) 1张绿证=1000kWh绿电；3) 绿电交易附带的绿证自动划转，无需单独购买；4) 绿证购买后需在绿证交易系统完成核销方可计入消纳。",
        ),
        (
            ["esg", "报告", "碳足迹"],
            "ESG报告建议披露：1) 绿电消纳比例及目标；2) PUE及节能进展；3) 碳排放总量及强度（tCO2/万元营收）；4) 需求响应参与次数及减碳量；5) 绿电直连/PPA签约情况。MSCI ESG评级提升可降低融资成本约30bp。",
        ),
    ],
}

_DEFAULT_REPLIES = [
    "收到，我来分析一下。建议您查看「电力交易」相关页面获取详细数据，或@对应专业智能体获取更精准的回答。",
    "好的，这个问题涉及多个方面，我已记录。您可以尝试@电力市场交易专员 或 @算力调度与AI优化工程师 获取专业建议。",
    "明白。如需实时数据，请查看工作台的实时市场状态面板。我也可以帮您推送相关告警到飞书群。",
]


def feishu_agent_reply(agent_key: str, question: str) -> str:
    """Generate a simulated reply from a professional agent, using keyword scoring."""
    q = question.lower()
    best_reply = None
    best_score = 0
    for keywords, reply in _AGENT_REPLIES.get(agent_key, []):
        score = 0
        for kw in keywords:
            if kw in question or kw in q:
                score += 2 if len(kw) >= 3 else 1
        if score > best_score:
            best_score = score
            best_reply = reply
    if best_reply:
        return best_reply
    import hashlib

    idx = int(hashlib.sha256(question.encode()).hexdigest(), 16) % len(_DEFAULT_REPLIES)
    return _DEFAULT_REPLIES[idx]


def feishu_send_message(
    sender: str, content: str, sender_type: str = "user", agent_key: str | None = None
) -> dict[str, Any]:
    """Add a message to the in-memory Feishu stream."""
    with _feishu_lock:
        _msg_counter[0] += 1
        now = datetime.now()
        msg = {
            "id": f"m{_msg_counter[0]:03d}",
            "sender": sender,
            "sender_type": sender_type,
            "content": content,
            "time": now.strftime("%H:%M:%S"),
            "agent_key": agent_key,
        }
        _feishu_messages.append(msg)
        if len(_feishu_messages) > 50:
            _feishu_messages.pop(0)
        return msg


def feishu_get_messages(limit: int = 30) -> list[dict[str, Any]]:
    """Return recent messages (newest last)."""
    with _feishu_lock:
        return list(_feishu_messages[-limit:])
