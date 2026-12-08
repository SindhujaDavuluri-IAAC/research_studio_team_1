"""Frozen-plan synthetic research: select using one year, evaluate the next.

Run from pipeline/: python -m step08_compare_investment.research_multiyear
  --case examples/research_multiyear_a160.json --out data/research/.../report.json
Paths are relative to the pipeline directory. This is not a site assessment.
"""
import argparse
import csv
import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from step05_forecast_demand import demand_dataset
from step07_share_energy.frozen_replay import replay
from step07_share_energy.research_a160_frozen_replay import select_group
from step07_share_energy.research_case import read_solar, sha
from step08_compare_investment import costs, research_case_finance


def load_period(spec, ids, scenario):
    solar_path, demand_path = Path(spec['solar_csv']), Path(spec['demand_csv'])
    if not spec.get('solar_source') or not spec.get('demand_source'):
        raise ValueError('Each period needs solar and demand source descriptions')
    times, gen = read_solar(solar_path, spec.get('solar_time_convention'), spec.get('solar_naive_timestamps_are_utc') is True)
    dataset = demand_dataset.load(demand_path)
    match_times = times.tz_localize(None).to_numpy(dtype='datetime64[m]')
    profiles = []
    for participant in ids:
        series = dataset.get((participant, scenario))
        if series is None or series.time_kind != 'utc':
            raise ValueError(f'Missing explicit UTC demand for {participant}/{scenario}')
        profiles.append(demand_dataset.demand(dataset, participant, scenario, match_times, allow_ineligible=True)[0])
    return times.floor('h'), gen, np.asarray(profiles)


def read_prices(path, hours):
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) != len(hours):
        raise ValueError('A price row is required for every evaluation hour')
    stamps, pvpc, spot = [], [], []
    for row in rows:
        t = pd.Timestamp(row['timestamp_utc'])
        if pd.isna(t) or t.tzinfo is None or t.utcoffset() != timedelta(0) or t != t.floor('h'):
            raise ValueError('Price timestamps must identify whole UTC hours')
        stamps.append(t.tz_convert('UTC'))
        pvpc.append(float(row['pvpc_eur_kwh'])); spot.append(float(row['spot_eur_kwh']))
    if not pd.DatetimeIndex(stamps).equals(hours):
        raise ValueError('Price hours do not exactly match the evaluation solar hours')
    pvpc, spot = np.asarray(pvpc), np.asarray(spot)
    if not np.isfinite(pvpc).all() or not np.isfinite(spot).all():
        raise ValueError('Prices must be finite')
    return pvpc, spot


def run(case_path):
    case_path = Path(case_path)
    case = json.loads(case_path.read_text(encoding='utf-8'))
    ids, scenarios = case.get('participants'), case.get('scenarios')
    if case.get('research_only') is not True or not case.get('case_id'):
        raise ValueError('A research-only case identifier is required')
    if not isinstance(ids, list) or not ids or len(ids) > 13 or any(not isinstance(i, str) or not i.strip() for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Specify a host and up to 12 unique participant IDs')
    if not isinstance(scenarios, list) or not scenarios or any(not isinstance(s, str) or not s for s in scenarios) or len(set(scenarios)) != len(scenarios):
        raise ValueError('Specify unique scenarios')
    counts = case['guest_member_counts']
    if not isinstance(counts, dict) or set(counts) != set(ids[1:]) or any(not isinstance(n, int) or isinstance(n, bool) or n < 1 for n in counts.values()):
        raise ValueError('Provide a positive member count for every guest')
    if not case.get('price_source') or not case.get('evaluation_relationship'):
        raise ValueError('Price source and relationship between years must be described')
    price_path, cost_path = Path(case['price_csv']), Path(case['cost_csv'])
    cost_book = costs.load_costs(cost_path)
    central = costs.values(cost_book)
    keys = case.get('cost_sensitivity_keys', [])
    if not isinstance(keys, list) or len(set(keys)) != len(keys) or any(k not in cost_book for k in keys):
        raise ValueError('Cost sensitivity keys must be unique entries in the cost book')
    variations = []
    for key in keys:
        for side in ('low', 'high'):
            value = cost_book[key][side]
            if value is not None:
                variations.append((f'{key}:{side}', {**central, key: value}))
    fingerprints = {'case': sha(case_path), 'prices': sha(price_path), 'costs': sha(cost_path)}
    for period in ('planning', 'evaluation'):
        for field in ('solar_csv', 'demand_csv'):
            fingerprints[f'{period}_{field}'] = sha(Path(case[period][field]))
        sidecar = Path(case[period]['demand_csv']).with_suffix('.provenance.json')
        if sidecar.exists():
            fingerprints[f'{period}_demand_provenance'] = sha(sidecar)
    results = []
    for scenario in scenarios:
        pt, pg, pdemand = load_period(case['planning'], ids, scenario)
        et, eg, edemand = load_period(case['evaluation'], ids, scenario)
        if pt[-1] >= et[0]:
            raise ValueError('The full evaluation period must follow the planning period')
        pvpc, spot = read_prices(price_path, et)
        selected, groups = select_group(pg, pdemand)
        selected_ids = [ids[i] for i in selected]
        frozen = replay(selected_ids, pt, pg, pdemand[list(selected)], et, eg, edemand[list(selected)])
        beta = [frozen['frozen_coefficients'][i] for i in selected_ids]
        months = np.asarray(et.tz_convert('Europe/Madrid').month)
        finance = research_case_finance.compare(eg, edemand[list(selected)], beta, months, pvpc, spot,
                                                case['capacity_kwp'], central,
                                                [counts[i] for i in selected_ids[1:]], case['guest_discount'])
        sensitivities = []
        for label, assumptions in variations:
            alternative = research_case_finance.compare(eg, edemand[list(selected)], beta, months, pvpc, spot,
                case['capacity_kwp'], assumptions, [counts[i] for i in selected_ids[1:]], case['guest_discount'])
            sensitivities.append({'cost_variant': label,
                'host_only_npv_eur': alternative['options']['host_only']['finance']['npv_eur'],
                'fixed_share_npv_eur': alternative['options']['fixed_share']['finance']['npv_eur'] if 'fixed_share' in alternative['options'] else None})
        results.append({'scenario': scenario, 'participants': selected_ids, 'groups_compared': groups,
                        'frozen_energy_replay': frozen, 'finance': finance, 'cost_sensitivities': sensitivities})
    return {'case_id': case['case_id'], 'research_only': True, 'hypothetical': True,
            'energy_sharing_eligible': False, 'not_a_recommendation': True,
            'evaluation_relationship': case['evaluation_relationship'], 'price_source': case['price_source'],
            'assumed_capacity_kwp': case['capacity_kwp'], 'assumed_guest_discount': case['guest_discount'],
            'assumed_guest_member_counts': counts, 'price_csv': str(price_path), 'cost_csv': str(cost_path),
            'planning_source': case['planning'], 'evaluation_source': case['evaluation'],
            'input_sha256': fingerprints, 'cost_assumptions': cost_book,
            'limitations': ['Synthetic research only. Replayed profiles are not independent validation.',
                            'Fixed shares selected on planning solar use, without financial, legal or consent checks.',
                            'If solar uses samples within an hour, pairing to the containing demand hour is approximate.',
                            'Finance repeats evaluation-year cash flows under cost-book assumptions; one cost varies at a time; no battery.',
                            'The assumed commercial tariff, participant counts and grid compensation require review.'],
            'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.case)
    input_paths = [args.case, *(Path(result[f'{period}_source'][field]) for period in ('planning', 'evaluation') for field in ('solar_csv', 'demand_csv'))]
    spec = json.loads(args.case.read_text(encoding='utf-8'))
    input_paths.extend((Path(spec['price_csv']), Path(spec['cost_csv'])))
    if args.out.resolve() in {p.resolve() for p in input_paths}:
        raise ValueError('Output must not overwrite an input')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"Research-only multi-year case {result['case_id']}: {len(result['results'])} scenarios -> {args.out}")


if __name__ == '__main__':
    main()
