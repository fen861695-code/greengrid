"""Day-ahead compute-power coordination scheduler, v1 (batch-1 task 5).

The optimizer moves *flexible* compute load (classified by ``workload_model``)
away from expensive / carbon-intensive periods toward cheap, green periods,
while keeping rigid load untouched and total flexible energy conserved.

Why a greedy heuristic instead of an LP solver for v1:
  * no third-party dependency (scipy is not in the project);
  * every scheduling decision is explainable to a competition jury and to an
    enterprise operator;
  * the bi-level / robust optimization from the 《电网技术》 literature can be
    slotted in later behind the same input/output contract.

Periods may be 24 (hourly) or 96 (15-minute); all math is period-count
agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from greenflex import electricity
from greenflex.data_sources import registry

# Illustrative renewable-availability curve for the built-in sample (24h):
# wind-rich night + solar-rich midday. Clearly labelled simulated in output.
_SAMPLE_GREEN_24 = [
    0.72,
    0.75,
    0.78,
    0.8,
    0.79,
    0.74,
    0.62,
    0.5,
    0.45,
    0.48,
    0.55,
    0.66,
    0.74,
    0.78,
    0.76,
    0.7,
    0.58,
    0.46,
    0.4,
    0.44,
    0.52,
    0.6,
    0.66,
    0.7,
]


@dataclass(frozen=True)
class OptimizationInput:
    """Validated optimizer input."""

    prices: list[float]
    rigid_mw: list[float]
    baseline_flex_mw: list[float]
    green_ratio: list[float]
    period_minutes: float = 60.0
    green_weight: float = 0.05
    # Default 0: the optimized schedule must never create a new peak above the
    # baseline peak (true peak shaving). Operators may allow headroom explicitly.
    peak_headroom: float = 0.0
    labels: list[str] | None = None


def _equal_lengths(*series: list[float]) -> int:
    length = len(series[0])
    if length == 0:
        raise ValueError("输入序列不能为空")
    for series_item in series[1:]:
        if len(series_item) != length:
            raise ValueError("价格、刚性负荷、柔性负荷序列长度必须一致")
    return length


def optimize_day_ahead(opt: OptimizationInput) -> dict[str, Any]:
    """Run the day-ahead flexible-load shifting optimization.

    Returns per-period schedules plus monetary/green/peak metrics.
    """
    n = _equal_lengths(opt.prices, opt.rigid_mw, opt.baseline_flex_mw, opt.green_ratio)
    if any(p < 0 for p in opt.rigid_mw) or any(f < 0 for f in opt.baseline_flex_mw):
        raise ValueError("负荷不能为负数")
    if opt.period_minutes <= 0:
        raise ValueError("period_minutes 必须为正")

    # Effective score: prefer cheap AND green. green_weight converts green
    # share into a yuan/kWh-equivalent discount (explicit planning parameter).
    scores = [opt.prices[t] - opt.green_weight * opt.green_ratio[t] for t in range(n)]
    baseline_total = [opt.rigid_mw[t] + opt.baseline_flex_mw[t] for t in range(n)]
    peak_cap = max(baseline_total) * (1 + opt.peak_headroom)

    # Conserve total flexible energy; reallocate it MW-period by MW-period to
    # the cheapest periods that still have headroom under the peak cap.
    flex_energy = sum(opt.baseline_flex_mw)
    remaining_cap = [peak_cap - opt.rigid_mw[t] for t in range(n)]
    optimized_flex = [0.0] * n
    order = sorted(range(n), key=lambda t: scores[t])
    for t in order:
        if flex_energy <= 1e-9:
            break
        take = min(max(remaining_cap[t], 0.0), flex_energy)
        optimized_flex[t] = take
        flex_energy -= take
    if flex_energy > 1e-6:
        # Cap too tight to place everything: spread the remainder proportionally.
        for t in order:
            extra = min(flex_energy, max(opt.rigid_mw[t], 0.0001))
            optimized_flex[t] += extra
            flex_energy -= extra
            if flex_energy <= 1e-9:
                break

    # 绿电消纳硬底线（算电协同承诺）：优化后绿电加权电量不得低于优化前。
    # 贪心按"电价-绿电折价"综合分分配，便宜时段若不够绿会让消纳微降；
    # 用"低绿时段→高绿时段且仍有峰值裕量"的对调修复，同增益优先低电价时段。
    def _green_energy(flex: list[float]) -> float:
        return sum((opt.rigid_mw[t] + flex[t]) * opt.green_ratio[t] for t in range(n))

    green_base = _green_energy(opt.baseline_flex_mw)
    for _ in range(n):
        if _green_energy(optimized_flex) + 1e-9 >= green_base:
            break
        best: tuple[tuple[float, float], int, int] | None = None
        for a in range(n):
            if optimized_flex[a] <= 1e-9:
                continue
            for b in range(n):
                room = peak_cap - opt.rigid_mw[b] - optimized_flex[b]
                if room <= 1e-9 or opt.green_ratio[b] <= opt.green_ratio[a] + 1e-9:
                    continue
                gain = opt.green_ratio[b] - opt.green_ratio[a]
                key = (round(gain, 6), -(opt.prices[b] - opt.prices[a]))
                if best is None or key > best[0]:
                    best = (key, a, b)
        if best is None:
            break
        _, donor, recv = best
        move = min(
            optimized_flex[donor],
            peak_cap - opt.rigid_mw[recv] - optimized_flex[recv],
        )
        if move <= 1e-9:
            break
        optimized_flex[donor] -= move
        optimized_flex[recv] += move

    optimized_total = [round(opt.rigid_mw[t] + optimized_flex[t], 4) for t in range(n)]
    kwh_per_mw = opt.period_minutes / 60.0 * 1000.0

    def _cost(load: list[float]) -> float:
        return sum(load[t] * kwh_per_mw * opt.prices[t] for t in range(n))

    baseline_cost = _cost(baseline_total)
    optimized_cost = _cost(optimized_total)
    savings = baseline_cost - optimized_cost

    def _green_share(load: list[float]) -> float:
        denom = sum(load)
        if denom <= 0:
            return 0.0
        return sum(load[t] * opt.green_ratio[t] for t in range(n)) / denom

    shifted_mwh = (
        sum(abs(optimized_flex[t] - opt.baseline_flex_mw[t]) for t in range(n))
        * opt.period_minutes
        / 60.0
        / 2.0  # half because moved-out == moved-in
    )
    labels = opt.labels or [f"{t:02d}:{(t * int(opt.period_minutes)) % 60:02d}" for t in range(n)]
    periods = [
        {
            "period": t,
            "label": labels[t],
            "price": round(opt.prices[t], 4),
            "green_ratio": round(opt.green_ratio[t], 3),
            "rigid_mw": round(opt.rigid_mw[t], 4),
            "baseline_flex_mw": round(opt.baseline_flex_mw[t], 4),
            "optimized_flex_mw": round(optimized_flex[t], 4),
            "baseline_total_mw": round(baseline_total[t], 4),
            "optimized_total_mw": optimized_total[t],
        }
        for t in range(n)
    ]
    return {
        "period_count": n,
        "period_minutes": opt.period_minutes,
        "metrics": {
            "baseline_cost_yuan": round(baseline_cost, 2),
            "optimized_cost_yuan": round(optimized_cost, 2),
            "savings_yuan": round(savings, 2),
            "savings_pct": round(100 * savings / baseline_cost, 2) if baseline_cost else 0.0,
            "peak_before_mw": round(max(baseline_total), 4),
            "peak_after_mw": round(max(optimized_total), 4),
            "peak_shaving_mw": round(max(baseline_total) - max(optimized_total), 4),
            "shifted_energy_mwh": round(shifted_mwh, 3),
            "green_share_before_pct": round(100 * _green_share(baseline_total), 2),
            "green_share_after_pct": round(100 * _green_share(optimized_total), 2),
        },
        "periods": periods,
    }


def _sample_input() -> OptimizationInput:
    """Built-in 24h demo built from existing simulated electricity data."""
    prices = [float(x) for x in cast(Any, electricity.PRICE_DAILY)["price"]]
    original = [float(x) for x in cast(Any, electricity.LOAD_CURVES)["original"]]
    rigid = [round(v * 0.8, 3) for v in original]
    flex = [round(v * 0.2, 3) for v in original]
    labels = [f"{h:02d}:00" for h in range(24)]
    return OptimizationInput(
        prices=prices,
        rigid_mw=rigid,
        baseline_flex_mw=flex,
        green_ratio=_SAMPLE_GREEN_24,
        period_minutes=60.0,
        labels=labels,
    )


def _input_from_imports(green_weight: float, peak_headroom: float) -> tuple[OptimizationInput, str]:
    """Build optimizer input from imported datasets; fall back to sample."""
    price_rows = registry.get_dataset("price_curve")
    load_rows = registry.get_dataset("load_curve")
    if not price_rows and not load_rows:
        opt = _sample_input()
        return OptimizationInput(
            prices=opt.prices,
            rigid_mw=opt.rigid_mw,
            baseline_flex_mw=opt.baseline_flex_mw,
            green_ratio=opt.green_ratio,
            period_minutes=opt.period_minutes,
            green_weight=green_weight,
            peak_headroom=peak_headroom,
            labels=opt.labels,
        ), "simulated"

    # 某个域整段缺失时，用内置示例曲线整体兜底（不能逐行填 0，否则成本为 0）。
    sample = _sample_input()
    n = max(len(price_rows) or len(sample.prices), len(load_rows) or len(sample.rigid_mw))

    def _at(seq: list[float], t: int) -> float:
        return seq[t] if t < len(seq) else seq[t % len(seq)]

    sample_labels: list[str] = sample.labels or [str(i) for i in range(len(sample.prices))]

    prices: list[float] = []
    green: list[float] = []
    total_load: list[float] = []
    it_load: list[float | None] = []
    labels: list[str] = []
    for t in range(n):
        if price_rows:
            p_row = price_rows[t] if t < len(price_rows) else {}
            prices.append(float(p_row.get("price_yuan_kwh", _at(sample.prices, t))))
            green.append(float(p_row.get("green_ratio", _at(sample.green_ratio, t))))
            labels.append(str(p_row.get("timestamp", t)))
        else:
            prices.append(_at(sample.prices, t))
            green.append(_at(sample.green_ratio, t))
            labels.append(str(sample_labels[t]) if t < len(sample_labels) else str(t))
        if load_rows:
            l_row = load_rows[t] if t < len(load_rows) else {}
            total_load.append(float(l_row.get("total_mw", 0.0)))
            it_load.append(l_row.get("it_mw"))
            if not price_rows:
                labels[t] = str(l_row.get("timestamp", labels[t]))
        else:
            # 没有载入负荷：整体用示例刚性/弹性负荷兜底
            total_load.append(_at(sample.rigid_mw, t) + _at(sample.baseline_flex_mw, t))
            it_load.append(None)
    # Rigid = IT load when provided, else assume 80% rigid / 20% flexible.
    rigid: list[float] = []
    for t in range(n):
        it_value = it_load[t]
        if it_value is not None:
            rigid.append(round(float(it_value), 4))
        elif load_rows:
            rigid.append(round(total_load[t] * 0.8, 4))
        else:
            rigid.append(round(_at(sample.rigid_mw, t), 4))
    flex: list[float] = []
    for t in range(n):
        if load_rows:
            flex.append(round(max(total_load[t] - rigid[t], 0.0), 4))
        else:
            flex.append(round(_at(sample.baseline_flex_mw, t), 4))
    period_minutes = 15.0 if n == 96 else 60.0
    source = "live" if price_rows and load_rows else "live+sample"
    return OptimizationInput(
        prices=prices,
        rigid_mw=rigid,
        baseline_flex_mw=flex,
        green_ratio=green,
        period_minutes=period_minutes,
        green_weight=green_weight,
        peak_headroom=peak_headroom,
        labels=labels,
    ), source


def run_day_ahead(
    green_weight: float = 0.05,
    peak_headroom: float = 0.0,
    green_override: list[float] | None = None,
    price_override: list[float] | None = None,
    price_source_label: str | None = None,
) -> dict[str, Any]:
    """High-level entry used by the API: picks imported data or the sample.

    price_override: 显式注入的 24/96 点电价（元/kWh），用于让自动驾驶默认走
    国内电价而不是内置模拟曲线；长度需与优化周期一致。price_source_label 是
    给人看的来源说明（如“公开:蒙西分时电价(220kV,2026-04)”）。
    """
    opt, source = _input_from_imports(green_weight, peak_headroom)
    overrides: dict[str, Any] = {}
    if green_override is not None and len(green_override) == len(opt.prices):
        overrides["green_ratio"] = [float(x) for x in green_override]
    if price_override is not None and len(price_override) == len(opt.prices):
        opt_prices = [float(x) for x in price_override]
        overrides["prices"] = opt_prices
        if price_source_label:
            source = price_source_label
    if overrides:
        opt = OptimizationInput(
            prices=overrides.get("prices", opt.prices),
            rigid_mw=opt.rigid_mw,
            baseline_flex_mw=opt.baseline_flex_mw,
            green_ratio=overrides.get("green_ratio", opt.green_ratio),
            period_minutes=opt.period_minutes,
            green_weight=opt.green_weight,
            peak_headroom=opt.peak_headroom,
            labels=opt.labels,
        )
    result = optimize_day_ahead(opt)
    result["source"] = source
    return result
