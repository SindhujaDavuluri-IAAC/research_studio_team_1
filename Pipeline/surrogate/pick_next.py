"""Which real buildings to run next: the Poblenou AI estimates the model is least sure about.

    py -m surrogate.pick_next [--n 6]      -> data/surrogate/next_picks.json (and a ranked table)

Uncertainty = the width of the NPV B range (its own 10-90 range, surrogate/quantiles.py) divided by |NPV B|.
Only roofs whose footprint the LiDAR tiles in data/lidar cover in full count (step 02's own test), so the full run
reads the roof from LiDAR. Kinds are mixed: at least 2 offices and at least 1 sports centre or industrial building.
No pools, nothing already studied. Each pick gets the full-pipeline kind and floor rule it would run with:
- office: Catastro OFICINA floor area (step 05's rule), needs some;
- sports: DEPORTIVO in Consulta_DNPRC, covered floor (step 05's rule for sports centres);
- industrial (INSPIRE 3_industrial): run as an office on its covered floor ('floor': 'covered'), the same office
  shape the AI uses for industrial roofs (ASSUMPTION).
"""
import argparse
import csv
import json

from shapely.ops import unary_union

from surrogate.collect_runs import DATA, PIPELINE, _load
from surrogate.poblenou import ESTIMATES, studied_plots
from surrogate import roof_shape

OUT = DATA / "surrogate"
UI_JSON = PIPELINE.parent / "UI" / "data" / "ai_estimates.json"
NPV_FLOOR = 1000.0       # ASSUMPTION: |NPV B| below EUR 1,000 counts as 1,000, so a near-zero value doesn't top the list
MAX_FOOTPRINT = 6000.0   # ASSUMPTION: about the largest studied roof (5,803 m2), so a full run stays near 20-60 min
POOL_IDS = {"cem_jupiter", "cem_novaicaria", "cem_bacderoda"}


def _pools() -> set:
    refs = set()
    for r in csv.DictReader(open(PIPELINE / "examples" / "poblenou_host_candidates.csv", encoding="utf-8")):
        if r["refcat"] and (r["host_id"] in POOL_IDS or (r.get("pool") or "").strip().lower() in {"yes", "true", "1"}):
            refs.add(r["refcat"][:14])
    return refs


def lidar_covered(ref: str) -> bool:
    from step02_pv_capacity import roof_source
    bs, _ = roof_shape._plot(ref)
    fp = unary_union([b["footprint"] for b in bs if b["footprint"] is not None])
    return not roof_source.lidar_status(fp, str(PIPELINE / "data" / "lidar"))[1]


def run_kind(rec: dict) -> tuple[str | None, str]:
    """(kind the full pipeline would run it as, why); None = it can't run."""
    i, c = rec["result"]["inputs"], rec["candidate"]
    uses = {k.upper(): v for k, v in (i.get("catastro_uses_m2") or {}).items()}
    if c["catastro_use"] == "3_industrial":
        return "industrial", "INSPIRE use industrial: runs as an office on its covered floor"
    if uses.get("OFICINA", 0) + uses.get("OFICINAS", 0) > 0 and c["catastro_use"] == "4_1_office":
        return "office", f"Consulta_DNPRC office floor {uses.get('OFICINA', 0) + uses.get('OFICINAS', 0):,} m2"
    if uses.get("DEPORTIVO", 0) > 0 and not uses.get("ENSENANZA"):
        return "sports", f"Consulta_DNPRC sports floor {uses['DEPORTIVO']:,} m2 (covered floor used)"
    if uses.get("ENSENANZA", 0) > 0:
        return "school", f"Consulta_DNPRC teaching floor {uses['ENSENANZA']:,} m2"
    return None, "no office, sports or teaching floor in Consulta_DNPRC"


def ranked() -> list[dict]:
    ui = {b["id"]: b for b in _load(UI_JSON)["buildings"]}
    recs = {}
    for line in ESTIMATES.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["ok"]:
            recs[r["refcat"]] = r
    studied, pools = studied_plots(), _pools()
    out = []
    for ref, b in ui.items():
        r = recs.get(ref)
        row = {"refcat": ref, "name": b["name"], "catastro_use": b["catastro_use"], "footprint_m2": b["footprint_m2"],
               "lat": b["lat"], "lon": b["lon"], "recommended": b["recommended"]}
        nb = b.get("npv_b_eur")
        why = None
        if ref in studied:
            why = "already studied"
        elif ref in pools:
            why = "pool"
        elif r is None or r.get("guests_estimated"):
            why = "neighbours not searched"
        elif not nb:
            why = "no NPV B (no guests)"
        elif b["footprint_m2"] > MAX_FOOTPRINT:
            why = f"footprint over {MAX_FOOTPRINT:,.0f} m2"
        if not why:
            kind, kwhy = run_kind(r)
            row.update(run_kind=kind, kind_note=kwhy)
            if kind is None:
                why = kwhy
        if not why and not lidar_covered(ref):
            why = "outside the LiDAR tiles"
        if nb:
            row["npv_b"] = nb
            row["uncertainty"] = round((nb["high"] - nb["low"]) / max(abs(nb["estimate"]), NPV_FLOOR), 3)
        row["excluded"] = why
        out.append(row)
    return sorted(out, key=lambda x: -(x.get("uncertainty") or 0))


def pick(rows: list[dict], n: int = 6) -> list[dict]:
    ok = [r for r in rows if not r["excluded"]]
    picks = [r for r in ok if r["run_kind"] == "office"][:2]
    picks += [r for r in ok if r["run_kind"] in ("sports", "industrial") and r not in picks][:1]
    picks += [r for r in ok if r not in picks][: n - len(picks)]
    return sorted(picks, key=lambda x: -x["uncertainty"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=6)
    a = ap.parse_args(argv)
    rows = ranked()
    picks = pick(rows, a.n)
    from collections import Counter
    res = {"rule": __doc__.split("\n\n")[1], "excluded_counts": dict(Counter(r["excluded"] or "eligible" for r in rows)),
           "eligible_by_kind": dict(Counter(r.get("run_kind") for r in rows if not r["excluded"])),
           "picks": picks, "top_eligible": [r for r in rows if not r["excluded"]][:20]}
    (OUT / "next_picks.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["excluded_counts"], ensure_ascii=False), res["eligible_by_kind"])
    for r in picks:
        print(f"{r['refcat']} {r['run_kind']:10s} unc {r['uncertainty']:6.2f}  {r['footprint_m2']:>6,} m2  "
              f"NPV B {r['npv_b']['low']:,}..{r['npv_b']['high']:,} (est {r['npv_b']['estimate']:,})  {r['name']}")
    return res


if __name__ == "__main__":
    main()
