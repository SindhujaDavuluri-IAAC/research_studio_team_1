"""Which real buildings to run next: the Poblenou AI estimates the model is least sure about.

    py -m surrogate.pick_next [--n 6] [--precheck]   -> data/surrogate/next_picks.json (and a ranked table)

With --precheck, each ranked candidate is first put through the roof pre-check (surrogate/precheck_roof.py: the full
run's own steps 01-03 only), in ranking order, and only PASS roofs are kept until there are --n picks. Every FAIL
is listed in next_picks.json with its reason.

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


def distance_to_poblenou(lat: float, lon: float) -> int:
    """Metres from the centroid of the barri "el Poblenou" (Open Data BCN boundaries); if they aren't on disk, from
    Rambla del Poblenou at Carrer de Pujades, lat 41.3995, lon 2.2005 (ASSUMPTION)."""
    from pyproj import Transformer
    from surrogate import districts
    t = Transformer.from_crs("EPSG:4326", "EPSG:25831", always_xy=True)
    x, y = t.transform(lon, lat)
    if districts.available():
        _, polys, names = districts._barris()
        c = next(polys[i] for i, (_, b) in enumerate(names) if b == "el Poblenou").centroid
        cx, cy = c.x, c.y
    else:
        cx, cy = t.transform(2.2005, 41.3995)
    return round(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5)


def pick_prechecked(rows: list[dict], n: int = 6) -> tuple[list[dict], list[dict]]:
    """pick()'s mix (at least 2 offices, at least 1 sports or industrial, then the most uncertain of any kind), taking
    candidates in ranking order and keeping only roofs that PASS the roof pre-check. -> (picks, fails)."""
    from surrogate.precheck_roof import precheck
    ok = [r for r in rows if not r["excluded"]]
    picks, fails, tried = [], [], set()

    def take(cond, k):
        for r in ok:
            if k <= 0 or len(picks) >= n:
                return
            if r["refcat"] in tried or not cond(r):
                continue
            tried.add(r["refcat"])
            c = precheck([r["refcat"]])[0]
            pre = {k2: c[k2] for k2 in ("footprint_m2", "usable_m2", "usable_per_footprint", "panels", "kwp", "layout",
                                         "seconds", "result", "reason")}
            if c["result"] == "PASS":
                picks.append({**r, "precheck": pre})
                k -= 1
            else:
                fails.append({"refcat": r["refcat"], "name": r["name"], "run_kind": r["run_kind"],
                              "uncertainty": r["uncertainty"], "reason": c["reason"], "precheck": pre})

    take(lambda r: r["run_kind"] == "office", 2)
    take(lambda r: r["run_kind"] in ("sports", "industrial"), 1)
    take(lambda r: True, n - len(picks))
    return sorted(picks, key=lambda x: -x["uncertainty"]), fails


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--precheck", action="store_true", help="keep only roofs that pass surrogate/precheck_roof.py")
    a = ap.parse_args(argv)
    rows = ranked()
    fails = None
    if a.precheck:
        picks, fails = pick_prechecked(rows, a.n)
    else:
        picks = pick(rows, a.n)
    for r in picks:
        r["distance_to_poblenou_m"] = distance_to_poblenou(r["lat"], r["lon"])
    from collections import Counter
    res = {"rule": __doc__.split("\n\n")[1], "excluded_counts": dict(Counter(r["excluded"] or "eligible" for r in rows)),
           "eligible_by_kind": dict(Counter(r.get("run_kind") for r in rows if not r["excluded"])),
           "picks": picks, "top_eligible": [r for r in rows if not r["excluded"]][:20]}
    if fails is not None:
        from surrogate.precheck_roof import MIN_KWP, MIN_USABLE_SHARE
        res["precheck"] = {"rule": f"PASS needs kWp >= {MIN_KWP:g} (best 540 W layout) and usable/footprint >= "
                                   f"{MIN_USABLE_SHARE:g} (ASSUMPTIONS)", "fails": fails}
    (OUT / "next_picks.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["excluded_counts"], ensure_ascii=False), res["eligible_by_kind"])
    for r in picks:
        print(f"{r['refcat']} {r['run_kind']:10s} unc {r['uncertainty']:6.2f}  {r['footprint_m2']:>6,} m2  "
              f"NPV B {r['npv_b']['low']:,}..{r['npv_b']['high']:,} (est {r['npv_b']['estimate']:,})  "
              f"{r['distance_to_poblenou_m']:,} m  {r['name']}"
              + (f"  pre-check {r['precheck']['kwp']} kWp" if "precheck" in r else ""))
    for r in fails or []:
        print(f"FAIL {r['refcat']} {r['run_kind']:10s} {r['reason']}  {r['name']}")
    return res


if __name__ == "__main__":
    main()
