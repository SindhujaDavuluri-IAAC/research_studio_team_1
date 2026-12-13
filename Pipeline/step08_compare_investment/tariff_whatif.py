"""3.0TD tariff what-if for the worked examples (8 Dec 2026, research-checks Task 7).

For each building's website default run (base demand, default schedule and route), reruns step 08 roi.py with the
inputs that run recorded, twice, both with each building's taxes (step06 prices.tax_factor):
  PVPC     the tool's price (PVPC 2.0TD energy price) x the building's tax factor
  3.0TD    hourly spot + retailer margin 0.010 EUR/kWh (ASSUMPTION; 0.005-0.020 shown as a range) + 2026 period toll
           and charges, x the building's tax factor
so the difference is the tariff only. The website keeps PVPC before tax (the default; nothing here is exported).
Since 8 Dec 2026 (follow-up) the 3.0TD runs price options B and C hour by hour (roi.py --hourly-arrays, from the
hours saved by step08 hourly_arrays.py); the old price-ratio estimate is still run, only to show "ratio estimate ->
hourly" for B, C and B+C and to apply the switch rule: every hourly NPV within SWITCH_TOLERANCE of its estimate.
Outputs go to data/roi_whatif/<run>_<tariff>; the table is printed and written to --md.

    python -m step08_compare_investment.tariff_whatif --md ../UI/dec8-tariff-whatif.md
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from step06_prices_and_battery.prices import RETAIL_MARGIN_3_0TD, tax_factor

HERE = Path(__file__).resolve().parents[1]
SWITCH_TOLERANCE = 0.10       # brief of 8 Dec 2026: switch the website to 3.0TD only if every hourly NPV is this close
# the website default run of each showcase building, and its kind for VAT (offices deduct it, ASSUMPTION)
SHOWCASE = [("CEP9 (Institut Quatre Cantons)", "cep9_legal_fee0", "school"),
            ("A160", "a160__closed_base_legal_hourly", "office"),
            ("P180", "p180__closed_base_legal_hourly", "office"),
            ("Escola Pere IV", "esc_pereiv__closed_base_legal_hourly", "school"),
            ("Escola Bogatell", "esc_bogatell__closed_base_legal_hourly", "school"),
            ("CEM Bogatell", "cem_bogatell__closed_base_legal_hourly", "sports"),
            ("CEM Mar Bella", "cem_marbella__closed_base_legal_hourly", "sports"),
            ("Incubadora 165", "incubadora_165__closed_base_legal_hourly", "office")]


def command(run, out, extra):
    r = json.loads((HERE / "data" / "roi" / run / "roi_summary.json").read_text(encoding="utf-8"))
    inp, ov = r["inputs"], r.get("overrides") or {}
    c = [sys.executable, "-m", "step08_compare_investment.roi", "--kwp", str(r["kwp"]), "--connection", r["connection"],
         "--price-year", str(r["price_year"]), "--out", str(out)]
    for k, flag in (("host_dir", "--host-dir"), ("battery_dir", "--battery-dir"), ("match_dir", "--match-dir"),
                    ("sharing_dir", "--sharing-dir"), ("agreed_dir", "--agreed-dir"), ("prices_dir", "--prices-dir")):
        if inp.get(k):
            c += [flag, inp[k]]
    if "legal_manager_eur_per_member_yr" in ov:
        c += ["--manager-fee-eur-per-member", str(ov["legal_manager_eur_per_member_yr"])]
    return c + extra, r


def run_one(run, label, extra):
    out = HERE / "data" / "roi_whatif" / f"{run}_{label}"
    c, website = command(run, out, extra)
    p = subprocess.run(c, capture_output=True, text=True, encoding="utf-8", cwd=HERE)
    if p.returncode:
        raise SystemExit(f"{run} {label}: {p.stderr.strip().splitlines()[-1]}")
    return json.loads((out / "roi_summary.json").read_text(encoding="utf-8")), website


def figures(s, opt):
    o, t = s["options"][opt], s.get("tariff") or {}
    return {"bill_energy": t.get("bill_energy_without_solar_eur"), "power": t.get("bill_power_term_eur"),
            "own_use": round(o["year1"]["own_use_eur"]), "npv": round(o["npv_eur"]), "payback": o.get("discounted_payback_y")}


def main(argv=None):
    ap = argparse.ArgumentParser(description="3.0TD tariff what-if for the showcase buildings")
    ap.add_argument("--md", help="write the table as Markdown here")
    ap.add_argument("--option", default="B", help="the option whose NPV is compared (default B, the default route)")
    args = ap.parse_args(argv)
    print("LONG RUN - KEEP LAPTOP AWAKE", flush=True)
    t0 = time.time()
    rows = []
    for name, run, kind in SHOWCASE:
        base = ["--taxes", "--host-kind", kind]
        hourly = ["--hourly-arrays"]
        pv, website = run_one(run, "pvpc_taxes", base + ["--tariff", "pvpc"] + hourly)
        td, _ = run_one(run, "3_0td_taxes", base + ["--tariff", "3.0td"] + hourly)
        est, _ = run_one(run, "3_0td_taxes_ratio_estimate", base + ["--tariff", "3.0td"])
        lo, _ = run_one(run, "3_0td_taxes_margin_low", base + ["--tariff", "3.0td", "--retail-margin", str(RETAIL_MARGIN_3_0TD["low"])] + hourly)
        hi, _ = run_one(run, "3_0td_taxes_margin_high", base + ["--tariff", "3.0td", "--retail-margin", str(RETAIL_MARGIN_3_0TD["high"])] + hourly)
        opt = args.option if args.option in pv["options"] else "A"
        f_pv, f_td = figures(pv, opt), figures(td, opt)
        rows.append({"name": name, "run": run, "kind": kind, "factor": tax_factor(kind), "opt": opt,
                     "website_npv": round(website["options"][opt]["npv_eur"]), "pv": f_pv, "td": f_td,
                     "td_npv_range": (round(hi["options"][opt]["npv_eur"]), round(lo["options"][opt]["npv_eur"])),
                     "ratio_vs_hourly": {o: (round(est["options"][o]["npv_eur"]), round(td["options"][o]["npv_eur"]))
                                         for o in ("B", "C", "B+C") if o in td["options"] and o in est["options"]},
                     "guest_tariffs": td["tariff"].get("guest_tariffs") or {},
                     "kw": td["tariff"]["contracted_kw_assumed"], "mean": (pv["tariff"]["mean_price_eur_per_kwh"],
                                                                           td["tariff"]["mean_price_eur_per_kwh"])})
        print(f"  {name}: done ({time.time() - t0:.0f} s)", flush=True)
    md = table(rows)
    print(md)
    off = switch_check(rows)
    print("Switch rule (every hourly NPV within 10% of its ratio estimate): " +
          ("PASSED" if not off else "FAILED for " + "; ".join(f"{n} {o}: {a:,} -> {b:,} ({d:+.0%})" for n, o, a, b, d in off)))
    print(f"elapsed {time.time() - t0:.0f} s")
    if args.md:
        Path(args.md).write_text(md + "\n", encoding="utf-8")
    return rows


def switch_check(rows):
    """-> [(building, option, ratio estimate, hourly, relative difference)] outside SWITCH_TOLERANCE."""
    off = []
    for r in rows:
        for o, (a, b) in r["ratio_vs_hourly"].items():
            d = (b - a) / abs(a) if a else (0.0 if b == a else float("inf"))
            if abs(d) > SWITCH_TOLERANCE:
                off.append((r["name"], o, a, b, d))
    return off


def pct(new, old):
    return f"{(new - old) / abs(old) * 100:+.0f}%" if old else "-"


def table(rows):
    f = lambda v: "-" if v is None else f"{v:,}"
    yrs = lambda v: "never" if v is None else f"{v} y"
    out = ["| Building (default run) | VAT | Tariff | Mean price EUR/kWh | Energy bill without solar EUR/yr | Power term EUR/yr | "
           "Own-use savings EUR/yr | NPV EUR (option) | Discounted payback | NPV vs PVPC | NPV ratio estimate -> hourly (B, C, B+C) |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        vat = "deducts" if r["kind"] == "office" else "pays 21%"
        out.append(f"| {r['name']} (`{r['run']}`) | {vat} | PVPC 2.0TD price | {r['mean'][0]:.3f} | {f(r['pv']['bill_energy'])} | "
                   f"not modelled | {f(r['pv']['own_use'])} | {f(r['pv']['npv'])} ({r['opt']}) | {yrs(r['pv']['payback'])} | - | - |")
        lo, hi = r["td_npv_range"]
        out.append(f"| | | 3.0TD | {r['mean'][1]:.3f} | {f(r['td']['bill_energy'])} | {f(r['td']['power'])} | "
                   f"{f(r['td']['own_use'])} ({pct(r['td']['own_use'], r['pv']['own_use'])}) | {f(r['td']['npv'])} ({r['opt']}; "
                   f"margin 0.020-0.005: {f(lo)} to {f(hi)}) | {yrs(r['td']['payback'])} | {pct(r['td']['npv'], r['pv']['npv'])} | "
                   + "; ".join(f"{o}: {a:,} -> {b:,} ({pct(b, a)})" for o, (a, b) in r["ratio_vs_hourly"].items()) + " |")
    notes = [
        "",
        "All money in this table includes each building's taxes: electricity tax 5.11269632% (Ley 38/1992; the temporary "
        "0.5% of RDL 7/2026 ignored) and VAT 21% (Ley 37/1992) for buildings that cannot deduct it (schools, fire station, "
        "social services, homes; ASSUMPTION that the public bodies are final consumers). Offices deduct VAT. So the PVPC rows "
        "differ from the website, which shows PVPC before tax: website NPV " +
        ", ".join(f"{r['name'].split(' (')[0]} {r['website_npv']:,}" for r in rows) + " EUR.",
        "3.0TD energy price = hourly spot (the tool's typical year) + retailer margin 0.010 EUR/kWh (ASSUMPTION; range "
        "0.005-0.020) + the period's 2026 tolls and charges (CNMC Res. 18 Dec 2025, BOE-A-2025-26348; Orden TED/1524/2025, "
        "BOE-A-2025-26705; via vedraerp.es). Periods: CNMC Circular 3/2020 art. 7.2. Self-consumption avoids the energy "
        "price and the toll (RD 244/2019 art. 17.1; Ley 24/2013 art. 9.5); the power term does not change with solar and "
        "is shown only for the bill (ASSUMPTION: contracted power = the highest hourly demand in each period).",
        "Own-use savings: year 1, option shown. Every hour is priced (roi.py --hourly-arrays): options B and C from the "
        "hours of steps 06/07, worked out again with their own code and checked against their yearly files within 0.5% "
        "(step08 hourly_arrays.py). Guests over 10 kW (peak hourly kWh per dwelling, ASSUMPTION) pay 3.0TD, homes PVPC "
        "2.0TD, both before taxes (as step 07's PVPC money); guest sales = 0.9 x that price. Exports unchanged (market "
        "price). Battery: the size option C chose under PVPC (5 kWh), its dispatch planned on PVPC (ASSUMPTION). "
        "The last column compares each 3.0TD NPV with the old estimate that scaled the PVPC money of B and C by a price "
        "ratio; the website switches to 3.0TD only if every one is within 10%.",
        "Guest tariffs (3.0TD / PVPC 2.0TD, peak kW per dwelling): " + "; ".join(
            f"{r['name'].split(' (')[0]}: " + ", ".join(f"{g} {t[0]} {t[1]}" for g, t in r["guest_tariffs"].items())
            for r in rows if r["guest_tariffs"]) + ".",
        "Modelled, not measured: synthetic demand profiles and the tool's typical price year.",
    ]
    return "\n".join(out + notes)


if __name__ == "__main__":
    main()
