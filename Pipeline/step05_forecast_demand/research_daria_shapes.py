"""Research-only A160 profiles using Daria's aggregated hourly shapes.

Keep the existing synthetic profile's local-day totals and substitute Daria's
GoiEner/Barcelona within-day shapes. This isolates shape differences; it does
not implement Daria's full demand engine or independently validate any profile.
Run from the project root: cd Pipeline; python -m step05_forecast_demand.research_daria_shapes
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from step05_forecast_demand import demand_dataset
from step05_forecast_demand.barcelona_pseudo_demand import nominal_to_utc

REFERENCE = Path('../Models/model_02_demand/daria_reference/pipeline/demand/data')
PROFILES = Path('../Datasets/synthetic/a160_pseudo_demand_bcn_2025/a160_hourly_demand_scenarios.csv')
OUT = Path('../Datasets/synthetic/a160_daria_shape_experiment/a160_hourly_demand_scenarios.csv')
TYPES = {'office': 'office', 'hospitality': 'hotel', 'education': 'school', 'household': 'home'}
YEAR = 2025


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_shapes(path):
    data = pd.read_csv(path)
    required = {'type', 'sector', 'day_type', 'month', 'hour', 'share'}
    if not required.issubset(data.columns) or data.duplicated(['type', 'day_type', 'month', 'hour']).any():
        raise ValueError('Shape table must have the expected unique hourly rows')
    lookup = {}
    for (kind, day, month), group in data.groupby(['type', 'day_type', 'month']):
        ordered = group.sort_values('hour')
        v = ordered['share'].to_numpy(dtype=float)
        if not np.array_equal(ordered['hour'].to_numpy(), np.arange(24)) or not np.isfinite(v).all() or (v < 0).any() or abs(v.sum() - 1) > .0001:
            raise ValueError(f'Invalid daily shape: {kind}/{day}/{month}')
        lookup[(kind, day, int(month))] = v / v.sum()
    return lookup


def day_type(day, holidays):
    if day.date() in holidays:
        return 'holiday'
    return 'sunday' if day.weekday() == 6 else 'saturday' if day.weekday() == 5 else 'weekday'


def convert(series, lookup, holidays, year=YEAR):
    kind = TYPES.get(series.typology)
    if kind is None:
        raise ValueError(f'No reviewed Daria typology mapping for {series.typology!r}')
    issues = demand_dataset.errors(series)
    if issues or series.time_kind != 'utc' or not series.hypothetical or not series.origin.upper().startswith(('SYNTHETIC', 'SIMULATED')):
        raise ValueError(f'{series.building_id}/{series.scenario} is not a valid synthetic UTC input: {issues}')
    start = pd.Timestamp(f'{year}-01-01', tz='Europe/Madrid').tz_convert('UTC')
    end = pd.Timestamp(f'{year + 1}-01-01', tz='Europe/Madrid').tz_convert('UTC')
    expected = pd.date_range(start, end, inclusive='left', freq='h')
    timestamps = pd.to_datetime(series.times, utc=True)
    if not timestamps.equals(expected):
        raise ValueError('Input must cover the complete matching local-calendar year in UTC')
    local = timestamps.tz_convert('Europe/Madrid')
    dates = pd.date_range(f'{year}-01-01', f'{year + 1}-01-01', inclusive='left', freq='D')
    totals = pd.Series(series.kwh, index=local.tz_localize(None).normalize()).groupby(level=0).sum().reindex(dates)
    if totals.isna().any():
        raise ValueError('Every Barcelona local day must have a demand total')
    pieces, fallback = [], 0
    for date, daily in totals.items():
        day = day_type(date, holidays)
        key = (kind, day, date.month)
        if key not in lookup and day == 'holiday':
            key = (kind, 'sunday', date.month)
            fallback += 1
        if key not in lookup:
            raise ValueError(f'Missing Daria shape {key}')
        pieces.append(float(daily) * lookup[key])
    utc, values = nominal_to_utc(np.concatenate(pieces), year)
    if not utc.equals(expected) or not np.isclose(values.sum(), series.yearly_kwh, atol=1e-6, rtol=0):
        raise AssertionError('DST conversion must preserve timestamps and annual energy')
    out_daily = pd.Series(values, index=utc.tz_convert('Europe/Madrid').tz_localize(None).normalize()).groupby(level=0).sum().reindex(dates)
    if not np.allclose(out_daily, totals, atol=1e-6, rtol=0):
        raise AssertionError('Reshaping must preserve each local-day total')
    return utc, values, kind, fallback


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--profiles', type=Path, default=PROFILES)
    ap.add_argument('--shapes', type=Path, default=REFERENCE / 'hourly_shapes_barcelona.csv')
    ap.add_argument('--holidays', type=Path, default=REFERENCE / 'holidays_barcelona.csv')
    ap.add_argument('--out', type=Path, default=OUT)
    args = ap.parse_args()
    if args.out.resolve() in {args.profiles.resolve(), args.shapes.resolve(), args.holidays.resolve()}:
        raise ValueError('Output must not overwrite an input')
    lookup = read_shapes(args.shapes)
    holiday_table = pd.read_csv(args.holidays, parse_dates=['date'])
    holiday_dates = set(holiday_table.loc[holiday_table.date.dt.year == YEAR, 'date'].dt.date)
    if not holiday_dates:
        raise ValueError(f'No Barcelona holidays supplied for {YEAR}')
    dataset = demand_dataset.load(args.profiles)
    rows, assumptions, comparisons = [], [], []
    for key in sorted(dataset):
        series = dataset[key]
        utc, values, kind, fallback = convert(series, lookup, holiday_dates)
        rows.append(pd.DataFrame({'building_id': series.building_id, 'scenario': series.scenario,
            'timestamp_utc': utc.strftime('%Y-%m-%dT%H:%MZ'), 'demand_kwh': np.round(values, 4),
            'data_origin': 'SYNTHETIC_DARIA_SHAPES_EXISTING_DAILY_TOTALS', 'energy_sharing_eligible': 'false',
            'source_typology': kind, 'hypothetical': 'true', 'training_eligible': 'false'}))
        assumptions.append({'building_id': series.building_id, 'scenario': series.scenario,
                            'annual_electricity_target_kwh': series.yearly_kwh,
                            'upstream_typology': series.typology, 'daria_type': kind,
                            'holiday_sunday_fallback_days': fallback})
        comparisons.append({'building_id': series.building_id, 'scenario': series.scenario,
                            'fraction_of_annual_kwh_redistributed_between_hours':
                                float(np.abs(values - series.kwh).sum() / (2 * series.yearly_kwh))})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(rows, ignore_index=True).to_csv(args.out, index=False)
    meta = {'research_only': True, 'hypothetical': True, 'training_eligible': False,
        'energy_sharing_eligible': False, 'year_local': YEAR,
        'method': 'Daria hourly shares within each local day, scaled to the existing synthetic profile local-day totals. Rounded shares normalised; Sunday fallback for missing holiday month/type.',
        'clock': 'Local 2025 year expressed as UTC: spring missing 02:00 moves to 03:00; autumn 02:00 is split between both UTC hours. Each local-day energy total is conserved.',
        'limitations': ['Synthetic source totals are assumed, not metered A160 values.',
                        'Preserving the existing profile daily totals does not implement Dariaâ€™s full annual or seasonal demand engine.',
                        'GoiEner shapes and Barcelona aggregate correction are not building-level validation.',
                        'No energy-sharing agreement or training eligibility is implied.'],
        'sources_sha256': {'profiles': sha(args.profiles), 'shapes': sha(args.shapes), 'holidays': sha(args.holidays)},
        'source_branch_commit': '8ed9e312c6a8c2a4d6337a91c663b3783e7d2176', 'annual_assumptions': assumptions,
        'hourly_shape_comparison': comparisons,
        'comparison_note': 'Half the absolute hourly difference divided by annual demand; compares two synthetic profiles, not prediction error or validation.'}
    args.out.with_suffix('.provenance.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Research-only: {len(assumptions)} synthetic building/scenarios -> {args.out}')


if __name__ == '__main__':
    main()


