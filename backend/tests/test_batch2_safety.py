"""Tests for batch-2 item 4: safety_boundary gate + API endpoints."""

import pytest

from greenflex import safety_boundary as sb
from greenflex.routes import router

pytestmark = pytest.mark.asyncio


# ---------- cooling ----------


def test_cooling_recommended_pass():
    checks = sb.review_cooling(setpoint_c=24, drift_hours=1.5, step_c=0.4)
    assert all(c["level"] == "pass" for c in checks)


def test_cooling_28_warns_but_not_blocks():
    checks = sb.review_cooling(setpoint_c=28)
    (rec,) = [c for c in checks if c["key"] == "cool_recommended"]
    assert rec["level"] == "warn"  # inside A1 allowable, outside recommended


def test_cooling_33_blocks():
    checks = sb.review_cooling(setpoint_c=33)
    (hard,) = [c for c in checks if c["key"] == "cool_allowable"]
    assert hard["level"] == "block"


def test_cooling_drift_over_2h_blocks():
    checks = sb.review_cooling(drift_hours=3)
    assert checks[0]["level"] == "block"


def test_cooling_step_too_big_warns():
    checks = sb.review_cooling(step_c=0.8)
    assert checks[0]["level"] == "warn"


def test_liquid_condensation_margin_blocks():
    checks = sb.review_cooling(liquid_supply_c=18, dewpoint_c=17)
    assert checks[0]["level"] == "block"


# ---------- storage ----------


def test_storage_soc_hard_band_violation_blocks():
    checks = sb.review_storage(soc_series_pct=[50, 10, 50])
    assert checks[0]["level"] == "block"


def test_storage_soc_economic_band_warns():
    checks = sb.review_storage(soc_series_pct=[50, 92])
    (econ,) = [c for c in checks if c["key"] == "storage_soc_econ"]
    assert econ["level"] == "warn"


def test_storage_over_rating_blocks():
    checks = sb.review_storage(
        charge_mw=[5], discharge_mw=[12], rated_power_mw=10, local_load_mw=[20]
    )
    (power,) = [c for c in checks if c["key"] == "storage_power"]
    assert power["level"] == "block"


def test_storage_backfeed_blocks():
    checks = sb.review_storage(discharge_mw=[8], rated_power_mw=10, local_load_mw=[5])
    (bf,) = [c for c in checks if c["key"] == "storage_backfeed"]
    assert bf["level"] == "block"
    assert bf["violations"]
    # 展示给用户的证据必须是中文人话，禁止泄漏 Python 字典 repr
    assert "{" not in bf["actual"]
    assert "第0时段放8MW>负荷5MW" in bf["actual"]


# ---------- grid / direct supply ----------


def test_grid_backfeed_blocks_in_non_spot_region():
    checks = sb.review_grid_backfeed(
        renewable_mw=[10, 50], load_mw=[20, 30], spot_market_continuous=False
    )
    (bf,) = [c for c in checks if c["key"] == "grid_no_backfeed"]
    assert bf["level"] == "block"
    assert bf["violations"][0]["curtail_or_store_mw"] == 20
    assert "{" not in bf["actual"]
    assert "净负荷" in bf["actual"]


def test_grid_surplus_ok_in_continuous_spot_region():
    checks = sb.review_grid_backfeed(renewable_mw=[50], load_mw=[30], spot_market_continuous=True)
    assert checks[0]["level"] == "pass"


def test_grid_self_consumption_soft():
    checks = sb.review_grid_backfeed(renewable_mw=[5], load_mw=[20], annual_self_consumption_pct=55)
    (sc,) = [c for c in checks if c["key"] == "grid_self_consumption"]
    assert sc["level"] == "warn"


def test_grid_length_mismatch_raises():
    with pytest.raises(ValueError):
        sb.review_grid_backfeed(renewable_mw=[1, 2], load_mw=[1])


# ---------- electrical ----------


def test_electrical_over_capacity_blocks():
    checks = sb.review_electrical(total_load_mw=[100, 140], supply_capacity_mw=135)
    assert checks[0]["level"] == "block"


def test_security_load_shed_blocks():
    checks = sb.review_electrical(
        total_load_mw=[100],
        supply_capacity_mw=135,
        post_action_load_mw=[18],
        security_load_mw=19,
    )
    (sec,) = [c for c in checks if c["key"] == "electrical_security"]
    assert sec["level"] == "block"


# ---------- SLA ----------


def test_sla_energy_conservation_pass():
    checks = sb.review_sla(baseline_flex_mw=[3, 3, 3], optimized_flex_mw=[0, 9, 0])
    assert checks[0]["level"] == "pass"


def test_sla_energy_loss_blocks():
    checks = sb.review_sla(baseline_flex_mw=[3, 3, 3], optimized_flex_mw=[0, 8, 0])
    assert checks[0]["level"] == "block"


def test_sla_missed_deadline_blocks():
    checks = sb.review_sla(
        moved_tasks=[{"task_id": "t1", "scheduled_finish_hours": 20, "deadline_hours": 18}]
    )
    assert checks[0]["level"] == "block"


def test_sla_rigid_moved_blocks():
    checks = sb.review_sla(moved_tasks=[{"task_id": "r1", "flex_class": "rigid", "moved": True}])
    assert checks[0]["level"] == "block"


# ---------- DR ----------


def test_dr_within_deviation_pass():
    checks = sb.review_dr(declared_mw=10, actual_mw=10.3, sustained_minutes=60, max_minutes=120)
    assert all(c["level"] == "pass" for c in checks)


def test_dr_deviation_blocks():
    checks = sb.review_dr(declared_mw=10, actual_mw=10.7)
    assert checks[0]["level"] == "block"
    assert checks[0]["deviation_pct"] == pytest.approx(7.0, abs=0.01)


def test_dr_over_duration_blocks():
    checks = sb.review_dr(sustained_minutes=130, max_minutes=120)
    assert checks[0]["level"] == "block"


# ---------- aggregator ----------


def test_review_plan_empty_passes():
    out = sb.review_plan({})
    assert out["verdict"] == "pass"
    assert out["counts"]["total"] == 0


def test_review_plan_aggregates_block_and_feishu_urgent():
    out = sb.review_plan(
        {
            "cooling": {"setpoint_c": 33},
            "storage": {"soc_series_pct": [50]},
        }
    )
    assert out["verdict"] == "block"
    assert out["counts"]["block"] == 1
    alert = out["feishu_alert"]
    assert alert["level"] == "urgent" and alert["needs_approval"]
    assert "efficiency" in alert["suggested_agents"]


def test_review_plan_warn_only_does_not_require_approval():
    out = sb.review_plan({"cooling": {"setpoint_c": 28}})
    assert out["verdict"] == "warn"
    assert out["feishu_alert"]["needs_approval"] is False


def test_rules_catalog_complete():
    cat = sb.rules_catalog()
    assert len(cat["rules"]) == 18
    keys = {r["key"] for r in cat["rules"]}
    assert {"cool_allowable", "storage_soc_hard", "grid_no_backfeed", "dr_deviation"} <= keys
    assert tuple(cat["envelopes"]["soc_hard_pct"]) == (15.0, 95.0)
    assert len(cat["policy_refs"]) >= 5


# ---------- API ----------


async def test_safety_rules_endpoint(api_client):
    resp = await api_client.get("/api/v1/electricity/safety/rules")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["rules"]) == 18


async def test_safety_review_endpoint_block(api_client):
    resp = await api_client.post(
        "/api/v1/electricity/safety/review",
        json={"cooling": {"setpoint_c": 33}, "dr": {"declared_mw": 10, "actual_mw": 11}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["verdict"] == "block"
    assert body["counts"]["block"] == 2


async def test_safety_review_endpoint_bad_payload_422(api_client):
    # mismatched lengths -> ValueError -> 422
    resp = await api_client.post(
        "/api/v1/electricity/safety/review",
        json={"grid": {"renewable_mw": [1, 2], "load_mw": [1]}},
    )
    assert resp.status_code == 422


def test_router_has_safety_paths():
    paths = {r.path for r in router.routes}
    assert "/api/v1/electricity/safety/rules" in paths
    assert "/api/v1/electricity/safety/review" in paths
