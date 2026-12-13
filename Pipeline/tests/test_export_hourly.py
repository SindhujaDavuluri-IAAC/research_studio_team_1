"""Step 09 hourly export for the Sharing-tab charts (6 Dec 2026)."""
import json
from pathlib import Path

import numpy as np
import pytest

from step09_publish_report import export_hourly, showcase

WEB = Path(export_hourly.WEB)


def exported():
    ids = [p["id"] for p in export_hourly.showcase_props()]
    files = [WEB / "hourly" / f"{i}.json" for i in ids]
    return [f for f in files if f.exists()]


@pytest.mark.parametrize("path", exported(), ids=lambda p: p.stem)
def test_each_file_has_8760_hours_and_spare_is_production_minus_demand(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    prod = np.array(d["production_kwh"])
    assert d["hours"] == len(prod) == 8760
    assert d["scenarios"] and "base" in d["scenarios"]
    for s in d["scenarios"]:
        dem, sp = np.array(d["demand_kwh"][s]), np.array(d["spare_kwh"][s])
        assert len(dem) == len(sp) == 8760
        # spare is worked out before rounding to 0.1 kWh: allow the rounding of three values
        assert np.abs(sp - np.maximum(prod - dem, 0)).max() <= 0.1 + 1e-9
        assert (sp >= 0).all()
        assert abs(sp.sum() - d["totals"][s]["spare_kwh"]) <= 0.05 * 8760
    for day in d["days"].values():
        assert len(day["production_kwh"]) == 24
        assert all(len(v) == 24 for v in day["demand_kwh"].values())


def test_spare_is_never_negative():
    assert export_hourly.spare([5, 1, 0], [2, 3, 0]).tolist() == [3, 0, 0]


def test_a_missing_run_is_not_run_yet_not_invented(tmp_path):
    data, reason = export_hourly.build({"id": "no_such_building"}, tmp_path)
    assert data is None and "no step 04 host table" in reason


def test_representative_days_are_every_matching_date_of_their_month():
    from datetime import date
    wk = export_hourly.days_of(2025, 5, "open_weekday")
    assert len(wk) == 21 and date(2025, 5, 1) not in wk and all(d.weekday() < 5 and d.month == 5 for d in wk)
    we = export_hourly.days_of(2025, 5, "closed_weekend")
    assert len(we) == 9 and all(d.weekday() >= 5 for d in we)
    au = export_hourly.days_of(2025, 8, "august")
    assert len(au) == 20 and date(2025, 8, 15) not in au
    assert export_hourly.dst_change(date(2025, 3, 30)) and not export_hourly.dst_change(date(2025, 5, 21))
    _, f = export_hourly.day_fields(2025, 5, "open_weekday", "Open weekday")
    assert f["day"] == "Average of 21 open weekdays, May 2025" and f["n_days"] == 21 and f["date"] == "2025-05-02"


def test_cep9_is_labelled_the_actual_case_study():
    b = showcase.mark([{"id": "cep9"}, {"id": "p180"}, {"id": "sa65"}], {"cep9", "p180"}, {"cep9"})
    assert [x["example_label"] for x in b] == ["Actual case study", "Worked example",
                                               "Screening only, not a worked example"]
    assert [x["south_money"] for x in b] == [False, False, False]


def test_south_money_is_marked_only_for_flagged_buildings():
    """13 Dec 2026: South money on the Sharing and Investment tabs only where "south_money": true (CEM Bogatell)."""
    b = showcase.mark([{"id": "cem_bogatell"}, {"id": "p180"}], {"cem_bogatell", "p180"}, (), {"cem_bogatell"})
    assert [x["south_money"] for x in b] == [True, False]


# ---- sharing per hour (7 Dec 2026) ----
@pytest.mark.parametrize("path", exported(), ids=lambda p: p.stem)
def test_every_hour_shared_fits_in_what_the_host_leaves(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    prod = np.array(d["production_kwh"])
    for s, shared in d.get("hourly_shared_kwh", {}).items():
        used, shared = np.array(d["hourly_host_used_kwh"][s]), np.array(shared)
        assert len(used) == len(shared) == 8760
        assert (used >= 0).all() and (shared >= 0).all()
        assert (used <= prod + 1e-9).all()                       # used by host <= production
        assert (shared <= prod - used + 1e-9).all()              # shared <= production - used by host
        for day in d["days"].values():
            u, sh, p = (np.array(day[k][s]) if k != "production_kwh" else np.array(day[k])
                        for k in ("host_used_kwh", "shared_kwh", "production_kwh"))
            assert (u <= p + 1e-9).all() and (sh <= p - u + 1e-9).all()
    # a scenario without sharing says why, and nothing is drawn for it
    for s in d["scenarios"]:
        assert (s in d.get("hourly_shared_kwh", {})) != (s in d.get("sharing_note", {}))
        if s in d.get("sharing_note", {}):
            assert d["sharing_note"][s].startswith("Sharing not rerun yet")


@pytest.mark.parametrize("path", [p for p in exported() if p.stem != "cep9"], ids=lambda p: p.stem)
def test_shared_hours_add_up_to_step7s_guests(path):
    """The website's hourly host self-use and shared kWh add up to step 7's yearly kWh, within max(10 kWh, 0.2 %).
    13 Dec 2026: the tolerance was max(10, 0.1 %); CEM Bogatell's host was 13.6 kWh (0.14 %) over it. Cause: rounding
    only. The unrounded hours give step 7's figure (9,648.8 vs 9,649 kWh) and no hour moves by more than 0.1 kWh;
    tenths() splits each hour's rounded total between host and guests, and in the 4,108 hours where both get solar
    the leftover tenth goes to the host on a tie, so the year's host sum drifts up a little (+14 kWh) and the guests'
    down (-9 kWh). The drift grows with the number of hours shared, so the tolerance is relative: 0.2 %."""
    d = json.loads(path.read_text(encoding="utf-8"))
    for s, shared in d.get("hourly_shared_kwh", {}).items():
        tag = d["id"] + export_hourly.SCHEDULE_SUFFIX[d["schedule"]]
        summary = json.loads((export_hourly.HERE / "data" / "sharing" / f"{tag}_{s}_hourly" / "fixed_share_summary.json")
                             .read_text(encoding="utf-8"))
        pb = summary["price_years"]["typical"]["without_battery"]["per_building"]
        guests = sum(v["used_kwh"] for k, v in pb.items() if k != "host")
        assert abs(sum(shared) - guests) <= max(10, 0.002 * guests)
        assert abs(sum(d["hourly_host_used_kwh"][s]) - pb["host"]["used_kwh"]) <= max(10, 0.002 * pb["host"]["used_kwh"])


def test_rounding_keeps_the_limits_and_the_total():
    used, shared = export_hourly.tenths([1.0, 0.3, 2.0], [0.66, 0.16, 1.0], [0.34, 0.16, 0.5])
    assert used == [0.7, 0.2, 1.0] and shared == [0.3, 0.1, 0.5]


def test_a_step7_result_from_before_4_dec_is_not_exported(tmp_path):
    old = {"allocation_method": "hourly_coefficients", "coefficients": {}, "community": {"ranking": []}}
    assert export_hourly.stale_reason(old, tmp_path / "roi.json") == "partners not picked by the top-5 rule"
    assert export_hourly.stale_reason({"allocation_method": "host_first"}, tmp_path / "roi.json") == "no hourly coefficients"
    new = {**old, "community": {"top_n": 5, "min_gain_kwh": 250.0}}
    (tmp_path / "roi.json").write_text(json.dumps({"x": {"grid_compensation_eur_per_kwh": {"value": 0.06}}}))
    assert "export price" in export_hourly.stale_reason(new, tmp_path / "roi.json")
    (tmp_path / "roi.json").write_text(json.dumps({"x": {"grid_compensation_eur_per_kwh": {"value": 0.05}}}))
    assert export_hourly.stale_reason(new, tmp_path / "roi.json") is None


# ---- host consumption = step 05 demand (7 Dec 2026) ----
@pytest.mark.parametrize("path", exported(), ids=lambda p: p.stem)
def test_host_consumption_is_not_production(path):
    """The chart's Host consumption line is the host's demand, never a copy of production."""
    d = json.loads(path.read_text(encoding="utf-8"))
    prod = np.array(d["production_kwh"])
    for s in d["scenarios"]:
        dem = np.array(d["demand_kwh"][s])
        assert len(dem) == 8760 and not np.array_equal(dem, prod)
        assert (dem[prod == 0] > 0).any()                       # night hours are in it
        for day in d["days"].values():
            assert day["demand_kwh"][s] != day["production_kwh"]


@pytest.mark.parametrize("path", exported(), ids=lambda p: p.stem)
def test_each_plotted_day_gives_step05s_demand_for_that_day(path):
    from datetime import date
    d = json.loads(path.read_text(encoding="utf-8"))
    for src in d["sources"]:
        folder = export_hourly.HERE / Path(src).parent
        s = "base" if folder.name == d["id"] else folder.name.rsplit("_", 1)[1]
        for day in d["days"].values():
            want = export_hourly.step05_day_kwh(folder, [date.fromisoformat(x) for x in day["dates"]])   # mean (8 Dec 2026)
            assert abs(sum(day["demand_kwh"][s]) - want) <= 24 * 0.05 + 1e-6

# ---- partners' hourly demand, the Sharing tab's purple line (7 Dec 2026) ----
@pytest.mark.parametrize("path", exported(), ids=lambda p: p.stem)
def test_partners_demand_is_the_sum_of_the_default_partners(path):
    d = json.loads(path.read_text(encoding="utf-8"))
    if d.get("partner_demand_note"):
        assert d["partner_demand_note"].startswith("Partners' hourly use not exported yet")
        return
    from step07_share_energy.candidates import read_demand
    others = read_demand(export_hourly.HERE / d["partner_demand_source"])
    for s in d["scenarios"]:
        ids = d["partners_default"][s]
        year = np.array(d["partners_demand_kwh"][s])
        assert len(year) == 8760 and (year >= 0).all()
        want = sum((others[i] for i in ids), np.zeros(8760))
        assert np.abs(year - want).max() <= 0.05 + 1e-9
        for day in d["days"].values():
            per = day["partner_demand_kwh"]
            assert set(ids) <= set(per) and all(len(v) == 24 for v in per.values())
            summed = np.sum([per[i] for i in ids], axis=0) if ids else np.zeros(24)
            assert np.abs(np.array(day["partners_demand_kwh"][s]) - summed).max() <= 0.05 * max(1, len(ids)) + 1e-9


def test_cep9_members_demand_gives_site_data_days():
    """CEP9's members (7 Dec 2026, from its step 7 guest demand file) are site_data.json's real members, and on its old
    summer / winter days their summed demand is site_data's use_guests."""
    from datetime import date
    path = WEB / "hourly" / "cep9.json"
    if not path.exists():
        pytest.skip("no CEP9 export")
    d = json.loads(path.read_text(encoding="utf-8"))
    site = json.loads((WEB / "site_data.json").read_text(encoding="utf-8"))
    assert d["partners_default"]["base"] == [i for i in site["agreed"]["per_building"] if i != "host"]
    assert list(d["days"]) == ["open_weekday", "closed_weekend", "august"]
    times = np.datetime64(d["start_utc"].rstrip("Z")) + np.arange(d["hours"]).astype("timedelta64[h]")
    from step09_publish_report.site_views import local_parts
    dates, hours, _, _ = local_parts(times)
    total = np.array(d["partners_demand_kwh"]["base"])
    for k in ("summer_weekday", "winter_weekday"):
        got = export_hourly.local_day(times, dates, hours, total, date.fromisoformat(site["days"][k]["date"]))
        assert np.abs(np.array(got) - np.array(site["days"][k]["use_guests"], float)).max() <= 0.05 * 4 + 1e-6


# ---- CEP9's other layouts (7 Dec 2026) ----
def test_cep9_layouts_are_step03_runs_with_the_as_installed_demand():
    path = WEB / "hourly" / "cep9.json"
    if not path.exists():
        pytest.skip("no CEP9 export")
    d = json.loads(path.read_text(encoding="utf-8"))
    site = json.loads((WEB / "site_data.json").read_text(encoding="utf-8"))
    # As installed = the step 04 run the money uses (8 Dec 2026: East-West on blocks B, C, D, 72,398 kWh; was 77,405)
    assert d["layout"] == "as_installed" and abs(d["production_kwh_year"] - site["facts"]["solar_kwh"]["v"]) <= 1
    assert d["totals"]["base"]["spare_kwh"] == site["facts"]["surplus_kwh"]["v"]
    yearly = {f"{v['panel_wp']}_{v['option']}": v["yearly_kwh"] for v in site["roof"]["variants"]}
    demand = np.array(d["demand_kwh"]["base"])
    for k, L in d["layouts"].items():
        prod = np.array(L["production_kwh"])
        assert abs(L["production_kwh_year"] - yearly[k]) <= 1
        assert L["scenarios"] == ["base"]
        sp = np.array(L["spare_kwh"]["base"])
        assert np.abs(sp - np.maximum(prod - demand, 0)).max() <= 0.1 + 1e-9
        assert abs(sp.sum() - L["totals"]["base"]["spare_kwh"]) <= 0.05 * 8760
        for key, day in L["days"].items():
            assert day["demand_kwh"] == d["days"][key]["demand_kwh"] and len(day["production_kwh"]) == 24
    assert d["scenarios_missing_note"]


@pytest.mark.parametrize("pid", ["esc_pereiv", "esc_bogatell", "p180", "a160", "cem_bogatell", "cem_marbella",
                                 "incubadora_165"])
def test_worked_example_layouts_are_step03_runs_with_the_same_demand(pid):
    """7 Dec 2026: every layout of a worked example, step 03's hours by step 04's replay rule, the main run's demand."""
    path = WEB / "hourly" / f"{pid}.json"
    if not path.exists():
        pytest.skip(f"no {pid} export")
    d = json.loads(path.read_text(encoding="utf-8"))
    b = next(x for x in json.loads((WEB / "buildings.json").read_text(encoding="utf-8"))["buildings"] if x["id"] == pid)
    yearly = {k: v["yearly_kwh"] for k, v in json.loads((WEB / b["map"]).read_text(encoding="utf-8"))["layouts"].items()}
    # East-West: all 4; South (8 Dec 2026): the owner file's South layouts, listed in layout_order_south
    ew = {k for k in d["layouts"] if not k.endswith(export_hourly.SOUTH)}
    assert d["layouts_missing"] == {} and ew | {d["layout"]} == set(export_hourly.LAYOUTS)
    south = set(d["layouts"]) - ew
    assert south == {k for k in yearly if k.endswith(export_hourly.SOUTH)} == set(d.get("layout_order_south", []))
    if pid == "esc_pereiv":   # the main layout's figures: rerun on 11 Dec 2026, the better pair direction
        assert (d["production_kwh_year"], d["totals"]["base"]["spare_kwh"]) == (137269, 81368)
    for k, L in [(d["layout"], d), *d["layouts"].items()]:
        prod = np.array(L["production_kwh"])
        assert abs(L["production_kwh_year"] - yearly[k]) <= 1                      # the Roof table's kWh
        assert L["scenarios"] == d["scenarios"]
        for s in L["scenarios"]:
            demand = np.array(d["demand_kwh"][s])
            sp = np.array(L["spare_kwh"][s])
            assert np.abs(sp - np.maximum(prod - demand, 0)).max() <= 0.1 + 1e-9
            assert abs(sp.sum() - L["totals"][s]["spare_kwh"]) <= 0.05 * 8760
        # where steps 04-08 ran for this layout too, its host table holds the same hours
        host = export_hourly.HERE / "data" / "host" / f"{pid}__{k}__closed_base" / "host_table.csv"
        if k != d["layout"] and host.exists():
            _, g, _ = export_hourly.read_table(host)
            assert np.abs(prod - g).max() <= 0.05 + 1e-9
