"""Owner schedules (step 05) and hourly sharing coefficients (step 07), team decisions of 4 Dec 2026."""
import json

import numpy as np
import pytest

from step05_forecast_demand import owner_schedule as osch
from step05_forecast_demand.baseline_profiles import local_hours
from step07_share_energy import fixed_shares as fs

TIMES = np.arange(np.datetime64("2024-12-31T23:00"), np.datetime64("2025-12-31T23:00"), np.timedelta64(1, "h"))


def _office_year(seed=0):
    rng = np.random.default_rng(seed)
    hour, weekday, _ = local_hours(TIMES)
    shape = np.where((hour >= 8) & (hour < 19), 3.0, 1.0) * np.where(weekday < 5, 1.0, 0.7)
    return shape * rng.uniform(0.9, 1.1, len(TIMES))


def _solar():
    hour, _, month = local_hours(TIMES)
    return np.clip(np.sin((hour - 6) / 13 * np.pi), 0, None) * (1 + 0.3 * np.cos((month - 6.5) / 6 * np.pi)) * 4


def _day(times, iso):
    return osch.local_dates(times) == np.datetime64(iso)


def test_closed_at_weekends_keeps_the_year_and_closes_weekends_and_holidays():
    d = _office_year()
    sched = osch.schedule_for("office")
    out = osch.apply(d, TIMES, sched)
    assert out.sum() == pytest.approx(d.sum())                          # yearly kWh unchanged
    sunday, monday = out[_day(TIMES, "2025-03-09")], out[_day(TIMES, "2025-03-10")]
    assert np.ptp(sunday) == pytest.approx(0)                           # flat base load
    open_days = [out[_day(TIMES, f"2025-03-{x:02d}")].sum() for x in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 17, 18, 19,
                                                                       20, 21, 24, 25, 26, 27, 28, 31)]
    assert sunday.sum() == pytest.approx(0.35 * np.mean(open_days), rel=1e-6)   # base: 35% of an open day (ASSUMPTION)
    low = osch.apply(d, TIMES, osch.schedule_for("office", "low"))
    high = osch.apply(d, TIMES, osch.schedule_for("office", "high"))
    assert low[_day(TIMES, "2025-03-09")].sum() < sunday.sum() < high[_day(TIMES, "2025-03-09")].sum()
    assert monday.sum() > 2 * sunday.sum()
    assert np.ptp(out[_day(TIMES, "2025-09-24")]) == pytest.approx(0)  # La Mercè, a Wednesday: closed
    assert np.ptp(out[_day(TIMES, "2025-08-05")]) > 0                   # offices open in August


def test_schools_also_close_in_july_and_august():
    s = osch.schedule_for("school")
    types = osch.day_types(TIMES, s)
    assert set(types[_day(TIMES, "2025-07-15")]) == {"closed"} and set(types[_day(TIMES, "2025-08-05")]) == {"closed"}
    assert set(types[_day(TIMES, "2025-06-17")]) == {"open"}
    assert set(osch.day_types(TIMES, osch.schedule_for("office"))[_day(TIMES, "2025-07-15")]) == {"open"}
    assert osch.DEFAULT_SCHEDULE == "closed_weekends" and osch.CLOSED_SHARE == {"low": 0.25, "base": 0.35, "high": 0.45}


def _members():
    gen = _solar()
    host = osch.apply(_office_year(1), TIMES, osch.schedule_for("office")) * 1.2
    hour, weekday, _ = local_hours(TIMES)
    homes = np.where((hour >= 18) | (hour < 9), 1.5, 0.8) + np.where(weekday >= 5, 0.6, 0.0)
    shop = np.where((hour >= 9) & (hour < 21), 1.0, 0.1)
    return gen, np.vstack([host, homes, shop]), (osch.day_types(TIMES, osch.schedule_for("office")), hour)


def test_hourly_coefficients_add_up_to_1_and_repeat_within_a_day_type():
    gen, demands, slots = _members()
    table, beta = fs.host_first_hourly(gen, demands, *slots)
    assert set(table) == {"open", "closed"} and all(np.asarray(t).shape == (24, 3) for t in table.values())
    assert np.allclose(beta.sum(0), 1.0) and (beta >= 0).all()
    day_type, hour = slots
    for t in table:
        for h in (3, 12, 17):
            k = (day_type == t) & (hour == h)
            assert np.allclose(beta[:, k], beta[:, k][:, :1])            # identical on every day of that type
    assert np.allclose(table["open"][2], [1, 0, 0])                       # night: no solar, host keeps it
    assert table["closed"][13][0] < table["open"][13][0]                  # closed days: more for the guests


def test_guests_never_get_more_than_the_host_surplus_of_each_slot():
    gen, demands, slots = _members()
    _, beta = fs.host_first_hourly(gen, demands, *slots)
    alloc, used, _ = fs.flows(gen, demands, beta)
    day_type, hour = slots
    surplus = np.maximum(gen - demands[0], 0)
    for t in ("open", "closed"):
        for h in range(24):
            k = (day_type == t) & (hour == h)
            assert used[1:, k].sum() <= alloc[1:, k].sum() + 1e-9 <= surplus[k].sum() + 1e-6


def test_with_the_same_coefficients_every_hour_hourly_and_fixed_give_the_same_money():
    gen, demands, slots = _members()
    shares = fs.host_first(gen, demands)
    table = {t: np.tile(shares, (24, 1)) for t in ("open", "closed")}
    beta = fs.expand(table, *slots)
    rng = np.random.default_rng(3)
    pvpc, spot = rng.uniform(0.1, 0.3, len(gen)), rng.uniform(0.0, 0.1, len(gen))
    _, _, months = local_hours(TIMES)
    a = fs.money(gen, demands, shares, pvpc, spot, months, 0.9, ["host", "homes", "shop"])
    b = fs.money(gen, demands, beta, pvpc, spot, months, 0.9, ["host", "homes", "shop"])
    assert a == b


def test_hourly_coefficients_are_frozen_and_rejected_when_an_hour_does_not_add_up():
    gen, demands, slots = _members()
    table, beta = fs.host_first_hourly(gen, demands, *slots)
    ids = ["host", "homes", "shop"]
    back = fs.table_from_json(fs.table_json(table, ids), ids)
    assert np.allclose(fs.expand(back, *slots), beta, atol=1e-6)
    bad = beta.copy()
    bad[0, 100] += 0.1
    with pytest.raises(ValueError, match="every hour"):
        fs.flows(gen, demands, bad)


def test_the_roi_and_website_accept_hourly_coefficients_on_the_legal_route():
    from step08_compare_investment.roi import LEGAL_ALLOCATIONS
    from step09_publish_report.export_site_data import ALLOCATION_FOR_CONNECTION, ROI_RUNS
    assert fs.HOURLY in LEGAL_ALLOCATIONS and fs.HOURLY in ALLOCATION_FOR_CONNECTION["legal"]
    assert ROI_RUNS == ("legal", "wired", "legal_hourly")              # no separate no-fee run (4 Dec 2026)
    assert fs.HOURLY_LABEL == ("Hourly coefficients set in advance (allowed by RD 244/2019 + Orden TED/1247/2021; "
                               "our proposed table, not a signed agreement)")


def test_cep9_keeps_its_real_fixed_shares_by_default():
    from step09_publish_report.cep9_real_blocks import WEB
    site = json.loads((WEB / "site_data.json").read_text(encoding="utf-8"))
    assert site["roi"]["legal_fee0"]["sharing_allocation_method"] == "verified_fixed_coefficients"
    assert site["default_conn"] == "legal_fee0"                        # fixed by default
    assert site["roi"]["legal_hourly"]["sharing_allocation_method"] == fs.HOURLY   # hourly only as a "What if"
    assert site["agreed"]["per_building"]["host"]["share"] == 0.3


def test_a_frozen_table_read_back_adds_up_to_exactly_1_every_hour():
    gen, demands, slots = _members()
    demands = np.vstack([demands, demands[1:] * 0.37])          # more members: more 6-decimal rounding
    table, _ = fs.host_first_hourly(gen, demands, *slots)
    ids = [f"m{i}" for i in range(len(demands))]
    beta = fs.expand(fs.table_from_json(fs.table_json(table, ids), ids), *slots)
    assert np.abs(beta.sum(0) - 1).max() < 1e-12
    fs.flows(gen * 50, demands, beta)                              # big plant: conservation still holds


def test_office_and_school_guests_close_at_weekends_homes_and_shops_do_not():
    from step07_share_energy import candidates as cd
    host = {"times": TIMES, "surplus_kwh": _solar()}
    rows = [{"building_id": b, "use_type": u, "lat": 41.4, "lon": 2.2, "floor_m2": 2000, "dwellings": 20}
            for b, u in (("o", "office"), ("s", "school"), ("h", "home"), ("p", "shop"))]
    kw = dict(host_latlon=(41.4, 2.2), n=0, all_members=True)
    _, _, typical = cd.shortlist(host, rows, **kw)
    scored, _, closed = cd.shortlist(host, rows, guest_schedule="closed_weekends", **kw)
    sunday = _day(TIMES, "2025-03-09")
    for b in ("o", "s"):
        assert closed[b].sum() == pytest.approx(typical[b].sum())
        # the proxy shapes' Sunday (~30% / 28% of a weekday) is already under the 35% ceiling: kept, not raised
        k = typical[b][sunday].sum() / closed[b][sunday].sum()
        assert np.allclose(closed[b][sunday] * k, typical[b][sunday])
    for b in ("h", "p"):
        assert np.array_equal(closed[b], typical[b])
    assert {r["building_id"]: r["demand_source"].endswith("+closed_weekends") for r in scored} == \
        {"o": True, "s": True, "h": False, "p": False}


def test_the_closed_day_share_is_a_ceiling_only_reduce_never_raise():
    hour, weekday, _ = local_hours(TIMES)
    base = np.where((hour >= 8) & (hour < 19), 3.0, 1.0)
    for sunday_level, expect_flat in ((0.2, False), (0.9, True)):     # 20% of a weekday: kept; 90%: cut to 35%
        d = base * np.where(weekday == 6, sunday_level, 1.0)
        out = osch.apply(d, TIMES, osch.schedule_for("office"))
        sunday, monday = _day(TIMES, "2025-03-09"), _day(TIMES, "2025-03-10")
        ratio = out[sunday].sum() / out[monday].sum()
        assert ratio <= 0.35 + 1e-9                                    # never above the ceiling
        if expect_flat:
            assert np.ptp(out[sunday]) == pytest.approx(0) and ratio == pytest.approx(0.35, rel=0.02)
        else:
            assert ratio == pytest.approx(sunday_level, rel=1e-6)         # own lower value kept, not raised
            assert np.ptp(out[sunday]) > 0                             # and its own hourly shape


def test_partners_are_picked_greedily_by_solar_added_closer_first_on_ties():
    """4 Dec 2026: each step adds the neighbour that raises the solar used the most; same whole kWh -> the closer one."""
    gen, demands, slots = _members()
    twin = np.vstack([demands, demands[1]])                       # member 3 = a copy of member 1, further away
    chosen, added, solo = fs.greedy_partners(gen, twin, slots, distances=[50, 20, 90], min_gain=0)
    assert solo[0] == pytest.approx(solo[2])
    assert 2 not in chosen or chosen.index(0) < chosen.index(2)   # same kWh alone: the closer one first
    first = max(range(3), key=lambda i: (round(solo[i]), -[50, 20, 90][i]))
    assert chosen[0] == first and added[0] == pytest.approx(solo[first])
    for n in range(1, len(chosen) + 1):                            # what they added = the community's solar used
        used, _ = fs._community(gen, twin, slots, [0] + [c + 1 for c in chosen[:n]])
        assert used.sum() == pytest.approx(np.minimum(twin[0], gen).sum() + sum(added[:n]))


def test_partner_search_stops_at_5_or_under_250_kwh():
    gen, demands, slots = _members()
    many = np.vstack([demands] + [demands[1] * (0.3 + 0.1 * k) for k in range(6)])    # 8 guests
    chosen, added, _ = fs.greedy_partners(gen, many, slots, distances=list(range(8)), min_gain=0)
    assert len(chosen) == fs.TOP_N == 5
    assert fs.MIN_GAIN_KWH == 250
    big = fs.greedy_partners(gen, many, slots, list(range(8)), min_gain=1e12)
    assert big[0] == [] and big[1] == []                           # nobody adds enough: no partner
    none = np.vstack([demands[0], np.zeros_like(demands[0])])
    assert fs.greedy_partners(gen, none, slots, [10])[0] == []     # absorbs nothing: not chosen


def test_choice_list_fills_to_5_past_the_250_kwh_stop_and_default_is_where_it_stops():
    """7 Dec 2026: the website lists the top 5 even when the later ones add under 250 kWh (0 kWh too, closer first);
    the default community is where the min_gain rule would stop."""
    gen, demands, slots = _members()
    many = np.vstack([demands] + [demands[1] * (0.3 + 0.1 * k) for k in range(6)])    # 8 guests
    stop = fs.greedy_partners(gen, many, slots, list(range(8)), min_gain=1e12)
    full, added, _ = fs.greedy_partners(gen, many, slots, list(range(8)), min_gain=1e12, fill=True)
    assert stop[0] == [] and len(full) == fs.TOP_N and fs.default_size(added, 1e12) == 0
    assert full[:1] == fs.greedy_partners(gen, many, slots, list(range(8)), min_gain=0)[0][:1]   # same greedy order
    assert fs.default_size([900, 300, 249, 400, 0]) == 2 and fs.default_size([300, 260]) == 2 and fs.default_size([]) == 0
    none = np.vstack([demands[0], np.zeros_like(demands[0]), np.zeros_like(demands[0])])
    chosen, added, _ = fs.greedy_partners(gen, none, slots, [30, 10], fill=True)
    assert chosen == [1, 0] and added == pytest.approx([0.0, 0.0], abs=1e-6)                # nothing added: still listed, closer first


def test_all_31_subsets_of_5_partners_are_worked_out():
    gen, demands, slots = _members()
    many = np.vstack([demands] + [demands[1] * (0.3 + 0.1 * k) for k in range(6)])
    chosen, _, _ = fs.greedy_partners(gen, many, slots, list(range(8)), min_gain=0)
    subs = fs.subsets(gen, many, slots, chosen, pvpc=np.full(len(gen), 0.2), guest_price=0.9)
    assert len(subs) == 31 and len({tuple(s["members"]) for s in subs}) == 31
    assert [sum(s["n"] == n for s in subs) for n in range(1, 6)] == [5, 10, 10, 5, 1]
    for s in subs:
        assert s["shared_kwh"] + s["host_used_kwh"] + s["to_grid_kwh"] == pytest.approx(gen.sum(), abs=3)
        assert s["owner_sales_eur"] == pytest.approx(0.9 * 0.2 * s["shared_kwh"], abs=1 + 0.002 * s["shared_kwh"])


def test_no_manager_fee_by_default():
    """4 Dec 2026: an owner may charge members a fee; the tool doesn't assume one (costs.csv 0, low 0, high 50)."""
    import csv
    from pathlib import Path
    rows = {r["key"]: r for r in csv.DictReader(open(Path(fs.__file__).parents[1] / "step08_compare_investment" / "costs.csv",
                                                       encoding="utf-8"))}
    fee = rows["legal_manager_eur_per_member_yr"]
    assert (float(fee["value"]), float(fee["low"]), float(fee["high"])) == (0.0, 0.0, 50.0)
    from step08_compare_investment import roi
    c = {"legal_net_meter_eur": 500.0, "legal_manager_eur_per_member_yr": 0.0}
    assert roi.connection_terms("legal", [{"id": "h", "count": 120}], c, 0)["yearly_eur"] == 0


def _subset_case():
    gen, demands, slots = _members()
    many = np.vstack([demands] + [demands[1] * (0.3 + 0.1 * k) for k in range(3)])     # 5 guests
    ids = ["host"] + [f"g{k}" for k in range(1, len(many))]
    _, _, months = local_hours(TIMES)
    rng = np.random.default_rng(4)
    pv = {"pvpc": {y: rng.uniform(0.05, 0.25, len(TIMES)) for y in ("typical", 2023, 2024, 2025)},
          "spot": {y: rng.uniform(0.0, 0.1, len(TIMES)) for y in ("typical", 2023, 2024, 2025)}}
    return gen, many, slots, ids, months, pv


def test_partner_subsets_hourly_route_match_the_search_subsets_and_include_nobody():
    """7 Dec 2026, the website's 'remove a partner': every subset of the top partners, the empty one included, by the
    route's own rule; the hourly route's non-empty ones are the search's own subsets()."""
    gen, many, slots, ids, months, pv = _subset_case()
    top = ["g2", "g1", "g4"]
    subs, coefs = fs.partner_subsets(gen, many[[0, 2, 1, 4]], ["host"] + top, top, slots, pv, months, 0.9)
    assert len(subs) == 8 and fs.subset_key([]) == "" and "" in subs and fs.subset_key(top) == "g1|g2|g4"
    nobody = subs[""]
    assert nobody["members"] == [] and nobody["shared_kwh"] == 0
    assert nobody["host_used_kwh"] == pytest.approx(np.minimum(many[0], gen).sum(), abs=1)   # the host alone (step 04)
    rows = fs.subsets(gen, many[[0, 2, 1, 4]], slots, [0, 1, 2])
    for r in rows:
        key = fs.subset_key([top[m] for m in r["members"]])
        assert subs[key]["shared_kwh"] == pytest.approx(r["shared_kwh"], abs=len(r["members"]))
        assert subs[key]["host_used_kwh"] == pytest.approx(r["host_used_kwh"], abs=1)
    for k, s in subs.items():
        assert set(s["members"]) | set(s["removed"]) == set(top)
        assert s["shared_kwh"] + s["host_used_kwh"] + s["to_grid_kwh"] == pytest.approx(gen.sum(), abs=len(top) + 2)
        assert set(s["price_years"]) == {"typical", "2023", "2024", "2025"}
        table = fs.table_from_json(coefs[k], ["host"] + s["members"])
        assert all(np.allclose(t.sum(1), 1.0) for t in table.values())     # each hour adds up to 1


def test_partner_subsets_fixed_route_keep_the_other_members_and_freeze_shares():
    gen, many, slots, ids, months, pv = _subset_case()
    top = ["g1", "g3"]
    subs, coefs = fs.partner_subsets(gen, many, ids, top, None, pv, months, 0.9)
    assert len(subs) == 4
    assert subs[""]["members"] == ["g2", "g4", "g5"]                    # only top partners can be removed
    assert subs["g1|g3"]["members"] == ids[1:]
    assert sum(coefs["g3"].values()) == pytest.approx(1.0)
    full = fs.host_first(gen, many)
    assert [coefs["g1|g3"][i] for i in ids] == pytest.approx(full)     # the route's own rule (host first)
    # low / high: the base run's shares for each subset, applied to another year of demand
    again, _ = fs.partner_subsets(gen, many * 1.3, ids, top, None, pv, months, 0.9, frozen=coefs)
    assert again["g1"]["per_building"]["g1"]["share"] == pytest.approx(subs["g1"]["per_building"]["g1"]["share"], abs=1e-4)
    assert again["g1"]["shared_kwh"] != subs["g1"]["shared_kwh"]


def test_top_partners_only_from_the_top_5_search():
    assert fs.top_partners({"community": {"min_gain_kwh": 250, "default_n": 2,
                                          "ranking": [{"building_id": "a"}, {"building_id": "b"}, {"building_id": "c"}]}}) == ["a", "b", "c"]   # the whole choice list
    assert fs.top_partners({"community": {"ranking": [{"building_id": "a"}], "default_n": 1}}) == []   # the older rule
    assert fs.top_partners({}) == []
