"""CSV importer for real enterprise data (load curves, prices, workloads).

Design goals:
  * Zero third-party dependencies (stdlib ``csv``); enterprise Excel files can
    be "Save as CSV" — native .xlsx support is deferred to batch 2.
  * Accept both English canonical headers and common Chinese headers, since
    enterprise exports use Chinese column names.
  * Never raise on a single bad row: collect errors, skip the row, keep going.
  * Normalize records to canonical English keys consumed by the scheduler.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from greenflex.data_sources import DOMAIN_KEYS

# Canonical field -> accepted header aliases (lower-cased, stripped).
_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "timestamp": ("timestamp", "time", "时间", "时段", "时刻", "日期时间"),
    "total_mw": ("total_mw", "total_load_mw", "总负荷", "总负荷mw", "总功率", "总功率mw", "负荷mw"),
    "it_mw": ("it_mw", "it负荷", "it功率", "it负荷mw"),
    "cooling_mw": ("cooling_mw", "制冷负荷", "冷负荷", "制冷功率", "制冷mw"),
    "pue": ("pue", "电能利用效率"),
    "price_yuan_kwh": (
        "price_yuan_kwh",
        "price",
        "电价",
        "日前电价",
        "现货电价",
        "电价元每度",
        "电价(元/kwh)",
        "元/kwh",
    ),
    "green_ratio": ("green_ratio", "绿电占比", "可再生占比", "新能源占比", "绿电比例"),
    "carbon_intensity": ("carbon_intensity", "碳强度", "碳排放因子"),
    "task_id": ("task_id", "id", "任务id", "任务编号", "任务名称"),
    "task_type": ("task_type", "type", "任务类型", "类型"),
    "power_mw": ("power_mw", "功率mw", "负荷mw", "功率", "算力负荷mw"),
    "gpu_count": ("gpu_count", "gpu数", "卡数", "gpu数量"),
    "duration_hours": ("duration_hours", "持续时长h", "时长h", "持续小时", "运行时长h"),
    "deadline_hours": ("deadline_hours", "截止h", "最晚完成h", "截止时间h", "可等待h", "宽限h"),
    "interruptible": ("interruptible", "可中断", "是否可中断", "能否暂停"),
    "earliest_hour": ("earliest_hour", "最早开始h", "可开始h"),
    "latest_hour": ("latest_hour", "最晚开始h", "窗口结束h"),
}

REQUIRED_BY_DOMAIN: dict[str, tuple[str, ...]] = {
    "load_curve": ("timestamp", "total_mw"),
    "price_curve": ("timestamp", "price_yuan_kwh"),
    "workload": ("task_id", "task_type"),
}

MAX_ROWS = 4000  # 96 points * ~40 days, generous upper bound


@dataclass
class ImportResult:
    """Outcome of parsing one uploaded CSV file."""

    domain: str
    accepted: int = 0
    skipped: int = 0
    records: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    mapped_columns: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.accepted > 0 and not self.errors


def _normalize_header(name: str) -> str:
    return name.strip().lower().replace(" ", "").replace("（", "(").replace("）", ")")


def _build_header_map(header_row: list[str]) -> dict[int, str]:
    """Map source column index -> canonical field name."""
    alias_lookup = {
        alias.lower().replace(" ", ""): canonical
        for canonical, aliases in _HEADER_ALIASES.items()
        for alias in aliases
    }
    mapped: dict[int, str] = {}
    for idx, raw in enumerate(header_row):
        key = alias_lookup.get(_normalize_header(raw))
        if key:
            mapped[idx] = key
    return mapped


def parse_float(value: str, field_name: str, row_no: int, errors: list[str]) -> float | None:
    """Parse a number, tolerating percent signs, commas and unit suffixes."""
    text = (value or "").strip().replace(",", "").replace("％", "%")
    if not text:
        return None
    percent = text.endswith("%")
    text = text.rstrip("%").strip()
    # Strip common Chinese unit suffixes.
    for suffix in ("mw", "MW", "kWh", "张", "个"):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
    try:
        number = float(text)
    except ValueError:
        errors.append(f"第 {row_no} 行字段「{field_name}」不是数字：{value!r}")
        return None
    return number / 100 if percent else number


def parse_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "是", "可", "可以"}


def parse_csv(domain: str, text: str) -> ImportResult:
    """Parse CSV text for the given domain into canonical records."""
    if domain not in DOMAIN_KEYS:
        raise KeyError(f"unknown data domain: {domain}")
    result = ImportResult(domain=domain)
    # utf-8-sig transparently strips the BOM produced by Excel on Windows.
    reader = csv.reader(io.StringIO(text.lstrip("﻿"), newline=""))
    rows = list(reader)
    if not rows:
        result.errors.append("文件为空，没有任何内容")
        return result
    header_map = _build_header_map(rows[0])
    result.mapped_columns = {rows[0][i]: canonical for i, canonical in header_map.items()}
    required = REQUIRED_BY_DOMAIN[domain]
    missing = [c for c in required if c not in header_map.values()]
    if missing:
        labels = "、".join(missing)
        result.errors.append(f"缺少必需列：{labels}（请对照标准模板的表头）")
        return result

    for offset, raw_row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in raw_row):
            continue  # silently ignore blank lines
        record: dict[str, Any] = {}
        row_errors_before = len(result.errors)
        for idx, canonical in header_map.items():
            cell = raw_row[idx] if idx < len(raw_row) else ""
            if canonical in {"task_id", "task_type", "timestamp"}:
                record[canonical] = cell.strip()
            elif canonical == "interruptible":
                record[canonical] = parse_bool(cell)
            else:
                parsed = parse_float(cell, canonical, offset, result.errors)
                if parsed is not None:
                    record[canonical] = parsed
        # Required values must exist and be non-empty.
        valid = True
        for col in required:
            if record.get(col) in (None, ""):
                result.errors.append(f"第 {offset} 行缺少必需值「{col}」")
                valid = False
        if len(result.errors) > row_errors_before or not valid:
            result.skipped += 1
            continue
        result.records.append(record)
        result.accepted += 1
        if result.accepted >= MAX_ROWS:
            result.warnings.append(f"超过 {MAX_ROWS} 行上限，后续行未读取")
            break
    if result.accepted == 0 and not result.errors:
        result.errors.append("表头之后没有任何数据行")
    return result


# Canonical CSV templates (header + one example row), downloadable from the UI.
TEMPLATES: dict[str, str] = {
    "load_curve": ("timestamp,total_mw,it_mw,cooling_mw,pue\n2026-09-01 00:00,12.5,9.8,2.1,1.24\n"),
    "price_curve": (
        "timestamp,price_yuan_kwh,green_ratio,carbon_intensity\n2026-09-01 00:00,0.285,0.62,0.48\n"
    ),
    "workload": (
        "task_id,task_type,power_mw,gpu_count,duration_hours,deadline_hours,"
        "interruptible,earliest_hour,latest_hour\n"
        "T001,离线训练,2.0,256,4,12,是,0,20\n"
    ),
}
