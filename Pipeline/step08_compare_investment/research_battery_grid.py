"""Run limited fixed-share battery sensitivities and compare conditional NPVs.

Run from pipeline/: python -m step08_compare_investment.research_battery_grid
These are synthetic what-ifs, not a battery recommendation or legal assessment.
"""
import csv
import json
import subprocess
import sys

from step08_compare_investment import costs, roi
from step08_compare_investment import research_fixed_comparison as fixed

SIZES = (10, 50, 100)
SCENARIOS = ('low', 'base', 'high')
YEARS = (2023, 2024, 2025)
BATTERY_KEY = 'battery_installed_eur_per_kwh'


def main():
    fixed_meta = json.loads((fixed.OUT / 'provenance.json').read_text(encoding='utf-8'))
    if fixed.sha(fixed.OUT / 'comparison.csv') != fixed_meta['output_sha256']:
        raise ValueError('Fixed comparison has changed; regenerate it first')
    fixed_csv = {}
    with (fixed.OUT / 'comparison.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            fixed_csv[(row['demand_scenario'], int(row['price_profile']), row['cost_variant'])] = row
    all_costs = costs.load_costs(); central = costs.values(all_costs)
    cost_variants = [('central', central)]
    for key, row in all_costs.items():
        if key not in fixed.RELEVANT_COSTS | {BATTERY_KEY}:
            continue
        for side in ('low', 'high'):
            if row[side] is not None:
                cost_variants.append((f'{key}:{side}', {**central, key: row[side]}))
    results = []
    for scenario in SCENARIOS:
        for year in YEARS:
            sensitivity = {}
            for size in SIZES:
                command = [sys.executable, '-m', 'step08_compare_investment.research_fixed_battery',
                           '--demand-scenario', scenario, '--price-year', str(year), '--battery-kwh', str(size)]
                subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
                path = fixed.ROOT / 'battery_sensitivity' / f'{scenario}_{year}_{size}kwh.json'
                record = json.loads(path.read_text(encoding='utf-8'))
                if record['frozen_plan_sha256'] != fixed_meta['inputs_sha256']['frozen_plan']:
                    raise ValueError('Battery scenario has a different frozen plan')
                sensitivity[size] = {r['allocation']: r for r in record['results']}
            for label, assumptions in cost_variants:
                # Battery-only cost variants do not change the no-battery cases.
                baseline_variant = 'central' if label.startswith(BATTERY_KEY + ':') else label
                row = fixed_csv[(scenario, year, baseline_variant)]
                scores = {'no_investment': 0.0, 'host_only': float(row['host_only_npv_eur']),
                          'fixed_share': float(row['fixed_share_npv_eur'])}
                chosen = {}
                conn = roi.connection_terms('legal', [{'id': fixed.GUEST, 'count': 1}], assumptions, 0.)
                for mode, option in (('host_only', 'host_battery'), ('fixed_share', 'fixed_share_battery')):
                    options = []
                    for size in SIZES:
                        energy = sensitivity[size][mode]
                        battery = roi.battery_terms(size, energy['battery_cycles_per_year'],
                                                    assumptions[BATTERY_KEY], assumptions, 'lfp')
                        connection_capex = conn['capex_eur'] if mode == 'fixed_share' else 0.
                        connection_yearly = conn['yearly_eur'] if mode == 'fixed_share' else 0.
                        calc = roi.build_option(option, energy['financial_inputs'], 200.88, assumptions,
                            battery['capex_eur'] + connection_capex, battery['yearly_eur'] + connection_yearly,
                            battery['replacements'])
                        options.append((calc['npv_eur'], size))
                    scores[option], chosen[option] = max(options)
                best = max(scores.values())
                winners = [name for name, value in scores.items() if abs(value - best) < .01]
                results.append({'demand_scenario': scenario, 'price_profile': year, 'cost_variant': label,
                    **{f'{name}_npv_eur': round(value, 2) for name, value in scores.items()},
                    'host_battery_kwh': chosen['host_battery'], 'fixed_share_battery_kwh': chosen['fixed_share_battery'],
                    'highest_npv': winners[0] if len(winners) == 1 else 'tie'})
            print(f'Completed {scenario} demand / {year} price sensitivities', flush=True)
    output = fixed.ROOT / 'battery_sensitivity' / 'comparison_grid.csv'
    with output.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0])); writer.writeheader(); writer.writerows(results)
    keys = ('no_investment', 'host_only', 'fixed_share', 'host_battery', 'fixed_share_battery', 'tie')
    meta = {'research_only': True, 'hypothetical': True, 'energy_sharing_eligible': False, 'not_a_recommendation': True,
            'cases': len(results), 'scenario_counts_not_probabilities': {k: sum(row['highest_npv'] == k for row in results) for k in keys},
            'battery_sizes_tested_kwh': list(SIZES), 'cost_variants': [v[0] for v in cost_variants],
            'fixed_plan_sha256': fixed_meta['inputs_sha256']['frozen_plan'],
            'fixed_comparison_sha256': fixed.sha(fixed.OUT / 'comparison.csv'), 'output_sha256': fixed.sha(output),
            'limitations': ['Synthetic base plan and synthetic scenario data are not independent validation.',
                '2023 modeled solar and saved price profiles are replayed onto a different demand calendar.',
                'Only host-share PV can charge the host-owned battery; only the host can use its discharge.',
                'The 48-hour controller sees future prices perfectly and is not a validated AI forecast.',
                'Only three battery sizes and one-at-a-time cost variations are tested; the counts are not probabilities.',
                'Guest eligibility, allocation agreements, network, billing and applicable tariff are unverified.',
                'Price-per-kWh range is from a larger reference system and may not transfer to these small battery sizes.',
                'No wiring option, engineering design, operational control or investment recommendation.']}
    (output.parent / 'comparison_grid.provenance.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    print(f'Research-only: {len(results)} scenarios -> {output}. No investment recommendation.')


if __name__ == '__main__':
    main()
