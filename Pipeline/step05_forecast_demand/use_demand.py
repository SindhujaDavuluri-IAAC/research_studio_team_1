"""Synthetic yearly demand for screening schools and sports centres (3 Dec 2026): built floor area x kWh/m2 by use.

    python -m step05_forecast_demand.use_demand

Same method as office_demand.py (offices keep that file and their EMAS values): hourly use = a Barcelona-fitted
GoiEner shape (../Datasets/synthetic/a160_pseudo_demand_bcn_2025/profiles_per_1kwh_year.csv) x a yearly kWh, where

    yearly kWh = Catastro built floor area of the use (Consulta_DNPRC) x low / base / high kWh per m2.

  school: 19.54 / 40.69 / 50.84 kWh of electricity per m2 [ICAEN Quadern Practic 7, example 6, as R15 in Sindhuja's
          electricity_benchmarks.csv]; shape 'education' (GoiEner CNAE 85).
  sports: 40 / 50 / 60 kWh per m2 for a sports hall without a pool: ASSUMPTION. The 40-60 kWh/m2 pavilion range is
          quoted from the Catalan sports-facilities energy diagnosis (2017) in web-search results; the PDF could not be
          read here, so it is not confirmed whether it is electricity only. Shape 'other' (GoiEner has no sports type:
          CNAE 93, sport, falls in 'other'); flagged as the closest type, not a sports profile.

Reads examples/hosts_demand_inputs.csv (building_id, use_kind, floor_m2, floor_source, refcat) and writes the
contract dataset (Project Notes/references/DEMAND_DATA_CONTRACT.md), marked energy_sharing_eligible = false
(synthetic: research runs only, with --allow-ineligible-demand).
"""
import argparse
from pathlib import Path

import pandas as pd

from step05_forecast_demand.barcelona_pseudo_demand import export_contract

ICAEN_URL = ("https://icaen.gencat.cat/web/.content/10_ICAEN/17_publicacions_informes/04_coleccio_QuadernPractic/"
             "quadern_practic/arxius/Exemple_6_QP7.pdf")
SPORTS_NOTE = ("ASSUMPTION: 40-60 kWh/m2 pavilion range quoted from 'Diagnosi energetica i potencial d'estalvi energetic "
               "dels equipaments esportius de Catalunya' (2017) via web search; electricity-only not confirmed")
USES = {
    "school": {"profile": "education", "kwh_m2": {"low": 19.54, "base": 40.69, "high": 50.84}, "url": ICAEN_URL,
               "note": "ICAEN Quadern Practic 7 example 6 (R15, audited school electricity); not this building's meter"},
    "sports": {"profile": "other", "kwh_m2": {"low": 40.0, "base": 50.0, "high": 60.0},
               "url": "https://portalirecpro.azurewebsites.net/wp-content/uploads/2026/06/4_201712_DiagnosiEnergetica.pdf",
               "note": SPORTS_NOTE + "; GoiEner 'other' shape (CNAE 93 sport has no type of its own)"},
}
INPUTS = Path("examples/hosts_demand_inputs.csv")
PROFILES = Path("../Datasets/synthetic/a160_pseudo_demand_bcn_2025/profiles_per_1kwh_year.csv")
OUT = Path("../Datasets/synthetic/hosts_pseudo_demand_bcn_2025/hosts_hourly_demand_scenarios.csv")


def cases(inputs):
    """inputs: building_id, use_kind, floor_m2, floor_source -> export_contract's cases table (one row per scenario)."""
    rows = []
    for _, r in inputs.iterrows():
        if r.use_kind not in USES:
            raise SystemExit(f"{r.building_id}: use_kind must be one of {sorted(USES)}, got {r.use_kind}")
        area, u = float(r.floor_m2), USES[r.use_kind]
        if not area > 0:
            raise SystemExit(f"{r.building_id}: floor_m2 must be positive, got {r.floor_m2}")
        for s, k in u["kwh_m2"].items():
            rows.append({"building_id": r.building_id, "scenario": s, "profile_type": u["profile"],
                         "yearly_kwh": round(area * k, 1), "source_url": u["url"],
                         "derivation_note": f"{area:,.0f} m2 {r.use_kind} floor ({r.floor_source}) x {k:g} kWh/m2 ({s}): {u['note']}"})
    return pd.DataFrame(rows)


def build(inputs=INPUTS, profiles=PROFILES, out=OUT):
    table = cases(pd.read_csv(inputs))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cases_csv = Path(out).with_name("hosts_demand_cases.csv")
    table.to_csv(cases_csv, index=False)
    export_contract(profiles, cases_csv, out, sharing_eligible=False)
    return table


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--inputs", default=str(INPUTS))
    ap.add_argument("--profiles", default=str(PROFILES))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    t = build(a.inputs, a.profiles, a.out)
    print(t.pivot(index="building_id", columns="scenario", values="yearly_kwh")[["low", "base", "high"]].to_string())


if __name__ == "__main__":
    main()
