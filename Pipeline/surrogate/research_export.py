"""Numbers for the "City Wide Model Research" section of UI/research.html -> UI/data/ai_research.json.

    py -m surrogate.research_export

Reads committed files only (no network, no model). Every number shown in the section comes from this file.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[1]
DATA = PIPELINE / "data" / "surrogate"
UI_DATA = PIPELINE.parent / "UI" / "data"
OUT = UI_DATA / "ai_research.json"

# In no committed JSON, so typed here with their source.
KEEP_RULE = {
    "source": "Pipeline/surrogate/README.md 'Seven more schools and roof shape' and "
              "Pipeline/data/surrogate/run_log.md (14 Dec 2026)",
    "columns": ["self_use_share", "surplus_kwh", "npv_a", "npv_b", "payback_b", "recommended"],
    "first_13": {
        "before": {"buildings": 13, "variants": 10000, "within_10pct": [100, 87, 64, 59, 80, 87]},
        "after": {"buildings": 20, "variants": 25000, "within_10pct": [100, 87, 70, 62, 77, 88]},
    },
    "new_schools": {"buildings": 7, "before": {"npv_a": 41, "npv_b": 33, "payback_b": 64, "recommended": 88},
                    "after": {"npv_a": 64, "npv_b": 41, "payback_b": 80, "recommended": 93}},
    "max_drop_points": 3,
    "rejected": {"buildings": ["Pamplona 86", "Tànger 43"], "panels_each": 4, "npv_a_points": -7.5, "npv_b_points": -8.6},
    "kept": {"buildings": ["Ramon Turró 133", "Ciutat de Granada 47", "Roc Boronat 99", "Avinguda Litoral 49"],
             "option_points": 2.6, "largest_drop_points": -2.6},
}
TIMES = {
    "source": "Pipeline/data/surrogate/run_log.md (14 Dec 2026)",
    "pipeline_minutes": [21, 29],          # the four buildings of 14 Dec: 21.0 to 29.1 min
    "estimate_seconds": 1.5,               # predict.py, 1.3-1.6 s with one live Catastro look-up
    "estimate_seconds_offline": 0.21,      # all-Barcelona refresh: 837 s for 3,949 roofs
    "variant_seconds": 0.24,
}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def number(v):
    """NaN (the pipeline has no option B without neighbours) -> None, so the file is valid JSON."""
    return None if isinstance(v, float) and v != v else v


def scores(block: dict) -> dict:
    return {t: {k: s[k] for k in ("within_10pct", "mae", "n")} for t, s in block.items() if t != "recommended"}


def learning_curve() -> list[dict]:
    with open(DATA / "learning_curve.csv", encoding="utf-8", newline="") as f:
        return [{k: v == "True" if k == "extra_features" else int(v) if k in ("variants", "real_runs", "real_buildings")
                 else float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def runs_per_building(buildings) -> dict:
    """How the real runs are made up, counted in real_runs.csv for the buildings used in training."""
    with open(DATA / "real_runs.csv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["building_id"] in buildings]
    south = {}
    for r in rows:
        if r["roof_part"] == "south":
            south[r["building_id"]] = south.get(r["building_id"], 0) + 1
    count = lambda key: len({r[key] for r in rows})
    main = {}
    for r in rows:
        if r["roof_part"] != "south":
            main[r["building_id"]] = main.get(r["building_id"], 0) + 1
    return {"layouts": count("layout"), "demand_cases": count("demand_case"), "schedules": count("weekend"),
            "routes": count("route"), "main_max": max(main.values()), "south_roofs": len(south),
            "south_runs_each": max(south.values()), "max": max(main[b] + south.get(b, 0) for b in main)}


def two_buildings(names: dict) -> list[dict]:
    keys = ("self_use_share", "surplus_kwh", "npv_a", "npv_b", "payback_a", "payback_b", "recommended")
    out = []
    for bid, b in read(DATA / "predict_check.json").items():
        out.append({"id": bid, "name": names.get(bid, bid),
                    "estimate": {"kwp": b["inputs"]["kwp"], **{k: b["estimate"][k]["estimate"] for k in keys}},
                    "pipeline": {"kwp": b["pipeline_inputs"]["kwp"], "n_guests": b["pipeline_inputs"]["n_guests"],
                                 **{k: number(b["pipeline"][k]) for k in keys}}})
    return out


def build() -> dict:
    metrics, quantiles = read(DATA / "metrics.json"), read(DATA / "models" / "quantiles.json")
    roof = read(DATA / "models" / "roof_models.json")["targets"]
    bcn, poblenou = read(UI_DATA / "ai_estimates_bcn.json"), read(UI_DATA / "ai_estimates.json")
    local = read(DATA / "local_vs_live.json")
    names = {b["id"]: b["name"] for b in read(UI_DATA / "buildings.json")["buildings"]}
    lobo, folds = metrics["leave_one_building_out"], metrics["group_kfold"]
    real = lobo["real_rows"]["recommended"]
    c = bcn["counts"]
    options = [b["recommended"] for b in poblenou["buildings"]]
    return {
        "made": bcn["made"], "model_version": bcn["model_version"], "trained_on": bcn["trained_on"],
        "times": TIMES, "runs": runs_per_building(set(lobo["per_building"])), "features": metrics["features"],
        "within_10pct_rule": metrics["within_10pct_rule"],
        "lobo": scores(lobo["real_rows"]), "group_kfold": {"folds": folds["folds"], **scores(folds["real_rows"])},
        "option_accuracy": {"lobo": real["accuracy"], "group_kfold": folds["real_rows"]["recommended"]["accuracy"],
                            "always_B_baseline": round(real["labels"]["B"] / real["n"], 4)},
        "per_building": [{"id": b, "name": names.get(b, b), "option_accuracy": s["recommended"]["accuracy"],
                          "npv_a_within_10pct": s["npv_a"]["within_10pct"], "n": s["recommended"]["n"]}
                         for b, s in sorted(lobo["per_building"].items(), key=lambda x: x[1]["recommended"]["accuracy"])],
        "learning_curve": learning_curve(),
        "importance": {t: [{"feature": f, "value": v} for f, v in
                           sorted(metrics["permutation_importance"][t].items(), key=lambda x: -x[1])[:5]]
                       for t in ("self_use_share", "surplus_kwh", "npv_b", "recommended")
                       if t in metrics["permutation_importance"]},
        "quantile_coverage": {"target": quantiles["cover"], **{t: {"raw": q["coverage_raw"], "calibrated": q["coverage_calibrated"]}
                                                               for t, q in quantiles["coverage"].items()}},
        "city": {"min_footprint_m2": bcn["min_footprint_m2"], "trained_district": bcn["trained_district"],
                 "funnel": {k: c[k] for k in ("plots_with_buildings", "footprint_400", "residential_or_agri", "no_use",
                                              "studied", "kept", "estimated")},
                 "A": c["A"], "B": c["B"], "extrapolated": c["extrapolated"], "by_use": c["by_use"],
                 "by_district": bcn["by_district"]},
        "poblenou": {"estimated": len(options), "A": options.count("A"), "B": options.count("B")},
        "bulk_check": bcn["accuracy"]["bulk_vs_dnprc"],
        "local_vs_live": {"compared": local["compared"], "same_option": round(local["compared"] * local["same_option_pct"] / 100)},
        "roof_size_error_pct": {"usable_area": roof["usable_per_footprint"]["check_24"]["current_on_24"],
                                "kwp_per_m2": roof["kwp_per_usable_m2"]["mean_abs_pct_error"]["hgb"]},
        "two_buildings": two_buildings(names),
        "keep_rule": KEEP_RULE,
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
