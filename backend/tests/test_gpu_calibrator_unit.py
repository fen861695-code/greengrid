"""Unit tests for GpuCalibrator (measurement-based efficiency correction)."""

from __future__ import annotations

import pytest

from greenflex.domain import EnergyDataProvenance
from greenflex.energy_estimator import EnergyEstimator, get_default_benchmarks
from greenflex.gpu_calibrator import GpuCalibrator
from greenflex.models import GpuEnergyProfileRecord, ModelEnergyBenchmarkRecord, ModelRecord


def _make_model(model_id: str = "qwen2.5-0.5b-q4", parameter_b: str = "0.5B") -> ModelRecord:
    return ModelRecord(
        id=model_id,
        runtime_name=model_id,
        display_name=model_id,
        tier="economy",
        parameter_b=parameter_b,
        context_limit=8192,
        recommended_for_json="{}",
        input_rate_micro_rmb_per_million=100,
        output_rate_micro_rmb_per_million=200,
        estimated_tokens_per_second=100,
        estimated_energy_micro_wh_per_1k_output=0,
        digest=None,
        enabled=True,
        energy_data_provenance="insufficient_data",
        energy_data_source=None,
        energy_confidence_bps=0,
        reference_gpu_model=None,
        parameter_count_b=None,
        quantization_bits=4,
        architecture_family=None,
    )


@pytest.fixture
def estimator() -> EnergyEstimator:
    benchmarks = [ModelEnergyBenchmarkRecord(**b) for b in get_default_benchmarks()]
    return EnergyEstimator(
        benchmarks=benchmarks, gpu_profiles=[], local_gpu_model="rtx-3060-laptop"
    )


def test_first_measurement_starts_from_unit_factor(estimator: EnergyEstimator) -> None:
    calibrator = GpuCalibrator(estimator=estimator, gpu_profiles=[])
    model = _make_model()
    result = calibrator.calibrate_from_measurement(
        model=model,
        measured_energy_micro_wh_per_1k=5000,
        measured_tokens_per_second=120,
    )
    assert result.old_efficiency_factor == 1.0
    assert result.sample_count == 1
    # First sample: alpha=0.5, so the new factor sits halfway between 1.0 and the ratio
    assert result.new_efficiency_factor == pytest.approx(
        (1.0 + result.correction_ratio) / 2, abs=1e-9
    )
    assert 0.3 <= result.new_efficiency_factor <= 3.0
    assert result.confidence_bps == 3000


def test_ema_blends_with_existing_profile(estimator: EnergyEstimator) -> None:
    profile = GpuEnergyProfileRecord(
        id="gpu-1",
        gpu_model="rtx-3060-laptop",
        efficiency_factor=1.2,
        calibration_sample_count=10,
    )
    calibrator = GpuCalibrator(estimator=estimator, gpu_profiles=[profile])
    result = calibrator.calibrate_from_measurement(
        model=_make_model(),
        measured_energy_micro_wh_per_1k=999_999,  # extreme -> ratio clamps at 3.0
        measured_tokens_per_second=80,
    )
    assert result.old_efficiency_factor == 1.2
    assert result.sample_count == 11
    assert result.correction_ratio == 3.0  # clamped
    # alpha at 10 samples = 0.5, so factor moves halfway toward 3.0
    assert result.new_efficiency_factor == pytest.approx(1.2 * 0.5 + 3.0 * 0.5, abs=1e-9)
    assert result.confidence_bps == 8000


def test_zero_expected_energy_yields_unit_ratio(estimator: EnergyEstimator) -> None:
    # An L1 model whose stored measured energy is zero hits the defensive guard
    zero_model = _make_model("local-zero-model")
    zero_model.energy_data_provenance = "l1_local_measured"
    zero_model.estimated_energy_micro_wh_per_1k_output = 0
    calibrator = GpuCalibrator(estimator=estimator, gpu_profiles=[])
    result = calibrator.calibrate_from_measurement(
        model=zero_model,
        measured_energy_micro_wh_per_1k=4000,
        measured_tokens_per_second=60,
    )
    assert result.expected_energy_micro_wh_per_1k == 0
    assert result.correction_ratio == 1.0


def test_explicit_gpu_argument_is_normalized(estimator: EnergyEstimator) -> None:
    calibrator = GpuCalibrator(estimator=estimator, gpu_profiles=[])
    result = calibrator.calibrate_from_measurement(
        model=_make_model(),
        measured_energy_micro_wh_per_1k=5000,
        measured_tokens_per_second=120,
        gpu_model="RTX 3060 Laptop",
    )
    assert result.gpu_model == "rtx-3060-laptop"


def test_build_profile_creates_then_updates(estimator: EnergyEstimator) -> None:
    calibrator = GpuCalibrator(estimator=estimator, gpu_profiles=[])
    record = calibrator.build_profile_record(
        gpu_model="rtx-4090",
        efficiency_factor=0.9,
        sample_count=2,
        tdp_watts=450,
    )
    assert record.gpu_model == "rtx-4090"
    assert record.tdp_watts == 450
    assert record.calibration_provenance == "local_measured"

    # Second call with the same GPU updates in place instead of creating another
    calibrator2 = GpuCalibrator(estimator=estimator, gpu_profiles=[record])
    updated = calibrator2.build_profile_record(
        gpu_model="RTX 4090",
        efficiency_factor=0.85,
        sample_count=5,
    )
    assert updated is record
    assert updated.efficiency_factor == 0.85
    assert updated.calibration_sample_count == 5


def test_promote_model_to_l1() -> None:
    model = _make_model()
    GpuCalibrator.promote_model_to_l1(
        model,
        measured_energy_micro_wh_per_1k=4200,
        measured_tokens_per_second=150,
    )
    assert model.estimated_energy_micro_wh_per_1k_output == 4200
    assert model.estimated_tokens_per_second == 150
    assert model.energy_data_provenance == EnergyDataProvenance.L1_LOCAL_MEASURED
    assert model.energy_confidence_bps == 9500
    assert model.reference_gpu_model == "local"
