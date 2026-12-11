"""Step 07 fixed_shares.py and its use in step 08 roi.py (legal route, fixed shares, no B+C)."""
import csv
import json

import numpy as np
import pytest

from step05_forecast_demand.baseline_profiles import local_hours
from step07_share_energy import fixed_shares as fs
from step08_compare_investment import roi
from step08_compare_investment.costs import load_costs, values
from step09_publish_report.export_site_data import roi_allocation_verified

H = 72
IDS = ["host", "homes_30", "can_felipa"]
CEP9 = {"host": 0.30, "homes_30": 0.30, "can_felipa": 0.13, "bombers_llevant": 0.14, "maria_espinalt": 0.13}


def _hours():
    rng = np.random.default_rng(7)
    day = np.clip(np.sin((np.arange(H) % 24 - 6) / 12 * np.pi), 0, None)
    gen = 20 * day * rng.uniform(0.6, 1.0, H)
    demands = np.vstack([rng.uniform(1, 8, H), rng.uniform(0.5, 4, H), rng.uniform(0, 6, H)])
    times = np.arange("2023-06-01T00:30", H, dtype="datetime64[h]").astype("datetime64[m]")
    pvpc = rng.uniform(0.05, 0.25, H)
    spot = rng.uniform(0.0, 0.12, H)
    return gen, demands, times, pvpc, spot


def _prices(pvpc, spot):
    return {"pvpc": {y: pvpc for y in ("typical", 2023, 2024, 2025)},
            "spot": {y: spot for y in ("typical", 2023, 2024, 2025)}}


def test_bad_shares_are_refused():
    gen, demands, *_ = _hours()
    for shares in ([0.5, 0.3, 0.1], [1.2, -0.1, -0.1], [0.5, 0.5], [np.nan, 0.5, 0.5]):
        with pytest.raises(ValueError):
            fs.flows(gen, demands, shares)


def test_energy_is_conserved_every_hour_and_nobody_uses_more_than_it_needs():
    gen, demands, *_ = _hours()
    allocated, used, excess = fs.flows(gen, demands, [0.4, 0.35, 0.25])
    assert np.allclose(used.sum(0) + excess.sum(0), gen, atol=1e-9)
    assert (used <= demands + 1e-12).all() and (excess >= -1e-12).all()
    assert np.allclose(allocated, np.array([0.4, 0.35, 0.25])[:, None] * gen)


def test_host_share_one_is_option_a():
    """Shares host 1.0 must give exactly roi.py's option A (built from host_table.csv)."""
    gen, demands, times, pvpc, spot = _hours()
    _, _, months = local_hours(times)
    row = fs.money(gen, demands, [1.0, 0.0, 0.0], pvpc, spot, months, 0.9, IDS)
    self_used = np.minimum(gen, demands[0])
    a = roi._monthly_from_hours(months, gen - self_used, spot, demands[0] - self_used, pvpc)
    assert row["owner_host_saving_eur"] == pytest.approx(float((self_used * pvpc).sum()), abs=0.01)
    assert row["owner_sales_to_guests_eur"] == 0
    for k in a:
        assert row["monthly"][k] == pytest.approx(a[k], abs=1e-3)


def test_free_guests_is_cep9_real_terms():
    """B with guests paying nothing must be the REF row ("CEP9 real terms")."""
    gen, demands, times, pvpc, spot = _hours()
    _, _, months = local_hours(times)
    shares = [0.3, 0.4, 0.3]
    row = fs.money(gen, demands, shares, pvpc, spot, months, 0.0, IDS)
    ref = roi.reference_money(gen, demands[0], 0.3, months, pvpc, spot)
    assert row["owner_host_saving_eur"] == pytest.approx(ref["host_saving_eur"], abs=0.01)
    assert row["owner_sales_to_guests_eur"] == 0
    for k in ref["monthly"]:
        assert row["monthly"][k] == pytest.approx(ref["monthly"][k], abs=1e-3)


def test_guests_pay_for_what_they_use_and_their_excess_is_not_the_owners():
    gen, demands, times, pvpc, spot = _hours()
    _, _, months = local_hours(times)
    shares = np.array([0.3, 0.4, 0.3])
    row = fs.money(gen, demands, shares, pvpc, spot, months, 0.9, IDS)
    _, used, excess = fs.flows(gen, demands, shares)
    assert row["owner_sales_to_guests_eur"] == pytest.approx(0.9 * float((used[1:] * pvpc).sum()), abs=0.01)
    assert sum(row["monthly"]["export_kwh"]) == pytest.approx(float(excess[0].sum()), abs=0.01)
    assert row["guests_excess_kwh"] == round(float(excess[1:].sum()))


def test_allocation_method_needs_a_source():
    gen, demands, times, pvpc, spot = _hours()
    _, _, months = local_hours(times)
    sy = _prices(pvpc, spot)
    shares = np.array([0.3, 0.4, 0.3])
    assert fs.run(gen, IDS, demands, shares, sy, months, 0.9)["allocation_method"] == fs.UNSOURCED
    res = fs.run(gen, IDS, demands, shares, sy, months, 0.9, "CEP9, 27 Nov 2026")
    assert res["allocation_method"] == fs.VERIFIED == "verified_fixed_coefficients"
    assert res["sizing_with_guests"] == [] and res["battery_kwh"] == 0
    assert res["guest_discount"] == pytest.approx(0.1)
    with pytest.raises(ValueError):
        fs.run(gen, IDS, demands, shares, sy, months, 1.5, "x")


def test_legal_route_accepts_only_sourced_fixed_shares():
    for method in ("dynamic_wired_dispatch", "legacy_unknown_or_dynamic", fs.UNSOURCED):
        with pytest.raises(SystemExit):
            roi.validate_allocation_compatibility("legal", {"B": {}, "sharing_allocation_method": method})
    roi.validate_allocation_compatibility("legal", {"B": {}, "sharing_allocation_method": fs.VERIFIED})
    roi.validate_allocation_compatibility("wired", {"B": {}, "sharing_allocation_method": "dynamic_wired_dispatch"})


def _write_case(tmp_path):
    """A 72-hour CEP9-like case on disk, in the files steps 04, 06 and 07 write."""
    gen, demands, times, pvpc, spot = _hours()
    ids = list(CEP9)
    rng = np.random.default_rng(3)
    demands = np.vstack([demands, rng.uniform(1, 5, (2, H))])
    stamps = [str(t) + "Z" for t in times]
    host = tmp_path / "host"; host.mkdir()
    with open(host / "host_table.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc", "generation_kwh", "host_demand_kwh", "self_consumed_kwh", "surplus_kwh"])
        for h in range(H):
            s = min(gen[h], demands[0, h])
            w.writerow([stamps[h], gen[h], demands[0, h], s, gen[h] - s])
    prices = tmp_path / "prices"; prices.mkdir()
    with open(prices / "prices_hourly_solar_year.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc"] + [f"{k}_{y}" for k in ("pvpc", "spot") for y in (2023, 2024, 2025, "typical")])
        for h in range(H):
            w.writerow([stamps[h]] + [pvpc[h]] * 4 + [spot[h]] * 4)
    nb = tmp_path / "neighbours"; nb.mkdir()
    with open(nb / "demand_hourly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "timestamp_utc", "consumed_kwh", "source_type", "quality_flag"])
        for k, i in enumerate(ids[1:], start=1):
            for h in range(H):
                w.writerow([i, stamps[h], demands[k, h], "proxy", "assumed"])
    with open(nb / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "use_type", "distance_m", "location_private", "dwellings"])
        w.writerows([["homes_30", "home", 0, "yes", 30], ["can_felipa", "office", 10, "", ""],
                     ["bombers_llevant", "shop", 83, "", ""], ["maria_espinalt", "school", 258, "", ""]])
    agreed = tmp_path / "agreed"; agreed.mkdir()
    (agreed / "agreed_shares_summary.json").write_text(json.dumps({"per_building": {
        i: {"share": s, **({"dwellings": 30} if i == "homes_30" else {})} for i, s in CEP9.items()}}), encoding="utf-8")
    return host, prices, nb, agreed


def test_cep9_legal_roi_runs_end_to_end_with_the_confirmed_shares(tmp_path, monkeypatch):
    host, prices, nb, agreed = _write_case(tmp_path)
    out = tmp_path / "sharing"
    shares = ",".join(f"{k}={v}" for k, v in CEP9.items())
    monkeypatch.setattr("sys.argv", ["fixed_shares", "--host-dir", str(host), "--neighbours-dir", str(nb),
                                     "--prices-dir", str(prices), "--shares", shares,
                                     "--shares-source", "CEP9, email from Cesar Ochoa, 27 Nov 2026", "--out", str(out)])
    fs.main()
    summary = json.loads((out / "fixed_share_summary.json").read_text(encoding="utf-8"))
    assert summary["shares"] == pytest.approx({"host": 0.30, **{k: v for k, v in CEP9.items() if k != "host"}})
    inputs = roi.read_inputs(host, None, out, nb, prices, 58.32, "typical", agreed_dir=agreed)
    roi.validate_allocation_compatibility("legal", inputs)          # no longer blocked
    assert inputs["BC_rows"] == []                                   # no B+C with fixed shares
    assert [g["count"] for g in inputs["guests"]] == [30, 1, 1, 1]   # homes are 30 members
    costs = load_costs()
    s = roi.run(inputs, costs, "legal")
    assert set(s["options"]) == {"A", "B", "REF"}
    assert s["break_even"]["max_cable_m"] is None                    # fixed-share kWh can't price a cable
    assert s["sharing_allocation_method"] == fs.VERIFIED
    # B and REF share the same kWh: same own use and grid income; only the guests' payment differs
    c = values(costs)
    assert s["options"]["B"]["year1"]["own_use_eur"] == pytest.approx(s["options"]["REF"]["year1"]["own_use_eur"], abs=1)
    assert s["options"]["B"]["year1"]["grid_income_eur"] == pytest.approx(s["options"]["REF"]["year1"]["grid_income_eur"], abs=1)
    assert s["options"]["B"]["year1"]["guest_sales_eur"] > 0
    assert c["legal_net_meter_eur"] == s["options"]["B"]["capex_parts"]["option_eur"]


def test_battery_agent_file_still_blocks_the_legal_route(tmp_path):
    host, prices, nb, _ = _write_case(tmp_path)
    sharing = tmp_path / "agent"; sharing.mkdir()
    row = {"owner_host_saving_eur": 1, "monthly": {"export_kwh": [0] * 12, "export_spot_eur": [0] * 12,
                                                   "host_grid_kwh": [0] * 12, "host_grid_eur": [0] * 12}}
    (sharing / "battery_agent_summary.json").write_text(json.dumps({
        "allocation_method": "dynamic_wired_dispatch", "battery_kwh": 0, "guest_discount": 0.1,
        "buildings": list(CEP9), "sizing_with_guests": [],
        "price_years": {"typical": {"without_battery": row, "with_battery": row}}}), encoding="utf-8")
    inputs = roi.read_inputs(host, None, sharing, nb, prices, 58.32, "typical")
    with pytest.raises(SystemExit):
        roi.validate_allocation_compatibility("legal", inputs)


def test_website_shows_investment_only_when_each_route_has_its_own_sharing():
    legal = {"connection": "legal", "sharing_allocation_method": fs.VERIFIED}
    wired = {"connection": "wired", "sharing_allocation_method": "dynamic_wired_dispatch"}
    assert roi_allocation_verified({"legal": legal, "legal_fee0": legal, "wired": wired})
    assert not roi_allocation_verified({})
    assert not roi_allocation_verified({"legal": {**legal, "sharing_allocation_method": "dynamic_wired_dispatch"}})
    assert not roi_allocation_verified({"wired": {**wired, "sharing_allocation_method": "legacy_unknown_or_dynamic"}})


def test_legal_route_keeps_adding_guests_until_under_5_percent_goes_to_the_grid():
    """4 Dec 2026: no 5-member cap on the legal route. Guests are added best fit first until under 5% of the
    solar goes to the grid; with too few guests, every one is kept."""
    gen = np.full(24, 10.0)
    host = np.full(24, 2.0)                       # the host uses 20%
    guests = [np.full(24, 3.0)] * 8               # each guest 30%: 8 guests could take everything
    k, shares, left = fs.grow_members(gen, np.vstack([host, *guests]), 0.05)
    assert k == 3 and left < 0.05                 # 20% + 3 x 30% covers the solar; 2 would leave 20%
    assert np.isclose(shares.sum(), 1.0) and len(shares) == 4
    k, _, left = fs.grow_members(gen, np.vstack([host, guests[0]]), 0.05)
    assert k == 1 and left > 0.05                 # candidates run out: all kept, the rest goes to the grid
    k, shares, _ = fs.grow_members(gen, np.vstack([np.full(24, 20.0), *guests]), 0.05)
    assert k == 0 and shares[0] == 1.0            # a host that uses everything needs no guest


def test_members_count_every_flat_no_join_rate(tmp_path):
    """4 Dec 2026 (later): no join rate. A home building is counted whole: every flat a member; others are 1."""
    from step07_share_energy import candidates as nb
    assert not hasattr(nb, "JOIN_RATE")
    est = {"use_type": "home", "dwellings": "319", "demand_source": "proxy_home"}
    assert nb.members(est) == 319
    assert nb.members({**est, "dwellings": "1"}) == 1                        # a guest has at least 1 member
    assert nb.members({"use_type": "home", "dwellings": "30", "demand_source": "dataset"}) == 30
    assert nb.members({"use_type": "shop", "dwellings": "0", "demand_source": "proxy_shop"}) == 1
    with open(tmp_path / "shortlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["building_id", "use_type", "distance_m", "location_private", "dwellings", "members"])
        w.writerows([["H", "home", 47, "", 319, 128], ["OLD", "home", 10, "", 30, ""], ["S", "shop", 87, "", 0, 1]])
    assert [g["count"] for g in roi.read_guests(tmp_path, ["H", "OLD", "S"])] == [128, 30, 1]


def test_partner_subsets_end_to_end_full_set_is_the_main_result_and_nobody_is_host_only(tmp_path, monkeypatch):
    """7 Dec 2026, the website's 'remove a partner': step 07 --partner-subsets, then step 08 values every subset."""
    host, prices, nb, _ = _write_case(tmp_path)
    hourly = tmp_path / "hourly.json"
    hourly.write_text(json.dumps({"community": {"min_gain_kwh": 250, "default_n": 2, "ranking": [
        {"building_id": "can_felipa"}, {"building_id": "homes_30"}, {"building_id": "bombers_llevant"}]}}), encoding="utf-8")
    out = tmp_path / "sharing"
    monkeypatch.setattr("sys.argv", ["fixed_shares", "--host-dir", str(host), "--neighbours-dir", str(nb),
                                     "--prices-dir", str(prices), "--rule", "host_first", "--partner-subsets", str(hourly),
                                     "--out", str(out)])
    fs.main()
    summary = json.loads((out / "fixed_share_summary.json").read_text(encoding="utf-8"))
    ps = summary["partner_subsets"]
    # 7 Dec 2026: the whole choice list (3), past default_n (2); the fixed route gets the hourly route's community block
    assert ps["top"] == ["can_felipa", "homes_30", "bombers_llevant"] and len(ps["subsets"]) == 8
    assert summary["community"]["default_n"] == 2 and len(summary["community"]["ranking"]) == 3
    assert "price_years" not in ps["subsets"][""]                           # the money rows stay in partner_subsets.json
    full = ps["subsets"]["bombers_llevant|can_felipa|homes_30"]
    typ = summary["price_years"]["typical"]["without_battery"]
    assert full["per_building"] == typ["per_building"] and full["to_grid_kwh"] == typ["generated_kwh"] - typ["used_by_buildings_kwh"]
    assert ps["subsets"][""]["members"] == ["maria_espinalt"]   # not a top partner: it stays
    costs = load_costs()
    inputs = roi.read_inputs(host, None, out, nb, prices, 58.32, "typical")
    s = roi.run(inputs, costs, "legal")
    sub = s["subsets"]
    for k in ("A", "B"):
        assert sub["bombers_llevant|can_felipa|homes_30"]["options"][k]["npv_eur"] == pytest.approx(s["options"][k]["npv_eur"])
    assert sub["bombers_llevant|can_felipa|homes_30"]["recommended"] == s["recommended"]
    assert sub["can_felipa"]["guests"] == 2 and sub[""]["guests"] == 1
    # nobody left at all: host only, no B, and A is the same as the main result's A
    assert "maria_espinalt" not in ps["top"]
    inputs_nobody = {**inputs, "partner_subsets": {"": {"members": [], "B": inputs["B"]}}}
    none = roi.partner_subset_options(inputs_nobody, values(costs), "legal", 0.0, None)[""]
    assert set(none["options"]) == {"A"} and none["recommended"] == "A" and none["guests"] == 0
    assert none["options"]["A"]["npv_eur"] == pytest.approx(s["options"]["A"]["npv_eur"])
    # 11 Dec 2026: published with fewer guests than the top partners, every subset still knows its own guests: the one
    # who stays in all of them, then the top partners
    path = out / "fixed_share_summary.json"
    path.write_text(json.dumps({**summary, "buildings": ["host", "maria_espinalt"]}), encoding="utf-8")
    few = roi.read_inputs(host, None, out, nb, prices, 58.32, "typical")
    assert [g["id"] for g in few["guests"]] == ["maria_espinalt"]
    assert [g["id"] for g in few["subset_guests"]] == ["maria_espinalt", *ps["top"]]
    subs = roi.run(few, costs, "legal")["subsets"]
    assert {k: v["guests"] for k, v in subs.items()} == {k: v["guests"] for k, v in sub.items()}
    assert all("B" in v["options"] for v in subs.values())


def test_search_partners_writes_each_partners_demand_and_its_joined_community_use(tmp_path):
    """8 Dec 2026, the Sharing tab's partner rows: ranking demand_kwh = the building's yearly use (its demand row),
    joined_used_kwh = the solar it uses in the community it joined (the top `rank`); for rank 1 that community's
    shared kWh. used_kwh stays the solar it uses with all listed partners in."""
    gen, demands, times, pvpc, _ = _hours()
    hours = np.arange(H) % 24
    slots = (np.where((np.arange(H) // 24) % 7 < 5, "open", "closed"), hours)
    (tmp_path / "shortlist.csv").write_text("building_id,distance_m,use_type\nhomes_30,10,home\ncan_felipa,40,shop\n",
                                            encoding="utf-8")
    c = fs.search_partners(gen, demands, slots, IDS, tmp_path, pvpc, 0.9)
    assert [r["rank"] for r in c["ranking"]] == list(range(1, len(c["ranking"]) + 1)) and c["ranking"]
    for r in c["ranking"]:
        row = IDS.index(r["building_id"])
        assert r["demand_kwh"] == round(float(demands[row].sum()))
        assert 0 <= r["joined_used_kwh"] <= r["demand_kwh"]
    first = c["ranking"][0]
    assert first["joined_used_kwh"] == c["communities"][0]["shared_kwh"]
    if len(c["ranking"]) == len(IDS) - 1:                  # the last one joined the full list: the same as used_kwh
        assert c["ranking"][-1]["joined_used_kwh"] == c["ranking"][-1]["used_kwh"]
    for s in c["subsets"]:
        assert s["guests_saving_with_taxes_eur"] == pytest.approx(s["guests_saving_eur"] * 1.0511 * 1.21, abs=1)
