import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipeline.case_study import validate_case_study_demand
from pipeline.common import InputError
from pipeline.temporal import as_utc, require_hourly_index

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'datasets/synthetic/research_aligned/a160/retrospective_base__demand_base'


def test_research_profiles_match_solar_clock_and_preserve_annual_assumptions():
    if not (OUTPUT / 'provenance.json').is_file():
        pytest.skip('Optional generated research alignment not present in this checkout')
    metadata = json.loads((OUTPUT / 'provenance.json').read_text(encoding='utf-8'))
    solar_path = ROOT / metadata['solar_csv']
    if not solar_path.is_file():
        pytest.skip('Local hypothetical PVGIS output is not present in this checkout')
    solar = pd.read_csv(solar_path)
    demand = pd.read_csv(OUTPUT / 'demand_hourly.csv')
    expected = pd.DatetimeIndex(as_utc(solar.timestamp_utc))
    require_hourly_index(expected, 'PV')
    assumptions = json.loads((ROOT / 'datasets/synthetic/a160_goiener/provenance.json').read_text(encoding='utf-8'))
    annual = {r['building_id']: float(r['annual_electricity_target_kwh']) for r in assumptions['annual_assumptions'] if r['scenario'] == 'base'}
    assert set(demand.building_id) == set(annual)
    for building, group in demand.groupby('building_id'):
        assert pd.DatetimeIndex(as_utc(group.timestamp_utc)).equals(expected)
        assert np.isclose(group.demand_kwh.sum(), annual[building], atol=0.00001)
        local = pd.DatetimeIndex(as_utc(group.timestamp_utc)).tz_convert('Europe/Madrid')
        assert sum((local.month == 3) & (local.day == 26) & (local.hour == 2)) == 0
        assert sum((local.month == 10) & (local.day == 29) & (local.hour == 2)) == 2
    assert metadata['energy_sharing_eligible'] is False
    with pytest.raises(InputError):
        validate_case_study_demand(demand)


@pytest.mark.parametrize('flags', [dict(hypothetical=[True]), dict(hypothetical=[1]), dict(hypothetical=['unknown']), dict(energy_sharing_eligible=[False]), dict(energy_sharing_eligible=['unknown'])])
def test_real_case_rejects_explicitly_ineligible_demand(flags):
    with pytest.raises(InputError):
        validate_case_study_demand(pd.DataFrame(flags))
