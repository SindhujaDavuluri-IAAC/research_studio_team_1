"""Prepare A160 repeated-year synthetic data for integration testing only.

Run from pipeline/: python -m step08_compare_investment.research_a160_repeated_year
The second year repeats the first exactly. It is not an independent test and
does not represent weather, demand or prices observed in the later year.
"""
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

from step04_read_host_demand.host_table import read_hourly
from step07_share_energy.research_case import sha
from step08_compare_investment.research_fixed_comparison import price_profiles, PRICES

ROOT = Path('data/research/a160_2025_replay')
OUT = ROOT / 'repeated_year_demo'
PROFILES = Path('../Datasets/synthetic/a160_pseudo_demand_bcn_2025/a160_hourly_demand_scenarios.csv')
SOLAR = ROOT / 'hypothetical_solar_2025_replay.csv'
COSTS = Path('step08_compare_investment/costs.csv')


def main():
    provenance = json.loads((ROOT / 'solar_replay.provenance.json').read_text(encoding='utf-8'))
    if sha(SOLAR) != provenance['output_sha256'] or sha(PROFILES) != provenance['demand_sha256']:
        raise ValueError('Inputs changed since A160 replay was created')
    times, solar = read_hourly(SOLAR)
    if len(times) != 8760:
        raise ValueError('Expected the documented 8760-hour A160 replay')
    OUT.mkdir(parents=True, exist_ok=True)
    shifted = times + np.timedelta64(365, 'D')
    solar_out = OUT / 'repeated_solar.csv'
    with solar_out.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f); w.writerow(['time_utc', 'kwh'])
        w.writerows((str(t) + 'Z', v) for t, v in zip(shifted, solar))
    demand_out = OUT / 'repeated_demand.csv'
    with PROFILES.open(encoding='utf-8-sig', newline='') as src, demand_out.open('w', encoding='utf-8', newline='') as dst:
        reader = csv.DictReader(src); writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            t = pd.Timestamp(row['timestamp_utc']) + pd.Timedelta(days=365)
            row['timestamp_utc'] = t.isoformat()
            row['data_origin'] = 'SYNTHETIC_A160_REPEATED_YEAR'
            row['energy_sharing_eligible'] = 'false'; row['hypothetical'] = 'true'; row['training_eligible'] = 'false'
            writer.writerow(row)
    pvpc, spot = price_profiles(times)[2025]
    price_out = OUT / 'repeated_prices.csv'
    with price_out.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f); writer.writerow(['timestamp_utc', 'pvpc_eur_kwh', 'spot_eur_kwh'])
        writer.writerows((str(t.astype('datetime64[h]')) + ':00:00Z', p, s) for t, p, s in zip(shifted, pvpc, spot))
    plan = {'solar_csv': str(SOLAR), 'solar_source': 'Hypothetical A160 2023 modelled weather replayed to 2025.',
            'solar_time_convention': 'sample_in_containing_utc_hour', 'solar_naive_timestamps_are_utc': True,
            'demand_csv': str(PROFILES), 'demand_source': 'Synthetic GoiEner / Barcelona-fitted 2025 profiles.'}
    evaluation = {'solar_csv': str(solar_out), 'solar_source': 'Exact 365-day shift of planning solar; not later-year weather.',
                  'solar_time_convention': 'sample_in_containing_utc_hour', 'demand_csv': str(demand_out),
                  'demand_source': 'Exact 365-day shift of planning profiles; not later-year consumption.'}
    case = {'case_id': 'a160_repeated_year_integration_demo', 'research_only': True,
            'participants': ['A160', 'NH_POBLENOU', 'ITAEB', 'CDG95_97'], 'scenarios': ['low', 'base', 'high'],
            'planning': plan, 'evaluation': evaluation,
            'evaluation_relationship': 'Exact 365-day replay of planning solar and synthetic demand. Integration test only; evaluation is not independent.',
            'price_csv': str(price_out), 'price_source': '2025 saved price profile replayed onto the shifted evaluation hours; not later-year prices.',
            'cost_csv': str(COSTS), 'capacity_kwp': 200.88, 'guest_discount': .1,
            'cost_sensitivity_keys': ['panel_capex_eur_per_kwp', 'panel_degradation_per_yr', 'legal_manager_eur_per_member_yr', 'discount_rate', 'price_escalation_per_yr'],
            'guest_member_counts': {'NH_POBLENOU': 1, 'ITAEB': 1, 'CDG95_97': 18}}
    case_path = OUT / 'case.json'
    case_path.write_text(json.dumps(case, indent=2) + '\n', encoding='utf-8')
    meta = {'research_only': True, 'not_independent_validation': True,
            'source_sha256': {'solar': sha(SOLAR), 'demand': sha(PROFILES), 'prices': sha(PRICES)},
            'output_sha256': {'case': sha(case_path), 'solar': sha(solar_out), 'demand': sha(demand_out), 'prices': sha(price_out)},
            'warning': 'A 365-day repeat preserves each hourly value, not weekdays or holidays. No future-year measurement is represented.'}
    (OUT / 'provenance.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    print(f'Research-only repeated year prepared -> {case_path}')


if __name__ == '__main__':
    main()
