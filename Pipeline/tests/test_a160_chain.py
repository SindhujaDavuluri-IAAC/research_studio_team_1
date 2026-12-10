"""A160 chain (2 Dec 2026): host-first shares (ASSUMPTION), frozen shares across demand scenarios, the price
clock check and price replay, every member kept, the generic website case file (update_roi --case)."""
import csv
import json

import numpy as np
import pytest

from step05_forecast_demand.baseline_profiles import local_hours
from step06_prices_and_battery import prices as pr
from step06_prices_and_battery import replay_prices as rp
from step07_share_energy import candidates as cand
from step07_share_energy import fixed_shares as fs
from step08_compare_investment import roi
from step08_compare_investment.costs import load_costs
from step09_publish_report import export_owner_data as eod
from step09_publish_report import update_roi as ur
from step09_publish_report.export_site_data import roi_allocation_verified

H = 72
MEMBERS = ["host", "nh_diagonal_poblenou", "ciutat_granada_95", "itaeb"]


def _case(scale=1.0, start="2025-06-02T00:30"):
    """72 hours: an office host that cannot use all its solar, a hotel, 18 homes and a school."""
    rng = np.random.default_rng(11)
    hour = np.arange(H) % 24
    gen = 30 * np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None)
    host = scale * (4 + 18 * ((hour >= 8) & (hour < 18)))
    guests = np.vstack([scale * rng.uniform(5, 15, H), scale * rng.uniform(0.5, 2, H), scale * rng.uniform(0, 6, H)])
    times = np.arange(start, H, dtype="datetime64[h]").astype("datetime64[m]")
    return gen, np.vstack([host, guests]), times


# ---------- host-first rule (ASSUMPTION) ----------
def test_host_first_shares_sum_to_one_and_follow_the_rule():
    gen, demands, _ = _case()
    s = fs.host_first(gen, demands)
    assert s.sum() == pytest.approx(1.0) and (s >= 0).all()
    assert s[0] == pytest.approx(np.minimum(demands[0], gen).sum() / gen.sum())       # host = its own self-use
    sunny = np.minimum(demands[1:], gen).sum(1)
    assert s[1:] / s[1:].sum() == pytest.approx(sunny / sunny.sum())                    # guests ∝ sunny-hour use


def test_host_first_gives_everything_to_the_host_when_no_guest_uses_solar():
    gen, demands, _ = _case()
    demands[1:] = 0
    assert fs.host_first(gen, demands) == pytest.approx([1, 0, 0, 0])


def _write(tmp_path, name, gen, demands, times):
    """A case on disk in the files steps 04, 06 and 07 write (host table, prices, neighbours with 18 dwellings)."""
    stamps = [str(t) + "Z" for t in times]
    rng = np.random.default_rng(5)
    pvpc, spot = rng.uniform(0.08, 0.25, H), rng.uniform(0.0, 0.1, H)
    host = tmp_path / name / "host"; host.mkdir(parents=True)
    with open(host / "host_table.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc", "generation_kwh", "host_demand_kwh", "self_consumed_kwh", "surplus_kwh"])
        for h in range(H):
            s = min(gen[h], demands[0, h])
            w.writerow([stamps[h], gen[h], demands[0, h], s, gen[h] - s])
    prices = tmp_path / name / "prices"; prices.mkdir()
    with open(prices / "prices_hourly_solar_year.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc"] + [f"{k}_{y}" for k in ("pvpc", "spot") for y in (2023, 2024, 2025, "typical")])
        for h in range(H):
            w.writerow([stamps[h]] + [pvpc[h]] * 4 + [spot[h]] * 4)
    nb = tmp_path / name / "neighbours"; nb.mkdir()
    with open(nb / "demand_hourly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "timestamp_utc", "consumed_kwh", "source_type", "quality_flag"])
        for k, i in enumerate(MEMBERS[1:], start=1):
            for h in range(H):
                w.writerow([i, stamps[h], demands[k, h], "dataset", "synthetic"])
    with open(nb / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "use_type", "distance_m", "location_private", "dwellings"])
        w.writerows([["nh_diagonal_poblenou", "hotel", 105, "", ""], ["ciutat_granada_95", "home", 199, "", 18],
                     ["itaeb", "school", 235, "", ""]])
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [2.19, 41.39]},
              "properties": {"building_id": i, "name": i, "use_type": u, "distance_m": d, "location_private": "",
                             "dwellings": dw, "demand_source": "dataset:TEST"}}
             for i, u, d, dw in (("nh_diagonal_poblenou", "hotel", 105, ""), ("ciutat_granada_95", "home", 199, "18"),
                                 ("itaeb", "school", 235, ""))]
    (nb / "candidate_buildings.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}),
                                                   encoding="utf-8")
    return host, prices, nb


def _fixed(monkeypatch, host, prices, nb, out, *how):
    monkeypatch.setattr("sys.argv", ["fixed_shares", "--host-dir", str(host), "--neighbours-dir", str(nb),
                                     "--prices-dir", str(prices), *how, "--out", str(out)])
    fs.main()
    return json.loads((out / "fixed_share_summary.json").read_text(encoding="utf-8"))


def test_host_first_is_labelled_assumed_and_shares_freeze_across_scenarios(tmp_path, monkeypatch):
    base = _write(tmp_path, "base", *_case(1.0))
    low = _write(tmp_path, "low", *_case(0.5))
    b = _fixed(monkeypatch, *base, tmp_path / "base_fixed", "--rule", "host_first")
    assert b["allocation_method"] == fs.ASSUMED == "assumed_fixed_coefficients"
    assert b["share_rule"] == "host_first" and "ASSUMPTION" in b["shares_source"]
    assert b["shares_frozen_from"] is None
    assert b["price_years"]["typical"]["without_battery"]["per_building"]["ciutat_granada_95"]["dwellings"] == 18
    frozen = tmp_path / "base_fixed" / "fixed_share_summary.json"
    lo = _fixed(monkeypatch, *low, tmp_path / "low_fixed", "--shares-from", str(frozen))
    assert lo["shares"] == pytest.approx(b["shares"])                       # base shares reused, not re-derived
    assert lo["allocation_method"] == fs.ASSUMED and lo["shares_frozen_from"] == str(frozen)
    assert lo["price_years"]["typical"]["without_battery"]["used_share"] < \
        b["price_years"]["typical"]["without_battery"]["used_share"]       # less demand, same shares: more to the grid


def test_frozen_shares_refuse_a_different_member_list(tmp_path, monkeypatch):
    base = _write(tmp_path, "base", *_case())
    _fixed(monkeypatch, *base, tmp_path / "base_fixed", "--rule", "host_first")
    summary = tmp_path / "base_fixed" / "fixed_share_summary.json"
    s = json.loads(summary.read_text(encoding="utf-8"))
    s["shares"] = {"host": 0.9, "someone_else": 0.1}
    summary.write_text(json.dumps(s), encoding="utf-8")
    with pytest.raises(SystemExit):
        _fixed(monkeypatch, *base, tmp_path / "again", "--shares-from", str(summary))


def test_assumed_shares_pass_the_legal_route_and_flexible_results_are_still_refused():
    roi.validate_allocation_compatibility("legal", {"B": {}, "sharing_allocation_method": fs.ASSUMED})
    for method in ("dynamic_wired_dispatch", fs.UNSOURCED, "legacy_unknown_or_dynamic"):
        with pytest.raises(SystemExit):
            roi.validate_allocation_compatibility("legal", {"B": {}, "sharing_allocation_method": method})
    # the website shows a wired run only with the battery agent's split (fixed shares there: tab hidden)
    legal = {"connection": "legal", "sharing_allocation_method": fs.ASSUMED}
    wired = {"connection": "wired", "sharing_allocation_method": "dynamic_wired_dispatch"}
    assert roi_allocation_verified({"legal": legal, "wired": wired})
    assert not roi_allocation_verified({"legal": legal, "wired": {**wired, "sharing_allocation_method": fs.ASSUMED}})


def test_four_member_legal_roi_end_to_end_with_host_first_shares(tmp_path, monkeypatch):
    host, prices, nb = _write(tmp_path, "base", *_case())
    out = tmp_path / "fixed"
    _fixed(monkeypatch, host, prices, nb, out, "--rule", "host_first")
    inputs = roi.read_inputs(host, None, out, nb, prices, 200.88, "typical")
    roi.validate_allocation_compatibility("legal", inputs)
    assert inputs["BC_rows"] == []                                     # no B+C on the legal route
    assert [g["count"] for g in inputs["guests"]] == [1, 18, 1]         # 18 homes are 18 members
    s = roi.run(inputs, load_costs(), "legal")
    assert set(s["options"]) == {"A", "B"} and s["sharing_allocation_method"] == fs.ASSUMED
    assert s["break_even"]["max_cable_m"] is None


# ---------- price clock ----------
def test_price_clock_mismatch_stops_the_run():
    _, _, times = _case()
    sy = {"times": times}
    pr.check_clock(sy, times)
    with pytest.raises(SystemExit, match="replay_prices"):
        pr.check_clock({"times": times - np.timedelta64(60, "m")}, times)     # one hour off
    with pytest.raises(SystemExit):
        pr.check_clock({"times": times[:-1]}, times)
    with pytest.raises(SystemExit):
        pr.check_clock({}, times)


def test_solar_year_is_the_middle_hours_year():
    """A 2025 local year on a UTC clock starts at 2024-12-31 23:00; prices for 2025 must not move a year."""
    times = np.arange("2024-12-31T23:30", 8760, dtype="datetime64[h]").astype("datetime64[m]")
    series = {np.datetime64("2025-01-01T00", "h") + np.timedelta64(k, "h"): float(k) for k in range(24 * 14)}
    out = pr.to_solar_year(series, times[:24 * 14], 2025)
    assert out[1] == pytest.approx(0.0)        # 2025-01-01 00:30 UTC gets 2025-01-01 00 h, not a 52-week shift


def test_calendar_replay_copies_by_date_and_writes_its_assumption(tmp_path):
    shared = tmp_path / "shared.csv"
    t23 = np.arange("2023-06-02T00:30", H, dtype="datetime64[h]").astype("datetime64[m]")
    with open(shared, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc", "pvpc_2023", "pvpc_typical", "spot_2023", "spot_typical"])
        for k, t in enumerate(t23):
            w.writerow([str(t) + ":00Z", k / 100, k / 100, k / 1000, k / 1000])
    _, _, t25 = _case()
    sy, method, _ = rp.build(t25, tmp_path / "out", shared=shared, calendar=True)
    assert method == "calendar_replay_weekdays_shift"
    assert sy["pvpc"]["typical"] == pytest.approx(np.arange(H) / 100)    # same month-day-hour, row by row
    back = pr.read_solar_year_prices(tmp_path / "out" / "prices_hourly_solar_year.csv")
    pr.check_clock(back, t25)                                               # the new file is on the host's clock
    meta = json.loads((tmp_path / "out" / "replay_prices.provenance.json").read_text(encoding="utf-8"))
    assert "ASSUMPTION" in meta["assumption"] and "weekdays shift" in meta["assumption"]
    with pytest.raises(SystemExit):                                         # a host hour with no price stops it
        rp.build(t25 + np.timedelta64(30, "D"), tmp_path / "bad", shared=shared, calendar=True)


def test_ree_rebuild_needs_the_ree_file(tmp_path):
    _, _, t25 = _case()
    with pytest.raises(SystemExit, match="calendar-replay"):
        rp.build(t25, tmp_path / "out", ree_file=tmp_path / "missing.csv")


# ---------- every member kept ----------
def test_all_members_keeps_members_with_no_fit():
    gen, _, times = _case()
    host = {"times": times, "surplus_kwh": np.zeros(H)}               # no spare solar: every fit is 0
    rows = [{"building_id": "itaeb", "name": "ITAEB", "lat": "", "lon": "", "use_type": "school", "floor_m2": "",
             "dwellings": "", "yearly_kwh": "101725", "distance_m": "235", "location_private": ""},
            {"building_id": "far", "name": "Far", "lat": "", "lon": "", "use_type": "office", "floor_m2": "",
             "dwellings": "", "yearly_kwh": "50000", "distance_m": "900", "location_private": ""}]
    _, best, _ = cand.shortlist(host, rows, (41.39, 2.19), max_distance=300)
    assert best == []
    _, best, demand = cand.shortlist(host, rows, (41.39, 2.19), max_distance=300, all_members=True)
    assert [r["building_id"] for r in best] == ["itaeb"] and list(demand) == ["itaeb"]   # still not out of reach


# ---------- website case file ----------
def _roi_summary(conn, method, kwp=200.88):
    opt = {"npv_eur": 1000.0, "capex_eur": 5000.0, "simple_payback_y": 9.0,
           "grid": {"lost_to_cap_eur": 0, "rule": "simplified compensation"}}
    return {"connection": conn, "kwp": kwp, "price_year": "typical", "sharing_allocation_method": method,
            "sharing_shares_source": "ASSUMPTION", "cable_m": 0, "cable_m_source": "", "options": {"A": opt, "B": opt},
            "recommended": "A", "recommendation": "", "break_even": {}, "most_sensitive": [], "sensitivity": [],
            "costs_used": {}, "warnings": [], "roi_note": ""}


def _site_case(tmp_path, scenarios=("low", "base"), wired_method="dynamic_wired_dispatch"):
    d = tmp_path / "data"
    for s in scenarios:
        (d / "host" / f"x_{s}").mkdir(parents=True)
        (d / "host" / f"x_{s}" / "host_summary.json").write_text(json.dumps(
            {"self_consumption_ratio": 0.9, "surplus_kwh": 100, "surplus_weekend_kwh": 60, "host_demand_kwh": 1000,
             "demand_source": f"dataset:TEST:{s}"}), encoding="utf-8")
        pb = {"host": {"share": 0.9, "used_kwh": 90}, "g1": {"share": 0.1, "used_kwh": 10}}
        (d / "sharing" / f"x_{s}_fixed").mkdir(parents=True)
        (d / "sharing" / f"x_{s}_fixed" / "fixed_share_summary.json").write_text(json.dumps(
            {"allocation_method": fs.ASSUMED, "shares_source": "ASSUMPTION", "share_rule": "host_first",
             "guest_price_share_of_grid": 0.9, "price_years": {"typical": {"without_battery": {
                 "generated_kwh": 120, "used_by_buildings_kwh": 100, "used_share": 0.83, "per_building": pb}}}}),
            encoding="utf-8")
        (d / "sharing" / f"x_{s}").mkdir(parents=True)
        (d / "sharing" / f"x_{s}" / "battery_agent_summary.json").write_text(json.dumps(
            {"price_years": {"typical": {"without_battery": {"used_share": 0.95}}}}), encoding="utf-8")
        (d / "neighbours" / f"x_{s}").mkdir(parents=True)
        (d / "neighbours" / f"x_{s}" / "candidate_buildings.geojson").write_text(json.dumps({"features": [
            {"geometry": {"type": "Point"}, "properties": {"building_id": "g1", "name": "G1", "use_type": "home",
                                                          "distance_m": 50, "dwellings": "18"}},
            {"geometry": {"type": "Point"}, "properties": {"building_id": "not_a_member", "name": "N",
                                                          "use_type": "shop", "distance_m": 90}}]}), encoding="utf-8")
        for run, conn, method in (("legal", "legal", fs.ASSUMED), ("legal_fee0", "legal", fs.ASSUMED),
                                  ("wired", "wired", wired_method)):
            (d / "roi" / f"x_{s}_{run}").mkdir(parents=True)
            (d / "roi" / f"x_{s}_{run}" / "roi_summary.json").write_text(json.dumps(_roi_summary(conn, method)),
                                                                         encoding="utf-8")
    web = tmp_path / "web"; web.mkdir()
    (web / "buildings.json").write_text(json.dumps({"buildings": [{"id": "x", "map": "x_owner.json", "full": None}]}),
                                        encoding="utf-8")
    return d, web


def test_update_roi_writes_a_case_file_per_scenario_and_points_the_building_at_it(tmp_path):
    d, web = _site_case(tmp_path)
    text = {"shares_label": "assumed shares (host-first rule)", "host_label": "X (host)"}
    path, ok = ur.write_case("x", ["low", "base"], "base", text, d, web, building="x")
    case = json.loads(path.read_text(encoding="utf-8"))
    assert ok == {"low": True, "base": True}
    assert case["default_scenario"] == "base" and case["scenario_order"] == ["low", "base"]
    assert case["text"]["shares_label"] == "assumed shares (host-first rule)"
    assert [b["id"] for b in case["buildings"]] == ["host", "g1"]          # only members, host first
    assert case["buildings"][1]["dwellings"] == 18
    assert case["shares_same_in_every_scenario"] is True
    blk = case["scenarios"]["low"]
    # no separate fee0 run since 4 Dec; an existing legal_fee0 folder is still read (8 Dec 2026) so a re-exported case
    # file keeps the field (UI fields are never removed); the website shows it as the same "Legal, fixed" button
    assert set(blk["roi"]) == {"legal", "legal_fee0", "wired"} and blk["roi_allocation_verified"] is True
    assert blk["agreed"]["to_grid_kwh"] == 20 and blk["facts"]["shared_used_share"]["v"] == 0.95
    assert json.loads((web / "buildings.json").read_text(encoding="utf-8"))["buildings"][0]["full"] == "x_case.json"


def test_update_roi_leaves_out_a_legal_fee0_run_older_than_legal(tmp_path):
    """10 Dec 2026: a rerun refreshes legal but never legal_fee0, which the website would show as "Legal, fixed"."""
    d, web = _site_case(tmp_path)
    p = d / "roi" / "x_low_legal" / "roi_summary.json"
    r = json.loads(p.read_text(encoding="utf-8"))
    r["options"]["A"]["npv_eur"] = 2000.0
    p.write_text(json.dumps(r), encoding="utf-8")
    path, _ = ur.write_case("x", ["low", "base"], "base", {}, d, web)
    case = json.loads(path.read_text(encoding="utf-8"))
    assert set(case["scenarios"]["low"]["roi"]) == {"legal", "wired"}
    assert set(case["scenarios"]["base"]["roi"]) == {"legal", "legal_fee0", "wired"}       # still equal: kept


def test_update_roi_hides_investment_when_a_route_has_the_wrong_sharing(tmp_path):
    d, web = _site_case(tmp_path, wired_method=fs.ASSUMED)
    _, ok = ur.write_case("x", ["low", "base"], "base", {}, d, web)
    assert ok == {"low": False, "base": False}
    with pytest.raises(SystemExit):
        ur.write_case("x", ["low", "base"], "high", {}, d, web)               # default must be a scenario run


def test_case_text_refuses_unknown_keys(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"shares_label": "x", "share_label": "typo"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        ur.read_text(p)
    p.write_text(json.dumps({"_comment": "ok", "shares_label": "x"}), encoding="utf-8")
    assert ur.read_text(p) == {"shares_label": "x"}


def test_case_text_files_in_examples_are_valid():
    for name in ("a160_site_text.json", "cep9_site_text.json"):
        t = ur.read_text(f"examples/{name}")
        assert t["shares_label"] and t["sharing_copy"]
    assert "Hypothetical" in ur.read_text("examples/a160_site_text.json")["kwp_label"]


def test_roof_only_rerun_keeps_the_case_file(tmp_path):
    p = tmp_path / "buildings.json"
    p.write_text(json.dumps({"buildings": [{"id": "a160", "map": "a160_owner.json", "full": "a160_case.json"}]}),
                 encoding="utf-8")
    out = eod.upsert_building({"id": "a160", "map": "a160_owner.json", "full": None}, p)
    assert out["buildings"][0]["full"] == "a160_case.json"


def test_case_file_has_each_layouts_own_money_and_polygon_guests_get_a_position(tmp_path):
    """run_all_properties --layouts (3 Dec 2026): one block per layout; a layout that does not fit says so;
    a Catastro polygon guest (EPSG:25831) is listed with lon/lat (before: only Point guests were listed)."""
    import shutil
    d, web = _site_case(tmp_path)
    for s in ("low", "base"):
        gj = d / "neighbours" / f"x_{s}" / "candidate_buildings.geojson"
        g = json.loads(gj.read_text(encoding="utf-8"))
        g["features"][0]["geometry"] = {"type": "Polygon", "coordinates": [[[433180, 4584060], [433200, 4584060],
                                        [433200, 4584080], [433180, 4584080], [433180, 4584060]]]}
        gj.write_text(json.dumps(g), encoding="utf-8")
        (d / "neighbours" / f"x_{s}" / "shortlist.csv").write_text("building_id\ng1\nnot_a_member\n", encoding="utf-8")
        for sub in ("host", "neighbours", "sharing"):
            shutil.copytree(d / sub / f"x_{s}", d / sub / f"x__540_max_{s}")
        shutil.copytree(d / "sharing" / f"x_{s}_fixed", d / "sharing" / f"x__540_max_{s}_fixed")
        for run in ("legal", "legal_fee0", "wired"):
            (d / "roi" / f"x__540_max_{s}_{run}").mkdir(parents=True)
            r = json.loads((d / "roi" / f"x_{s}_{run}" / "roi_summary.json").read_text(encoding="utf-8"))
            (d / "roi" / f"x__540_max_{s}_{run}" / "roi_summary.json").write_text(json.dumps({**r, "kwp": 250.0}), encoding="utf-8")
    path, _ = ur.write_case("x", ["low", "base"], "base", {}, d, web, layouts={"540_neat": "x", "540_max": "x__540_max",
                                                                             "420_neat": ""}, default_conn="legal_fee0")
    case = json.loads(path.read_text(encoding="utf-8"))
    assert case["layout_order"] == ["540_neat", "540_max", "420_neat"] and case["default_conn"] == "legal_fee0"
    assert case["layouts"]["540_neat"] == {"fits": True, "case": "x", "kwp": 200.88, "main": True}
    assert case["layouts"]["420_neat"] == {"fits": False}
    lay = case["layouts"]["540_max"]
    assert lay["kwp"] == 250.0 and set(lay["scenarios"]) == {"low", "base"}
    g1 = case["buildings"][1]
    assert g1["id"] == "g1" and 2.19 < g1["lon"] < 2.21 and 41.40 < g1["lat"] < 41.41
    gs = case["scenarios"]["base"]["guests"]
    assert gs == {"found_100m": 2, "sharing": 1, "taken_kwh": 10, "surplus_kwh": 100, "left_kwh": 20, "kept_share": 0.8}
    assert g1["label"] == "G1"                                             # a named guest keeps its name
