"""多租户碳账单（第二批第 9 项）。

把一个数据中心园区的用电量，按租户（业务线/客户）拆开算碳排放，回答：
每个租户这个月用了多少电、排了多少碳、认证绿电抵了多少、要交多少碳钱（情景）。

口径（与 GHG Protocol Scope 2 双口径一致，并显式标注）：
* 位置法 location-based：全部用电量 × 电网排放因子，绿电不抵扣（反映物理电网清洁度）；
* 市场法 market-based：只有**持绿证/绿电合同凭证**的绿电按零碳抵扣，其余网购电 × 因子；
  没有凭证的"绿色电量"不允许抵扣。

因子来源：生态环境部、国家统计局《关于发布2022年电力二氧化碳排放因子的公告》
（公告 2024 年第33号），省级优先、缺省级用区域、再缺用全国均值，并记录取值层级；
该因子为年度平均值，不是实时边际因子，账单中显式说明。
"""

from __future__ import annotations

from typing import Any

from greenflex import public_data


class CarbonBillingError(ValueError):
    """碳账单输入不合法。"""


# 全国口径键 → 中文名
_NATIONAL_SCOPE_ZH = {
    "national_avg": "全国电力平均",
    "national_excl_nonfossil_market": "全国（不含市场化非化石电量）",
    "national_fossil_only": "全国化石能源",
}


def available_factors() -> dict[str, Any]:
    """前端下拉用：全国 3 口径 + 7 区域 + 30 省因子。"""
    rows = public_data.china_carbon_factors()
    meta = public_data.carbon_factor_meta()
    return {
        "meta": meta,
        "national": [
            {
                "scope": r["scope"],
                "name_zh": _NATIONAL_SCOPE_ZH.get(r["scope"], r["scope"]),
                "factor_kgco2_per_kwh": r["factor_kgco2_per_kwh"],
            }
            for r in rows
            if r["level"] == "national"
        ],
        "regions": [
            {"name": r["name"], "factor_kgco2_per_kwh": r["factor_kgco2_per_kwh"]}
            for r in rows
            if r["level"] == "region"
        ],
        "provinces": [
            {"name": r["name"], "factor_kgco2_per_kwh": r["factor_kgco2_per_kwh"]}
            for r in rows
            if r["level"] == "province"
        ],
    }


def resolve_factor(
    province: str | None = None,
    region: str | None = None,
    national_scope: str = "national_avg",
) -> dict[str, Any]:
    """省级优先 → 区域 → 全国；返回因子与取值层级（不静默降级，层级写清楚）。"""
    rows = public_data.china_carbon_factors()
    if province:
        # 归一化：兼容"广东省/广东 "等用户输入（官方表用短名"广东"）
        def _norm(x: str) -> str:
            return x.strip().removesuffix("省").removesuffix("市").strip()

        want = _norm(province)
        for r in rows:
            if r["level"] == "province" and _norm(r["name"]) == want:
                return {
                    "factor": r["factor_kgco2_per_kwh"],
                    "level": "province",
                    "level_zh": f"省级因子（{r['name']}）",
                    "name": r["name"],
                }
        raise CarbonBillingError(f"官方因子表中没有省级数据：{province}（请改用区域或全国口径）")
    if region:
        for r in rows:
            if r["level"] == "region" and r["name"] == region:
                return {
                    "factor": r["factor_kgco2_per_kwh"],
                    "level": "region",
                    "level_zh": f"区域因子（{region}）",
                    "name": region,
                }
        raise CarbonBillingError(f"官方因子表中没有区域：{region}")
    for r in rows:
        if r["level"] == "national" and r["scope"] == national_scope:
            return {
                "factor": r["factor_kgco2_per_kwh"],
                "level": "national",
                "level_zh": _NATIONAL_SCOPE_ZH.get(national_scope, national_scope),
                "name": "全国",
            }
    raise CarbonBillingError(f"未知全国口径：{national_scope}")


def _nonneg(value: Any, field: str) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise CarbonBillingError(f"{field} 必须是数字，收到 {value!r}") from exc
    if v < 0:
        raise CarbonBillingError(f"{field} 不能为负")
    return v


def bill_one_tenant(
    tenant: dict[str, Any], factor: float, carbon_price_yuan_per_t: float | None = None
) -> dict[str, Any]:
    """单个租户碳账单（标量月度电量，单位 kWh）。"""
    name = str(tenant.get("name", "")).strip()
    if not name:
        raise CarbonBillingError("租户缺少 name")
    total = _nonneg(tenant.get("energy_kwh", 0), f"{name} 用电量")
    green_raw = _nonneg(tenant.get("green_kwh", 0) or 0, f"{name} 绿电量")
    certified = bool(tenant.get("certified", True))
    if green_raw - total > 1e-6:
        raise CarbonBillingError(f"{name} 绿电量({green_raw})不能大于总用电量({total})")
    green = green_raw if certified else 0.0  # 无凭证绿电市场法不抵扣
    grid = total - green

    location_kg = total * factor
    market_kg = grid * factor
    avoided_kg = green * factor
    # 市场法度电碳排（kg/kWh）
    intensity = market_kg / total if total else 0.0
    out: dict[str, Any] = {
        "name": name,
        "energy_kwh": round(total, 2),
        "grid_kwh": round(grid, 2),
        "certified_green_kwh": round(green, 2),
        "claimed_green_kwh": round(green_raw, 2),
        "green_certified": certified,
        "location_based_kg": round(location_kg, 2),
        "market_based_kg": round(market_kg, 2),
        "green_avoided_kg": round(avoided_kg, 2),
        "market_intensity_kg_per_kwh": round(intensity, 4),
        "green_share_pct": round(100 * green_raw / total, 2) if total else 0.0,
    }
    if not certified and green_raw > 0:
        out["green_note"] = "申报了绿电但无绿证/合同凭证，市场法不予抵扣"
    if carbon_price_yuan_per_t is not None:
        out["location_carbon_cost_yuan"] = round(location_kg / 1000 * carbon_price_yuan_per_t, 2)
        out["market_carbon_cost_yuan"] = round(market_kg / 1000 * carbon_price_yuan_per_t, 2)
    return out


def build_carbon_bill(
    tenants: list[dict[str, Any]],
    *,
    province: str | None = None,
    region: str | None = None,
    national_scope: str = "national_avg",
    carbon_price_yuan_per_t: float | None = None,
    period: str | None = None,
) -> dict[str, Any]:
    """整园区多租户碳账单汇总。"""
    if not tenants:
        raise CarbonBillingError("至少需要一个租户")
    if carbon_price_yuan_per_t is not None and carbon_price_yuan_per_t < 0:
        raise CarbonBillingError("碳价不能为负")
    fac = resolve_factor(province, region, national_scope)
    factor = float(fac["factor"])
    bills = [bill_one_tenant(t, factor, carbon_price_yuan_per_t) for t in tenants]

    tot_energy = sum(b["energy_kwh"] for b in bills)
    tot_green = sum(b["certified_green_kwh"] for b in bills)
    tot_loc = sum(b["location_based_kg"] for b in bills)
    tot_mkt = sum(b["market_based_kg"] for b in bills)
    for b in bills:
        b["share_of_energy_pct"] = (
            round(100 * b["energy_kwh"] / tot_energy, 2) if tot_energy else 0.0
        )
        b["share_of_market_emission_pct"] = (
            round(100 * b["market_based_kg"] / tot_mkt, 2) if tot_mkt else 0.0
        )
    # 按市场法排放排序（高碳租户排前面，便于治理）
    ranking = sorted(bills, key=lambda b: b["market_based_kg"], reverse=True)

    result: dict[str, Any] = {
        "period": period,
        "factor_kgco2_per_kwh": factor,
        "factor_lineage": fac["level_zh"],
        "factor_source": public_data.carbon_factor_meta()["document"],
        "factor_note": (
            "年度平均排放因子（2022数据年），非实时边际因子；"
            "位置法全部电量×因子，市场法仅凭证绿电零碳抵扣"
        ),
        "tenants": bills,
        "ranking": [b["name"] for b in ranking],
        "totals": {
            "energy_kwh": round(tot_energy, 2),
            "certified_green_kwh": round(tot_green, 2),
            "green_share_pct": round(100 * tot_green / tot_energy, 2) if tot_energy else 0.0,
            "location_based_kg": round(tot_loc, 2),
            "market_based_kg": round(tot_mkt, 2),
            "green_avoided_kg": round(tot_loc - tot_mkt, 2),
            "location_based_t": round(tot_loc / 1000, 3),
            "market_based_t": round(tot_mkt / 1000, 3),
            "market_intensity_kg_per_kwh": round(tot_mkt / tot_energy, 4) if tot_energy else 0.0,
        },
    }
    if carbon_price_yuan_per_t is not None:
        result["carbon_price_scenario"] = {
            "yuan_per_t": carbon_price_yuan_per_t,
            "location_cost_yuan": round(tot_loc / 1000 * carbon_price_yuan_per_t, 2),
            "market_cost_yuan": round(tot_mkt / 1000 * carbon_price_yuan_per_t, 2),
            "note": "碳价为情景假设值，用于内部测算，非官方定价",
        }
    return result


def demo_carbon_bill() -> dict[str, Any]:
    """公开数据演练：Google 集群轨迹拆 3 个示例租户 + 乌兰察布绿电占比，内蒙古因子。

    明确标注 simulated_demo：租户划分为演示比例，非真实租户分表数据。
    """
    # 日电量（kWh）：Google 第201天 24h 负荷 MW × 1h ×1000
    load = public_data.workload_day("google", 200, 100)["total_mw"]
    green = public_data.green_curve("2025-06-21", pv_mw=60, wind_mw=120, local_load_mw=200)[
        "green_ratio"
    ]
    days = 30
    # 三个示例租户的用电分摊比例（演示用，非分表实测）
    shares = [("租户A·在线推理", 0.5), ("租户B·离线训练", 0.3), ("租户C·渲染批处理", 0.2)]
    tenants: list[dict[str, Any]] = []
    for name, share in shares:
        energy = sum(load) * share * 1000 * days  # kWh/月
        # 绿电量=逐时电量×逐时绿电占比 再×天数
        green_kwh = sum(load[h] * share * green[h] for h in range(24)) * 1000 * days
        tenants.append(
            {
                "name": name,
                "energy_kwh": round(energy, 1),
                "green_kwh": round(green_kwh, 1),
                "certified": name != "租户C·渲染批处理",  # 故意让 C 无凭证，演示不抵扣
            }
        )
    bill = build_carbon_bill(
        tenants,
        province="内蒙古",
        carbon_price_yuan_per_t=90.0,
        period="模拟账期（Google轨迹+乌兰察布绿电，30天折算，租户为演示划分）",
    )
    bill["lineage"] = "simulated_demo"
    bill["demo_note"] = (
        "租户用电按 50%/30%/20% 演示拆分，真实账单需各租户分表电量；"
        "租户C 故意无绿证以演示'无凭证不抵扣'"
    )
    return bill
