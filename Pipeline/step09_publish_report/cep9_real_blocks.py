"""Step 09: CEP9's real plant is 108 panels in blocks B, C and D (team decision, Breno, 4 Dec 2026).

    py -m step09_publish_report.cep9_real_blocks

Block A (22 panels, top corner of the Institut roof) is visible on the aerial photo but is "Not in use / not counted
in the 108" (ASSUMPTION: likely a separate or inactive system). No more follow-up with CEP9 is planned. Inputs:
examples/cep9_actual.json and data/roof/cep9_real_blocks_reference.geojson ("in_use": false on block A).

This refreshes only the real-plant fields of the two CEP9 website files, from the same functions the full export
uses (export_site_data.actual_variant, export_owner_data.owner_map), and drops the "waiting on CEP9's count"
wording. The real numbers (108 panels, 58.32 kWp, 73,750 kWh/yr, the 30/13/13/14/30 shares) and every other field
stay as they are. New fields only, nothing renamed or removed (the website is edited in parallel):

  site_data.json  roof.variants[actual]: blocks_not_in_use; traced[].in_use, traced[].block, traced[].note;
                  warnings (from examples/cep9_site_text.json, 12 Dec 2026); roof.below_note removed (12 Dec 2026);
                  facts.usable_m2 = roof.usable_m2 (12 Dec 2026); compare_note from cep9_site_text.json, per-home
                  figures from agreed.per_building.homes_30 (12 Dec 2026); kind_label / kind_note on members whose
                  shown type differs from their use_type (the fire station, 12 Dec 2026); reported (CEP9's own
                  figures for the Research page, 12 Dec 2026)
  cep9_owner.json real.blocks_not_in_use; real.outline features: in_use, note
"""
import json
from pathlib import Path

from .export_owner_data import owner_map
from .export_site_data import actual_variant, fill_compare_note

HERE = Path(__file__).resolve().parents[1]
ACTUAL = HERE / "examples" / "cep9_actual.json"
WEB = HERE.parent / "UI" / "data"
REAL_KEYS = ("blocks", "blocks_not_in_use", "traced", "traced_by", "model_panels_on_blocks", "model_kwh_per_kwp",
             "model_yearly_kwh")
PROPERTY_FILES = ("a160_building.json",)   # step 01 records shown on the Research page (export_site_data --property)
NOT_IN_USE_LABEL = "Not in use / not counted in the 108"

# the old wording that read 130 as a possible installed count, or waited on CEP9 to confirm it -> the new wording
TEXT = {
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
    # 12 Dec 2026: the Overview boxes come from examples/cep9_site_text.json "warnings" (they were --warning arguments
    # of export_site_data that no file kept). The "money still uses the old 85-panel run" box and roof.below_note are
    # gone: the money sections use the East-West rerun on the real 108 panels (8 Dec 2026).
    site["warnings"] = text["warnings"]
    site["roof"].pop("below_note", None)
    # 12 Dec 2026: the Overview's usable roof is the current roof run's (roof.usable_m2, block-first LiDAR run), not
    # the old step 02 south-row run (577.2 m2)
    # 12 Dec 2026: the property records' check results, from the --property files export_site_data read (A160: its
    # roof passed with the worked-example run, so the step 01 "not flat" warning is gone and roof_check is shown)
    for name in PROPERTY_FILES:
        rec = json.loads((HERE / "examples" / name).read_text(encoding="utf-8"))
        for prop in site.get("step01", {}).get("properties", []):
            if prop.get("refcat") == rec.get("refcat"):
                for k in ("warnings", "roof_check"):
                    if k in rec:
                        prop[k] = rec[k]
    # 12 Dec 2026: a member's building type as the website shows it (the fire station's use_type "shop" stays: it
    # picks the day shape), in every list that carries the member
    labels = text.get("kind_labels", {})
    lists = [site.get("buildings", []), site.get("candidates", [])] + \
        [m.get("candidates", []) for m in (site.get("match") or {}).values()]
    for rows in lists:
        for r in rows:
            extra = labels.get(r.get("id") or r.get("building_id"))
            if extra:
                r.update(extra)
    # 12 Dec 2026: CEP9's reported figures, shown first in every CEP9 section of the Research page
    site["reported"] = text["reported"]
    # 12 Dec 2026: the reality-check sentence, its per-home figures read from agreed.per_building.homes_30
    site["compare_note"] = fill_compare_note(text["compare_note"], site.get("agreed"))
    site["facts"]["usable_m2"] = {**site["facts"]["usable_m2"], "v": site["roof"]["usable_m2"],
                                  "note": "step 02, block-first East-West rules"}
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
