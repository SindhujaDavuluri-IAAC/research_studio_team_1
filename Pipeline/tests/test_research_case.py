import csv
import json

import pandas as pd
import pytest

from step07_share_energy.research_case import run


def build_case(folder, host, guest):
    folder.mkdir()
    times = pd.date_range('2025-01-01', periods=8760, freq='h', tz='UTC')
    solar = folder / 'solar.csv'
    with solar.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['time_utc', 'kwh'])
        w.writerows((t.isoformat(), 2) for t in times)
    demand = folder / 'demand.csv'
    with demand.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['building_id', 'scenario', 'timestamp_utc', 'demand_kwh', 'data_origin', 'energy_sharing_eligible'])
        for participant, value in ((host, 1), (guest, 2)):
            w.writerows((participant, 'base', t.isoformat(), value, 'SYNTHETIC_TEST', 'false') for t in times)
    case = {'case_id': host, 'research_only': True, 'participants': [host, guest], 'scenarios': ['base'],
            'solar_csv': str(solar), 'solar_source': 'test scenario', 'solar_time_convention': 'utc_hour_start',
            'demand_csv': str(demand), 'evaluation_start_utc': '2025-10-01T00:00:00Z'}
    path = folder / 'case.json'; path.write_text(json.dumps(case), encoding='utf-8')
    return path, case


def test_two_building_cases_stay_separate_and_research_only(tmp_path):
    first, _ = build_case(tmp_path / 'first', 'office_a', 'guest_a')
    second, _ = build_case(tmp_path / 'second', 'office_b', 'guest_b')
    a, b = run(first), run(second)
    assert a['case_id'] == 'office_a' and b['case_id'] == 'office_b'
    assert set(a['results'][0]['all_participants']['frozen_coefficients']) == {'office_a', 'guest_a'}
    assert set(b['results'][0]['all_participants']['frozen_coefficients']) == {'office_b', 'guest_b'}
    assert not a['energy_sharing_eligible'] and a['research_only']
    assert a['results'][0]['all_participants']['change_in_used_kwh'] > 0


def test_missing_participant_profile_is_not_replaced(tmp_path):
    path, case = build_case(tmp_path / 'building', 'office', 'guest')
    case['participants'].append('missing')
    path.write_text(json.dumps(case), encoding='utf-8')
    with pytest.raises(ValueError, match='Missing missing/base'):
        run(path)


def test_unlabelled_naive_solar_timestamp_is_rejected(tmp_path):
    path, case = build_case(tmp_path / 'building', 'office', 'guest')
    solar = tmp_path / 'building' / 'solar.csv'
    solar.write_text(solar.read_text(encoding='utf-8').replace('+00:00', ''), encoding='utf-8')
    with pytest.raises(ValueError, match='naive-UTC assumption'):
        run(path)
