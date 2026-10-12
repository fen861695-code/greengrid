"""第二批第11项：日内滚动优化（触发式）测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import rolling_dispatch

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="需要 public_data 公开数据集")


def _toy_inputs(**over):
    prices = [0.45 if h not in (18, 19, 20) else 0.67 for h in range(24)]
    rigid = [80 + 10 * (1 if 8 <= h <= 20 else 0) for h in range(24)]
    flex = [x * 0.15 for x in rigid]
    green = [0.5 for _ in range(24)]
    base = dict(
        prices_da=prices,
        rigid_fc=rigid,
        flex_fc=flex,
        green_fc=green,
        rigid_real=rigid,
        flex_real=flex,
        green_real=green,
    )
    base.update(over)
    return base


def test_hold_when_no_trigger():
    """无新信息（阈值拉满）时全部 hold，滚动结果与死守日前完全一致。"""
    out = rolling_dispatch.rolling_replay(
        **_toy_inputs(), price_trigger_pct=99, load_trigger_mw=9999
    )
    assert out["policy"] == "hold-on-no-trigger"
    assert out["replan_count"] == 0
    assert out["hold_count"] == 5
    assert out["costs_yuan"]["intraday_rolling"] == out["costs_yuan"]["day_ahead_only"]
    assert out["savings_yuan"]["rolling_beats_dayahead"] == 0


def test_price_trigger_replans():
    """剩余时段价格大幅更新时触发重排。"""
    inp = _toy_inputs()
    now = list(inp["prices_da"])
    for h in (13, 14, 15):
        now[h] *= 3
    for h in (20, 21, 22):
        now[h] *= 0.3
    out = rolling_dispatch.rolling_replay(**inp, prices_now=now, load_trigger_mw=9999)
    assert out["replan_count"] >= 1
    fired = [x for x in out["roll_log"] if x["action"] == "replan"]
    assert all(any(t.startswith("price") for t in x["triggers"]) for x in fired)


def test_backtest_evidence_constant():
    ev = rolling_dispatch.BACKTEST_EVIDENCE
    assert ev["days"] == 41
    assert ev["scheduled_replan_winrate_pct"] == 0
    assert ev["repro_script"].endswith("backtest_rolling.py")


@pytest.mark.parametrize("bad", ["length", "points", "negative", "green"])
def test_invalid_inputs(bad):
    inp = _toy_inputs()
    if bad == "length":
        inp["rigid_real"] = inp["rigid_real"][:-1]
    elif bad == "points":
        inp["prices_da"] = inp["prices_da"] + [0.4]
    elif bad == "negative":
        inp["rigid_fc"] = [-1.0] * 24
    elif bad == "green":
        inp["green_fc"] = [1.5] * 24
    with pytest.raises(rolling_dispatch.RollingDispatchError):
        rolling_dispatch.rolling_replay(**inp)


def test_bad_roll_points():
    with pytest.raises(rolling_dispatch.RollingDispatchError):
        rolling_dispatch.rolling_replay(**_toy_inputs(), roll_at=(0, 8))


def test_safety_guard_runs_each_replan():
    """容量给得极小时，安全门应在重排轮次记录违规。"""
    inp = _toy_inputs()
    now = list(inp["prices_da"])
    for h in range(12, 24):
        now[h] *= 2
    out = rolling_dispatch.rolling_replay(
        **inp, prices_now=now, load_trigger_mw=9999, supply_capacity_mw=1.0
    )
    assert out["safety_violation_count"] >= 1
    assert any(x["safety_verdict"] == "fail" for x in out["roll_log"])


def test_series_length_and_keys():
    out = rolling_dispatch.rolling_replay(**_toy_inputs())
    ser = out["series"]
    assert len(ser["hours"]) == 24
    for k in ("prices_da", "rigid_real_mw", "flex_dayahead_mw", "flex_rolling_mw"):
        assert len(ser[k]) == 24


@requires_public
def test_demo_real_data_outcome():
    d = rolling_dispatch.demo_rolling()
    assert d["lineage"] == "historical_replay"
    assert d["replan_count"] >= 1
    assert d["safety_violation_count"] == 0
    # 价格排序反转情景下，滚动应跑赢死守日前
    assert d["savings_yuan"]["rolling_beats_dayahead"] > 0
    assert d["demo_inputs"]["load_day_index"] == 200
    assert "1630号" in d["demo_inputs"]["tariff"]
    # 三套成本都非负、点数齐全
    assert all(v >= 0 for v in d["costs_yuan"].values())
    assert len(d["series"]["flex_rolling_mw"]) == 24


@requires_public
async def test_evidence_endpoint(api_client):
    r = await api_client.get("/api/v1/electricity/rolling/evidence")
    assert r.status_code == 200
    assert r.json()["days"] == 41


@requires_public
async def test_demo_endpoint(api_client):
    r = await api_client.post("/api/v1/electricity/rolling/demo")
    assert r.status_code == 200
    body = r.json()
    assert body["policy"] == "hold-on-no-trigger"
    assert "roll_log" in body


async def test_replay_endpoint_validation(api_client):
    r = await api_client.post("/api/v1/electricity/rolling/replay", json={"prices_da": [0.4]})
    assert r.status_code == 422


async def test_replay_endpoint_ok(api_client):
    inp = _toy_inputs()
    r = await api_client.post("/api/v1/electricity/rolling/replay", json=inp)
    assert r.status_code == 200
    assert r.json()["hold_count"] == 5
