"""Generate labeled CEP9 demand scenarios from GoiEner-derived profile tables.

No observations for CEP9, model training, UTC mapping or energy-sharing inputs
are produced. Annual scales and analog typologies are explicit assumptions.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'external/breno_pipeline_snapshot/pipeline/examples/demand_model'
DEST = ROOT / 'datasets/synthetic/cep9_goiener'
YEAR = 2023
GROUPS = {
    'quatre_cantons': {'typology': 'education', 'annual_base_kwh': 108700, 'annual_source': 'Barcelona municipal institut average, 2018; upstream CEP9 reference', 'proxy_limit': 'Municipal average, not this school meter'},
    'maria_espinalt': {'typology': 'education', 'annual_base_kwh': 108700, 'annual_source': 'Barcelona municipal institut average, 2018; upstream CEP9 reference', 'proxy_limit': 'Municipal average, not this school meter'},
    'can_felipa_social_services': {'typology': 'health_social', 'annual_base_kwh': 85100, 'annual_source': 'Barcelona municipal civic-centre average, 2018; upstream CEP9 reference', 'proxy_limit': 'Whole civic-centre annual average applied to social services; likely boundary mismatch'},
    'llevant_fire_station': {'typology': 'other', 'annual_base_kwh': 172800, 'annual_source': 'Barcelona municipal fire-station average, 2018; upstream CEP9 reference', 'proxy_limit': 'Other is a heterogeneous weak proxy, not a fire-station schedule'},
    'households_30': {'typology': 'household', 'annual_base_kwh': 82950, 'annual_source': '30 homes × 2,765 kWh nonthermal electricity per household, IDAE 2025 2–3 person category', 'proxy_limit': 'Assumed household sizes; excludes space heating, hot water and common services'},
}
FACTORS = {'low': .75, 'base': 1.0, 'high': 1.25}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def season(month):
    return ('winter' if month in (12, 1, 2) else 'spring' if month in (3, 4, 5)
            else 'summer' if month in (6, 7, 8) else 'autumn')


def read_profiles():
    shapes, daily = {}, {}
    with (SOURCE / 'hourly_shape.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            k = (r['btype'], r['season'], int(r['weekend']), int(r['hour']))
            v = float(r['share'])
            if k in shapes or not math.isfinite(v) or v < 0: raise ValueError(f'Invalid shape: {k}')
            shapes[k] = v
    with (SOURCE / 'daily_averages.csv').open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            k = (r['btype'], int(r['month']), int(r['weekend']))
            v = float(r['kwh_day_median'])
            if k in daily or not math.isfinite(v) or v <= 0: raise ValueError(f'Invalid daily median: {k}')
            daily[k] = v
    return shapes, daily


def yearly_weights(kind, hours, shapes, daily):
    weights = []
    for h in hours:
        weekend = int(h.weekday() >= 5)
        shape_key = (kind, season(h.month), weekend, h.hour)
        daily_key = (kind, h.month, weekend)
        if shape_key not in shapes or daily_key not in daily:
            raise ValueError(f'Missing profile: {shape_key} {daily_key}')
        shape_sum = sum(shapes[(kind, season(h.month), weekend, n)] for n in range(24))
        if shape_sum <= 0:
            raise ValueError('Empty hourly profile')
        weights.append(daily[daily_key] * shapes[shape_key] / shape_sum)
    annual_weight = sum(weights)
    if not math.isfinite(annual_weight) or annual_weight <= 0:
        raise ValueError('Invalid annual profile')
    return [weight / annual_weight for weight in weights]


def main():
    shapes, daily = read_profiles()
    output = DEST / 'hourly_demand_scenarios.csv'
    DEST.mkdir(parents=True, exist_ok=True)
    start = datetime(YEAR, 1, 1)
    hours = [start + timedelta(hours=i) for i in range(8760)]
    totals = {}
    with output.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['scenario', 'building_id', 'source_typology', 'timestamp_nominal_local', 'demand_kwh', 'data_origin', 'hypothetical', 'training_eligible', 'energy_sharing_eligible'])
        for building, config in GROUPS.items():
            kind = config['typology']
            weights = yearly_weights(kind, hours, shapes, daily)
            for scenario, factor in FACTORS.items():
                annual = config['annual_base_kwh'] * factor
                totals[f'{building}:{scenario}'] = annual
                for h, weight in zip(hours, weights):
                    writer.writerow([scenario, building, kind, h.isoformat(timespec='minutes'),
                        f'{annual * weight:.9f}', 'SYNTHETIC_GOIENER_ANALOG', 'true', 'false', 'false'])
    templates = DEST / 'hourly_typology_templates.csv'
    kinds = sorted({key[0] for key in shapes})
    with templates.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['source_typology', 'timestamp_nominal_local', 'fraction_of_assumed_annual_kwh', 'data_origin'])
        for kind in kinds:
            for h, weight in zip(hours, yearly_weights(kind, hours, shapes, daily)):
                writer.writerow([kind, h.isoformat(timespec='minutes'), f'{weight:.12f}', 'SYNTHETIC_GOIENER_ANALOG'])
    manifest = {
        'description': 'CEP9-scale synthetic scenarios using upstream GoiEner-derived shapes; not CEP9 meter observations',
        'source_dataset': 'https://zenodo.org/records/7362094',
        'source_snapshot': 'dd50766ab5af028ffa1b4e5e56f0b81ae6f4dc5f',
        'hourly_shape_sha256': sha(SOURCE / 'hourly_shape.csv'), 'daily_averages_sha256': sha(SOURCE / 'daily_averages.csv'),
        'source_notes': 'Derived upstream from Spanish GoiEner supply points, mostly Basque Country. The locally downloaded imp-in archive is imputed 2020–21 data. Upstream code assumes input timestamps UTC before converting to Europe/Madrid; verify that assumption. Profiles are not Barcelona-specific.',
        'annual_benchmark_sources': ['https://bcnroc.ajuntament.barcelona.cat/jspui/bitstream/11703/129947/3/Consums%20Energ%c3%a8tics%20Edificis%202008-2018.pdf.txt', 'https://www.idae.es/sites/default/files/estudios_informes_y_estadisticas/20250911_Estudio_CONSUMO_y_GASTO_ENERGETICO_HOGARES_espanoles.pdf'],
        'groups': GROUPS, 'scenario_factors': FACTORS, 'annual_targets_kwh': totals,
        'method': 'Multiply typology seasonal/weekday hourly share by monthly/weekday median daily level and normalize each year to an assumed annual electricity target. Bounds are arbitrary ±25% magnitude sensitivities, not statistical uncertainty. All three scenarios have the same normalized time shape.',
        'calendar': '2023 nominal local wall-clock labels, 8760 entries, no timezone or DST conversion; not UTC-aligned and no weather sequence. Do not join to PV.',
        'restrictions': 'Synthetic analog, not observed or independent forecast-validation labels; no actual CEP9 accuracy claim, no real-case sharing input. No school holidays, weather response or building-specific schedules modeled.',
        'training_eligible': False, 'energy_sharing_eligible': False, 'output_sha256': sha(output), 'rows': len(hours)*len(GROUPS)*len(FACTORS),
        'typology_templates': {'file': templates.name, 'sha256': sha(templates), 'typologies': kinds, 'rows': len(hours)*len(kinds), 'unit': 'fraction of assumed annual electricity consumption; not kWh'},
    }
    (DEST / 'provenance.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(f'Created {manifest["rows"]} labeled synthetic scenario rows in {output}')


if __name__ == '__main__':
    main()
