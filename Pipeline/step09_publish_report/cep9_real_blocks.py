"""Step 09: CEP9's real plant is 108 panels in blocks B, C and D (team decision, Breno, 4 Dec 2026).

    py -m step09_publish_report.cep9_real_blocks

Block A (22 panels, top corner of the Institut roof) is visible on the aerial photo but is "Not in use / not counted
in the 108" (ASSUMPTION: likely a separate or inactive system). No more follow-up with CEP9 is planned. Inputs:
examples/cep9_actual.json and data/roof/cep9_real_blocks_reference.geojson ("in_use": false on block A).

This refreshes only the real-plant fields of the two CEP9 website files, from the same functions the full export
uses (export_site_data.actual_variant, export_owner_data.owner_map), and drops the "waiting on CEP9's count"
wording. The real numbers (108 panels, 58.32 kWp, 73,750 kWh/yr, the 30/13/13/14/30 shares) and every other field
stay as they are. New fields only, nothing renamed or removed (the website is edited in parallel):

  site_data.json  roof.variants[actual]: blocks_not_in_use; traced[].in_use, traced[].block, traced[].note
  cep9_owner.json real.blocks_not_in_use; real.outline features: in_use, note
"""
import json
from pathlib import Path

from .export_owner_data import owner_map
from .export_site_data import actual_variant

HERE = Path(__file__).resolve().parents[1]
ACTUAL = HERE / "examples" / "cep9_actual.json"
WEB = HERE.parent / "UI" / "data"
REAL_KEYS = ("blocks", "blocks_not_in_use", "traced", "traced_by", "model_panels_on_blocks", "model_kwh_per_kwp",
             "model_yearly_kwh")
NOT_IN_USE_LABEL = "Not in use / not counted in the 108"

# the old wording that read 130 as a possible installed count, or waited on CEP9 to confirm it -> the new wording
TEXT = {
    ("warnings", 2, "text"): "The money sections still use the old run: our south-facing layout (85 panels) x 108/85 "
        "(ASSUMPTION: same yield per panel), 58.32 kWp, 77,404 kWh a year against 73,750 reported (+5.0%). The roof "
        "section above already uses the block-first East-West rules (rerun 10 Dec 2026): 138 panels in 5 neat blocks, "
        "against the real 108 panels in 3 blocks (B, C and D).",
    ("warnings", 2, "next"): "Rerun steps 04-08 with the East-West layout on the real 108-panel plant (blocks B, C and D).",
    ("roof", "below_note"): "This roof section uses the block-first layout rules of 30 Nov 2026 (East-West pairs, from "
        "the LiDAR alone). The sections below (spare power, neighbours, battery, money) still use the old run: 85 "
        "south-facing panels scaled to the real 108 (58.32 kWp).",
    ("roof", "rule_change", "note"): "All rows: East-West pairs at 10 degrees along the building's long axis, 540 W "
        "CEP9 panels, roof treated as empty, no CEP9-only setting. The neat rules were tuned on this roof against the "
        "real plant in two rounds (step 03 README). Blue outlines: the real plant, 108 panels in blocks B, C and D; "
        "grey: block A, visible on the photo but not in use and not counted in the 108 (ASSUMPTION). Neat blocks "
        "now (10 Dec 2026, one axis per building part): 138 panels in 5 blocks, IoU 0.48 with the photo blocks (block A "
        "included; 0.54 on 30 Nov); 40 of them sit where the photo shows no panels (mostly a 6th pair row on the big "
        "block, a block by the north-east plant room and a strip along the top edge). A160 is the independent test.",
    # a sources row is found by its first words (8 Dec 2026: fixed indices broke when SOURCES.md grew)
    ("sources_row", "Real CEP9 panel blocks"): "Real CEP9 panel blocks (answer key, scoring only): D 7 × 5 pairs = 70, C 7 × 2 "
        "= 28, B 5 × 1 = 10; total 108, the reported count. Block A (2 × 5 + 1 extra pair = 22) is visible on the "
        "photo but not in use and not counted (ASSUMPTION, 4 Dec 2026)",
    ("text", "small_print"): None,      # from examples/cep9_site_text.json (edited there)
}


def _set(d, path, value):
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value


def refresh_site(site, actual):
    """site_data.json dict -> the same dict with the real-plant fields and the wording above updated (in place)."""
    variants = site["roof"]["variants"]
    i = next(k for k, v in enumerate(variants) if v.get("actual"))
    new = actual_variant(actual, [v for v in variants if not v.get("actual")])
    for k in REAL_KEYS:
        variants[i][k] = new[k]
    text = json.loads((HERE / "examples" / "cep9_site_text.json").read_text(encoding="utf-8"))
    for path, value in TEXT.items():
        if path[0] == "sources_row":
            for sec in site.get("sources", []):
                for row in sec.get("rows", []):
                    if row and str(row[0]).startswith(path[1]):
                        row[0] = value
            continue
        _set(site, path, text[path[-1]] if value is None else value)
    return site


def refresh_owner(owner, site):
    """cep9_owner.json dict -> only its "real" block rebuilt from the site's roof (in place)."""
    owner["real"] = owner_map(site["roof"])["real"]
    return owner


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main(web=WEB, actual=ACTUAL):
    web = Path(web)
    a = json.loads(Path(actual).read_text(encoding="utf-8"))
    site = refresh_site(json.loads((web / "site_data.json").read_text(encoding="utf-8")), a)
    _write(web / "site_data.json", site)
    owner_path = web / "cep9_owner.json"
    _write(owner_path, refresh_owner(json.loads(owner_path.read_text(encoding="utf-8")), site))
    used = sum(b["panels_estimate"] for b in a["blocks"] if b.get("in_use", True))
    print(f"CEP9 real plant: {a['panels']} panels ({used} traced in the blocks in use); "
          f"block A marked '{NOT_IN_USE_LABEL}'")


if __name__ == "__main__":
    main()
