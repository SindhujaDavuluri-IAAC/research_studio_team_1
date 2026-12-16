"""16 Dec 2026: the numbers behind the Research page's "City Wide Model Research" section."""
import json

import pytest

from surrogate import research_export as rx


@pytest.fixture(scope="module")
def data():
    return rx.build()


def pct(share):
    return pytest.approx(share * 100, abs=0.051)


def test_committed_file_is_up_to_date(data):
    assert json.loads(rx.OUT.read_text(encoding="utf-8")) == json.loads(json.dumps(data))


def test_training_data(data):
    assert data["trained_on"] == {"real_runs": 1494, "real_buildings": 24, "variants": 26500}
    assert sum(b["n"] for b in data["per_building"]) == 1494
    r = data["runs"]
    assert r["layouts"] * r["demand_cases"] * r["schedules"] * r["routes"] == r["main_max"] == 72
    assert (r["south_roofs"], r["south_runs_each"], r["max"]) == (7, 12, 84)


def test_accuracy(data):
    want = {"self_use_share": 99.8, "surplus_kwh": 87.2, "shared_kwh": 56.9, "grid_kwh": 43.8,
            "npv_a": 67.8, "npv_b": 53.5, "payback_a": 99.4, "payback_b": 81.7}
    for target, value in want.items():
        assert value == pct(data["lobo"][target]["within_10pct"]), target
    option = data["option_accuracy"]
    assert (round(option["lobo"] * 100, 1), round(option["group_kfold"] * 100, 1)) == (93.0, 92.5)
    assert round(option["always_B_baseline"] * 100) == 58


def test_weakest_buildings(data):
    worst = [(b["name"], round(b["option_accuracy"] * 100)) for b in data["per_building"][:3]]
    assert worst == [("Escola Bogatell", 71), ("Complex Esportiu Municipal Bogatell", 80), ("Escola La Mar Bella", 83)]
    npv = {b["id"]: round(b["npv_a_within_10pct"] * 100) for b in data["per_building"]}
    assert npv["esc_fluvia"] == npv["ind_litoral49"] == 26 == min(npv.values())


def test_quantile_ranges(data):
    want = {"surplus_kwh": (74.0, 80.6), "npv_a": (40.8, 79.7), "npv_b": (58.3, 79.6), "payback_b": (53.4, 79.8)}
    for target, (raw, widened) in want.items():
        q = data["quantile_coverage"][target]
        assert (round(q["raw"] * 100, 1), round(q["calibrated"] * 100, 1)) == (raw, widened), target


def test_city(data):
    c = data["city"]
    f = c["funnel"]
    assert (f["plots_with_buildings"], f["footprint_400"], f["residential_or_agri"], f["kept"], f["estimated"]) == \
        (69911, 14043, 9898, 3962, 3949)
    assert f["footprint_400"] - f["residential_or_agri"] - f["no_use"] - f["studied"] == f["kept"]
    assert (c["A"], c["B"], c["extrapolated"]) == (1716, 2233, 3204)
    assert list(c["by_use"].values()) == [1013, 808, 758, 1383]
    assert sum(d["hosts"] for d in c["by_district"].values()) == f["estimated"]
    p = data["poblenou"]
    assert p["A"] + p["B"] == p["estimated"] == 388


def test_catastro_checks(data):
    b = data["bulk_check"]
    assert (b["compared"], b["kind_match_pct"], b["floor_diff_pct_median"], round(b["floor_diff_pct_p90"]),
            b["option_match_pct"], b["studied_option_match"]) == (411, 88.3, 0.1, 371, 90.3, "13 of 13")
    assert data["local_vs_live"] == {"compared": 164, "same_option": 164}


def test_learning_curve_and_importance(data):
    assert len(data["learning_curve"]) == 14 and sum(r["extra_features"] for r in data["learning_curve"]) == 7
    top = data["importance"]
    assert all(len(v) == 5 for v in top.values())
    assert all(top[t][0]["feature"] == "demand_ratio" for t in ("self_use_share", "surplus_kwh", "npv_b"))
    assert [(i["feature"], round(i["value"], 3)) for i in top["recommended"][:2]] == \
        [("guest_demand_kwh", 0.276), ("demand_ratio", 0.236)]


def test_two_buildings(data):
    p180, pere = data["two_buildings"]
    assert (p180["id"], pere["id"]) == ("p180", "esc_pereiv")
    assert p180["pipeline"]["npv_b"] is None and p180["pipeline"]["payback_b"] is None and p180["pipeline"]["n_guests"] == 0
    assert all(b["estimate"]["recommended"] == b["pipeline"]["recommended"] for b in (p180, pere))
