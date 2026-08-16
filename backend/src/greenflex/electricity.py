"""Electricity market data and trading analytics for AI data centers.

Ported from the suan-diantong (算电通) project. Provides simulated but
realistic Guangdong electricity spot market data for August 2026,
including prices, load, trading strategy, green power compliance,
demand response, and settlement.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Market overview
# ---------------------------------------------------------------------------

MARKET_OVERVIEW = {
    "date": "2026-08-16",
    "province": "广东",
    "day_ahead_avg": 0.388,
    "day_ahead_change": -2.3,
    "peak_price": 0.823,
    "valley_price": 0.200,
    "spread": 0.623,
    "green_cert_price": 5.43,
    "green_cert_change": 5.2,
    "green_premium": 0.046,
    "long_term_price": 0.410,
    "annual_contract_price": 0.372,
}

PROVINCES = [
    {"name": "广东", "da_max": 0.438, "da_min": 0.338, "rt_max": 0.458, "rt_min": 0.349, "avg": 0.388},
    {"name": "山东", "da_max": 0.523, "da_min": 0.194, "rt_max": 0.510, "rt_min": 0.176, "avg": 0.358},
    {"name": "山西", "da_max": 0.399, "da_min": 0.248, "rt_max": 0.497, "rt_min": 0.261, "avg": 0.324},
    {"name": "蒙西", "da_max": 0.347, "da_min": 0.200, "rt_max": 0.396, "rt_min": 0.224, "avg": 0.310},
    {"name": "陕西", "da_max": 0.343, "da_min": 0.079, "rt_max": 0.296, "rt_min": 0.088, "avg": 0.210},
    {"name": "辽宁", "da_max": 0.403, "da_min": -0.016, "rt_max": 0.463, "rt_min": -0.067, "avg": 0.195},
    {"name": "江苏", "da_max": 0.388, "da_min": 0.284, "rt_max": 0.385, "rt_min": 0.293, "avg": 0.336},
    {"name": "安徽", "da_max": 0.311, "da_min": 0.198, "rt_max": 0.336, "rt_min": 0.220, "avg": 0.254},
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
        "title": "广东2026削峰需求响应年度交易：2.7元/kWh",
        "desc": "广东电力交易中心开展2026年度需求响应交易，削峰补偿2.7元/度、填谷0.298元/度，虚拟电厂和符合条件的电力用户均可参与。",
        "date": "2026-07-25",
    },
]

# ---------------------------------------------------------------------------
# Price data
# ---------------------------------------------------------------------------

_HOURS = [f"{h:02d}:00" for h in range(24)]

PRICE_DAILY = {
    "hours": _HOURS,
    "price": [
        0.285, 0.262, 0.245, 0.238, 0.235, 0.250, 0.310, 0.385,
        0.425, 0.398, 0.310, 0.245, 0.200, 0.215, 0.278, 0.395,
        0.520, 0.680, 0.823, 0.780, 0.650, 0.480, 0.380, 0.320,
    ],
    "contract_price": 0.410,
    "price_cap": 1.25,
    "price_floor": 0.015,
}

PRICE_WEEKLY = {
    "dates": ["8/10", "8/11", "8/12", "8/13", "8/14", "8/15", "8/16"],
    "avg_price": [0.385, 0.412, 0.398, 0.356, 0.342, 0.378, 0.388],
    "peak_price": [0.720, 0.850, 0.780, 0.650, 0.620, 0.710, 0.823],
    "valley_price": [0.180, 0.195, 0.175, 0.150, 0.145, 0.165, 0.200],
}

PRICE_PROVINCE_COMPARE = {
    "provinces": ["广东", "山东", "山西", "江苏"],
    "peak": [0.823, 0.950, 0.780, 0.720],
    "flat": [0.410, 0.380, 0.350, 0.365],
    "valley": [0.200, 0.175, 0.220, 0.285],
}

PRICE_STATS = {
    "avg": 0.388,
    "max": 0.823,
    "max_time": "18:00",
    "min": 0.200,
    "min_time": "12:00",
    "spread": 0.623,
    "spread_rate": 311.5,
    "negative_prob": 8.3,
    "contract_vs_spot": -0.022,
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
        90, 90, 90, 90, 90, 90, 92, 95, 98, 100, 102, 103,
        103, 102, 100, 98, 95, 93, 92, 92, 91, 90, 90, 90,
    ],
    "optimized": [
        85, 82, 80, 78, 78, 80, 75, 72, 75, 82, 100, 105,
        108, 105, 100, 85, 72, 68, 63, 62, 65, 78, 85, 88,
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
    {"period": "00:00-06:00", "type": "valley", "price": "0.235-0.285", "action": "保持部分训练任务，储能充电", "color": "#10b981"},
    {"period": "07:00-09:00", "type": "flat", "price": "0.310-0.425", "action": "早高峰逐步减少训练负荷", "color": "#f59e0b"},
    {"period": "10:00-14:00", "type": "solar", "price": "0.200-0.310", "action": "光伏大发，全部训练+批处理满负荷运行", "color": "#00d4ff"},
    {"period": "15:00-17:00", "type": "ramp", "price": "0.395-0.680", "action": "晚高峰前压减训练，储能放电准备", "color": "#f59e0b"},
    {"period": "18:00-20:00", "type": "peak", "price": "0.650-0.823", "action": "尖峰时段仅保留刚性负荷+最小制冷", "color": "#ef4444"},
    {"period": "21:00-23:00", "type": "decline", "price": "0.320-0.480", "action": "电价回落，逐步恢复训练任务", "color": "#10b981"},
]

# ---------------------------------------------------------------------------
# Trading strategy
# ---------------------------------------------------------------------------

STRATEGY_MIX = [
    {"name": "年度中长期合约", "value": 55, "price": 0.372, "color": "#00d4ff", "desc": "锁定基础负荷"},
    {"name": "月度集中竞价", "value": 20, "price": 0.410, "color": "#ff6b35", "desc": "月度调整"},
    {"name": "现货市场", "value": 15, "price": 0.388, "color": "#f59e0b", "desc": "灵活购电"},
    {"name": "绿电交易", "value": 10, "price": 0.484, "color": "#10b981", "desc": "含环境溢价0.046"},
]

STRATEGY_BIDDING = {
    "hours": _HOURS,
    "rigid": [60, 60, 60, 60, 60, 60, 62, 65, 68, 70, 72, 73, 73, 72, 70, 68, 65, 63, 62, 62, 61, 60, 60, 60],
    "flexible": [25, 22, 20, 18, 18, 20, 13, 7, 7, 12, 28, 32, 35, 33, 30, 17, 7, 5, 1, 0, 4, 18, 25, 28],
    "price": PRICE_DAILY["price"],
}

STRATEGY_REVENUE = {
    "arbitrage_daily": 52800,
    "arbitrage_desc": "37MW弹性负荷峰谷迁移",
    "dr_monthly": 216000,
    "dr_desc": "按每月4次×2h×37MW×2.7元保守估算",
    "green_cost_monthly": 82800,
    "green_desc": "10%绿电量×环境溢价0.046元/kWh",
    "total_cost_per_kwh": 0.386,
    "baseline_cost_per_kwh": 0.425,
    "saving_rate": 9.2,
    "monthly_saving": 1980000,
}

# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

CONTRACTS = [
    {"name": "2026年度双边协商", "volume": 33700, "price": 0.372, "progress": 68, "type": "年度", "status": "执行中"},
    {"name": "8月集中竞价", "volume": 6200, "price": 0.410, "progress": 100, "type": "月度", "status": "已成交"},
    {"name": "9月集中竞价（申报中）", "volume": 12200, "price": 0.405, "progress": 20, "type": "月度", "status": "申报中"},
    {"name": "绿电月度挂牌", "volume": 1380, "price": 0.484, "progress": 100, "type": "绿电", "status": "已成交"},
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
    {"name": "绿电直连", "energy_price": 0.35, "premium": 0.03, "cert": "按需", "advantage": "价格低、可溯源", "scenario": "新建数据中心", "color": "#10b981"},
    {"name": "绿电交易", "energy_price": 0.438, "premium": 0.046, "cert": "1张/千度", "advantage": "灵活、市场化", "scenario": "月度常态化采购", "color": "#00d4ff"},
    {"name": "绿证购买", "energy_price": None, "premium": 5.43, "cert": "单独购买", "advantage": "最快补缺口", "scenario": "紧急合规", "color": "#f59e0b"},
    {"name": "分布式光伏自发自用", "energy_price": 0.25, "premium": 0, "cert": "全部绿电", "advantage": "长期最省", "scenario": "有屋顶/土地", "color": "#8b5cf6"},
]

GREEN_HOLDINGS = {
    "months": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
    "signed": [820, 780, 910, 850, 980, 1020, 1150, 1200, 1250, 1280, 1300, 1350],
    "target": [1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080, 1080],
}

GREEN_ADVICE = [
    {"priority": "high", "text": "当前缺口7.5个百分点，建议8月紧急采购绿证约2.7万张（约14.7万元），确保月度合规。"},
    {"priority": "medium", "text": "9月起增加绿电交易月度签约比例至15%，逐步减少对绿证的依赖。"},
    {"priority": "low", "text": "长期建议推进绿电直连项目（688号文政策支持），可降低绿电采购成本约20%。"},
    {"priority": "medium", "text": "注意：绿证必须为考核年度内生产电量的绿证，跨年绿证不计入合规核算。"},
]

# ---------------------------------------------------------------------------
# Demand response
# ---------------------------------------------------------------------------

DR_CAPABILITY = {
    "capacity": 37,
    "speed": "5分钟",
    "duration": "2-4小时",
    "markets": ["广东需求响应", "虚拟电厂", "辅助服务调频"],
    "flexible_load": "训练任务30MW + 批处理10MW + 制冷调节3.6MW",
}

DR_PROVINCES = [
    {"province": "广东", "peak_comp": 2.7, "valley_comp": 0.298, "speed": "5-30分钟", "status": "三大运营商已接入"},
    {"province": "上海", "peak_comp": 9.0, "valley_comp": None, "speed": "分钟级", "status": "16家数据中心已参与"},
    {"province": "广州", "peak_comp": 3.5, "valley_comp": None, "speed": "分钟级", "status": "虚拟电厂聚合"},
    {"province": "山东", "peak_comp": 4.0, "valley_comp": 0.3, "speed": "15分钟", "status": "算电协同验证完成"},
]

DR_HISTORY = [
    {"date": "2026-08-12", "type": "削峰", "period": "14:00-16:00", "capacity": 35, "price": 2.7, "revenue": 189000},
    {"date": "2026-08-05", "type": "削峰", "period": "15:00-17:00", "capacity": 32, "price": 2.5, "revenue": 160000},
    {"date": "2026-07-28", "type": "填谷", "period": "01:00-05:00", "capacity": 18, "price": 0.298, "revenue": 21456},
    {"date": "2026-07-20", "type": "削峰", "period": "14:00-16:00", "capacity": 30, "price": 2.3, "revenue": 138000},
    {"date": "2026-07-15", "type": "削峰", "period": "15:00-17:00", "capacity": 28, "price": 2.0, "revenue": 112000},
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
    "dates": ["8/1", "8/2", "8/3", "8/4", "8/5", "8/6", "8/7", "8/8", "8/9", "8/10", "8/11", "8/12", "8/13", "8/14", "8/15"],
    "cost": [82, 85, 91, 78, 76, 73, 70, 88, 95, 102, 108, 96, 88, 84, 80],
    "spot_price": [0.365, 0.372, 0.412, 0.358, 0.342, 0.335, 0.328, 0.398, 0.425, 0.455, 0.485, 0.410, 0.385, 0.372, 0.358],
}

SETTLEMENT_DETAIL = [
    {"date": "8/9", "volume": 168, "lt_cost": 48.2, "spot_cost": 9.8, "dev_cost": 1.2, "total": 80.0, "unit_cost": 0.476},
    {"date": "8/10", "volume": 172, "lt_cost": 49.4, "spot_cost": 12.5, "dev_cost": 2.1, "total": 84.0, "unit_cost": 0.488},
    {"date": "8/11", "volume": 175, "lt_cost": 50.2, "spot_cost": 14.8, "dev_cost": 3.5, "total": 88.0, "unit_cost": 0.503},
    {"date": "8/12", "volume": 170, "lt_cost": 48.8, "spot_cost": 18.2, "dev_cost": 5.8, "total": 96.0, "unit_cost": 0.565},
    {"date": "8/13", "volume": 178, "lt_cost": 51.0, "spot_cost": 22.5, "dev_cost": 8.2, "total": 108.0, "unit_cost": 0.607},
    {"date": "8/14", "volume": 175, "lt_cost": 50.2, "spot_cost": 19.8, "dev_cost": 6.5, "total": 102.0, "unit_cost": 0.583},
    {"date": "8/15", "volume": 170, "lt_cost": 48.8, "spot_cost": 16.5, "dev_cost": 4.2, "total": 95.0, "unit_cost": 0.559},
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
    {"name": "中长期合约对冲收益", "value": 3400000, "positive": True, "desc": "现货高于合约价时段锁定低价"},
    {"name": "峰谷套利收益", "value": 528000, "positive": True, "desc": "弹性负荷迁移至低价时段"},
    {"name": "需求响应净收益", "value": 400000, "positive": True, "desc": "2次削峰+1次填谷"},
    {"name": "实时偏差损失", "value": -360000, "positive": False, "desc": "实际用电超申报2%"},
    {"name": "绿电溢价成本", "value": -240000, "positive": False, "desc": "绿电环境溢价0.046元/kWh"},
]

SETTLEMENT_NET_BENEFIT = 3728000

# ---------------------------------------------------------------------------
# Workbench (trading desk)
# ---------------------------------------------------------------------------

WORKBENCH_TASKS = [
    {"id": "T001", "title": "提交8月17日日前现货申报", "deadline": "2026-08-16 12:00", "status": "urgent", "priority": "high", "category": "现货申报", "description": "需提交96点负荷曲线，当前为草稿状态，待主管审核", "assignee": "交易员-张明", "progress": 60},
    {"id": "T002", "title": "9月月度集中竞价申报", "deadline": "2026-08-20 17:00", "status": "pending", "priority": "high", "category": "中长期", "description": "申报9月月度合约电量1.22亿kWh，需确认价格区间", "assignee": "交易主管-李华", "progress": 20},
    {"id": "T003", "title": "8月绿电挂牌交易补购", "deadline": "2026-08-18 10:00", "status": "pending", "priority": "high", "category": "绿电交易", "description": "当前绿电消纳缺口7.5个百分点，需紧急补购绿证2.7万张", "assignee": "合规专员-王芳", "progress": 0},
    {"id": "T004", "title": "核对8月14日日清分单", "deadline": "2026-08-16 18:00", "status": "pending", "priority": "medium", "category": "结算对账", "description": "D+1日核对日前与实时市场偏差费用，确认中长期合约分解电量", "assignee": "结算专员-赵强", "progress": 0},
    {"id": "T005", "title": "需求响应邀约确认（8月17日）", "deadline": "2026-08-16 12:00", "status": "pending", "priority": "medium", "category": "需求响应", "description": "调度机构发布削峰邀约37MW/2h，补偿2.7元/kWh，需确认是否参与", "assignee": "交易员-张明", "progress": 0},
    {"id": "T006", "title": "编写8月15日交易日报", "deadline": "2026-08-16 17:30", "status": "pending", "priority": "low", "category": "日报", "description": "汇总日前出清结果、实时偏差、收益情况，发送飞书群", "assignee": "交易员-张明", "progress": 0},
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
    {"level": "danger", "title": "绿电消纳缺口预警", "message": "当前绿电消纳比重22.5%，距30%目标缺口7.5个百分点，距年底仅剩138天", "time": "08:30"},
    {"level": "warning", "title": "日前申报截止提醒", "message": "8月17日日前现货申报将于12:00截止，当前申报进度60%", "time": "09:00"},
    {"level": "info", "title": "需求响应邀约", "message": "收到8月17日削峰邀约37MW/2h，补偿2.7元/kWh，请于12:00前确认", "time": "09:15"},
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
    "date": "2026-08-15",
    "day_ahead_avg": 0.388,
    "peak_price": 0.823,
    "valley_price": 0.200,
    "total_volume": 1700000,
    "total_cost": 800000,
    "unit_cost": 0.471,
    "arbitrage_gain": 52800,
    "deviation_cost": 42000,
    "dr_revenue": 0,
    "net_benefit": 10800,
    "green_ratio": 22.5,
    "summary": "8月15日现货均价0.388元/kWh，峰谷价差0.623元。通过弹性负荷峰谷迁移实现套利收益5.28万元，但晚高峰偏差2%产生偏差费用4.2万元，净收益1.08万元。",
}

WORKBENCH_LOGS = [
    {"time": "09:32:15", "operator": "张明", "action": "提交日前申报草稿", "detail": "申报电量1860MWh，均价0.386元/kWh", "type": "submit"},
    {"time": "09:15:03", "operator": "系统", "action": "收到需求响应邀约", "detail": "8月17日削峰37MW/2h，补偿2.7元/kWh", "type": "alert"},
    {"time": "08:45:22", "operator": "王芳", "action": "更新绿电采购计划", "detail": "8月18日挂牌采购绿证2.7万张", "type": "update"},
    {"time": "08:30:00", "operator": "系统", "action": "生成日报", "detail": "8月15日交易日报已生成", "type": "system"},
    {"time": "08:00:00", "operator": "赵强", "action": "完成日清分核对", "detail": "8月14日偏差费用4.2万元已确认", "type": "check"},
]
