"""Extra unit tests for EnergyEstimator helpers and retained L4/L5 analytical paths."""

from __future__ import annotations

import pytest

from greenflex.energy_estimator import (
    EnergyEstimator,
    _parse_parameter_count,
    get_default_benchmarks,
)
from greenflex.models import GpuEnergyProfileRecord, ModelEnergyBenchmarkRecord


def _estimator(
    *,
    profiles: list[GpuEnergyProfileRecord] | None = None,
    local_gpu: str = "rtx-3060-laptop",
) -> EnergyEstimator:
    benchmarks = [ModelEnergyBenchmarkRecord(**b) for b in get_default_benchmarks()]
    return EnergyEstimator(
        benchmarks=benchmarks,
        gpu_profiles=profiles or [],
        local_gpu_model=local_gpu,
    )


PARSE_CASES = [
    ("7B", 7.0),
    ("1.5B", 1.5),
    (" 7b ", 7.0),
    ("2T", 2000.0),
    ("500M", 0.5),
    ("7000000000", 7.0),
    ("", None),
    ("unknown", None),
]


@pytest.mark.parametrize(("raw", "expected"), PARSE_CASES)
def test_parse_parameter_count(raw: str, expected: float | None) -> None:
    result = _parse_parameter_count(raw)
    assert result == pytest.approx(expected) if expected is not None else result is None


def test_flops_estimate_floors() -> None:
    result = EnergyEstimator._flops_estimate(7.0)
    assert result["energy_micro_wh_per_1k"] >= 50_000
    assert result["tokens_per_second"] >= 1


def test_analytical_estimate_basic() -> None:
    estimator = _estimator()
    result = estimator._analytical_estimate(7.0, 4)
    assert result["energy_micro_wh_per_1k"] >= 10_000
    assert result["tokens_per_second"] >= 1


def test_analytical_estimate_applies_calibration() -> None:
    profile = GpuEnergyProfileRecord(
        id="p1",
        gpu_model="rtx-3060-laptop",
        efficiency_factor=0.8,
        calibration_sample_count=3,
    )
    estimator = _estimator(profiles=[profile])
    plain = _estimator()._analytical_estimate(7.0, 4)
    calibrated = estimator._analytical_estimate(7.0, 4)
    assert calibrated["energy_micro_wh_per_1k"] == int(plain["energy_micro_wh_per_1k"] * 0.8)


def test_gpu_normalization_from_known_specs() -> None:
    estimator = _estimator(local_gpu="rtx-4090")
    factor = estimator._gpu_efficiency_normalization("a100-80gb")
    assert 0.3 <= factor <= 3.0


def test_gpu_normalization_unknown_without_profiles_is_unit() -> None:
    estimator = _estimator()
    assert estimator._gpu_efficiency_normalization("mystery-gpu") == 1.0


def test_gpu_normalization_from_calibrated_profiles() -> None:
    source = GpuEnergyProfileRecord(id="s", gpu_model="mystery-source", efficiency_factor=1.2)
    local = GpuEnergyProfileRecord(id="l", gpu_model="rtx-3060-laptop", efficiency_factor=0.9)
    estimator = _estimator(profiles=[source, local])
    # local / source = 0.9 / 1.2 = 0.75
    assert estimator._gpu_efficiency_normalization("mystery-source") == pytest.approx(0.75)


def test_gpu_normalization_local_profile_adjusts_spec_factor() -> None:
    local = GpuEnergyProfileRecord(
        id="l2",
        gpu_model="rtx-4090",
        efficiency_factor=0.9,
        calibration_sample_count=2,
    )
    estimator = _estimator(profiles=[local], local_gpu="rtx-4090")
    baseline = _estimator(local_gpu="rtx-4090")._gpu_efficiency_normalization("a100-80gb")
    adjusted = estimator._gpu_efficiency_normalization("a100-80gb")
    assert adjusted == pytest.approx(baseline * 0.9)
