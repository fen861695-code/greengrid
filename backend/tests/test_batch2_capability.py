"""Tests for batch-2 task 3: adjustable-capability profile / VPP access self-check.

Thresholds asserted here mirror the cited rules (Mengxi DR rule v1.0 art.5,
GB/T 44260-2024); if the rulebook changes, update module + tests together.
"""

from __future__ import annotations

import pytest

from greenflex import capability_profile as cp


def _tasks() -> list[dict[str, object]]:
    return [
        {
            "task_id": "t1",
            "task_type": "离线训练",
            "duration_hours": 6,
            "deadline_hours": 24,
            "interruptible": True,
            "gpu_count": 8000,
        },
        {
            "task_id": "t2",
            "task_type": "在线推理",
            "duration_hours": 24,
            "deadline_hours": 0.5,
            "gpu_count": 4000,
        },
        {
            "task_id": "t3",
            "task_type": "批处理渲染",
            "duration_hours": 2,
            "deadline_hours": 10,
            "gpu_count": 3000,
        },
    ]


# ---------------------------------------------------------------------------
# Response-class mapping (T/CES advance-notice bands)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(0.5, "T1"), (10, "T2"), (20, "T3"), (120, "T4"), (720, "T5"), (3000, "T6")],
)
def test_response_class_bands(minutes: float, expected: str) -> None:
    assert cp.response_class_for(minutes) == expected


# ---------------------------------------------------------------------------
# Profile mechanics
# ---------------------------------------------------------------------------


def test_profile_blocks_and_overview_consistent() -> None:
    out = cp.build_profile(_tasks(), it_mw=100)
    ov = out["site_overview"]
    # total = IT * (1 + cooling ratio)
    assert ov["total_load_mw"] == pytest.approx(135.0)
    # security load is never counted as adjustable
    assert ov["security_load_mw"] == pytest.approx(20.25)
    resources = {b["resource"]: b for b in out["resource_blocks"]}
    # 8000+3000 GPUs flexible = 11000 * 0.00065 = 7.15 MW; rigid t2 excluded
    assert resources["算力任务时移"]["capacity_mw"] == pytest.approx(7.15)
    # cooling 35MW * 15% = 5.25 MW
    assert resources["制冷系统柔性（预冷+温度回调）"]["capacity_mw"] == pytest.approx(5.25)
    assert ov["adjustable_mw"] == pytest.approx(12.4)
    assert 0 < ov["adjustable_depth_pct"] < 100


def test_compute_sustained_hours_from_real_slack() -> None:
    # slacks: t1 18h, t3 8h -> median 13h (data-driven, not the 4h fallback)
    out = cp.build_profile(_tasks(), it_mw=100)
    comp = next(b for b in out["resource_blocks"] if b["resource"] == "算力任务时移")
    assert comp["max_continuous_hours"] == pytest.approx(13.0)
    assert comp["basis"] == "data"


def test_empty_tasks_compute_block_zero_assumption() -> None:
    out = cp.build_profile(it_mw=100)
    comp = next(b for b in out["resource_blocks"] if b["resource"] == "算力任务时移")
    assert comp["capacity_mw"] == 0.0
    assert comp["basis"] == "assumption"
    # small 5MW site: cooling flexibility alone (5*1.35*0.35*0.15≈0.35MW)
    # cannot reach the 1MW large-user threshold
    small = cp.build_profile(it_mw=5)
    large_user = next(c for c in small["access_checklist"] if c["key"] == "mengxi_large_user_cap")
    assert large_user["passed"] is False


def test_storage_block_two_way_and_duration() -> None:
    out = cp.build_profile(_tasks(), it_mw=100, storage_power_mw=10, storage_capacity_mwh=40)
    sto = next(b for b in out["resource_blocks"] if b["resource"] == "用户侧储能")
    assert sto["capacity_mw"] == 10.0
    assert sto["max_continuous_hours"] == pytest.approx(4.0)
    assert "可增可减" in sto["direction"]
    assert sto["response_class"] == "T2"


def test_storage_omitted_without_power() -> None:
    out = cp.build_profile(_tasks(), it_mw=100)
    assert all(b["resource"] != "用户侧储能" for b in out["resource_blocks"])


def test_ups_never_sold() -> None:
    out = cp.build_profile(it_mw=100)
    ups = out["excluded_resources"][0]
    assert ups["capacity_mw"] == 0.0
    assert "不参与" in ups["decision"]


def test_adjustable_never_exceeds_non_security_load() -> None:
    # absurdly high release assumptions must still be capped below security floor
    out = cp.build_profile(
        it_mw=100,
        security_ratio=0.9,
        cooling_release_pct=1.0,
    )
    ov = out["site_overview"]
    assert ov["adjustable_mw"] <= ov["total_load_mw"] - ov["security_load_mw"] + 1e-9


def test_access_checklist_passes_with_enough_capacity() -> None:
    # big site with storage: clears 20MW aggregator threshold and 2h cumulative
    out = cp.build_profile(_tasks() * 3, it_mw=900, storage_power_mw=60, storage_capacity_mwh=240)
    by_key = {c["key"]: c for c in out["access_checklist"]}
    assert by_key["mengxi_aggregator_cap"]["passed"] is True
    assert by_key["gbt_peakshaving_cap"]["passed"] is True
    # every check cites a source document
    assert all(c["source"] for c in out["access_checklist"])


def test_bid_suggestion_day_ahead_excludes_storage_but_fast_includes() -> None:
    out = cp.build_profile(_tasks(), it_mw=100, storage_power_mw=10, storage_capacity_mwh=40)
    bid = out["bid_suggestion"]
    # day-ahead pool = compute 7.15 + cooling 5.25 = 12.4 (storage is T2 fast)
    assert bid["bid_capacity_mw"] == pytest.approx(12.4)
    assert bid["fast_response_mw"] > bid["bid_capacity_mw"]
    # D-1 invitation timeline present (Mengxi rule art.13)
    assert any("D-1" in step for step in bid["timeline"])
    assert "基线" in bid["baseline_method"]


def test_assumptions_listed_and_overrides_tracked() -> None:
    out = cp.build_profile(it_mw=100, cooling_ratio=0.2)
    assert "cooling_ratio=0.2" not in out["assumptions"]
    assert "cooling_ratio" in out["overridden_params"]
    assert any(a.startswith("security_ratio") for a in out["assumptions"])


def test_policy_refs_cited() -> None:
    out = cp.build_profile(it_mw=10)
    joined = " ".join(out["policy_refs"])
    assert "GB/T 44260" in joined and "蒙西" in joined and "357号" in joined


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------


async def test_capability_rules_endpoint(api_client) -> None:  # type: ignore[no-untyped-def]
    r = await api_client.get("/api/v1/electricity/capability/access-rules")
    assert r.status_code == 200
    body = r.json()
    keys = {rule["key"] for rule in body["rules"]}
    assert {"mengxi_large_user_cap", "mengxi_aggregator_cap", "gbt_peakshaving_cap"} <= keys
    assert "T5" in body["response_class_legend"]


async def test_capability_profile_endpoint(api_client) -> None:  # type: ignore[no-untyped-def]
    r = await api_client.post("/api/v1/electricity/capability/profile", json={"it_mw": 100})
    assert r.status_code == 200
    body = r.json()
    assert body["site_overview"]["total_load_mw"] == pytest.approx(135.0)
    assert len(body["resource_blocks"]) >= 2
    assert body["workload_rows"] == 0
