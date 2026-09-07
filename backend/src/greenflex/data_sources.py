"""Data-source status registry (live/simulated dual mode).

The electricity panels historically rendered only built-in simulated data.
This registry records, per data domain, whether the backend currently holds
real imported data ("live") or falls back to the built-in sample data
("simulated"). Imported datasets live in process memory only — they are never
written to disk or the database, matching the enterprise requirement that
customer data stays inside the deployment and is minimally retained.
"""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class DataMode(StrEnum):
    """Where the data shown on a panel comes from."""

    LIVE = "live"  # real data imported by the operator
    SIMULATED = "simulated"  # built-in sample data


@dataclass(frozen=True)
class DomainSpec:
    """Metadata describing one importable data domain."""

    key: str
    label: str
    description: str
    required_columns: tuple[str, ...]


# Import order matters for the UI wizard.
DOMAINS: tuple[DomainSpec, ...] = (
    DomainSpec(
        "load_curve",
        "机房负荷曲线",
        "15分钟或小时级：总负荷、IT负荷、制冷负荷、PUE",
        ("timestamp", "total_mw"),
    ),
    DomainSpec(
        "price_curve",
        "市场电价曲线",
        "96点或24点：电价、绿电占比、碳强度（后两项可选）",
        ("timestamp", "price_yuan_kwh"),
    ),
    DomainSpec(
        "workload",
        "算力任务清单",
        "任务类型、功率/GPU数、截止时间、是否可中断",
        ("task_id", "task_type"),
    ),
)

DOMAIN_KEYS: frozenset[str] = frozenset(d.key for d in DOMAINS)


@dataclass
class DomainStatus:
    """Current state of one domain."""

    key: str
    label: str
    mode: DataMode = DataMode.SIMULATED
    rows: int = 0
    updated_at: str | None = None
    source_file: str | None = None
    note: str | None = None
    # Provenance when live: "enterprise" (CSV upload) or "public" (open dataset)
    source: str | None = None


class DataSourceRegistry:
    """Thread-safe holder of imported datasets and their status."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._status: dict[str, DomainStatus] = {
            d.key: DomainStatus(key=d.key, label=d.label) for d in DOMAINS
        }
        self._datasets: dict[str, list[dict[str, Any]]] = {d.key: [] for d in DOMAINS}

    def mark_imported(
        self,
        domain: str,
        records: list[dict[str, Any]],
        source_file: str,
        updated_at: str,
        source: str = "enterprise",
        note: str | None = None,
    ) -> None:
        """Record a successfully imported dataset.

        source="enterprise": operator CSV upload; source="public": bundled open
        dataset loaded through the public-data/tariff adapters.
        """
        if domain not in DOMAIN_KEYS:
            raise KeyError(f"unknown data domain: {domain}")
        with self._lock:
            self._datasets[domain] = list(records)
            status = self._status[domain]
            status.mode = DataMode.LIVE
            status.rows = len(records)
            status.updated_at = updated_at
            status.source_file = source_file
            status.source = source
            status.note = note or (
                "已导入企业真实数据" if source == "enterprise" else "已载入公开数据"
            )

    def reset_domain(self, domain: str) -> None:
        """Drop imported data for one domain (back to simulation)."""
        if domain not in DOMAIN_KEYS:
            raise KeyError(f"unknown data domain: {domain}")
        with self._lock:
            self._datasets[domain] = []
            status = self._status[domain]
            status.mode = DataMode.SIMULATED
            status.rows = 0
            status.updated_at = None
            status.source_file = None
            status.source = None
            status.note = None

    def get_dataset(self, domain: str) -> list[dict[str, Any]]:
        """Return a defensive copy of imported records (empty when simulated)."""
        with self._lock:
            return list(self._datasets.get(domain, ()))

    def is_live(self, domain: str) -> bool:
        with self._lock:
            return self._status[domain].mode == DataMode.LIVE

    def snapshot(self) -> dict[str, Any]:
        """Full status payload for the data-source badge and wizard."""
        with self._lock:
            domains = [asdict(s) for s in self._status.values()]
        live_count = sum(1 for d in domains if d["mode"] == DataMode.LIVE)
        return {
            "overall": DataMode.LIVE if live_count else DataMode.SIMULATED,
            "live_count": live_count,
            "simulated_count": len(domains) - live_count,
            "domains": domains,
            "domain_specs": [asdict(d) for d in DOMAINS],
        }


# Process-wide singleton (mirrors the in-memory feishu message stream pattern).
registry = DataSourceRegistry()
