"""Barcelona pseudo demand, on made-up Open Data BCN rows and made-up GoiEner meters."""
import numpy as np
import pandas as pd
import pytest

from step05_forecast_demand import barcelona_pseudo_demand as bp

BANDS = ["De 00:00:00 a 05:59:59 h", "De 06:00:00 a 11:59:59 h", "De 12:00:00 a 17:59:59 h", "De 18:00:00 a 23:59:59 h"]
HOME_SPLIT = [0.16, 0.26, 0.30, 0.28]
SERV_SPLIT = [0.17, 0.28, 0.31, 0.24]


def bcn_csv(year, last_day=None, gap=(), double=()):
    lines = ["Any,Data,Codi_Postal,Sector_Economic,Tram_Horari,Valor"]
    for d in pd.date_range(f"{year}-01-01", last_day or f"{year}-12-31"):
        if str(d.date()) in gap:
            continue
        season = 1 + 0.3 * np.cos(2 * np.pi * (d.dayofyear - 15) / 365)
        k = 2 if str(d.date()) in double else 1
        for pc in ("08005", "08018"):
            for sector, base, split in (("Residencial", 6000, HOME_SPLIT), ("Serveis", 9000, SERV_SPLIT), ("Indústria", 1000, SERV_SPLIT)):
                wk = 0.75 if (sector != "Residencial" and d.dayofweek >= 5) else 1.0
                for b, s in zip(BANDS, split):
                    lines.append(f"{year},{d.date()},{pc},{sector},{b},{round(k * base * season * wk * s)}")
            lines.append(f"{year},{d.date()},{pc},Residencial,No consta,{10 * k}")
    return "\n".join(lines)


def test_read_and_units():
    df = bp.read_bcn_csv(bcn_csv(2025, "2025-01-03"), ["08005"])
    home = df[(df.group == "home")].iloc[0]
    tot = home[["b0", "b1", "b2", "b3"]].sum()
    assert tot == pytest.approx(6000 * (1 + 0.3 * np.cos(2 * np.pi * -14 / 365)) + 10, rel=0.01)
    assert set(df.group) == {"home", "nonres"}   # industry joins services


def test_clean_replaces_gap_double_and_fills_december():
    cur = bp.read_bcn_csv(bcn_csv(2025, "2025-11-30", gap={"2025-08-19"}, double={"2025-01-09"}))
    prev = bp.read_bcn_csv(bcn_csv(2024))
    tg = bp.clean_targets(cur, 2025, prev)
    assert len(tg) == 2 * 365 and tg[["b0", "b1", "b2", "b3"]].notna().all().all()
    st = tg.set_index(["group", tg.date.dt.strftime("%Y-%m-%d")]).status
    assert st[("home", "2025-01-09")].startswith("replaced (bad")
    assert st[("home", "2025-08-19")].startswith("replaced (missing")
    assert st[("home", "2025-12-15")].startswith("filled (missing)")
    assert st[("home", "2025-03-10")] == "ok"
    jan9 = tg[(tg.group == "home") & (tg.date == "2025-01-09")].total.iloc[0]
    jan8 = tg[(tg.group == "home") & (tg.date == "2025-01-08")].total.iloc[0]
    assert jan9 == pytest.approx(jan8, rel=0.05)


def test_day_factors_match_bands_exactly():
    x = np.array([1.0] * 6 + [2.0] * 6 + [3.0] * 6 + [2.5] * 6)
    target = np.array([5.0, 10.0, 20.0, 15.0])
    f, smooth = bp.day_factors(x, target)
    assert np.allclose((f * x).reshape(4, 6).sum(axis=1), target)
    assert smooth


def test_calendar_keeps_day_type():
    src = pd.date_range("2021-06-01", "2022-05-31")
    tgt = pd.date_range("2025-01-01", "2025-12-31")
    types = [bp.day_type(d, set(bp.HOLIDAYS[2025])) for d in tgt]
    m = bp.map_calendar(tgt, types, src)
    for d, t, s in zip(tgt, types, m):
        assert s.month == d.month
        if t != "sunday_holiday":
            assert bp.source_day_type(s) == t


@pytest.fixture
def goiener(tmp_path):
    rng = np.random.default_rng(3)
    hours = pd.date_range("2021-06-01", "2022-05-31 23:00", freq="h")
    rows = []
    for i in range(16):
        home = i < 10
        if home:
            load = np.where((hours.hour >= 19) & (hours.hour < 23), 1.0, 0.3)
        else:
            load = np.where((hours.hour >= 8) & (hours.hour < 18) & (hours.dayofweek < 5), 1.0, 0.15)
        kwh = load * rng.uniform(0.5, 2) * (1 + 0.1 * rng.standard_normal(len(hours))).clip(0.2)
        pd.DataFrame({"timestamp": hours.strftime("%Y-%m-%d %H:%M:%S"), "kWh": kwh, "imputed": 0}).to_csv(tmp_path / f"u{i}.csv", index=False)
        rows.append({"user": f"u{i}", "cnae": 9820 if home else 6201, "p1": 4.4, "province": "Bizkaia",
                     "self_consumption_type": "" if i != 3 else "41"})
    pd.DataFrame(rows).to_csv(tmp_path / "metadata.csv", index=False)
    return tmp_path


def test_run_end_to_end(goiener, tmp_path):
    texts = {2025: bcn_csv(2025, "2025-11-30"), 2024: bcn_csv(2024)}
    rep = bp.run(goiener / "metadata.csv", goiener, tmp_path / "out", 2025, None, per_type=10, bcn_texts=texts, households=10)
    assert rep["members_per_type"] == {"household": 9, "office": 6}   # u3 has solar -> left out
    for g in ("home", "nonres"):
        r = rep["groups"][g]
        assert np.allclose(r["band_share_after"], r["band_share_barcelona"], atol=1e-6)
        assert np.allclose(r["month_share_after"], r["month_share_barcelona"], atol=1e-6)
    hourly = pd.read_csv(tmp_path / "out" / "members_hourly_kwh.csv")
    assert len(hourly) == 8760 and (hourly.drop(columns="timestamp_local") >= 0).all().all()
    prof = pd.read_csv(tmp_path / "out" / "profiles_per_1kwh_year.csv")
    assert prof.household.sum() == pytest.approx(1.0)
    area = pd.read_csv(tmp_path / "out" / "barcelona_area_hourly_kwh.csv")
    tg = pd.read_csv(tmp_path / "out" / "barcelona_daily_targets.csv")
    assert area.home_barcelona_kwh.sum() == pytest.approx(tg[tg.group == "home"].total.sum(), rel=1e-6)


def test_size_cases(tmp_path):
    prof = pd.DataFrame({"timestamp_local": ["2025-01-01 00:00", "2025-01-01 01:00"], "education": [0.4, 0.6]})
    prof.to_csv(tmp_path / "p.csv", index=False)
    pd.DataFrame([{"building_id": "school", "profile_type": "education", "yearly_kwh": 1000}]).to_csv(tmp_path / "m.csv", index=False)
    df = bp.size_cases(tmp_path / "p.csv", tmp_path / "m.csv", tmp_path / "o.csv")
    assert df.school_base.sum() == pytest.approx(1000) and df.school_low.sum() == pytest.approx(750)
    assert df.school_high.iloc[1] == pytest.approx(0.6 * 1250)


def test_cap_spikes():
    mat = pd.DataFrame(np.ones((365, 24)))
    mat.iloc[100, 14] = 50.0   # one bad hour
    capped, n, removed = bp.cap_spikes(mat)
    assert n == 1 and capped.values.max() == pytest.approx(2.0) and removed == pytest.approx(48.0)
    assert bp.cap_spikes(pd.DataFrame(np.ones((365, 24))))[1] == 0


def test_unusable_members():
    ok = pd.DataFrame(np.full((365, 24), 0.5))
    assert bp.unusable(ok, "household") is None and bp.unusable(ok, "office") is None
    empty = pd.DataFrame(np.zeros((365, 24)))
    empty.iloc[10, 10] = 1.5
    assert bp.unusable(empty, "office") == "too little use"
    sparse = pd.DataFrame(np.zeros((365, 24)))
    sparse.iloc[:, 20] = 50.0
    assert bp.unusable(sparse, "office") == "too few hours with use"
    lamp = pd.DataFrame(np.full((365, 24), 0.01))
    lamp.iloc[:, list(range(0, 8)) + list(range(18, 24))] = 2.0
    assert bp.unusable(lamp, "public_admin") == "night-only meter"


def test_nominal_to_utc_keeps_kwh_and_clock_changes():
    v = np.ones(8760)
    utc, out = bp.nominal_to_utc(v, 2025)
    assert len(out) == 8760 and out.sum() == pytest.approx(8760)
    assert str(utc[0]) == "2024-12-31 23:00:00+00:00" and str(utc[-1]) == "2025-12-31 22:00:00+00:00"
    assert out.max() == pytest.approx(2.0) and out.min() == pytest.approx(0.5)   # spring hour moved, autumn hour split


def test_export_contract(tmp_path):
    ts = pd.date_range("2025-01-01", periods=8760, freq="h").strftime("%Y-%m-%d %H:%M")
    pd.DataFrame({"timestamp_local": ts, "office": np.full(8760, 1 / 8760)}).to_csv(tmp_path / "p.csv", index=False)
    pd.DataFrame([{"building_id": "A160", "profile_type": "office", "yearly_kwh": 1000, "source_url": "x", "derivation_note": "y"}]).to_csv(tmp_path / "c.csv", index=False)
    df = bp.export_contract(tmp_path / "p.csv", tmp_path / "c.csv", tmp_path / "o.csv")
    assert set(df.scenario) == {"low", "base", "high"} and len(df) == 3 * 8760
    assert df[df.scenario == "high"].demand_kwh.sum() == pytest.approx(1250, rel=1e-3)
    assert (tmp_path / "o.provenance.json").exists() and df.timestamp_utc.iloc[0] == "2024-12-31T23:00Z"
