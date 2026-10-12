"""Domestic time-of-use (TOU) tariff ingester (batch-2 task 1; region-locked 蒙西).

把国内公开的工商业"峰谷分时电价表"转成优化器可用的 24/96 点电价曲线。
主地区统一为蒙西（内蒙古西部电网，乌兰察布/和林格尔数据中心适用）。

数据来源（公开 PDF/公告，本地副本 public_data/prices/）：
  * 内蒙古电力（集团）《代理购电工商业用户电价表》执行时间 2026 年 4 月；
  * 同表执行时间 2026 年 7 月（当前内置的最新完整月表）；
  * 规则文件：内发改价费字〔2023〕1630 号。
代理购电"电量分量"每月变化，故每期表带自己的 energy_component；新月表
发布后，在季节映射里追加一期即可，其余逻辑不变。

国内电价三层结构（2026-09 调研结论）：
  1. 峰谷分时电价表：完全公开、每月发布 —— 本模块负责；
  2. 现货日前/实时价：半公开 —— 走 spot_report / mengxi_public 适配器；
  3. 企业实际结算价：不公开 —— 走第一批 CSV 导入通道。

蒙西分时规则（内发改价费字〔2023〕1630 号，电价表注释）：
  * 大风季 1-5、9-12 月：峰 6h(06-08,18-22)、平 9h、谷 9h，
    峰在"代理购电电量分量"上 +68%、谷 -52%；
  * 小风季 6-8 月：峰 6h、平 13h、谷 5h，峰 +54%、谷 -56%；
  * 6-8 月另设尖峰 19:00-21:00、深谷 13:00-15:00。

尖峰/深谷只对"代理购电电量分量"再 ×1.2 / ×0.8，固定分量（上网线损+
电度输配电价+系统运行费+政府基金附加）不参与浮动（2026-07 表公式可验证）。
"""

from __future__ import annotations

from dataclasses import dataclass

# 2026-04 表中"代理购电价格"电量分量（元/kWh）：峰谷浮动只作用在这一分量上。
_ENERGY_COMPONENT_APR = 0.3217
# 2026-07 表中该分量（每月随购电成本变化）。
_ENERGY_COMPONENT_JUL = 0.3154
# 向后兼容默认值（4 月期）。
_ENERGY_COMPONENT = _ENERGY_COMPONENT_APR

_BIG_WIND_MONTHS = frozenset({1, 2, 3, 4, 5, 9, 10, 11, 12})

# 小时 -> 基础时段（左闭右开，如 06:00-08:00 = 第 6、7 小时）
_BIG_WIND_HOURS: dict[str, frozenset[int]] = {
    "valley": frozenset({0, 1, 2, 3, 11, 12, 13, 14, 15}),
    "flat": frozenset({4, 5, 8, 9, 10, 16, 17, 22, 23}),
    "peak": frozenset({6, 7, 18, 19, 20, 21}),
}
_SMALL_WIND_HOURS: dict[str, frozenset[int]] = {
    "valley": frozenset({11, 12, 13, 14, 15}),
    "flat": frozenset({0, 1, 2, 3, 4, 5, 8, 9, 10, 16, 17, 22, 23}),
    "peak": frozenset({6, 7, 18, 19, 20, 21}),
}
_JIANFENG_HOURS = frozenset({19, 20})  # 尖峰 19:00-21:00
_SHENGU_HOURS = frozenset({13, 14})  # 深谷 13:00-15:00

LEVEL_LABELS_ZH = {
    "peak": "峰",
    "flat": "平",
    "valley": "谷",
    "jianfeng": "尖峰",
    "shengu": "深谷",
}


@dataclass(frozen=True)
class VoltageTariff:
    """一行电压等级电价（元/kWh；容量价 元/kW·月、元/kVA·月）。

    flat/peak/valley 是该期表登载的平/峰/谷电度价；energy_component 是该期
    的"代理购电电量分量"，峰谷尖深只浮动它。
    """

    key: str
    label: str
    two_part: bool
    flat: float
    peak_april: float
    valley_april: float
    energy_component: float = _ENERGY_COMPONENT_APR
    demand_price: float | None = None  # 最大需量
    capacity_price: float | None = None  # 变压器容量


# 2026-04 期（大风季）。大型 AI 数据中心默认两部制 220kV 及以上。
MENGXI_2026_04: tuple[VoltageTariff, ...] = (
    VoltageTariff("single_lt1kv", "单一制·不满1kV", False, 0.561725, 0.780481, 0.394441),
    VoltageTariff("single_1_10kv", "单一制·1-10(20)kV", False, 0.534525, 0.753281, 0.367241),
    VoltageTariff("single_35kv", "单一制·35kV", False, 0.519525, 0.738281, 0.352241),
    VoltageTariff(
        "two_1_10kv", "两部制·1-10(20)kV", True, 0.485125, 0.703881, 0.317841, 0.3217, 32.8, 20.5
    ),
    VoltageTariff(
        "two_35kv", "两部制·35kV", True, 0.470125, 0.688881, 0.302841, 0.3217, 32.8, 20.5
    ),
    VoltageTariff(
        "two_110kv", "两部制·110kV", True, 0.458125, 0.676881, 0.290841, 0.3217, 31.2, 19.5
    ),
    VoltageTariff(
        "two_220kv", "两部制·220kV及以上", True, 0.451125, 0.669881, 0.283841, 0.3217, 31.2, 19.5
    ),
)

# 2026-07 期（小风季，最新完整月表；电量分量 0.3154）。
MENGXI_2026_07: tuple[VoltageTariff, ...] = (
    VoltageTariff("single_lt1kv", "单一制·不满1kV", False, 0.542925, 0.713241, 0.366301, 0.3154),
    VoltageTariff(
        "single_1_10kv", "单一制·1-10(20)kV", False, 0.515725, 0.686041, 0.339101, 0.3154
    ),
    VoltageTariff("single_35kv", "单一制·35kV", False, 0.500725, 0.671041, 0.324101, 0.3154),
    VoltageTariff(
        "two_1_10kv", "两部制·1-10(20)kV", True, 0.466325, 0.636641, 0.289701, 0.3154, 32.8, 20.5
    ),
    VoltageTariff(
        "two_35kv", "两部制·35kV", True, 0.451325, 0.621641, 0.274701, 0.3154, 32.8, 20.5
    ),
    VoltageTariff(
        "two_110kv", "两部制·110kV", True, 0.439325, 0.609641, 0.262701, 0.3154, 31.2, 19.5
    ),
    VoltageTariff(
        "two_220kv", "两部制·220kV及以上", True, 0.432325, 0.602641, 0.255701, 0.3154, 31.2, 19.5
    ),
)

# 期表按"风季"对应（不是按日历月份一刀切）：小风季 6-8 月用 2026-07 期表，
# 大风季 1-5、9-12 月用 2026-04 期表。新月表发布后在此追加季节映射即可。
_SMALL_WIND_MONTHS = frozenset({6, 7, 8})
DEFAULT_VOLTAGE_KEY = "two_220kv"


def tariff_row_for_month(voltage_key: str, month: int) -> tuple[VoltageTariff, int]:
    """按查询月所在风季选期表，返回 (该电压等级行, 期表月份 4|7)。"""
    if not 1 <= month <= 12:
        raise ValueError("month 必须在 1-12 之间")
    if month in _SMALL_WIND_MONTHS:
        table, period_month = MENGXI_2026_07, 7
    else:
        table, period_month = MENGXI_2026_04, 4
    by_key = {row.key: row for row in table}
    if voltage_key not in by_key:
        raise KeyError(f"未知电压等级：{voltage_key}")
    return by_key[voltage_key], period_month


def _base_level(hour: int, month: int) -> str:
    table = _BIG_WIND_HOURS if month in _BIG_WIND_MONTHS else _SMALL_WIND_HOURS
    for level, hours in table.items():
        if hour in hours:
            return level
    raise AssertionError(f"hour {hour} not mapped")  # pragma: no cover


def level_for_hour(hour: int, month: int) -> str:
    """Return the TOU level (peak/flat/valley/jianfeng/shengu) for an hour."""
    if not 0 <= hour <= 23:
        raise ValueError("hour 必须在 0-23 之间")
    if not 1 <= month <= 12:
        raise ValueError("month 必须在 1-12 之间")
    base = _base_level(hour, month)
    if month in _SMALL_WIND_MONTHS:
        if hour in _JIANFENG_HOURS:
            return "jianfeng"
        if hour in _SHENGU_HOURS:
            return "shengu"
    return base


def build_series(
    flat_price: float,
    energy_component: float = _ENERGY_COMPONENT,
    month: int = 4,
    points: int = 24,
) -> tuple[list[float], list[str]]:
    """Build a TOU price series (元/kWh) and per-slot level labels.

    ``flat_price`` 是平段电度电价；峰谷只浮动 energy_component（代理购电电量
    分量），固定分量不浮动，与官方表公式一致。尖峰=电量分量按小风季上浮后
    再 ×1.2、深谷=电量分量按小风季下浮后再 ×0.8，固定分量始终原样加回。
    """
    if points not in (24, 96):
        raise ValueError("points 只支持 24（小时）或 96（15 分钟）")
    if not 1 <= month <= 12:
        raise ValueError("month 必须在 1-12 之间")
    big_wind = month in _BIG_WIND_MONTHS
    up, down = (0.68, 0.52) if big_wind else (0.54, 0.56)
    fixed_component = flat_price - energy_component  # 线损+输配+系统运行+基金，不浮动
    peak_price = flat_price + energy_component * up
    valley_price = flat_price - energy_component * down
    # 尖峰/深谷仅 6-8 月出现，此时 up/down 即小风季 0.54/0.56。
    jianfeng_price = fixed_component + energy_component * (1 + 0.54) * 1.2
    shengu_price = fixed_component + energy_component * (1 - 0.56) * 0.8
    prices: list[float] = []
    levels: list[str] = []
    for slot in range(points):
        hour = slot if points == 24 else slot // 4
        level = level_for_hour(hour, month)
        if level == "peak":
            price = peak_price
        elif level == "valley":
            price = valley_price
        elif level == "jianfeng":
            price = jianfeng_price
        elif level == "shengu":
            price = shengu_price
        else:
            price = flat_price
        prices.append(round(price, 6))
        levels.append(level)
    return prices, levels


def tariff_options() -> list[dict[str, object]]:
    """Voltage-level options for the frontend dropdown（取最新期=7 月值）。"""
    april = {row.key: row for row in MENGXI_2026_04}
    out: list[dict[str, object]] = []
    for row in MENGXI_2026_07:
        apr = april[row.key]
        out.append(
            {
                "key": row.key,
                "label": row.label,
                "two_part": row.two_part,
                "flat_yuan_kwh": row.flat,
                "peak_yuan_kwh": row.peak_april,
                "valley_yuan_kwh": row.valley_april,
                "april_flat_yuan_kwh": apr.flat,
                "april_peak_yuan_kwh": apr.peak_april,
                "april_valley_yuan_kwh": apr.valley_april,
                "demand_price_yuan_kw_month": row.demand_price,
                "capacity_price_yuan_kva_month": row.capacity_price,
            }
        )
    return out


def _period_crosscheck(row: VoltageTariff, month: int) -> bool:
    """该期表公式结果必须与表登载的峰/谷值逐分一致。"""
    prices, _ = build_series(row.flat, row.energy_component, month, 24)
    big_wind = month in _BIG_WIND_MONTHS
    if big_wind:
        # 大风季：06:00 峰、02:00 谷
        return abs(prices[6] - row.peak_april) < 1e-6 and abs(prices[2] - row.valley_april) < 1e-6
    # 小风季：06:00 普通峰、11:00 普通谷
    return abs(prices[6] - row.peak_april) < 1e-6 and abs(prices[11] - row.valley_april) < 1e-6


def tariff_curve(
    voltage_key: str = DEFAULT_VOLTAGE_KEY, month: int = 4, points: int = 24
) -> dict[str, object]:
    """Full TOU curve payload for the API (prices in 元/kWh and 元/MWh)."""
    if points not in (24, 96):
        raise ValueError("points 只支持 24 或 96")
    row, table_month = tariff_row_for_month(voltage_key, month)
    prices_kwh, levels = build_series(row.flat, row.energy_component, month, points)
    counts = {name: levels.count(key) for key, name in LEVEL_LABELS_ZH.items()}
    # 两期表都做交叉校验，作为"公式与官方表一致"的证据。
    april_row = {r.key: r for r in MENGXI_2026_04}[voltage_key]
    july_row = {r.key: r for r in MENGXI_2026_07}[voltage_key]
    period_minutes = 60 if points == 24 else 15
    labels = [
        f"{t * period_minutes // 60:02d}:{(t * period_minutes) % 60:02d}" for t in range(points)
    ]
    return {
        "region": "内蒙古西部电网（蒙西，乌兰察布/和林格尔适用）",
        "source": "内蒙古电力公司代理购电工商业用户电价表（公开 PDF/公告）",
        "published_for_month": table_month,
        "table_month": table_month,
        "query_month": month,
        "energy_component_yuan_kwh": row.energy_component,
        "season": "大风季" if month in _BIG_WIND_MONTHS else "小风季",
        "voltage_key": row.key,
        "voltage_label": row.label,
        "points": points,
        "period_minutes": period_minutes,
        "labels": labels,
        "levels": levels,
        "level_labels_zh": [LEVEL_LABELS_ZH[x] for x in levels],
        "price_yuan_kwh": prices_kwh,
        "price_yuan_mwh": [round(p * 1000, 3) for p in prices_kwh],
        "level_slot_counts": {k: v for k, v in counts.items() if v},
        "april_table_crosscheck_ok": _period_crosscheck(april_row, 4),
        "july_table_crosscheck_ok": _period_crosscheck(july_row, 7),
        "capacity_note": (
            f"两部制容量电费：最大需量 {row.demand_price} 元/kW·月、"
            f"变压器容量 {row.capacity_price} 元/kVA·月"
            if row.two_part
            else "单一制无容量电费"
        ),
        "assumption": (
            f"平段电度价沿用 2026 年 {table_month} 月公开表（查询月 {month} 月就近取该期）；"
            "峰谷尖深按内发改价费字〔2023〕1630 号规则只浮动代理购电电量分量，"
            "新月表发布后在风季季节映射里追加即可。此为电网代理购电电价，"
            "非数据中心实际结算价、也非现货出清价；蒙西数据中心综合到户价"
            "约 0.33-0.36 元/kWh（SMM 2026-08）。"
        ),
    }
