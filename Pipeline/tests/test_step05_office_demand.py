"""Screening-office demand: Catastro office floor area x EMAS 79 / 97 / 115 kWh/m2 (step05 office_demand.py)."""
import numpy as np
import pandas as pd
import pytest

from step05_forecast_demand import demand_dataset, office_demand


def test_benchmarks_are_the_two_emas_years_and_their_average():
    k = office_demand.KWH_PER_M2
    assert (k["low"], k["high"]) == (79.0, 115.0) and k["base"] == (79.0 + 115.0) / 2


def test_cases_scale_with_floor_area():
    t = office_demand.cases(pd.DataFrame([{"building_id": "X", "office_floor_m2": 1000, "floor_source": "test"}]))
    assert list(t.scenario) == ["low", "base", "high"]
    assert list(t.yearly_kwh) == [79000.0, 97000.0, 115000.0]
    assert (t.profile_type == "office").all() and t.derivation_note.str.contains("ASSUMPTION").all()
    with pytest.raises(SystemExit):
        office_demand.cases(pd.DataFrame([{"building_id": "Y", "office_floor_m2": 0, "floor_source": "test"}]))


def test_written_file_passes_the_contract_check(tmp_path):
    hours = pd.date_range("2025-01-01", periods=8760, freq="h")
    shape = np.where((hours.hour >= 8) & (hours.hour < 19) & (hours.day_of_week < 5), 3.0, 1.0)
    prof = tmp_path / "profiles.csv"
    pd.DataFrame({"timestamp_local": hours.strftime("%Y-%m-%d %H:%M"), "office": shape / shape.sum()}).to_csv(prof, index=False)
    inputs = tmp_path / "inputs.csv"
    pd.DataFrame([{"building_id": "X", "office_floor_m2": 1000, "floor_source": "test"}]).to_csv(inputs, index=False)
    out = tmp_path / "offices.csv"
    office_demand.build(inputs, prof, out)
    data = demand_dataset.load(out)
    assert set(data) == {("X", "low"), ("X", "base"), ("X", "high")}
    for key, series in data.items():
        assert demand_dataset.errors(series) == []
        assert series.kwh.sum() == pytest.approx(office_demand.KWH_PER_M2[key[1]] * 1000, rel=1e-3)
    assert (tmp_path / "offices.provenance.json").exists()
    assert pd.read_csv(out).energy_sharing_eligible.astype(str).str.lower().eq("false").all()   # synthetic: research only
