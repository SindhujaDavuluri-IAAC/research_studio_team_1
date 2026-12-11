"""Add the South panel-orientation layouts to a building's owner-view file (UI/data/<id>_owner.json), 7 Dec 2026.

    python -m step09_publish_report.add_south --id esc_pereiv --south-yield data/pv/esc_pereiv_blocks_south_yield.json
    python -m step09_publish_report.add_south --id cep9 --south-yield data/pv/cep9_institut_blocks_south_yield.json --what-if

The South option is worked out for the five worked examples only (step 03 shade_yield --south-tilts): rows facing the
southern side of the building with more energy, at the tilt (5-35 deg) that gives the most energy. Its layouts are added next to the
East-West ones under layouts["<W>_<option>_south"] (the same fields, plus orientation, tilt_deg and tilt_table), and a
"south" block holds the chosen tilt per panel type. Nothing else in the file changes, so it runs after
export_owner_data (which rewrites the file) and on CEP9's published file alike. --what-if marks CEP9: its real plant is
East-West, South is a what-if on the same roof area.
"""
import argparse
import json
from pathlib import Path

from .export_owner_data import WEB, owner_map, roof_section

SUFFIX = "_south"
WHAT_IF_NOTE = "What-if: the real plant is East-West; South is modelled on the same roof area."


def south_layouts(south_yield):
    """{"<W>_<option>_south": owner-view layout} from a step 03 --south-tilts yield file."""
    lays = owner_map(roof_section(south_yield))["layouts"]
    for v in lays.values():     # every South panel faces the same way: no second "half" as in East-West pairs
        for f in v["geojson"]["features"]:
            f["properties"]["half"] = 0
    return {f"{k}{SUFFIX}": {**v, "orientation": "south"} for k, v in lays.items()}


def add_south(owner_path, south_yield, what_if=False):
    m = json.loads(Path(owner_path).read_text(encoding="utf-8"))
    y = json.loads(Path(south_yield).read_text(encoding="utf-8"))
    o = y.get("orientation") or {}
    if not o.get("south"):
        raise SystemExit(f"{south_yield} is not a South run (step 03 --south-tilts)")
    m["layouts"] = {**{k: v for k, v in m.get("layouts", {}).items() if not k.endswith(SUFFIX)},
                    **south_layouts(south_yield)}
    m["south"] = {"tilt_by_wp": {str(k): v for k, v in (o.get("tilt_by_wp") or {}).items()},
                  "tilts_tried": o.get("tilts_tried"), "azimuth_deg": o.get("azimuth_deg"),
                  "source": str(south_yield).replace("\\", "/"), "what_if": bool(what_if),
                  **({"note": WHAT_IF_NOTE} if what_if else {})}
    Path(owner_path).write_text(json.dumps(m, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description="Add the South layouts to UI/data/<id>_owner.json")
    ap.add_argument("--id", required=True)
    ap.add_argument("--south-yield", required=True, help="step 03 shade_yield --south-tilts <out>_yield.json")
    ap.add_argument("--what-if", action="store_true", help="CEP9: the real plant is East-West, South is a what-if")
    ap.add_argument("--web-data", default=str(WEB))
    a = ap.parse_args(argv)
    m = add_south(Path(a.web_data) / f"{a.id}_owner.json", a.south_yield, a.what_if)
    print(f"{a.id}: South layouts {sorted(k for k in m['layouts'] if k.endswith(SUFFIX))}, tilt {m['south']['tilt_by_wp']}")


if __name__ == "__main__":
    main()
