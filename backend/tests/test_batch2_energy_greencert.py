"""第二批第 10 项：节能审查自查 + 绿证台账测试。"""

from __future__ import annotations

import pytest

from greenflex import energy_review as er
from greenflex import green_cert_ledger as gl

# ---------------- 节能审查 ----------------


def test_tce_conversion() -> None:
    # 1000 kWh × 0.1229/1000 = 0.1229 tce
    assert er.annual_tce_from_electricity(1000) == pytest.approx(0.1229)
    with pytest.raises(er.EnergyReviewError):
        er.annual_tce_from_electricity(-1)


def test_authority_levels() -> None:
    assert er.review_authority(20_000)["level"] == "provincial"
    assert er.review_authority(600_000)["level"] == "national"
    assert er.review_authority(500)["level"] == "exempt"
    assert er.review_authority(3000)["level"] == "sub_provincial"
    # 煤炭 1 万吨以上也归省级
    assert er.review_authority(100, annual_coal_t=12_000)["level"] == "provincial"
    assert er.review_authority(20_000)["carbon_evaluation_required"] is True


def test_pue_grades() -> None:
    assert er.pue_grade(1.18)["grade"] == "grade_1"
    assert er.pue_grade(1.25)["grade"] == "grade_2"
    assert er.pue_grade(1.45)["verdict"] == "warn"
    assert er.pue_grade(1.6)["verdict"] == "fail"
    with pytest.raises(er.EnergyReviewError):
        er.pue_grade(0)


def test_self_check_hub_pass_and_fail() -> None:
    ok = er.self_check(
        annual_electricity_kwh=8e8,
        pue=1.22,
        green_share_pct=85,
        in_national_hub=True,
        rack_rate_pct=65,
    )
    assert ok["overall"] == "pass"
    assert ok["authority"]["level"] == "provincial"
    assert any(c["key"] == "carbon_eval" for c in ok["checks"])
    assert len(ok["required_materials"]) == 7
    bad = er.self_check(
        annual_electricity_kwh=8e8, pue=1.6, green_share_pct=40, in_national_hub=True
    )
    assert bad["overall"] == "fail"
    hub = next(c for c in bad["checks"] if c["key"] == "hub_green")
    assert hub["verdict"] == "warn"


def test_self_check_non_hub_no_hub_rule() -> None:
    out = er.self_check(
        annual_electricity_kwh=5e6, pue=1.35, green_share_pct=20, in_national_hub=False
    )
    assert any(c["key"] == "green_growth" for c in out["checks"])
    assert not any(c["key"] == "hub_green" for c in out["checks"])


def test_self_check_validation() -> None:
    with pytest.raises(er.EnergyReviewError):
        er.self_check(annual_electricity_kwh=-1, pue=1.3)
    with pytest.raises(er.EnergyReviewError):
        er.self_check(annual_electricity_kwh=1e6, pue=1.3, green_share_pct=150)


# ---------------- 绿证台账 ----------------


def _purchases():
    return [
        {"cert_id": "C1", "source": "wind", "volume_mwh": 100},
        {"cert_id": "C2", "source": "solar", "volume_mwh": 50},
    ]


def test_ledger_balance() -> None:
    led = gl.build_ledger(
        _purchases(),
        [
            {"cert_id": "C1", "tenant": "A", "period": "2025-06", "volume_mwh": 60},
            {"cert_id": "C1", "tenant": "B", "period": "2025-06", "volume_mwh": 40},
        ],
    )
    t = led["totals"]
    assert t["purchased_mwh"] == 150
    assert t["retired_mwh"] == 100
    assert t["held_mwh"] == 50
    c1 = next(c for c in led["certificates"] if c["cert_id"] == "C1")
    assert c1["status"] == "retired"


def test_retire_over_bought_rejected() -> None:
    with pytest.raises(gl.GreenCertError):
        gl.build_ledger(_purchases(), [{"cert_id": "C2", "tenant": "A", "volume_mwh": 999}])


def test_retire_unknown_cert_rejected() -> None:
    with pytest.raises(gl.GreenCertError):
        gl.build_ledger(_purchases(), [{"cert_id": "X9", "tenant": "A", "volume_mwh": 1}])


def test_duplicate_purchase_rejected() -> None:
    p = [*_purchases(), {"cert_id": "C1", "volume_mwh": 10}]
    with pytest.raises(gl.GreenCertError):
        gl.build_ledger(p, [])


def test_coverage_full_and_shortfall() -> None:
    led = gl.build_ledger(
        _purchases(),
        [
            {"cert_id": "C1", "tenant": "A", "volume_mwh": 100},
        ],
    )
    cov = gl.coverage_check(led, {"A": 100_000.0, "B": 80_000.0})
    a = next(t for t in cov["tenants"] if t["tenant"] == "A")
    b = next(t for t in cov["tenants"] if t["tenant"] == "B")
    assert a["verdict"] == "covered"
    assert b["verdict"] == "shortfall"
    assert b["shortfall_kwh"] == 80_000
    assert cov["all_covered"] is False
    assert cov["totals"]["coverage_pct"] == pytest.approx(55.56, abs=0.01)


def test_demo_consistency() -> None:
    d = gl.demo_ledger()
    assert d["lineage"] == "simulated_demo"
    # 守恒：买入=核销+持有
    t = d["totals"]
    assert t["held_mwh"] == pytest.approx(t["purchased_mwh"] - t["retired_mwh"])
    cov = d["coverage"]
    c = next(x for x in cov["tenants"] if "C" in x["tenant"])
    assert c["coverage_pct"] == 0 and c["verdict"] == "shortfall"
    assert not cov["all_covered"]


# ---------------- HTTP ----------------


async def test_energy_policy_api(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/energy-review/policy")
    assert resp.status_code == 200
    assert resp.json()["thresholds"]["pue_limit"] == 1.5


async def test_energy_check_api(api_client) -> None:
    body = {
        "annual_electricity_kwh": 8e8,
        "pue": 1.22,
        "green_share_pct": 85,
        "in_national_hub": True,
    }
    resp = await api_client.post("/api/v1/electricity/energy-review/check", json=body)
    assert resp.status_code == 200
    assert resp.json()["overall"] == "pass"


async def test_energy_check_bad_pue_422(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/energy-review/check", json={"annual_electricity_kwh": -1, "pue": 1.2}
    )
    assert resp.status_code == 422


async def test_green_cert_ledger_api(api_client) -> None:
    body = {
        "purchases": [{"cert_id": "C1", "volume_mwh": 100}],
        "retirements": [{"cert_id": "C1", "tenant": "A", "volume_mwh": 100}],
        "claims": {"A": 100000},
    }
    resp = await api_client.post("/api/v1/electricity/green-cert/ledger", json=body)
    assert resp.status_code == 200
    assert resp.json()["coverage"]["all_covered"] is True


async def test_green_cert_overretire_422(api_client) -> None:
    body = {
        "purchases": [{"cert_id": "C1", "volume_mwh": 10}],
        "retirements": [{"cert_id": "C1", "tenant": "A", "volume_mwh": 50}],
    }
    resp = await api_client.post("/api/v1/electricity/green-cert/ledger", json=body)
    assert resp.status_code == 422


async def test_green_cert_demo_api(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/green-cert/demo")
    assert resp.status_code == 200
    assert resp.json()["lineage"] == "simulated_demo"
