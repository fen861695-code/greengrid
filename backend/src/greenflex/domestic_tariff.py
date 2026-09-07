"""Domestic time-of-use (TOU) tariff ingester (batch-2 task 1).

把国内公开的工商业"峰谷分时电价表"转成优化器可用的 24/96 点电价曲线。

数据来源：内蒙古电力（集团）有限责任公司《代理购电工商业用户电价表》
（执行时间 2026 年 4 月，公开 PDF，本地副本 public_data/prices/）。
乌兰察布数据中心属蒙西电网、大容量数据中心对应两部制 110/220kV。

国内电价三层结构（2026-09-07 调研结论）：
  1. 峰谷分时电价表：完全公开、每月发布 —— 本模块负责；
  2. 现货日前/实时价：半公开（门户日均价、公众号日报图文），批量历史需
     市场主体账号或第三方数据商 —— 留后续抓取适配器；
  3. 企业实际结算价：不公开 —— 走第一批 CSV 导入通道。

蒙西分时规则（内发改价费字〔2023〕1630 号，电价表注释 3）：
  * 大风季 1-5、9-12 月：峰 6h(06-08,18-22)、平 9h、谷 9h，
    峰在平基础上 +68%、谷 -52%（只浮动"代理购电价格"分量）；
  * 小风季 6-8 月：峰 6h、平 13h、谷 5h，峰 +54%、谷 -56%；
  * 6-8 月另设尖峰 19:00-21:00（峰价×1.2）、深谷 13:00-15:00（谷价×0.8）。
"""

from __future__ import annotations

from dataclasses import dataclass

# 2026-04 表中"代理购电价格"分量（元/kWh）：峰谷浮动只作用在这一分量上，
# 线损、输配电价、系统运行费、政府基金附加固定不动（表内公式 8/10 可验证）。
_ENERGY_COMPONENT = 0.3217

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
    """一行电压等级电价（2026-04 蒙西表，元/kWh；容量价 元/kW·月）。"""

    key: str
    label: str
    two_part: bool
    flat: float
    peak_april: float
    valley_april: float
    demand_price: float | None = None  # 最大需量
    capacity_price: float | None = None  # 变压器容量


# 顺序与官方表一致；大型 AI 数据中心默认用两部制 220kV 及以上。
MENGXI_2026_04: tuple[VoltageTariff, ...] = (
    VoltageTariff("single_lt1kv", "单一制·不满1kV", False, 0.561725, 0.780481, 0.394441),
    VoltageTariff("single_1_10kv", "单一制·1-10(20)kV", False, 0.534525, 0.753281, 0.367241),
    VoltageTariff("single_35kv", "单一制·35kV", False, 0.519525, 0.738281, 0.352241),
    VoltageTariff(
        "two_1_10kv", "两部制·1-10(20)kV", True, 0.485125, 0.703881, 0.317841, 32.8, 20.5
    ),
    VoltageTariff("two_35kv", "两部制·35kV", True, 0.470125, 0.688881, 0.302841, 32.8, 20.5),
    VoltageTariff("two_110kv", "两部制·110kV", True, 0.458125, 0.676881, 0.290841, 31.2, 19.5),
    VoltageTariff(
        "two_220kv", "两部制·220kV及以上", True, 0.451125, 0.669881, 0.283841, 31.2, 19.5
    ),
)
DEFAULT_VOLTAGE_KEY = "two_220kv"

_BY_KEY = {row.key: row for row in MENGXI_2026_04}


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
    if month in {6, 7, 8}:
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

    ``flat_price`` is the 平段电度电价；峰谷只浮动 energy_component 分量，
    与官方表公式一致。尖峰=峰价×1.2、深谷=谷价×0.8（官方注释原文）。
    """
    if points not in (24, 96):
        raise ValueError("points 只支持 24（小时）或 96（15 分钟）")
    if not 1 <= month <= 12:
        raise ValueError("month 必须在 1-12 之间")
    big_wind = month in _BIG_WIND_MONTHS
    up, down = (0.68, 0.52) if big_wind else (0.54, 0.56)
    peak_price = flat_price + energy_component * up
    valley_price = flat_price - energy_component * down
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
            price = peak_price * 1.2
        elif level == "shengu":
            price = valley_price * 0.8
        else:
            price = flat_price
        prices.append(round(price, 6))
        levels.append(level)
    return prices, levels


def tariff_options() -> list[dict[str, object]]:
    """Voltage-level options for the frontend dropdown."""
    return [
        {
            "key": row.key,
            "label": row.label,
            "two_part": row.two_part,
            "flat_yuan_kwh": row.flat,
            "peak_april_yuan_kwh": row.peak_april,
            "valley_april_yuan_kwh": row.valley_april,
            "demand_price_yuan_kw_month": row.demand_price,
            "capacity_price_yuan_kva_month": row.capacity_price,
        }
        for row in MENGXI_2026_04
    ]


def tariff_curve(
    voltage_key: str = DEFAULT_VOLTAGE_KEY, month: int = 4, points: int = 24
) -> dict[str, object]:
    """Full TOU curve payload for the API (prices in 元/kWh and 元/MWh)."""
    if voltage_key not in _BY_KEY:
        raise KeyError(f"未知电压等级：{voltage_key}")
    if points not in (24, 96):
        raise ValueError("points 只支持 24 或 96")
    row = _BY_KEY[voltage_key]
    prices_kwh, levels = build_series(row.flat, _ENERGY_COMPONENT, month, points)
    counts = {name: levels.count(key) for key, name in LEVEL_LABELS_ZH.items()}
    # 4 月为大风季、无尖峰深谷，公式结果必须与官方表登载值逐分一致（交叉校验）。
    april_peak, _ = build_series(row.flat, _ENERGY_COMPONENT, 4, 24)
    crosscheck_ok = (
        abs(april_peak[6] - row.peak_april) < 1e-6 and abs(april_peak[2] - row.valley_april) < 1e-6
    )
    period_minutes = 60 if points == 24 else 15
    labels = [
        f"{t * period_minutes // 60:02d}:{(t * period_minutes) % 60:02d}" for t in range(points)
    ]
    return {
        "region": "内蒙古西部电网（蒙西，乌兰察布适用）",
        "source": "内蒙古电力公司代理购电工商业用户电价表（公开 PDF）",
        "published_for_month": 4,
        "query_month": month,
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
        "april_table_crosscheck_ok": crosscheck_ok,
        "capacity_note": (
            f"两部制容量电费：最大需量 {row.demand_price} 元/kW·月、"
            f"变压器容量 {row.capacity_price} 元/kVA·月"
            if row.two_part
            else "单一制无容量电费"
        ),
        "assumption": (
            "平段电度价沿用 2026 年 4 月公开表；其他月份仅按官方峰谷比例规则"
            "切换时段与浮动幅度，新月表发布后替换平段价即可。此为电网代理购电"
            "电价，非数据中心实际结算价、也非现货出清价。"
        ),
    }
