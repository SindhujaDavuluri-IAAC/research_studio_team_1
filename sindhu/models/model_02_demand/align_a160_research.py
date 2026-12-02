"""Build a labeled civil-time sensitivity on an existing A160 PVGIS clock.

This is not a measured profile or authorization for real-case sharing.
"""
import csv
import json
import math
from pathlib import Path

import pandas as pd

from models.model_02_demand.generate_a160_goiener_synthetic import DEST as DEMAND_DEST, TYPES, sha
from models.model_02_demand.generate_cep9_goiener_synthetic import SOURCE, read_profiles, yearly_weights
from pipeline.common import InputError, ROOT
from pipeline.temporal import as_utc, require_hourly_index

REPORT = ROOT / 'reports/pvgis/A160/hypothetical_acquisition.json'
DEST = ROOT / 'datasets/synthetic/research_aligned/a160'
ALLOWED_SOLAR = {'retrospective_conservative', 'retrospective_base', 'retrospective_optimistic', 'additional_base', 'additional_optimistic'}


def build(solar_scenario='retrospective_base', demand_scenario='base'):
    if solar_scenario not in ALLOWED_SOLAR or demand_scenario not in {'low', 'base', 'high'}:
        raise InputError('Select an available A160 hypothetical solar and demand scenario.')
    solar_report = json.loads(REPORT.read_text(encoding='utf-8'))
    settings = ROOT / 'config/pvgis_hypothetical.json'
    if sha(settings) != solar_report['settings_sha256']:
        raise InputError('Solar assumptions changed since acquisition.')
    entries = [r for r in solar_report['scenarios'] if r['scenario_id'] == solar_scenario]
    if len(entries) != 1:
        raise InputError('Expected exactly one solar scenario.')
    record = entries[0]
    if record.get('status') != 'available' or record.get('hypothetical') is not True or record.get('energy_sharing_eligible') is not False:
        raise InputError('Expected available, explicitly hypothetical, ineligible solar data.')
    roof_path = (ROOT / record['roof_source_path']).resolve()
    solar_path = (ROOT / record['output_csv']).resolve()
    if not roof_path.is_relative_to(ROOT) or not solar_path.is_relative_to(ROOT):
        raise InputError('Scenario sources must be within the workspace.')
    if sha(roof_path) != record['roof_source_sha256'] or sha(solar_path) != record['output_sha256']:
        raise InputError('Solar source changed since acquisition.')
    solar = pd.read_csv(solar_path)
    timestamps = as_utc(solar['timestamp_utc'])
    require_hourly_index(timestamps, 'Solar')
    if not timestamps.is_monotonic_increasing or len(timestamps) != 8760 or not timestamps.dt.year.eq(2017).all():
        raise InputError('Expected the complete, ordered non-leap 2017 UTC PVGIS year.')
    if not timestamps.iloc[0].month == timestamps.iloc[0].day == 1 or timestamps.iloc[0].hour != 0:
        raise InputError('PVGIS year must start at the first UTC hour.')
    if not (solar['hypothetical'].astype(str).str.lower().eq('true').all() and solar['energy_sharing_eligible'].astype(str).str.lower().eq('false').all()):
        raise InputError('Every PV row must remain hypothetical and ineligible.')
    manifest_path = DEMAND_DEST / 'provenance.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for name in ('hourly_shape.csv', 'daily_averages.csv'):
        if sha(SOURCE / name) != manifest['upstream_table_sha256'][name]:
            raise InputError('GoiEner source tables changed since the assumptions manifest was generated.')
    chosen = [r for r in manifest['annual_assumptions'] if r['scenario'] == demand_scenario]
    if len(chosen) != len(TYPES) or {r['building_id'] for r in chosen} != set(TYPES):
        raise InputError('Expected one annual assumption for each A160 participant.')
    for row in chosen:
        annual = float(row['annual_electricity_target_kwh'])
        if not math.isfinite(annual) or annual <= 0:
            raise InputError('Annual demand assumptions must be positive and finite.')
    shapes, daily = read_profiles()
    local = timestamps.dt.tz_convert('Europe/Madrid')
    local_labels = [t.to_pydatetime().replace(tzinfo=None) for t in local]
    weights = {kind: yearly_weights(kind, local_labels, shapes, daily) for kind in set(TYPES.values())}
    output_dir = DEST / f'{solar_scenario}__demand_{demand_scenario}'
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / 'demand_hourly.csv'
    with output.open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['timestamp_utc', 'local_civil_time', 'building_id', 'source_typology', 'demand_kwh', 'data_origin', 'hypothetical', 'training_eligible', 'energy_sharing_eligible'])
        for row in chosen:
            building = row['building_id']
            kind = TYPES[building]
            annual = float(row['annual_electricity_target_kwh'])
            for utc, civil, weight in zip(timestamps, local, weights[kind]):
                writer.writerow([utc.isoformat(), civil.isoformat(), building, kind, f'{annual * weight:.9f}', 'SYNTHETIC_GOIENER_ANALOG', 'true', 'false', 'false'])
    result = {
        'case': 'A160; not CEP9', 'purpose': 'Research-only timeline compatibility sensitivity; not an actual sharing result',
        'solar_scenario': solar_scenario, 'demand_scenario': demand_scenario,
        'solar_csv': solar_path.relative_to(ROOT).as_posix(), 'solar_sha256': sha(solar_path),
        'solar_report_sha256': sha(REPORT), 'demand_assumptions_sha256': sha(manifest_path),
        'source_tables_sha256': manifest['upstream_table_sha256'],
        'time_method': 'Recompute typology weights for each 2017 UTC PVGIS timestamp using Europe/Madrid civil month, weekday and hour, including spring skip and repeated autumn hour; normalize the 8760 weights to each assumed annual total. The synthetic 2023 file is not relabeled.',
        'minute_offset_approximation': 'Demand represents the civil-clock hour containing each PVGIS timestamp. PVGIS one-hour energy uses its preserved source minute offset; treating those as coextensive is an approximation, not exact interval overlap.',
        'limitations': 'GoiEner source timestamps and Barcelona transfer are unverified. Demand does not use 2017 weather or school holidays. PV is hypothetical A160, not CEP9 or existing measured generation. Annual figures are assumptions; no participant consent or eligibility established.',
        'hypothetical': True, 'training_eligible': False, 'energy_sharing_eligible': False,
        'rows': len(timestamps) * len(chosen), 'output_sha256': sha(output),
    }
    (output_dir / 'provenance.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Created {result["rows"]} research-only aligned demand rows in {output}')
    return result
