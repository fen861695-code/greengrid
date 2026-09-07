"""Tests for the added public datasets: multi-site/year weather + China grid carbon factors."""

from __future__ import annotations

from pathlib import Path

import pytest

from greenflex import public_data

PUBLIC_ROOT = Path(__file__).resolve().parents[2] / "public_data"
requires_public = pytest.mark.skipif(not PUBLIC_ROOT.exists(), reason="public_data 目录不存在")


@requires_public
def test_manifest_lists_weather_sites_and_carbon() -> None:
    m = public_data.manifest()
    sites = m["weather_sites"]
    assert sites["ulanqab"]["years"][2023] is True
    assert sites["ulanqab"]["years"][2024] is True
    assert sites["horinger"]["years"][2025] is True
    assert m["china_carbon_factors_available"] is True
    # 3 national + 7 region + 30 province = 40
    assert m["china_carbon_factor_records"] == 40


@requires_public
def test_archive_timeseries_multi_site_year() -> None:
    for site, year in [("ulanqab", 2023), ("ulanqab", 2024), ("horinger", 2025)]:
        times, ghi, wind = public_data.archive_timeseries(site, year)
        assert len(times) in (8760, 8784)
        assert len(ghi) == len(wind) == len(times)
        assert times[0].startswith(str(year))


@requires_public
def test_archive_timeseries_default_backward_compatible() -> None:
    times, _ghi, _wind = public_data.archive_timeseries()
    assert len(times) == 8760 and times[0].startswith("2025")


@requires_public
def test_archive_timeseries_unknown_site_raises() -> None:
    with pytest.raises(public_data.PublicDataMissingError):
        public_data.archive_timeseries("nope", 2025)


@requires_public
def test_china_carbon_factors_levels_and_values() -> None:
    regions = public_data.china_carbon_factors(level="region")
    provinces = public_data.china_carbon_factors(level="province")
    national = public_data.china_carbon_factors(level="national")
    assert len(regions) == 7 and len(provinces) == 30 and len(national) == 3
    nm = public_data.china_carbon_factors(name="内蒙古")
    assert len(nm) == 1 and nm[0]["factor_kgco2_per_kwh"] == pytest.approx(0.6849)
    # 官方原文逐字值：全国 0.5366、南方区域 0.3869
    nat = public_data.china_carbon_factors(name="全国", level="national")
    vals = {r["scope"]: r["factor_kgco2_per_kwh"] for r in nat}
    assert vals["national_avg"] == pytest.approx(0.5366)
    south = next(r for r in regions if r["name"] == "南方")
    assert south["factor_kgco2_per_kwh"] == pytest.approx(0.3869)


@requires_public
def test_carbon_factor_meta_provenance() -> None:
    meta = public_data.carbon_factor_meta()
    assert "生态环境部" in meta["publisher"]
    assert "33号" in meta["document"]
    assert meta["unit"].startswith("kgCO2")
