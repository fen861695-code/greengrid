"""第二批第 9 项：多租户碳账单单元测试。"""

from __future__ import annotations

import pytest

from greenflex import carbon_billing as cb


def test_available_factors_counts() -> None:
    f = cb.available_factors()
    assert len(f["national"]) == 3
    assert len(f["regions"]) == 7
    assert len(f["provinces"]) == 30
    names = [p["name"] for p in f["provinces"]]
    assert "内蒙古" in names and "四川" in names


def test_resolve_factor_priority() -> None:
    assert cb.resolve_factor(province="内蒙古")["factor"] == pytest.approx(0.6849)
    assert cb.resolve_factor(region="西南")["factor"] == pytest.approx(0.2268)
    assert cb.resolve_factor()["factor"] == pytest.approx(0.5366)
    assert cb.resolve_factor(national_scope="national_fossil_only")["factor"] == pytest.approx(
        0.8325
    )
    with pytest.raises(cb.CarbonBillingError):
        cb.resolve_factor(province="不存在省")


def test_tenant_location_vs_market_and_certificate() -> None:
    # 1000 kWh，因子 0.5，认证绿电 400
    cert = cb.bill_one_tenant(
        {"name": "A", "energy_kwh": 1000, "green_kwh": 400, "certified": True}, 0.5
    )
    assert cert["location_based_kg"] == 500
    assert cert["market_based_kg"] == 300  # 600 网购 ×0.5
    assert cert["green_avoided_kg"] == 200
    # 无凭证：市场法不抵扣
    uncert = cb.bill_one_tenant(
        {"name": "B", "energy_kwh": 1000, "green_kwh": 400, "certified": False}, 0.5
    )
    assert uncert["market_based_kg"] == 500
    assert "green_note" in uncert


def test_tenant_validation() -> None:
    with pytest.raises(cb.CarbonBillingError):
        cb.bill_one_tenant({"name": "A", "energy_kwh": 100, "green_kwh": 200}, 0.5)
    with pytest.raises(cb.CarbonBillingError):
        cb.bill_one_tenant({"name": "A", "energy_kwh": -1}, 0.5)
    with pytest.raises(cb.CarbonBillingError):
        cb.bill_one_tenant({"name": ""}, 0.5)


def test_build_totals_shares_and_ranking() -> None:
    out = cb.build_carbon_bill(
        [
            {"name": "A", "energy_kwh": 5000, "green_kwh": 1000},
            {"name": "B", "energy_kwh": 3000},
            {"name": "C", "energy_kwh": 2000, "green_kwh": 2000},
        ],
        province="广东",
    )
    assert out["factor_kgco2_per_kwh"] == pytest.approx(0.4403)
    t = out["totals"]
    assert t["energy_kwh"] == 10000
    assert t["certified_green_kwh"] == 3000
    # 位置法 = 10000×0.4403；市场法 = 7000×0.4403
    assert t["location_based_kg"] == pytest.approx(4403)
    assert t["market_based_kg"] == pytest.approx(3082.1)
    # 用电占比合计 100
    assert sum(x["share_of_energy_pct"] for x in out["tenants"]) == pytest.approx(100)
    # C 全绿电市场法排放 0，排最后；A 排放最高排第一
    assert out["ranking"][0] == "A"
    assert out["ranking"][-1] == "C"


def test_empty_tenants_rejected() -> None:
    with pytest.raises(cb.CarbonBillingError):
        cb.build_carbon_bill([], province="内蒙古")


def test_carbon_price_scenario() -> None:
    out = cb.build_carbon_bill(
        [{"name": "A", "energy_kwh": 1000}],
        province="内蒙古",
        carbon_price_yuan_per_t=100,
    )
    # 1000kWh×0.6849=684.9kg=0.6849t×100=68.49 元
    assert out["carbon_price_scenario"]["location_cost_yuan"] == pytest.approx(68.49)


def test_demo_consistency_and_uncertified_tenant() -> None:
    d = cb.demo_carbon_bill()
    assert d["lineage"] == "simulated_demo"
    assert d["factor_kgco2_per_kwh"] == pytest.approx(0.6849)
    t = d["totals"]
    # 租户之和=总账单
    assert sum(x["energy_kwh"] for x in d["tenants"]) == pytest.approx(t["energy_kwh"])
    assert sum(x["market_based_kg"] for x in d["tenants"]) == pytest.approx(t["market_based_kg"])
    c = [x for x in d["tenants"] if "无绿证" in x.get("green_note", "")]
    assert len(c) == 1  # 租户C 无凭证不抵扣


# ---------------- HTTP ----------------


async def test_carbon_factors_api(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/carbon-billing/factors")
    assert resp.status_code == 200
    assert len(resp.json()["provinces"]) == 30


async def test_carbon_build_api(api_client) -> None:
    body = {"province": "四川", "tenants": [{"name": "A", "energy_kwh": 10000, "green_kwh": 8000}]}
    resp = await api_client.post("/api/v1/electricity/carbon-billing/build", json=body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["factor_kgco2_per_kwh"] == pytest.approx(0.1404)


async def test_carbon_build_bad_province_422(api_client) -> None:
    body = {"province": "火星省", "tenants": [{"name": "A", "energy_kwh": 1}]}
    resp = await api_client.post("/api/v1/electricity/carbon-billing/build", json=body)
    assert resp.status_code == 422


async def test_carbon_demo_api(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/carbon-billing/demo")
    if resp.status_code == 404:
        pytest.skip("public_data unavailable")
    assert resp.status_code == 200
    assert resp.json()["lineage"] == "simulated_demo"
