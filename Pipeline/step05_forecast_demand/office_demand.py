"""Synthetic yearly demand for the screening offices (3 Dec 2026): office floor area x the EMAS office benchmark.

    python -m step05_forecast_demand.office_demand

An office with no meter gets hourly use = the Barcelona-fitted GoiEner "office" shape
(../Datasets/synthetic/a160_pseudo_demand_bcn_2025/profiles_per_1kwh_year.csv) x a yearly kWh, where

    yearly kWh = office floor area (Catastro, use OFICINA) x 79 / 97 / 115 kWh per m2 (low / base / high).

The three intensities are the two measured years of one organisation's offices in its EMAS statement [EMAS VOPI4
offices] (page 75): 0.079 MWh/m2 in 2024 (low), 0.115 in 2022 (high), and base = their average, 97 (team decision,
Breno, 3 Dec 2026). The same three values are used for every office: an ASSUMPTION, not each building's meter.

Reads examples/offices_demand_inputs.csv (one row per office: building_id, office_floor_m2, floor_source, ...)
and writes the contract dataset (Project Notes/references/DEMAND_DATA_CONTRACT.md) with step05
barcelona_pseudo_demand.export_contract, marked energy_sharing_eligible = false (synthetic: research runs only,
with --allow-ineligible-demand).
"""
import argparse
from pathlib import Path

import pandas as pd

from step05_forecast_demand.barcelona_pseudo_demand import export_contract

KWH_PER_M2 = {"low": 79.0, "base": 97.0, "high": 115.0}
SOURCE_URL = "https://www.gencat.cat/mediamb/declaracions_ambientals/ES-CAT-000320.pdf"
NOTES = {"low": "EMAS VOPI4 offices 2024, 0.079 MWh/m2 (p75)",
         "base": "average of the EMAS VOPI4 offices' 2024 and 2022 values, (79 + 115) / 2 = 97 kWh/m2 (team decision, 3 Dec 2026)",
         "high": "EMAS VOPI4 offices 2022, 0.115 MWh/m2 (p75)"}
INPUTS = Path("examples/offices_demand_inputs.csv")
PROFILES = Path("../Datasets/synthetic/a160_pseudo_demand_bcn_2025/profiles_per_1kwh_year.csv")
OUT = Path("../Datasets/synthetic/offices_pseudo_demand_bcn_2025/offices_hourly_demand_scenarios.csv")


def cases(inputs):
    """inputs: DataFrame with building_id, office_floor_m2, floor_source -> export_contract's cases table
    (one row per building and scenario)."""
    rows = []
    for _, r in inputs.iterrows():
        area = float(r.office_floor_m2)
        if not area > 0:
            raise SystemExit(f"{r.building_id}: office_floor_m2 must be positive, got {r.office_floor_m2}")
        for s, k in KWH_PER_M2.items():
            rows.append({"building_id": r.building_id, "scenario": s, "profile_type": "office",
                         "yearly_kwh": round(area * k, 1), "source_url": SOURCE_URL,
                         "derivation_note": f"{area:,.0f} m2 office floor ({r.floor_source}) x {k:g} kWh/m2: {NOTES[s]}; "
                                            "ASSUMPTION: another organisation's offices, not this building's meter"})
    return pd.DataFrame(rows)


def build(inputs=INPUTS, profiles=PROFILES, out=OUT):
    table = cases(pd.read_csv(inputs))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cases_csv = Path(out).with_name("offices_demand_cases.csv")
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
    print(t.pivot(index="building_id", columns="scenario", values="yearly_kwh")[list(KWH_PER_M2)].to_string())


if __name__ == "__main__":
    main()
