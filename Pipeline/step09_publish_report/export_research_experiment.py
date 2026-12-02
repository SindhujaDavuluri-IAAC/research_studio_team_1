"""Publish a clearly labelled, compact research replay summary to the website.

Run from pipeline/: python -m step09_publish_report.export_research_experiment
This is not an owner recommendation or a verified building assessment.
"""
import hashlib
import json
from pathlib import Path

REPORT = Path('data/research/a160_2025_replay/repeated_year_demo/comparison.json')
CASE = Path('data/research/a160_2025_replay/repeated_year_demo/case.json')
DEST = Path('../website/data/research_experiment.json')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(report_path=REPORT, case_path=CASE):
    report_path, case_path = Path(report_path), Path(case_path)
    r = json.loads(report_path.read_text(encoding='utf-8'))
    if r.get('case_id') != 'a160_repeated_year_integration_demo' or r.get('research_only') is not True or r.get('hypothetical') is not True or r.get('energy_sharing_eligible') is not False or r.get('not_a_recommendation') is not True:
        raise ValueError('Only the labelled A160 repeated-year research report is supported')
    paths = {'case': case_path, 'prices': Path(r['price_csv']), 'costs': Path(r['cost_csv'])}
    for period in ('planning', 'evaluation'):
        for field in ('solar_csv', 'demand_csv'):
            paths[f'{period}_{field}'] = Path(r[f'{period}_source'][field])
        sidecar = Path(r[f'{period}_source']['demand_csv']).with_suffix('.provenance.json')
        if f'{period}_demand_provenance' in r['input_sha256']:
            paths[f'{period}_demand_provenance'] = sidecar
    if any(sha(path) != r['input_sha256'].get(key) for key, path in paths.items()):
        raise ValueError('Research inputs have changed since the comparison; rerun before export')
    rows = []
    for item in r['results']:
        replay, finance = item['frozen_energy_replay'], item['finance']['options']
        host, share = replay['host_only'], replay['fixed_share']
        rows.append({'scenario': item['scenario'], 'participants': item['participants'],
                     'plan_period_utc': replay['plan_period_utc'], 'evaluation_period_utc': replay['evaluation_period_utc'],
                     'generated_kwh': host['generated_kwh'], 'host_only_used_kwh': host['used_kwh'],
                     'fixed_share_used_kwh': share['used_kwh'], 'change_in_used_kwh': replay['change_in_used_kwh'],
                     'host_only_npv_eur': finance['host_only']['finance']['npv_eur'],
                     'fixed_share_npv_eur': finance.get('fixed_share', {}).get('finance', {}).get('npv_eur'),
                     'sensitivity_count': len(item['cost_sensitivities'])})
    if {row['scenario'] for row in rows} != {'low', 'base', 'high'}:
        raise ValueError('Expected low, base and high demand scenarios')
    return {'case_id': r['case_id'], 'research_only': True, 'hypothetical': True,
            'not_a_recommendation': True, 'energy_sharing_eligible': False,
            'evaluation_relationship': r['evaluation_relationship'], 'price_source': r['price_source'],
            'capacity_kwp': r['assumed_capacity_kwp'], 'guest_discount': r['assumed_guest_discount'],
            'analysis_years': r['cost_assumptions']['analysis_years']['value'],
            'limitations': r['limitations'], 'source_report_sha256': sha(report_path), 'scenarios': rows}


def main():
    result = build()
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f'Research-only website summary -> {DEST}')


if __name__ == '__main__':
    main()
