"""Backfill each partner's yearly electricity use (demand_kwh) into the website's partner rankings (8 Dec 2026).

    python Pipeline/tools/backfill_ranking_demand.py            (from the repository root)
    python Pipeline/tools/backfill_ranking_demand.py --check    (report only, write nothing)

WHY: the Sharing tab's partner rows now say "uses X kWh of electricity a year" from community.ranking[].demand_kwh.
New runs write it (step07 fixed_shares.search_partners: the sum of that building's hourly demand). The case files
already published were made before, so this fills the field in without a rerun.

FROM: Pipeline/data/neighbours/<property>*/candidate_buildings.geojson, property yearly_kwh, for the building with
the same building_id. Every neighbours folder of a property (layouts, schedules, low/base/high) must give the same
yearly_kwh for a building (checked: the script stops if two disagree).

ONLY for case files made before 8 Dec 2026 (part E): since then step 07 writes demand_kwh itself, and partner offices'
yearly kWh differ between low / base / high, so this script would stop on them.

TO: every community.ranking[] row in UI/data/<property>_case.json, in every scenario, schedule and layout (the
whole file is walked). A row whose building is not in any neighbours folder is left without demand_kwh (the
website then leaves the phrase out) and is reported. The file is written back in its own compact format (no
spaces, UTF-8), so only the new fields change.
"""
import argparse
import glob
import json
from pathlib import Path

PROPERTIES = ("esc_pereiv", "esc_bogatell", "p180", "a160")
ROOT = Path(__file__).resolve().parents[2]
NEIGHBOURS = ROOT / "Pipeline" / "data" / "neighbours"
UI_DATA = ROOT / "UI" / "data"


def yearly_demand(prop, neighbours_dir=NEIGHBOURS):
    """{building_id: yearly_kwh} from every neighbours folder of the property; stops if two folders disagree."""
    found = {}
    files = sorted(set(glob.glob(str(neighbours_dir / f"{prop}_*" / "candidate_buildings.geojson"))
                       + glob.glob(str(neighbours_dir / f"{prop}__*" / "candidate_buildings.geojson"))))
    for f in files:
        for feature in json.loads(Path(f).read_text(encoding="utf-8"))["features"]:
            p = feature["properties"]
            bid, kwh = p.get("building_id"), p.get("yearly_kwh")
            if bid is None or kwh is None:
                continue
            kwh = round(float(kwh))
            if bid in found and found[bid] != kwh:
                raise SystemExit(f"{prop}: {bid} has yearly_kwh {found[bid]} and {kwh} in different folders ({f})")
            found[bid] = kwh
    return found, len(files)


def rankings(node):
    """Every community.ranking list in the case file (any depth)."""
    if isinstance(node, dict):
        community = node.get("community")
        if isinstance(community, dict) and isinstance(community.get("ranking"), list):
            yield community["ranking"]
        for value in node.values():
            yield from rankings(value)
    elif isinstance(node, list):
        for value in node:
            yield from rankings(value)


def backfill(case, demand):
    """Fill demand_kwh in every ranking row of one case file -> (rows filled, rows already right, missing ids)."""
    filled = same = 0
    missing = set()
    for ranking in rankings(case):
        for row in ranking:
            kwh = demand.get(row.get("building_id"))
            if kwh is None:
                missing.add(row.get("building_id"))
            elif row.get("demand_kwh") == kwh:
                same += 1
            else:
                row["demand_kwh"] = kwh
                filled += 1
    return filled, same, sorted(m for m in missing if m)


def main():
    ap = argparse.ArgumentParser(description="Backfill ranking demand_kwh into the website's case files (no rerun)")
    ap.add_argument("--check", action="store_true", help="report only, write nothing")
    ap.add_argument("--properties", nargs="+", default=list(PROPERTIES))
    args = ap.parse_args()
    for prop in args.properties:
        path = UI_DATA / f"{prop}_case.json"
        raw = path.read_text(encoding="utf-8")
        case = json.loads(raw)
        demand, folders = yearly_demand(prop)
        filled, same, missing = backfill(case, demand)
        print(f"{prop}: {folders} neighbours folders, {len(demand)} buildings; ranking rows filled {filled}, "
              f"already right {same}, buildings not found {len(missing)}{': ' + ', '.join(missing) if missing else ''}")
        if filled and not args.check:
            path.write_text(json.dumps(case, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
