"""Team demand dataset (step05 demand_dataset.py, Project Notes/references/DEMAND_DATA_CONTRACT.md) and its hooks in steps 04 and 07."""
import csv

import numpy as np
import pytest

from step05_forecast_demand import baseline_profiles as dm
from step05_forecast_demand import demand_dataset as dd

# the solar year as step 03 writes it: UTC, labelled at half past each hour, 2023
SOLAR = np.arange(np.datetime64("2023-01-01T00:30"), np.datetime64("2024-01-01T00:30"), np.timedelta64(60, "m"))


def _write(path, rows, time_col="timestamp_utc"):
    cols = ["scenario", "building_id", time_col, "demand_kwh", "data_origin", "energy_sharing_eligible"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)


def _year(bid, values, year=2023, time_col="timestamp_utc", origin="MEASURED", eligible="true", scenario="base"):
    t = np.arange(np.datetime64(f"{year}-01-01T00:00"), np.datetime64(f"{year + 1}-01-01T00:00"), np.timedelta64(60, "m"))
    suffix = "Z" if time_col == "timestamp_utc" else ""
    return [[scenario, bid, f"{x}{suffix}", v, origin, eligible] for x, v in zip(t.astype(str), values(t))]


def test_a_clean_utc_year_lines_up_hour_by_hour(tmp_path):
    p = tmp_path / "d.csv"
    hour = lambda t: ((t - t.astype("datetime64[D]")).astype("timedelta64[h]").astype(int)).astype(float)
    _write(p, _year("B1", hour))                                         # kWh = the UTC hour of day
    data = dd.load(p)
    s = data[("B1", "base")]
    assert dd.errors(s) == [] and s.time_kind == "utc" and s.yearly_kwh == pytest.approx(11.5 * 8760)
    use, source = dd.demand(data, "B1", "base", SOLAR)
    assert source == "dataset:MEASURED:base" and len(use) == len(SOLAR)
    assert np.allclose(use, (SOLAR - SOLAR.astype("datetime64[D]")).astype("timedelta64[h]").astype(int))


def test_local_clock_hours_follow_barcelona_summer_time(tmp_path):
    # kWh = the LOCAL clock hour: 1.0 only at 12:00 local. In July (UTC+2) that is 10:30 UTC on the solar file.
    p = tmp_path / "d.csv"
    noon = lambda t: (((t - t.astype("datetime64[D]")).astype("timedelta64[h]").astype(int)) == 12).astype(float)
    _write(p, _year("B2", noon, time_col="timestamp_local"), time_col="timestamp_local")
    use, _ = dd.demand(dd.load(p), "B2", "base", SOLAR)
    july = (SOLAR >= np.datetime64("2023-07-10")) & (SOLAR < np.datetime64("2023-07-11"))
    jan = (SOLAR >= np.datetime64("2023-01-10")) & (SOLAR < np.datetime64("2023-01-11"))
    assert SOLAR[july][use[july] == 1.0][0] == np.datetime64("2023-07-10T10:30")
    assert SOLAR[jan][use[jan] == 1.0][0] == np.datetime64("2023-01-10T11:30")


def test_a_different_year_is_not_silently_replayed(tmp_path):
    p = tmp_path / "d.csv"
    saturday = lambda t: (((t.astype("datetime64[D]").astype(int) + 3) % 7) == 5).astype(float)
    _write(p, _year("B3", saturday, year=2025))
    with pytest.raises(SystemExit, match="Cross-year calendar replay"):
        dd.demand(dd.load(p), "B3", "base", SOLAR)


def test_same_utc_hours_spanning_new_year_are_not_shifted(tmp_path):
    p = tmp_path / "d.csv"
    t = np.arange(np.datetime64('2024-12-31T23:00'), np.datetime64('2025-12-31T23:00'), np.timedelta64(60, 'm'))
    values = np.arange(len(t), dtype=float) / len(t) + 1
    _write(p, [['base', 'B', f'{ts}Z', value, 'MEASURED', 'true'] for ts, value in zip(t.astype(str), values)])
    data = dd.load(p)
    np.testing.assert_array_equal(dd.hourly_for(data[('B', 'base')], t), values)


def test_upstream_synthetic_true_still_requires_research_opt_in(tmp_path):
    p = tmp_path / 'd.csv'
    _write(p, _year('B', lambda t: np.ones(len(t)), origin='SYNTHETIC_GOIENER_BCN2025_FIT', eligible='true'))
    with pytest.raises(SystemExit, match='research'):
        dd.demand(dd.load(p), 'B', 'base', SOLAR)


def test_provenance_total_mismatch_blocks_series(tmp_path):
    import json
    p = tmp_path / 'd.csv'
    _write(p, _year('B', lambda t: np.ones(len(t))))
    p.with_suffix('.provenance.json').write_text(json.dumps({'annual_assumptions': [
        {'building_id': 'B', 'scenario': 'base', 'annual_electricity_target_kwh': 10000}]}))
    series = dd.load(p)[('B', 'base')]
    assert any('0.1%' in issue for issue in dd.errors(series))
    with pytest.raises(SystemExit, match='provenance'):
        dd.hourly_for(series, SOLAR)


def test_unknown_source_and_eligibility_are_not_silently_accepted(tmp_path):
    p = tmp_path / 'd.csv'
    _write(p, _year('B', lambda t: np.ones(len(t)), origin='UNKNOWN', eligible='maybe'))
    series = dd.load(p)[('B', 'base')]
    assert any('explicit boolean' in issue for issue in dd.errors(series))
    assert any('data_origin' in issue for issue in dd.errors(series))


@pytest.mark.parametrize('bad_time', ['2023-01-01T00:00', '2023-01-01T00:00:00+02:00'])
def test_utc_timestamp_requires_explicit_zero_offset(tmp_path, bad_time):
    p = tmp_path / 'd.csv'
    rows = _year('B', lambda t: np.ones(len(t)))
    rows[0][2] = bad_time
    _write(p, rows)
    with pytest.raises(SystemExit, match='zero offset'):
        dd.load(p)


def test_the_checks_catch_broken_series(tmp_path):
    p = tmp_path / "d.csv"
    rows = _year("OK", lambda t: np.ones(len(t)))
    short = _year("SHORT", lambda t: np.ones(len(t)))[:-5]
    neg = _year("NEG", lambda t: np.ones(len(t)))
    neg[10][3] = -1
    dup = _year("DUP", lambda t: np.ones(len(t)))
    dup[20][2] = dup[19][2]
    spike = _year("SPIKE", lambda t: np.ones(len(t)))
    spike[100][3] = 1000.0                                               # a unit error (Wh instead of kWh)
    _write(p, rows + short + neg + dup + spike)
    data = dd.load(p)
    assert dd.errors(data[("OK", "base")]) == []
    assert any("rows" in e for e in dd.errors(data[("SHORT", "base")]))
    assert any("negative" in e for e in dd.errors(data[("NEG", "base")]))
    assert any("duplicate" in e for e in dd.errors(data[("DUP", "base")]))
    assert any("units" in e for e in dd.errors(data[("SPIKE", "base")]))
    with pytest.raises(SystemExit):
        dd.demand(data, "NEG", "base", SOLAR)                            # a broken series is never used


def test_not_for_sharing_rows_are_refused_unless_allowed(tmp_path):
    p = tmp_path / "d.csv"
    _write(p, _year("SYN", lambda t: np.ones(len(t)), origin="SYNTHETIC_GOIENER_ANALOG", eligible="false"))
    data = dd.load(p)
    with pytest.raises(SystemExit):
        dd.demand(data, "SYN", "base", SOLAR)
    use, source = dd.demand(data, "SYN", "base", SOLAR, allow_ineligible=True)
    assert source.startswith("dataset:SYNTHETIC") and use.sum() == pytest.approx(8760)
    assert dd.demand(data, "NOT_THERE", "base", SOLAR) is None          # not in the dataset -> caller falls back


def test_step07_uses_the_dataset_and_falls_back_for_the_rest(tmp_path):
    from step07_share_energy.candidates import demand_for
    p = tmp_path / "d.csv"
    _write(p, _year("HOTEL_X", lambda t: np.full(len(t), 2.0)))
    data = dd.load(p)
    shapes = dm.profile_shapes(SOLAR)
    in_data = {"building_id": "h1", "dataset_id": "HOTEL_X", "use_type": "hotel"}
    use, source = demand_for(in_data, SOLAR, shapes, dataset=data)
    assert source == "dataset:MEASURED:base" and use.sum() == pytest.approx(2.0 * 8760)
    other = {"building_id": "s1", "use_type": "school", "yearly_kwh": "50000"}
    use, source = demand_for(other, SOLAR, shapes, dataset=data)
    assert source == "proxy_school" and use.sum() == pytest.approx(50000)
    with pytest.raises(SystemExit):                                      # a hotel needs a level: no kWh per m2 source
        demand_for({"building_id": "h2", "use_type": "hotel", "floor_m2": "1000"}, SOLAR, shapes)


def test_optimiser_passes_the_dataset_to_candidate_scoring(tmp_path, monkeypatch):
    from step07_share_energy import optimise
    p = tmp_path / 'd.csv'
    _write(p, _year('HOTEL_X', lambda t: np.full(len(t), 2.0)))
    dataset = dd.load(p)
    prices = {'pvpc': {'typical': np.full(len(SOLAR), 0.2)}, 'spot': {'typical': np.full(len(SOLAR), 0.05)},
              'times': np.asarray(SOLAR, dtype='datetime64[m]')}   # prices must state their hours (check_clock)
    monkeypatch.setattr(optimise, 'read_solar_year_prices', lambda path: prices)
    host = {'times': SOLAR, 'generation_kwh': np.full(len(SOLAR), 3.),
            'host_demand_kwh': np.ones(len(SOLAR)), 'surplus_kwh': np.full(len(SOLAR), 2.)}
    candidate = {'building_id': 'hotel', 'dataset_id': 'HOTEL_X', 'use_type': 'hotel',
                 'lat': '41.4', 'lon': '2.19', 'distance_m': '105'}
    scored, _, _, _ = optimise.run(host, [candidate], (41.4, 2.19), tmp_path,
                                    mode='legal', dataset=dataset)
    assert scored[0]['demand_source'] == 'dataset:MEASURED:base'
    assert scored[0]['yearly_kwh'] == 17520


def test_legal_roi_rejects_wired_dispatch():
    from step08_compare_investment.roi import validate_allocation_compatibility
    with pytest.raises(SystemExit, match='dynamic wired dispatch'):
        validate_allocation_compatibility('legal', {'B': {}, 'sharing_allocation_method': 'dynamic_wired_dispatch'})
    validate_allocation_compatibility('wired', {'B': {}, 'sharing_allocation_method': 'dynamic_wired_dispatch'})
    validate_allocation_compatibility('legal', {'B': None})


def test_research_replay_preserves_solar_energy_and_aligns_explicit_clock(tmp_path, monkeypatch):
    from step04_read_host_demand import research_solar_replay as replay
    source, dataset = tmp_path / 'solar.csv', tmp_path / 'demand.csv'
    with source.open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['time_utc', 'kwh'])
        w.writerows((str(t), i + 1) for i, t in enumerate(SOLAR))
    target = np.arange(np.datetime64('2024-12-31T23:00'), np.datetime64('2025-12-31T23:00'), np.timedelta64(60, 'm'))
    _write(dataset, [['base', 'A160', f'{t}Z', 1, 'SYNTHETIC_TEST', 'false'] for t in target.astype(str)])
    monkeypatch.setattr(replay, 'SOURCE', source)
    monkeypatch.setattr(replay, 'DATASET', dataset)
    monkeypatch.setattr(replay, 'DEST', tmp_path / 'research')
    result = replay.build()
    with result.open(newline='') as f:
        rows = list(csv.DictReader(f))
    assert rows[0]['time_utc'] == '2024-12-31T23:30'
    assert float(rows[0]['kwh']) == 8760
    assert sum(float(r['kwh']) for r in rows) == sum(range(1, 8761))
    assert len(rows) == 8760


def test_the_hotel_kind_behaves_like_a_hotel():
    shapes = dm.profile_shapes(SOLAR)
    _, weekday, _ = dm.local_hours(SOLAR)
    hotel, shop = shapes["hotel"], shapes["shop"]
    ratio = lambda s: s[weekday >= 5].sum() / 2 / (s[weekday < 5].sum() / 5)   # a weekend day / a weekday
    assert hotel.sum() == pytest.approx(1.0) and ratio(hotel) > 0.9 and ratio(shop) < ratio(hotel)
    assert dm.LEARNED_TYPE["hotel"] == "hospitality"


def test_the_a160_neighbours_are_ready_once_configured(tmp_path):
    import json
    rep = tmp_path / "report.json"
    rep.write_text(json.dumps({"per_type": {t: {"model_mae_kwh_day": 1.0, "baseline_mae_kwh_day": 2.0}
                                            for t in ("office", "education", "household", "hospitality")},
                               "supply_points_per_type": {t: 5 for t in ("office", "education", "household", "hospitality")}}))
    fit = dm.demand_model_fit
    assert fit("Hospitality", "4_2_retail", report_path=rep)["status"] == "check"           # Catastro says retail
    assert fit("Hospitality", "4_2_retail", report_path=rep, use_type="hotel")["status"] == "ready"
    assert fit("Education", None, report_path=rep)["status"] == "check"
    assert fit("Education", None, report_path=rep, use_type="school")["status"] == "ready"
    assert fit("Residential", "1_residential", 1, 18, report_path=rep)["status"] == "check"
    assert fit("Residential", "1_residential", 1, 18, report_path=rep, dwellings=18)["status"] == "ready"
    assert fit("Industry", None, report_path=rep)["status"] == "not_covered"
