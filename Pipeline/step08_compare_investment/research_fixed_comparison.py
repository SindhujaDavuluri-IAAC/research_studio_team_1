"""A160 research-only fixed-share comparison; no battery or legal determination.

Run from pipeline/: python -m step08_compare_investment.research_fixed_comparison
"""
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from step04_read_host_demand.host_table import read_host_table
from step05_forecast_demand import demand_dataset
from step07_share_energy.allocation import fixed
from step08_compare_investment import costs, roi

ROOT = Path('data/research/a160_2025_replay')
PROFILES = Path('../Datasets/synthetic/a160_pseudo_demand_bcn_2025/a160_hourly_demand_scenarios.csv')
PRICES = Path('data/prices/prices_hourly_solar_year.csv')
OUT = ROOT / 'fixed_comparison'
GUEST = 'NH_POBLENOU'
RELEVANT_COSTS = {'panel_capex_eur_per_kwp', 'panel_degradation_per_yr', 'legal_manager_eur_per_member_yr',
                  'discount_rate', 'price_escalation_per_yr'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def price_profiles(target_times):
    """Explicitly replay saved solar-year price profiles by UTC month/day/hour."""
    with PRICES.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 8760:
        raise ValueError('Expected 8760 saved solar-year price rows')
    keys = [r['timestamp_utc'][5:16] for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError('Price clock keys must be unique')
    index = {k: i for i, k in enumerate(keys)}
    try:
        indices = [index[str(t)[5:16]] for t in target_times]
    except KeyError as exc:
        raise ValueError('Price clock does not cover the target research year') from exc
    result = {}
    for year in (2023, 2024, 2025):
        pvpc = np.array([float(rows[i][f'pvpc_{year}']) for i in indices])
        spot = np.array([float(rows[i][f'spot_{year}']) for i in indices])
        if not np.isfinite(pvpc).all() or not np.isfinite(spot).all():
            raise ValueError('Price values must be finite')
        result[year] = (pvpc, spot)
    return result


def account(gen, host, guest, beta):
    gen, host, guest, beta = map(lambda x: np.asarray(x, dtype=float), (gen, host, guest, beta))
    if gen.shape != host.shape or gen.shape != guest.shape or beta.shape != (2,):
        raise ValueError('Generation, demands and two fixed coefficients must match')
    if not all(np.isfinite(v).all() for v in (gen, host, guest, beta)) or min(gen.min(), host.min(), guest.min(), beta.min()) < 0 or not np.isclose(beta.sum(), 1, atol=1e-9, rtol=0):
        raise ValueError('Inputs must be finite and nonnegative; fixed coefficients must sum to one')
    allocated = beta[:, None] * gen
    used = np.minimum(allocated, np.vstack((host, guest)))
    excess = allocated - used
    if not np.allclose(used.sum(axis=0) + excess.sum(axis=0), gen, atol=1e-8, rtol=0):
        raise AssertionError('Hourly generation is not conserved')
    return used, excess


def money(gen, host, guest, beta, months, pvpc, spot, discount=0.1):
    used, excess = account(gen, host, guest, beta)
    # Guest excess is not credited to the host; recipient billing is unresolved.
    return {'battery_kwh': 0.0, 'cycles_per_year': 0.0,
            'host_saving_eur': float((used[0] * pvpc).sum()),
            'guest_sales_eur': float(((1 - discount) * used[1] * pvpc).sum()),
            'monthly': roi._monthly_from_hours(months, excess[0], spot, host - used[0], pvpc)}, used, excess


def main():
    data = demand_dataset.load(PROFILES)
    base = read_host_table(ROOT / 'base/host')
    base_guest, _ = demand_dataset.demand(data, GUEST, 'base', base['times'], allow_ineligible=True)
    if base_guest is None:
        raise ValueError('Base hotel research profile is missing')
    coefficients = fixed(base['generation_kwh'], np.vstack([base['host_demand_kwh'], base_guest]))[:, 0]
    OUT.mkdir(parents=True, exist_ok=True)
    plan = {'participants': ['A160', GUEST], 'beta': coefficients.tolist(), 'frozen_from': 'same 2025 synthetic base scenario',
            'research_only': True, 'not_independent_validation': True,
            'method': 'Fixed shares proportional to host and hotel consumption during solar generation; frozen before low/base/high comparison.'}
    plan_path = OUT / 'frozen_plan.json'
    plan_path.write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    price_sets = price_profiles(base['times'])
    raw_costs = costs.load_costs()
    central = costs.values(raw_costs)
    variants = [('central', central)]
    for key, row in raw_costs.items():
        if key not in RELEVANT_COSTS:
            continue
        for side in ('low', 'high'):
            if row[side] is not None:
                variants.append((f'{key}:{side}', {**central, key: row[side]}))
    results = []
    for scenario in ('low', 'base', 'high'):
        host = read_host_table(ROOT / scenario / 'host')
        if not np.array_equal(host['times'], base['times']) or not np.allclose(host['generation_kwh'], base['generation_kwh']):
            raise ValueError('All scenarios must use identical solar and timestamps')
        guest, _ = demand_dataset.demand(data, GUEST, scenario, host['times'], allow_ineligible=True)
        if guest is None:
            raise ValueError(f'Missing hotel research profile: {scenario}')
        gen, use = host['generation_kwh'], host['host_demand_kwh']
        months = pd.to_datetime(host['times'], utc=True).tz_convert('Europe/Madrid').month.to_numpy()
        for year, (pvpc, spot) in price_sets.items():
            host_only, _, _ = money(gen, use, guest, np.array([1., 0.]), months, pvpc, spot)
            shared, used, excess = money(gen, use, guest, coefficients, months, pvpc, spot)
            for label, assumptions in variants:
                connection = roi.connection_terms('legal', [{'id': GUEST, 'count': 1}], assumptions, 0.)
                a = roi.build_option('A', host_only, 200.88, assumptions)
                b = roi.build_option('B', shared, 200.88, assumptions, connection['capex_eur'], connection['yearly_eur'])
                npvs = {'no_investment': 0.0, 'host_only': a['npv_eur'], 'fixed_share': b['npv_eur']}
                highest = max(npvs.values())
                winners = [name for name, value in npvs.items() if abs(value - highest) < 0.01]
                results.append({'demand_scenario': scenario, 'price_profile': year, 'cost_variant': label,
                    'no_investment_npv_eur': 0.0, 'host_only_npv_eur': round(a['npv_eur'], 2), 'fixed_share_npv_eur': round(b['npv_eur'], 2),
                    'highest_npv': winners[0] if len(winners) == 1 else 'tie',
                    'host_solar_used_kwh': round(float(used[0].sum()), 3), 'guest_solar_used_kwh': round(float(used[1].sum()), 3),
                    'host_excess_kwh': round(float(excess[0].sum()), 3), 'guest_excess_kwh': round(float(excess[1].sum()), 3)})
    fields = list(results[0])
    out = OUT / 'comparison.csv'
    with out.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(results)
    wins = {key: sum(r['highest_npv'] == key for r in results) for key in ('no_investment', 'host_only', 'fixed_share', 'tie')}
    meta = {'research_only': True, 'hypothetical': True, 'not_a_recommendation': True, 'cases': len(results), 'scenario_counts_not_probabilities': wins,
        'included_options': ['no_investment', 'host_only', 'fixed_share'], 'excluded_options': ['battery', 'fixed_share_plus_battery', 'wiring'],
        'varied_cost_keys': sorted(RELEVANT_COSTS),
        'limitations': ['Same synthetic base year used to choose participants and set coefficients; not independent validation.',
          'Solar is a hypothetical 2023-to-2025 weather replay; actual installed PV and generation are unknown.',
          'Saved solar-year price profiles are replayed by UTC month/day/hour, not an actual matching tariff bill.',
          'PVPC and guest-discount assumptions are not verified for large commercial supplies.',
          'Guest excess is not credited to host; participant billing, grid eligibility, consent and contracts are unverified.',
          'Cost variants are one-at-a-time sensitivities, not a representative probability distribution.',
          'No battery, no private wiring or construction feasibility, no legal determination.'],
        'assumptions': {'pv_capacity_kwp': 200.88, 'guest_discount': 0.1, 'guest_count': 1, 'costs_source': 'step08_compare_investment/costs.csv'},
        'inputs_sha256': {'profiles': sha(PROFILES), 'prices': sha(PRICES), 'costs': sha(costs.COSTS_CSV), 'frozen_plan': sha(plan_path)},
        'output_sha256': sha(out)}
    (OUT / 'provenance.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    print(f'Research-only: {len(results)} fixed-share/host-only cost scenarios -> {out}')
    print(f'Counts, not probabilities: {wins}. No investment recommendation.')


if __name__ == '__main__':
    main()
