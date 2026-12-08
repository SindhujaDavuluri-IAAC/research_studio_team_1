import csv
import json

import pandas as pd
import pytest

from step08_compare_investment import costs
from step08_compare_investment.research_multiyear import run
from test_research_case import build_case


def build_multiyear(tmp_path):
    plan_path, plan = build_case(tmp_path / 'plan', 'office', 'guest')
    future_path, future = build_case(tmp_path / 'future', 'office', 'guest')
    for path in (tmp_path / 'future' / 'solar.csv', tmp_path / 'future' / 'demand.csv'):
        path.write_text(path.read_text(encoding='utf-8').replace('2025-', '2026-'), encoding='utf-8')
    prices = tmp_path / 'prices.csv'
    with prices.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f); w.writerow(['timestamp_utc', 'pvpc_eur_kwh', 'spot_eur_kwh'])
        w.writerows((t.isoformat(), .2, .05) for t in pd.date_range('2026-01-01', periods=8760, freq='h', tz='UTC'))
    def period(c):
        return {key: c[key] for key in ('solar_csv', 'solar_source', 'solar_time_convention', 'demand_csv')} | {'demand_source': 'test synthetic'}
    case = {'case_id': 'office', 'research_only': True, 'participants': ['office', 'guest'], 'scenarios': ['base'],
            'planning': period(plan), 'evaluation': period(future), 'price_csv': str(prices),
            'price_source': 'test prices', 'cost_csv': str(costs.COSTS_CSV), 'capacity_kwp': 10.,
            'guest_discount': .1, 'guest_member_counts': {'guest': 1},
            'cost_sensitivity_keys': ['panel_capex_eur_per_kwp'],
            'evaluation_relationship': 'Synthetic repeated values, test only'}
    path = tmp_path / 'multiyear.json'; path.write_text(json.dumps(case), encoding='utf-8')
    return path, case


def test_full_year_frozen_energy_and_finance_use_same_allocations(tmp_path):
    path, case = build_multiyear(tmp_path)
    result = run(path)
    assert result['research_only'] and not result['energy_sharing_eligible']
    row = result['results'][0]
    energy = row['frozen_energy_replay']['fixed_share']
    finance_energy = row['finance']['options']['fixed_share']['energy']
    assert energy['used_kwh'] == pytest.approx(finance_energy['host_used_kwh'] + finance_energy['guest_used_kwh'])
    assert energy['generated_kwh'] == pytest.approx(finance_energy['generation_kwh'])
    assert row['participants'] == ['office', 'guest']
    assert len(row['cost_sensitivities']) == 2
    assert row['cost_sensitivities'][0]['host_only_npv_eur'] > row['cost_sensitivities'][1]['host_only_npv_eur']


def test_rejects_misaligned_prices_and_overlapping_periods(tmp_path):
    path, case = build_multiyear(tmp_path)
    prices = tmp_path / 'prices.csv'
    prices.write_text(prices.read_text(encoding='utf-8').replace('2026-01-01T00:00:00', '2026-01-01T01:00:00', 1), encoding='utf-8')
    with pytest.raises(ValueError, match='Price hours'):
        run(path)
    case['evaluation'] = case['planning']
    path.write_text(json.dumps(case), encoding='utf-8')
    with pytest.raises(ValueError, match='must follow'):
        run(path)


def test_evaluation_changes_do_not_change_planning_selection_or_shares(tmp_path):
    path, case = build_multiyear(tmp_path)
    first = run(path)['results'][0]
    demand = tmp_path / 'future' / 'demand.csv'
    contents = demand.read_text(encoding='utf-8').replace(',2,SYNTHETIC_TEST,false', ',4,SYNTHETIC_TEST,false')
    demand.write_text(contents, encoding='utf-8')
    second = run(path)['results'][0]
    assert first['participants'] == second['participants']
    assert first['frozen_energy_replay']['frozen_coefficients'] == second['frozen_energy_replay']['frozen_coefficients']
