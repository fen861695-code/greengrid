"""Compute workload flexibility classification (batch-1 task 4).

Grounded in the IEEE Access 2024 taxonomy of delay-tolerant workloads in data
center microgrids:

  * rigid               — latency-sensitive, cannot be moved (online inference)
  * deferrable_short    — short jobs that may be postponed to cheaper hours
  * continuous_long     — long jobs needing one contiguous run window
  * interruptible_long  — long jobs that may be paused/resumed across periods

Classification uses only fields an operator can realistically export:
task type, duration, deadline, interruptibility.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class FlexClass(StrEnum):
    """Flexibility class of a compute task."""

    RIGID = "rigid"
    DEFERRABLE_SHORT = "deferrable_short"
    CONTINUOUS_LONG = "continuous_long"
    INTERRUPTIBLE_LONG = "interruptible_long"


CLASS_LABELS_ZH: dict[FlexClass, str] = {
    FlexClass.RIGID: "刚性不可调",
    FlexClass.DEFERRABLE_SHORT: "短时可推迟",
    FlexClass.CONTINUOUS_LONG: "长时连续",
    FlexClass.INTERRUPTIBLE_LONG: "长时可中断",
}

# Task-type keyword groups (Chinese + English, case-insensitive).
_RIGID_TYPES = ("推理", "在线", "实时", "inference", "online", "realtime", "serving", "api")
_INTERRUPTIBLE_HINT_TYPES = ("离线", "批处理", "渲染", "batch", "offline", "render")
_LONG_TASK_HOURS = 4.0  # at/above this duration a job counts as "long"
_TIGHT_DEADLINE_HOURS = 1.0  # tighter than this leaves no room to move


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def classify_task(task: dict[str, Any]) -> tuple[FlexClass, str]:
    """Return (flexibility class, human-readable reason) for one task record."""
    task_type = str(task.get("task_type", "")).strip().lower()
    duration = _as_float(task.get("duration_hours"))
    deadline = _as_float(task.get("deadline_hours"))
    interruptible = bool(task.get("interruptible", False))

    if any(k in task_type for k in _RIGID_TYPES):
        return FlexClass.RIGID, "在线/推理类任务对延迟敏感，不能错峰"
    if interruptible:
        return FlexClass.INTERRUPTIBLE_LONG, "任务允许中断/暂停，可拆分到多个低价时段"
    if deadline is not None and deadline <= _TIGHT_DEADLINE_HOURS:
        return FlexClass.RIGID, "截止时间不足 1 小时，没有错峰空间"
    is_long = duration is not None and duration >= _LONG_TASK_HOURS
    if is_long:
        return FlexClass.CONTINUOUS_LONG, "持续时间长且不可中断，需要一个连续的低价窗口"
    if any(k in task_type for k in _INTERRUPTIBLE_HINT_TYPES) or deadline is not None:
        return FlexClass.DEFERRABLE_SHORT, "短任务且有宽限时间，可整体推迟到低价时段"
    # No flexibility information at all -> treat conservatively as rigid.
    return FlexClass.RIGID, "缺少时长/截止时间信息，按刚性保守处理"


@dataclass(frozen=True)
class ClassBreakdown:
    flex_class: FlexClass
    label_zh: str
    task_count: int
    power_mw: float


def assess_portfolio(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate flexible potential of a task portfolio.

    ``power_mw`` comes from the ``power_mw`` field; when absent it is estimated
    from ``gpu_count`` at 0.00065 MW per GPU (≈650 W per AI accelerator incl.
    cooling overhead, an explicit, overridable planning assumption).
    """
    kw_per_gpu = 0.00065
    per_task: list[dict[str, Any]] = []
    buckets: dict[FlexClass, dict[str, float]] = {fc: {"count": 0.0, "mw": 0.0} for fc in FlexClass}
    total_mw = 0.0
    for task in tasks:
        flex, reason = classify_task(task)
        power = _as_float(task.get("power_mw"))
        if power is None:
            gpus = _as_float(task.get("gpu_count"))
            power = round(gpus * kw_per_gpu, 4) if gpus else 0.0
        total_mw += power
        bucket = buckets[flex]
        bucket["count"] += 1
        bucket["mw"] += power
        per_task.append(
            {
                "task_id": task.get("task_id"),
                "flex_class": flex.value,
                "label_zh": CLASS_LABELS_ZH[flex],
                "power_mw": round(power, 4),
                "reason": reason,
            }
        )

    breakdown: list[ClassBreakdown] = []
    flexible_mw = 0.0
    for fc in FlexClass:
        info = buckets[fc]
        breakdown.append(
            ClassBreakdown(
                flex_class=fc,
                label_zh=CLASS_LABELS_ZH[fc],
                task_count=int(info["count"]),
                power_mw=round(info["mw"], 4),
            )
        )
        if fc != FlexClass.RIGID:
            flexible_mw += info["mw"]
    flexible_pct = round(100 * flexible_mw / total_mw, 1) if total_mw else 0.0
    return {
        "task_count": len(tasks),
        "total_mw": round(total_mw, 4),
        "flexible_mw": round(flexible_mw, 4),
        "rigid_mw": round(buckets[FlexClass.RIGID]["mw"], 4),
        "flexible_pct": flexible_pct,
        "breakdown": [
            {
                "flex_class": b.flex_class.value,
                "label_zh": b.label_zh,
                "task_count": b.task_count,
                "power_mw": b.power_mw,
            }
            for b in breakdown
        ],
        "per_task": per_task,
        "assumption": (
            "缺 power_mw 时按单卡约0.65kW（含制冷）估算，可在导入数据中直接给出实际功率覆盖"
        ),
    }
