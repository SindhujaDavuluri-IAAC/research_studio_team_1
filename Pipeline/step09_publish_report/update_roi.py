"""Step 09: refresh the website's sharing and investment data for one case, without the long export.

Two ways to run it:

1. A case already in site_data.json (CEP9): replace only its ROI block, and add its page text.

    python -m step09_publish_report.update_roi --name cep9 --text examples\\cep9_site_text.json

   Replaces the "roi" block with data/roi/<name>_legal, <name>_legal_fee0 and <name>_wired (the same
   folders export_site_data reads), sets "roi_allocation_verified" and, with --text, the "text" block
   (the case's wording for the owner view). Everything else in site_data.json stays as it is.

2. A case with demand scenarios (A160, 2 Dec 2026): write UI/data/<case>_case.json.

    python -m step09_publish_report.update_roi --case a160 --scenarios low base high --default-scenario base ^
        --building a160 --text examples\\a160_site_text.json

   For each scenario s it reads (all written by steps 04-08 for that scenario):
     data/host/<case>_<s>/host_summary.json                  self-use and spare solar (step 04)
     data/neighbours/<case>_<s>/candidate_buildings.geojson  the members (step 07 candidates)
     data/sharing/<case>_<s>_fixed/fixed_share_summary.json  the legal route's fixed shares (step 07)
     data/sharing/<case>_<s>/battery_agent_summary.json      best possible matching (step 07)
     data/roi/<case>_<s>_<run>/roi_summary.json              the 25-year return per route (step 08)
   and sets the building's "full" in UI/data/buildings.json to the new file, so the owner view
   opens its Sharing and Investment tabs.

roi_allocation_verified is true only when every run's option B uses the sharing its route allows:
legal = fixed shares (sourced, or the labelled host-first ASSUMPTION), wired = the battery agent.
The owner view hides the investment tab when it is false.

Owner schedules and hourly coefficients (4 Dec 2026), new fields only (nothing renamed or removed):
  --schedules typical closed_weekends --default-schedule closed_weekends
     the top-level blocks are the DEFAULT schedule's folders (<case><suffix>_<s>: "" typical, "__closed" closed at
     weekends); "schedules" lists each one {label, case, default} and the other schedules' own scenarios, members
     and layouts, for the website's schedule switch.
  each scenario block gets "agreed_hourly" (data/sharing/<case>_<s>_hourly: the hourly-coefficient result, same
     fields as "agreed" plus the coefficient table) and the roi run "legal_hourly"; the base scenario's table is
     copied to UI/data/coefficients/<case>_hourly_coefficients.csv (our proposed table; the distributor's .txt
     format is not written).
"""
import argparse
import json
import shutil
from pathlib import Path

from step09_publish_report.export_site_data import ROI_RUNS, fact, roi_allocation_verified, roi_runs, roi_sharing_check
CASE_ROI_RUNS = ("legal", "legal_fee0") + tuple(k for k in ROI_RUNS if k != "legal")
from step02_pv_capacity.roof_source import NOTE as ROOF_NOTE, NOTE_CHECK
from step05_forecast_demand.owner_schedule import DEFAULT_SCHEDULE, SCHEDULES

SCHEDULE_SUFFIX = {"typical": "", "closed_weekends": "__closed"}     # the same folders as run_all_properties.py

WEB_DATA = Path(__file__).resolve().parents[2] / "UI" / "data"
SITE_DATA = WEB_DATA / "site_data.json"
TEXT_KEYS = ("case_heading", "shares_label", "sharing_copy", "members_note", "small_print", "kwp_label",
             "invest_note", "scenario_note", "host_label", "host_kind")


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def read_text(path):
    """The case's page wording (a small JSON file kept next to the case's inputs). Unknown keys are refused,
    so a typo can't silently drop a sentence."""
    if not path:
        return None
    text = _read(path)
    # 12 Dec 2026: "warnings" (the Research page's Overview boxes) lives in the same file but is written to
    # site_data.json warnings by cep9_real_blocks.py, not into "text"
    # (and "compare_note", written to site_data.json compare_note by the same script)
    skip = {"_comment", "_comment_warnings", "warnings", "compare_note", "_comment_compare_note", "kind_labels",
            "_comment_kind_labels", "reported", "_comment_reported"}
    extra = set(text) - set(TEXT_KEYS) - skip
    if extra:
        raise SystemExit(f"{path}: unknown text keys {sorted(extra)}; allowed {TEXT_KEYS}")
    return {k: v for k, v in text.items() if k not in skip}


def update_roi(name, data_dir="data", site_data=SITE_DATA, roi_dirs=None, text=None):
    """-> (runs written, verified). Raises if no ROI folder is found, so a typo can't empty the section."""
    site_data = Path(site_data)
    roi = roi_runs(roi_dirs or [Path(data_dir) / "roi" / f"{name}_{k}" for k in ROI_RUNS], name)
    if not roi:
        raise SystemExit(f"no roi_summary.json in {data_dir}/roi/{name}_<run> for runs {ROI_RUNS}")
    data = _read(site_data)
    data["roi"] = roi
    data["roi_allocation_verified"] = roi_allocation_verified(roi)
    # hourly coefficients as a "What if" (CEP9, 4 Dec 2026): the sharing result and the table, new fields only
    hourly = Path(data_dir) / "sharing" / f"{name}_hourly" / "fixed_share_summary.json"
    if "legal_hourly" in roi and hourly.exists():
        data["agreed_hourly"] = agreed_block(_read(hourly))
        src = hourly.parent / "hourly_coefficients.csv"
        if src.exists():
            dest = site_data.parent / "coefficients" / f"{name}_hourly_coefficients.csv"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            data["agreed_hourly"]["csv"] = f"data/coefficients/{dest.name}"
    if text:
        data["text"] = text
    data["roi_sharing_check"] = roi_sharing_check(data)    # 8 Dec 2026: ROI kWh against the sharing results
    _write(site_data, data)
    return sorted(roi), data["roi_allocation_verified"]


USE_WORD = {"home": "Homes", "office": "Offices", "school": "School", "shop": "Shops", "hotel": "Hotel"}


def _lonlat(geom):
    """(lon, lat) of a candidate: a Point is already lon/lat (A160's list); a Catastro polygon is EPSG:25831
    (step 07 candidates) and gives a point inside it. None when there is no geometry."""
    if not geom or not geom.get("coordinates"):
        return None
    if geom["type"] == "Point":
        return geom["coordinates"][:2]
    from pyproj import Transformer
    from shapely.geometry import shape
    p = shape(geom).representative_point()
    return Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform(p.x, p.y)


def members(geojson, host_label, host_kind, keep):
    """The members as the owner view lists them: host first, then the guests that share the solar (keep).
    Until 3 Dec 2026 only Point features were read, so Catastro polygons (every run_all_properties case) gave
    the host alone."""
    out = [{"id": "host", "label": host_label, "kind": host_kind, "distance_m": 0, "distance_label": "host"}]
    for f in _read(geojson)["features"]:
        p = f["properties"]
        if p["building_id"] not in keep:
            continue
        ll = _lonlat(f["geometry"])
        private = str(p.get("location_private") or "").lower() in ("yes", "true", "1")
        # a Catastro guest has no name: its use and plot reference instead (e.g. "Homes · plot 3342325DF3834C")
        label = p.get("name") or (f"{USE_WORD.get(p.get('use_type'), str(p.get('use_type') or 'Building').capitalize())} · "
                                  f"plot {p['building_id']}" if p.get("use_type") else p["building_id"].replace("_", " "))
        out.append({"id": p["building_id"], "label": label,
                    "kind": p["use_type"], "distance_m": None if private else p["distance_m"],
                    "distance_label": "location private" if private else f"{p['distance_m']:,} m",
                    "dwellings": int(p["dwellings"]) if str(p.get("dwellings") or "").strip() else None, "source": p.get("demand_source"),
                    # plot position for the owner view's sharing map (left out when the location is private)
                    **({} if private or ll is None else {"lon": round(ll[0], 6), "lat": round(ll[1], 6)})})
    return out


def guests_summary(case, s, data_dir, agreed, spare_kwh):
    """The Sharing tab's line (legal route, fixed shares): buildings found within 100 m (every candidate step 07
    listed), how many share, the guests' kWh, and how much of the host's spare solar (step 04) is no longer sent
    to the grid. kept_share = (spare - left) / spare."""
    gj = Path(data_dir) / "neighbours" / f"{case}_{s}" / "candidate_buildings.geojson"
    if not gj.exists():   # an hourly-only run (South, 8 Dec 2026): the legal route's candidates within 100 m
        gj = Path(data_dir) / "neighbours" / f"{case}_base_legal" / "candidate_buildings.geojson"
    found = len(_read(gj)["features"]) if gj.exists() else None
    per = agreed["per_building"]
    taken = sum(m.get("used_kwh") or 0 for k, m in per.items() if k != "host")
    left = agreed["to_grid_kwh"]
    return {"found_100m": found, "sharing": len([k for k in per if k != "host"]), "taken_kwh": round(taken),
            "surplus_kwh": round(spare_kwh), "left_kwh": round(left),
            "kept_share": round((spare_kwh - left) / spare_kwh, 3) if spare_kwh > 0 else None}


def agreed_block(fixed):
    """A fixed_share_summary.json -> the website's "agreed" block (fixed shares or hourly coefficients)."""
    typ = fixed["price_years"]["typical"]["without_battery"]
    out = {"generated_kwh": typ["generated_kwh"], "used_kwh": typ["used_by_buildings_kwh"],
           "to_grid_kwh": typ["generated_kwh"] - typ["used_by_buildings_kwh"], "used_share": typ["used_share"],
           "guest_price_share_of_grid": fixed["guest_price_share_of_grid"],
           "allocation_method": fixed["allocation_method"], "share_rule": fixed.get("share_rule"),
           "shares_source": fixed["shares_source"], "shares_frozen_from": fixed.get("shares_frozen_from"),
           "per_building": typ["per_building"]}
    if fixed.get("coefficients"):
        out["coefficients"] = fixed["coefficients"]
    if fixed.get("community"):        # ranked neighbours, top-N communities and the default N (4 Dec 2026)
        out["community"] = fixed["community"]
    if fixed.get("partner_subsets"):  # every subset of the top partners (7 Dec 2026): the website's "remove a partner"
        out["partner_subsets"] = slim_subsets(fixed["partner_subsets"])
    return out


SUBSET_TOTALS = ("n", "shared_kwh", "host_used_kwh", "to_grid_kwh", "used_share", "guests_saving_eur")


def slim_subsets(ps):
    """7 Dec 2026: the website shows at most the 5 listed partners, so each published subset keeps only its totals
    (n = guests in it, the fixed route's other members included) and the per_building rows of the host and the
    listed partners. The full rows stay in step 07's partner_subsets.json."""
    keep = {"host", *ps.get("top", [])}
    subs = {k: {**{f: v[f] for f in SUBSET_TOTALS if f in v},
                "per_building": {i: r for i, r in (v.get("per_building") or {}).items() if i in keep}}
            for k, v in (ps.get("subsets") or {}).items()}
    return {**ps, "subsets": subs}


def scenario_block(case, s, data_dir, kwp):
    """One demand scenario: the fixed-share result (legal route), the facts the sharing tab shows and the ROI."""
    d = Path(data_dir)
    hs = _read(d / "host" / f"{case}_{s}" / "host_summary.json")
    fixed_path = d / "sharing" / f"{case}_{s}_fixed" / "fixed_share_summary.json"
    hourly_path = d / "sharing" / f"{case}_{s}_hourly" / "fixed_share_summary.json"
    agent_path = d / "sharing" / f"{case}_{s}" / "battery_agent_summary.json"
    # South layouts (8 Dec 2026) run the hourly-coefficient route only: no fixed shares, no wired agent. Their block
    # has agreed_hourly / guests_hourly and routes_run ["legal_hourly"], and no "agreed" (fixed-route) block
    hourly_only = not fixed_path.exists() and hourly_path.exists()
    agreed = None if hourly_only else agreed_block(_read(fixed_path))
    agent = _read(agent_path) if agent_path.exists() or not hourly_only else None
    hourly = agreed_block(_read(hourly_path)) if hourly_path.exists() else None
    facts = {"host_self_share": fact(hs["self_consumption_ratio"], "modelled", "step 04"),
             "surplus_kwh": fact(hs["surplus_kwh"], "modelled", "step 04", "kWh/yr"),
             "surplus_weekend_kwh": fact(hs["surplus_weekend_kwh"], "modelled", "step 04", "kWh/yr"),
             **({"shared_used_share": fact(agent["price_years"]["typical"]["without_battery"]["used_share"],
                                           "modelled", "step 07")} if agent else {}),
             "host_use_kwh": fact(hs["host_demand_kwh"], "assumption", "step 05", "kWh/yr", hs["demand_source"]),
             "kwp": fact(kwp, "assumption", "step 03", "kWp", "hypothetical")}
    # 8 Dec 2026: an older case's legal_fee0 folder is kept when it exists, so its case file keeps the field
    # (UI fields are never removed); legal_fee0 = legal since 4 Dec 2026 (no manager fee by default)
    roi = drop_stale_fee0(roi_runs([d / "roi" / f"{case}_{s}_{k}" for k in CASE_ROI_RUNS], f"{case}_{s}"), f"{case}_{s}")
    if not roi:
        raise SystemExit(f"no roi_summary.json in {d}/roi/{case}_{s}_<run> for runs {ROI_RUNS}")
    return {**({"agreed": agreed, "guests": guests_summary(case, s, data_dir, agreed, hs["surplus_kwh"])} if agreed else
               {"routes_run": ["legal_hourly"]}),
            "facts": facts, "roi": roi, "roi_allocation_verified": roi_allocation_verified(roi),
            **({"agreed_hourly": hourly, "guests_hourly": guests_summary(case, s, data_dir, hourly, hs["surplus_kwh"])}
               if hourly else {}),
            "demand_source": hs["demand_source"], "roof_source": hs.get("roof_source") or "lidar"}


def drop_stale_fee0(roi, tag):
    """The ROI runs without legal_fee0 when it no longer equals legal (10 Dec 2026). Nothing reruns a legal_fee0 folder,
    so after a rerun it still holds the old panels' money, and the website's "Legal, fixed" button would show that."""
    if "legal" in roi and "legal_fee0" in roi:
        a, b = roi["legal"]["options"], roi["legal_fee0"]["options"]
        if set(a) != set(b) or any(abs(a[k]["npv_eur"] - b[k]["npv_eur"]) > 1 for k in a):
            print(f"{tag}: legal_fee0 on disk is an older run than legal, left out of the case file")
            return {k: v for k, v in roi.items() if k != "legal_fee0"}
    return roi


def case_blocks(case, scenarios, default, text, data_dir):
    """-> (scenario blocks, members, kWp) of one set of step 04-08 folders (one layout)."""
    blocks = {}
    kwp = None
    for s in scenarios:
        roi_kwp = {r["kwp"] for r in roi_runs([Path(data_dir) / "roi" / f"{case}_{s}_{k}" for k in ROI_RUNS],
                                             f"{case}_{s}").values()}
        if len(roi_kwp) != 1 or (kwp is not None and roi_kwp != {kwp}):
            raise SystemExit(f"the ROI runs of {case} must share one kWp; found {sorted(roi_kwp)} in {s}")
        kwp = roi_kwp.pop()
        blocks[s] = scenario_block(case, s, data_dir, kwp)
    gj = Path(data_dir) / "neighbours" / f"{case}_{default}" / "candidate_buildings.geojson"
    if not gj.exists():   # hourly-only (South): the legal route's candidates
        gj = Path(data_dir) / "neighbours" / f"{case}_base_legal" / "candidate_buildings.geojson"
    first = blocks[default].get("agreed") or blocks[default]["agreed_hourly"]
    buildings = members(gj, (text or {}).get("host_label", "Host"), (text or {}).get("host_kind", "office"),
                        first["per_building"])
    return blocks, buildings, kwp


def case_view(case, scenarios, default, text, data_dir, layouts, web_data):
    """One schedule's blocks: {scenarios, buildings, kwp, shares_same_in_every_scenario, layouts?}.
    Copies each run's base hourly-coefficient table to <web_data>/coefficients/ (a link in agreed_hourly.csv)."""
    blocks, buildings, kwp = case_blocks(case, scenarios, default, text, data_dir)
    shares = {s: {k: v["share"] for k, v in b["agreed"]["per_building"].items()} for s, b in blocks.items()}
    view = {"buildings": buildings, "shares_same_in_every_scenario": all(v == shares[default] for v in shares.values()),
            "scenarios": blocks, "kwp": kwp}
    _export_coefficients(case, blocks, data_dir, web_data)
    if layouts:
        # Panel orientation (7 Dec 2026): layout_order stays the East-West layouts; the South ones ("<W>_<option>_south",
        # worked examples only) are listed in layout_order_south, every layout's blocks are under layouts as before
        view["layout_order"] = [k for k in layouts if not k.endswith("_south")]
        if any(k.endswith("_south") for k in layouts):
            view["layout_order_south"] = [k for k in layouts if k.endswith("_south")]
        view["layouts"] = {}
        for key, tag in layouts.items():
            if not tag:
                view["layouts"][key] = {"fits": False}
                continue
            if not any((Path(data_dir) / "roi" / f"{tag}_{default}_{r}" / "roi_summary.json").exists() for r in ROI_RUNS):
                # not run for this schedule (South: "closed at weekends" only, 8 Dec 2026): listed, never filled in
                view["layouts"][key] = {"fits": True, "case": tag, "not_run": True}
                continue
            if tag == case:      # the case's own layout: its blocks are the top-level ones (not stored twice)
                view["layouts"][key] = {"fits": True, "case": tag, "kwp": kwp, "main": True}
                continue
            b2, m2, k2 = case_blocks(tag, scenarios, default, text, data_dir)
            _export_coefficients(tag, b2, data_dir, web_data)
            view["layouts"][key] = {"fits": True, "case": tag, "kwp": k2, "buildings": m2, "scenarios": b2}
    return view


def _export_coefficients(case, blocks, data_dir, web_data):
    """data/sharing/<case>_base_hourly/hourly_coefficients.csv -> <web_data>/coefficients/<case>_hourly_coefficients.csv;
    every scenario's agreed_hourly gets the link (low and high reuse the base table, frozen)."""
    src = Path(data_dir) / "sharing" / f"{case}_base_hourly" / "hourly_coefficients.csv"
    if not src.exists():
        return
    dest = Path(web_data) / "coefficients" / f"{case}_hourly_coefficients.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    for b in blocks.values():
        if b.get("agreed_hourly"):
            b["agreed_hourly"]["csv"] = f"data/coefficients/{dest.name}"


def write_case(case, scenarios, default, text, data_dir="data", web_data=WEB_DATA, building=None, layouts=None,
               default_conn=None, schedules=None, default_schedule=None):
    """Write <web_data>/<case>_case.json and point the building's "full" at it. -> (path, {scenario: verified}).
    layouts: {key: folder name, or '' when the layout does not fit}: each layout's own sharing and investment
    (the Roof tab's layout switch picks one); the top-level blocks stay the case's own (main) layout.
    default_conn: the route the Investment tab opens on (legal_fee0 for municipal buildings, 3 Dec 2026)."""
    if default not in scenarios:
        raise SystemExit(f"--default-scenario {default} is not one of {scenarios}")
    web_data = Path(web_data)
    schedules = list(schedules or [])
    if default_schedule and default_schedule not in schedules:
        raise SystemExit(f"--default-schedule {default_schedule} is not one of {schedules}")
    default_schedule = default_schedule or (schedules[0] if schedules else None)
    suf = SCHEDULE_SUFFIX[default_schedule] if default_schedule else ""

    def with_suffix(lay, sx):
        return {k: (t + sx if t else t) for k, t in lay.items()} if lay else None

    view = case_view(case + suf, scenarios, default, text, data_dir, with_suffix(layouts, suf), web_data)
    blocks, kwp = view["scenarios"], view["kwp"]
    out = {"case": case, "text": text or {}, "default_scenario": default, "scenario_order": list(scenarios),
           "buildings": view["buildings"],
           "shares_same_in_every_scenario": view["shares_same_in_every_scenario"],
           "scenarios": blocks}
    if schedules:
        out["default_schedule"] = default_schedule
        out["schedule_order"] = schedules
        out["schedules"] = {}
        for sch in schedules:
            entry = {"label": SCHEDULES[sch]["label"], "case": case + SCHEDULE_SUFFIX[sch], "default": sch == default_schedule}
            if sch != default_schedule:
                entry.update(case_view(case + SCHEDULE_SUFFIX[sch], scenarios, default, text, data_dir,
                                       with_suffix(layouts, SCHEDULE_SUFFIX[sch]), web_data))
            out["schedules"][sch] = entry
    # lidar / pvgis_only: one PVGIS-only scenario makes the case PVGIS-only (the website's asterisk and note)
    if default_conn:
        out["default_conn"] = default_conn
    if layouts:
        out["layout_order"] = view["layout_order"]
        if view.get("layout_order_south"):
            out["layout_order_south"] = view["layout_order_south"]
        out["layouts"] = view["layouts"]
    out["roof_source"] = "pvgis_only" if any(b["roof_source"] == "pvgis_only" for b in blocks.values()) else "lidar"
    if out["roof_source"] == "pvgis_only":
        out["roof_source_note"] = f"{ROOF_NOTE} {NOTE_CHECK}"
    path = web_data / f"{case}_case.json"
    _write(path, out)
    if building:
        bpath = web_data / "buildings.json"
        b = _read(bpath)
        hit = [x for x in b["buildings"] if x["id"] == building]
        if not hit:
            raise SystemExit(f"{building} is not in {bpath}")
        hit[0]["full"] = path.name
        bpath.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")   # same layout as export_owner_data
    return path, {s: blk["roi_allocation_verified"] for s, blk in blocks.items()}


def main():
    ap = argparse.ArgumentParser(description="Step 09: refresh the website's sharing and investment data")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--name", help="a case already in site_data.json (only its ROI and text are replaced)")
    who.add_argument("--case", help="a case with demand scenarios: writes UI/data/<case>_case.json")
    ap.add_argument("--scenarios", nargs="+", default=["low", "base", "high"])
    ap.add_argument("--default-scenario", default="base")
    ap.add_argument("--building", help="the id in UI/data/buildings.json whose 'full' becomes the case file")
    ap.add_argument("--text", help="the case's page wording, e.g. examples\\a160_site_text.json")
    ap.add_argument("--layout", action="append", default=[],
                    help="(--case) KEY=FOLDER of one layout's step 04-08 runs, e.g. 540_max=esc_pereiv__540_max; "
                         "KEY= (empty) = the layout does not fit. Repeat it")
    ap.add_argument("--schedules", nargs="+", choices=list(SCHEDULE_SUFFIX), default=[],
                    help="(--case) owner schedules run (step05 owner_schedule.py); default: none (the folders as named)")
    ap.add_argument("--default-schedule", choices=list(SCHEDULE_SUFFIX),
                    help=f"(--case) the schedule the website opens on (4 Dec 2026: {DEFAULT_SCHEDULE})")
    ap.add_argument("--default-conn", choices=["legal", "legal_fee0", "wired", "legal_hourly"],
                    help="(--case) the route the Investment tab opens on")
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--site-data", default=str(SITE_DATA))
    ap.add_argument("--web-data", default=str(WEB_DATA))
    ap.add_argument("--roi-dir", action="append", default=[], help="(--name only) step 08 output folder; repeat it")
    args = ap.parse_args()
    text = read_text(args.text)
    if args.name:
        runs, ok = update_roi(args.name, args.data_dir, args.site_data, args.roi_dir, text)
        print(f"ROI runs {', '.join(runs)} -> {args.site_data}")
        oks = {"": ok}
    else:
        layouts = dict(x.split("=", 1) for x in args.layout) or None
        path, oks = write_case(args.case, args.scenarios, args.default_scenario, text, args.data_dir,
                               args.web_data, args.building, layouts, args.default_conn, args.schedules,
                               args.default_schedule)
        print(f"{args.case}: scenarios {', '.join(args.scenarios)} (default {args.default_scenario}) -> {path}")
    for s, ok in oks.items():
        print(f"Investment tab{' ' + s if s else ''}: " + ("shown (each route's sharing method checked)" if ok else
                                                          "HIDDEN: a run's sharing method does not match its route"))


if __name__ == "__main__":
    main()
