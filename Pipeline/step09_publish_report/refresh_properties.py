"""Rewrite only step01.properties of UI/data/site_data.json from step 01 building records, so every worked example
gets its building card (Address in Catastro, height, roof shape) without rebuilding the rest of the page's data.

Run from Pipeline/ (12 Dec 2026, the 5 worked examples):
    python -m step09_publish_report.refresh_properties ^
        --property cep9=data\\host\\cep9_yellow.json --property a160=examples\\a160_building.json ^
        --property esc_pereiv=data\\step01\\esc_pereiv_building.json ^
        --property esc_bogatell=data\\step01\\esc_bogatell_building.json --property p180=data\\step01\\p180_building.json

The records come from python -m step01_select_host.find_building "<address>, Barcelona" --laz-dir data\\lidar --out <file>.
Same record shape as export_site_data.py (read_properties / property_records); the id is the building's id in
UI/data/buildings.json. "analysed" stays on the building the page's case is about (meta.refcat).
"""
import argparse
import json
from pathlib import Path

from .export_site_data import property_records, read_properties


def refresh(specs, site="../UI/data/site_data.json"):
    p = Path(site)
    data = json.loads(p.read_text(encoding="utf-8"))
    data["step01"]["properties"] = property_records(read_properties(specs), data["meta"]["refcat"])
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(data["step01"]["properties"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--property", action="append", required=True, help="id=path of a step 01 building.json; repeat it")
    ap.add_argument("--site", default="../UI/data/site_data.json")
    a = ap.parse_args()
    print(refresh(a.property, a.site), "properties written to", a.site)


if __name__ == "__main__":
    main()
