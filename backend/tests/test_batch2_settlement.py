"""第二批第 8 项：真实结算复盘单元测试。"""

from __future__ import annotations

import pytest

from greenflex import settlement_review as sr


def test_template_structure() -> None:
    t = sr.template_payload()
    assert t["headers"][:3] == ["category", "category_zh", "item"]
    assert len(t["template_items"]) == len(sr.TEMPLATE_ITEMS) >= 10
    csv_text = sr.template_csv()
    assert csv_text.splitlines()[0].startswith("category,")
    # 覆盖两部制核心科目
    joined = csv_text
    for key in ("energy_charge", "demand_charge", "power_factor_charge", "dr_compensation"):
        assert key in joined


def _rows() -> list[dict[str, object]]:
    return [
        {
            "category": "energy_charge",
            "item": "电量电费",
            "system_estimate_yuan": 10000,
            "bill_amount_yuan": 10100,
        },  # +1% matched
        {
            "category": "demand_charge",
            "item": "基本电费",
            "system_estimate_yuan": 4000,
            "bill_amount_yuan": 4400,
        },  # +10% mismatch
        {
            "category": "green_trade",
            "item": "绿证",
            "system_estimate_yuan": 500,
            "bill_amount_yuan": None,
        },  # awaiting
        {
            "category": "other",
            "item": "滞纳金",
            "system_estimate_yuan": None,
            "bill_amount_yuan": 88,
        },  # unestimated
        {
            "category": "other",
            "item": "空行",
            "system_estimate_yuan": None,
            "bill_amount_yuan": None,
        },
    ]


def test_line_status_thresholds() -> None:
    out = sr.reconcile_statement(_rows(), tolerance_pct=3)
    by = {row["item"]: row for row in out["lines"]}
    assert by["电量电费"]["status"] == "matched"
    assert by["基本电费"]["status"] == "mismatch"
    assert by["绿证"]["status"] == "awaiting_bill"
    assert by["滞纳金"]["status"] == "unestimated"
    assert by["空行"]["status"] == "empty"
    assert out["counts"]["mismatch"] == 1


def test_common_diff_only_counts_two_sided_lines() -> None:
    out = sr.reconcile_statement(_rows())
    # 只有两边都有值的两行计入 common_diff：(10100-10000)+(4400-4000)=500
    assert out["totals"]["common_diff_yuan"] == 500
    assert out["totals"]["system_estimate_yuan"] == 14500
    assert out["totals"]["bill_amount_yuan"] == pytest.approx(14588)


def test_watch_band_between_one_and_two_tolerances() -> None:
    rows = [
        {"category": "other", "item": "x", "system_estimate_yuan": 100, "bill_amount_yuan": 104}
    ]  # +4%
    assert sr.reconcile_statement(rows, tolerance_pct=3)["lines"][0]["status"] == "watch"


def test_invalid_category_raises() -> None:
    with pytest.raises(sr.SettlementReviewError):
        sr.reconcile_statement([{"category": "nope", "item": "x"}])


def test_non_numeric_amount_raises() -> None:
    with pytest.raises(sr.SettlementReviewError):
        sr.reconcile_statement([{"category": "other", "item": "x", "bill_amount_yuan": "abc"}])


def test_optimization_realization_bands() -> None:
    good = sr.review_optimization(1000, 950)
    assert good["status"] == "realized" and good["realization_pct"] == 95
    mid = sr.review_optimization(1000, 700)
    assert mid["status"] == "partial"
    bad = sr.review_optimization(1000, 300)
    assert bad["status"] == "poor"
    wait = sr.review_optimization(1000, None)
    assert wait["status"] == "awaiting_meter"


def test_energy_conservation_check() -> None:
    ok = sr.review_optimization(100, 95, 1000, 1005)  # +0.5%
    assert ok["energy_check"]["conserved"] is True
    broken = sr.review_optimization(100, 95, 1000, 1100)  # +10%
    assert broken["energy_check"]["conserved"] is False


def test_dr_review_bands() -> None:
    assert sr.review_dr(2850, 2850)["status"] == "matched"
    short = sr.review_dr(2850, 2500)
    assert short["status"] == "short" and short["diff_yuan"] == -350
    assert sr.review_dr(2850, None)["status"] == "awaiting_bill"


def test_build_review_verdicts() -> None:
    # 有 mismatch → mismatch_found 优先
    bad = sr.build_review(_rows())
    assert bad["verdict"] == "mismatch_found"
    # 全部对上
    ok_rows = [
        {"category": "other", "item": "x", "system_estimate_yuan": 100, "bill_amount_yuan": 100}
    ]
    ok = sr.build_review(
        ok_rows,
        optimization={"planned_savings_yuan": 1000, "realized_savings_yuan": 960},
        dr={"expected_reward_yuan": 2850, "bill_reward_yuan": 2850},
    )
    assert ok["verdict"] == "fully_reconciled"
    # 缺账单 → partial_awaiting
    wait_rows = [
        {"category": "other", "item": "x", "system_estimate_yuan": 100, "bill_amount_yuan": None}
    ]
    assert sr.build_review(wait_rows)["verdict"] == "partial_awaiting"


def test_demo_is_marked_simulated_and_internally_consistent() -> None:
    d = sr.demo_review()
    assert d["lineage"] == "simulated_demo"
    assert d["statement"]["counts"]["mismatch"] == 0
    assert d["optimization_review"]["status"] == "realized"
    assert d["dr_review"]["status"] == "matched"
    # 示例账单金额必须为正数科目（力调奖励可为负）
    for line in d["statement"]["lines"]:
        if line["bill_amount_yuan"] is not None and line["category"] != "power_factor_charge":
            assert line["bill_amount_yuan"] >= 0


# --------------------------- HTTP 层 ---------------------------


async def test_settlement_template_api(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/settlement/template")
    assert resp.status_code == 200
    assert "template_csv" in resp.json()


async def test_settlement_review_api(api_client) -> None:
    body = {
        "statement": [
            {
                "category": "energy_charge",
                "item": "电量电费",
                "system_estimate_yuan": 1000,
                "bill_amount_yuan": 1000,
            },
        ],
        "optimization": {"planned_savings_yuan": 500, "realized_savings_yuan": 480},
    }
    resp = await api_client.post("/api/v1/electricity/settlement/review", json=body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "fully_reconciled"
    assert data["lineage"] == "enterprise"


async def test_settlement_review_bad_category_422(api_client) -> None:
    body = {"statement": [{"category": "bogus", "item": "x"}]}
    resp = await api_client.post("/api/v1/electricity/settlement/review", json=body)
    assert resp.status_code == 422


async def test_settlement_demo_api(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/settlement/demo")
    if resp.status_code == 404:  # 公开数据缺失环境（CI）允许跳过
        pytest.skip("public_data unavailable")
    assert resp.status_code == 200
    assert resp.json()["lineage"] == "simulated_demo"
