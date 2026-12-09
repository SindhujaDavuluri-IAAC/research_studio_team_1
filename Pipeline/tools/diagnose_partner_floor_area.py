"""Check the partner floor-area bug against Catastro itself, before the part E fix is rerun (8 Dec 2026).

    python Pipeline/tools/diagnose_partner_floor_area.py                       (from the repository root)
    python Pipeline/tools/diagnose_partner_floor_area.py --top 10              (more partners per example)
    python Pipeline/tools/diagnose_partner_floor_area.py --git-ref 2346539e    (published numbers from that commit,
                                                                                 e.g. after the rerun)

WHY: Breno asked for a diagnostic first, to be sure the bug is real and not a mistake of the person (or AI) who
found it. Until 8 Dec 2026, step 05 (baseline_profiles.building_from_catastro + predict_yearly) took a partner's
floor area as  (footprint of all its buildings) x (floors of its TALLEST part).  A plot with an 11-floor tower and
low wings is counted as 11 floors everywhere. The fix (part E) sums each Catastro building part's own footprint x
its own floors above ground.

WHAT IT DOES (needs internet; reads only, changes no pipeline file):
  1. takes the top N partners of each worked example from the website's first partner ranking
     (UI/data/<property>_case.json, community.ranking; the same rows as the "Part D" table);
  2. reads what the published run used: Pipeline/data/neighbours/catastro_cache.json (dwellings, floors, footprint);
  3. asks Catastro again (INSPIRE buildings WFS, the same service the pipeline uses) for every building and
     building part on the plot, and computes four floor areas, each with its own column:
       old_m2          the old formula, from the cache (what the website numbers were made from)
       per_part_m2     the fix: sum of each part's footprint x its own floors above ground
       official_m2     Catastro's own official built area of the buildings (officialArea; all floors, below ground
                       included, as Catastro publishes it)
       below_m2        sum of each part's footprint x its floors below ground
     official_m2 - below_m2 is a second, independent estimate of the area above ground: it does not use the floor
     counts above ground at all;
  4. checks:
       A  the published yearly kWh = the old formula on the cache (so the website really came from old_m2)
       B  the cache = Catastro today (same footprint within 1%, same tallest floor count)
       C  old_m2 / per_part_m2 above 1.3: overcounted by the per-part sum
       D  old_m2 / (official_m2 - below_m2) above 1.3: overcounted by Catastro's own official area
     A row flagged by both C and D is overcounted by two independent measures.

OUTPUT: a table on screen and Pipeline/data/diagnostics/partner_floor_area_check.csv, plus a short verdict.
"""
import argparse
import csv
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "Pipeline"
sys.path.insert(0, str(PIPELINE))

PROPERTIES = ("esc_pereiv", "esc_bogatell", "p180", "a160")
CACHE = PIPELINE / "data" / "neighbours" / "catastro_cache.json"
OUT = PIPELINE / "data" / "diagnostics" / "partner_floor_area_check.csv"
FLAG = 1.3      # a floor area more than 30% too big is flagged

# The demand formula as it was on main 2346539e (8 Dec 2026), copied here so the check does not depend on the fix.
OLD_RATE = {"office": 120.0, "school": 60.0, "shop": 100.0}
OLD_FLAT_BASE, OLD_FLAT_PER_M2, OLD_FLAT_DEFAULT = 1000.0, 18.0, 85.0


def old_floor_m2(info):
    """The old floor area: footprint of all buildings x the tallest part's floors (0 for a residential plot with no
    dwellings, as the old predict_yearly)."""
    floors = max(int(info.get("floors") or 1), 1)
    use = (info.get("current_use") or "").lower()
    if (info.get("dwellings") or 0) == 0 and not (use and "residential" not in use):
        return 0.0
    return float(info["footprint_m2"]) * floors


def old_yearly_kwh(info, use_type):
    """The old predict_yearly (main 2346539e) on a cache entry -> the yearly kWh step 07 published for use_type."""
    from step05_forecast_demand.baseline_profiles import kind_from_use
    kind = kind_from_use(info.get("current_use"), None)
    kind = "shop" if kind == "home" else kind
    rate = OLD_RATE.get(kind, OLD_RATE["shop"])
    dwellings = info.get("dwellings") or 0
    floors = max(int(info.get("floors") or 1), 1)
    fp = float(info["footprint_m2"])
    if dwellings == 0:
        home, shop = 0.0, old_floor_m2(info) * rate
    else:
        shop_floors = 1 if floors >= 3 else 0
        home_m2 = fp * (floors - shop_floors)
        flat_m2 = min(max(home_m2 / dwellings if home_m2 > 0 else OLD_FLAT_DEFAULT, 30), 250)
        home, shop = dwellings * (OLD_FLAT_BASE + OLD_FLAT_PER_M2 * flat_m2), fp * shop_floors * rate
    kwh = round(home) if use_type == "home" else round(shop)
    if kwh == 0 and use_type == "home":
        # step 07 candidates.demand_for: a row with no yearly kWh is counted as one flat of 85 m2 (2,530 kWh)
        kwh = round(OLD_FLAT_BASE + OLD_FLAT_PER_M2 * OLD_FLAT_DEFAULT)
    return kwh


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _int(elem, name):
    for e in elem.iter():
        if _local(e.tag) == name and e.text and e.text.strip():
            return int(float(e.text.strip()))
    return None


def official_area(building):
    """A Building element's official area (m2): its OfficialArea value, the gross floor area if several."""
    found = []
    for oa in building.iter():
        if _local(oa.tag) != "OfficialArea":
            continue
        ref = value = None
        for e in oa.iter():
            if _local(e.tag) == "officialAreaReference":
                ref = (e.text or "").strip()
            elif _local(e.tag) == "value" and e.text and e.text.strip():
                value = float(e.text.strip())
        if value is not None:
            found.append((ref, value))
    gross = [v for r, v in found if r == "grossFloorArea"]
    return gross[0] if gross else (found[0][1] if found else None)


def measure(buildings_xml, parts_xml):
    """Catastro WFS replies (GetBuildingByParcel, GetBuildingPartByParcel) -> the plot's areas (m2)."""
    from shapely.ops import unary_union
    from step01_select_host.catastro import _polygons
    footprint = official = 0.0
    no_official = 0
    for b in ET.fromstring(buildings_xml).iter():
        if _local(b.tag) != "Building":
            continue
        polys = _polygons(b)
        footprint += unary_union(polys).area if polys else 0.0
        area = official_area(b)
        if area is None:
            no_official += 1
        else:
            official += area
    above = below = ground = 0.0
    parts = no_floors = 0
    tallest = 0
    for p in ET.fromstring(parts_xml).iter():
        if _local(p.tag) != "BuildingPart":
            continue
        parts += 1
        polys = _polygons(p)
        area = unary_union(polys).area if polys else 0.0
        up, down = _int(p, "numberOfFloorsAboveGround"), _int(p, "numberOfFloorsBelowGround")
        if up is None:
            no_floors += 1
        above += area * (up or 0)
        below += area * (down or 0)
        ground += area if (up or 0) >= 1 else 0.0
        tallest = max(tallest, up or 0)
    return {"live_footprint_m2": round(footprint, 1), "live_tallest_floors": tallest, "parts": parts,
            "parts_without_floor_count": no_floors, "per_part_m2": round(above), "ground_floor_m2": round(ground),
            "below_m2": round(below), "official_m2": round(official) if official else None,
            "buildings_without_official_area": no_official}


def fetch(refcat, tries=3):
    """The two Catastro WFS replies for a plot (the pipeline's own request, step01 catastro._wfs)."""
    from step01_select_host import catastro
    for attempt in range(tries):
        try:
            return (catastro._wfs("GetBuildingByParcel", refcat[:14]),
                    catastro._wfs("GetBuildingPartByParcel", refcat[:14]))
        except Exception as e:
            if attempt == tries - 1:
                raise
            print(f"  {refcat}: {str(e)[:60]}; trying again")
            time.sleep(3)


def case_file(prop, git_ref=None):
    path = f"UI/data/{prop}_case.json"
    if git_ref:
        text = subprocess.run(["git", "show", f"{git_ref}:{path}"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout
    else:
        text = (ROOT / path).read_text(encoding="utf-8")
    return json.loads(text)


def first_ranking(node):
    """The first community.ranking list in a case file (the website's default view; the Part D table used it)."""
    if isinstance(node, dict):
        community = node.get("community")
        if isinstance(community, dict) and isinstance(community.get("ranking"), list):
            return community["ranking"]
        values = node.values()
    elif isinstance(node, list):
        values = node
    else:
        return None
    for value in values:
        found = first_ranking(value)
        if found is not None:
            return found
    return None


def ratio(a, b):
    return round(a / b, 2) if a and b else None


def check_row(prop, row, info, live):
    old_m2 = old_floor_m2(info)
    above_official = (live["official_m2"] - live["below_m2"]) if live["official_m2"] else None
    published = row.get("demand_kwh")
    recomputed = old_yearly_kwh(info, row.get("use_type") or "home")
    r_parts, r_official = ratio(old_m2, live["per_part_m2"]), ratio(old_m2, above_official)
    flags = [name for name, r in (("C", r_parts), ("D", r_official)) if r is not None and r > FLAG]
    return {
        "property": prop, "rank": row.get("rank"), "building_id": row["building_id"], "use_type": row.get("use_type"),
        "dwellings": info.get("dwellings"), "published_kwh": published, "old_formula_kwh": recomputed,
        "A_published_is_old_formula": None if published is None else abs(published - recomputed) <= 1,
        "cache_footprint_m2": info.get("footprint_m2"), "cache_tallest_floors": info.get("floors"),
        "B_cache_is_catastro_today": (abs(float(info["footprint_m2"]) - live["live_footprint_m2"])
                                      <= 0.01 * max(live["live_footprint_m2"], 1)
                                      and int(info.get("floors") or 0) == live["live_tallest_floors"]),
        "old_m2": round(old_m2), **live, "official_minus_below_m2": above_official,
        "old_over_per_part": r_parts, "old_over_official_minus_below": r_official,
        "flags": "+".join(flags) or "-",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--top", type=int, default=5, help="partners per worked example (default 5)")
    ap.add_argument("--properties", nargs="+", default=list(PROPERTIES))
    ap.add_argument("--git-ref", help="read the published case files from this commit (default: the working tree)")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    cache = json.loads(CACHE.read_text(encoding="utf-8"))
    rows = []
    for prop in args.properties:
        ranking = first_ranking(case_file(prop, args.git_ref)) or []
        for row in ranking[:args.top]:
            bid = row["building_id"]
            if bid not in cache:
                print(f"{prop} {bid}: not in the Catastro cache, left out")
                continue
            print(f"{prop} #{row.get('rank')} {bid}: asking Catastro")
            rows.append(check_row(prop, row, cache[bid], measure(*fetch(bid))))
            time.sleep(0.5)    # be gentle with the public service

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    show = ["property", "rank", "building_id", "use_type", "published_kwh", "A_published_is_old_formula",
            "B_cache_is_catastro_today", "old_m2", "per_part_m2", "official_m2", "below_m2", "old_over_per_part",
            "old_over_official_minus_below", "flags"]
    short = {"A_published_is_old_formula": "A", "B_cache_is_catastro_today": "B", "old_over_per_part": "old/parts",
             "old_over_official_minus_below": "old/(off-below)"}
    table = [[short.get(k, k) for k in show]] + [["-" if r[k] is None else str(r[k]) for k in show] for r in rows]
    widths = [max(len(t[i]) for t in table) for i in range(len(show))]
    print()
    for t in table:
        print("  ".join(x.ljust(n) for x, n in zip(t, widths)))

    n = len(rows)
    a = sum(1 for r in rows if r["A_published_is_old_formula"])
    b = sum(1 for r in rows if r["B_cache_is_catastro_today"])
    c = sum(1 for r in rows if "C" in r["flags"])
    d = sum(1 for r in rows if "D" in r["flags"])
    both = sum(1 for r in rows if r["flags"] == "C+D")
    print(f"""
A  published kWh = the old formula on the cache:          {a} of {n}
B  cache = Catastro today (footprint, tallest floors):    {b} of {n}
C  old floor area > 1.3 x the per-part sum:                {c} of {n}
D  old floor area > 1.3 x Catastro official - below ground: {d} of {n}
   flagged by both C and D:                                {both} of {n}
Parts with no floor count: {sum(r['parts_without_floor_count'] for r in rows)}; buildings with no official area: {sum(r['buildings_without_official_area'] for r in rows)}.
The bug is real if A and B hold for (almost) every row and rows are flagged by C and D.
Saved: {out}""")


if __name__ == "__main__":
    main()
