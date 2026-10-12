"""全功能生产模拟中发现问题的回归测试（2026-09-09）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import forecasting
from greenflex.carbon_billing import resolve_factor
from greenflex.scheduler import OptimizationInput, optimize_day_ahead

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="public_data 目录不存在")


def test_optimizer_never_reduces_green_share_adversarial() -> None:
    """电价与绿电反相关（便宜时段不绿）时，优化后绿电消纳也不得低于优化前。"""
    n = 24
    green = [t / 23 for t in range(n)]  # 0→1 单调上升
    prices = list(green)  # 越绿越贵，贪心会往低绿时段搬
    rigid = [50.0] * n
    flex = [10.0 + 2 * ((-1) ** t) for t in range(n)]
    out = optimize_day_ahead(
        OptimizationInput(
            prices=prices,
            rigid_mw=rigid,
            baseline_flex_mw=flex,
            green_ratio=green,
            period_minutes=60,
            green_weight=0.05,
        )
    )
    m = out["metrics"]
    assert m["green_share_after_pct"] + 1e-9 >= m["green_share_before_pct"]
    total_before = sum(rigid) + sum(flex)
    total_after = sum(p["optimized_total_mw"] for p in out["periods"])
    assert total_after == pytest.approx(total_before, abs=1e-3)


def test_unknown_load_source_is_value_error_not_keyerror() -> None:
    """未知负荷轨迹属于参数错误（422），不应抛 KeyError 被映射成 404。"""
    with pytest.raises(ValueError, match="未知任务轨迹来源"):
        forecasting.load_forecast("mars", 200, 100.0)


@requires_public
def test_resolve_factor_accepts_province_suffix() -> None:
    """用户输入'广东省'应归一化到官方短名'广东'。"""
    got = resolve_factor("广东省")
    assert got["factor"] == pytest.approx(0.4403)
    assert got["name"] == "广东"
