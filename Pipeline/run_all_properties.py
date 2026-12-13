"""Run every screening office, school and sports centre through steps 01-09 and put it on the owner website (3 Dec 2026).

    py run_all_properties.py                    # every building in examples/properties.json
    py run_all_properties.py --only sa65 a100   # some of them
    py run_all_properties.py --from-step 4      # reuse the roofs (steps 01-03) already on disk

To add a building: put it in UI/data/candidate_offices.json (name, address, pin, kind) and in examples/properties.json
(its Catastro plots; 'kind': 'school' or 'sports' for non-offices), then run with --only <id>.

Per building (team rules, 3 Dec 2026; Project Notes/references/SOURCES.md):
  01  Catastro footprints of the site's plots; one roof per Catastro building, or per building part with 2+ floors
      ('roofs': 'parts', e.g. ATRIUM's four towers).
  02  read_roof --roof-state empty --no-existing-check: the roof is treated as empty (every building but CEP9).
      LiDAR when data/lidar covers the roof, otherwise PVGIS only. Lower roofs (> 7 m below the main roof) are
      terraces: left out and reported.
  03  block-first layouts, 540 W neat as the main one (420 W and "fill" as alternatives); several roofs are added
      with combine_roofs.
  05  yearly kWh = Catastro floor area of the building's use (Consulta_DNPRC) x low / base / high kWh/m2:
      offices OFICINA x 79 / 97 / 115 (office_demand.py); 'kind': 'school' or 'sports' in properties.json ->
      use_demand.py (schools: teaching + sports + common floor x ICAEN 19.54 / 40.69 / 50.84, 'education' shape;
      sports: sports + common floor x 40 / 50 / 60 ASSUMPTION, GoiEner 'other' shape, flagged).
      'floor': 'covered' in properties.json (13 Dec 2026, any kind): the floor area is the covered floor above ground
      from Catastro's INSPIRE building parts (footprint x floors, covered_floor) instead of Consulta_DNPRC's use
      area, for a building whose DNPRC use is out of date (Incubadora 165: DNPRC lists only storage and parking).
      Sports centres always use the covered floor (DNPRC DEPORTIVO also counts open-air pitches).
  04  2025 replay of the solar, host table for low / base / high (synthetic: --allow-ineligible-demand).
  06  prices, battery sizing (option C is always worked out, even with no guest).
  07  guests within 100 m (Catastro), edge to edge from the host's Catastro outline to each plot's building
      outlines (4 Dec 2026); legal = fixed shares, host-first rule (ASSUMPTION).
      --from-step 7 reuses steps 04-06 on disk and reruns the neighbour scoring and everything after it.
  08  25-year return: legal fixed shares, legal hourly coefficients and wired (no manager fee: costs.csv default 0).
  09  website: <id>_owner.json + <id>_case.json.

Panel orientation (7 Dec 2026), --south: the worked examples only. Step 03 again with --south-tilts (rows facing the
southern side of the building with more energy, the tilt from 10 to 35 deg with the most energy, <pv>_south_*), steps 04 and 06-08 for
its 4 layouts (<id>__<W>_<option>_south), on the hourly-coefficient route and the "closed at weekends" schedule only
(8 Dec 2026: step 05's demand is reused, it takes no panel input), step 09 adds them to the owner file (add_south) and the case file. East-West stays
as it is. CEP9 (real, published): only step 03 South and add_south --what-if (the Roof and Energy to spare tabs).

A building that fails is recorded with the step and the reason in data/run_all/status.json and shown on the
website as "Pending: <reason>"; the runner goes on with the next one. Buildings that still send solar to the
grid after their 100 m guests stay so: only 100 m is searched (team decision, 4 Dec 2026; wider ranges are a service).
Every command run is written to data/run_all/<id>/commands.txt.
"""
import argparse
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "UI" / "data"
CONFIG = HERE / "examples" / "properties.json"
CANDIDATES = WEB / "candidate_offices.json"
DEMAND_INPUTS = HERE / "examples" / "offices_demand_inputs.csv"
DATASET = "../Datasets/synthetic/offices_pseudo_demand_bcn_2025/offices_hourly_demand_scenarios.csv"
HOST_INPUTS = HERE / "examples" / "hosts_demand_inputs.csv"
HOST_DATASET = "../Datasets/synthetic/hosts_pseudo_demand_bcn_2025/hosts_hourly_demand_scenarios.csv"
# Catastro use labels (Consulta_DNPRC, accents removed) counted as each kind's floor area
USE_LABELS = {"office": {"OFICINA", "OFICINAS"},
              "school": {"ENSENANZA", "DEPORTIVO", "ELEMENTOS COMUNES"},
              "sports": {"DEPORTIVO", "ELEMENTOS COMUNES"}}
KIND_WORD = {"office": "office", "school": "school", "sports": "sports centre"}
RUN_DIR = HERE / "data" / "run_all"
CACHE = "data/neighbours/catastro_cache.json"    # one Catastro cache for every building
SCENARIOS = ("low", "base", "high")
MAIN = "540_neat"
# owner schedules (step05 owner_schedule.py, 4 Dec 2026): typical = the synthetic year as is (folders <tag>_<s>);
# closed_weekends = the owner's schedule, the website default (folders <tag>__closed_<s>). CEP9 is never rescheduled.
SCHEDULE_SUFFIX = {"typical": "", "closed_weekends": "__closed"}
SCHED_DIR = "../Datasets/synthetic/schedules_bcn_2025"
LEGAL_GRID_SHARE = 0.05   # ASSUMPTION (4 Dec 2026): legal guests are added until under 5% of the solar goes to the grid
LAYOUTS = ["540_neat", "540_max", "420_neat", "420_max"]   # what the owner can pick (Roof tab)
SOUTH_LAYOUTS = [k + "_south" for k in LAYOUTS]           # Panel orientation South (worked examples, 7 Dec 2026)
REAL_SOUTH = {"cep9": "data/pv/cep9_institut_blocks"}      # CEP9's layout run (step 03 README): its South what-if
DNPRC = "https://ovc.catastro.meh.es/OVCServWeb/OVCWcfCallejero/COVCCallejero.svc/json/Consulta_DNPRC"
NOTE = ("Screening estimate: synthetic demand, hypothetical panels, not measured. "
        "Neighbours searched within 100 m only (both routes).")
PY = sys.executable


class Pending(Exception):
    """A step could not be done: the reason is shown on the website."""


# ---------- helpers ----------

def run(cmd, log):
    """Run one pipeline command from Pipeline/, append it and its output to the building's log."""
    log["commands"].append("py " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    t0 = time.time()
    p = subprocess.run([PY, *cmd], cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    took = time.time() - t0
    log.setdefault("times", []).append((cmd[1] if cmd[0] == "-m" else cmd[0], round(took, 1)))
    with open(log["file"], "a", encoding="utf-8") as f:
        f.write(f"\n$ {log['commands'][-1]}\n# {took:.1f} s\n{p.stdout}\n{p.stderr}\n")
    if p.returncode != 0:
        last = [x for x in (p.stderr or p.stdout).strip().splitlines() if x.strip()]
        raise RuntimeError(f"{cmd[1] if cmd[0] == '-m' else cmd[0]}: {last[-1] if last else 'failed'}")
    return p.stdout


def _plain(label):
    import unicodedata
    return unicodedata.normalize("NFKD", label.replace("\ufffd", "N")).encode("ascii", "ignore").decode().upper().strip()


def office_floor(refcats):
    return use_floor(refcats, "office")


def use_floor(refcats, kind="office"):
    """Floor area (m2) of the kind's Catastro uses (USE_LABELS) and every use Catastro lists, from Consulta_DNPRC (both reply shapes: one property with
    its units 'lcons', or a list of properties 'lrcdnp' with 'luso' and 'sfc')."""
    total, uses = 0.0, {}
    for ref in refcats:
        d = requests.get(DNPRC, params={"Provincia": "", "Municipio": "", "RefCat": ref}, timeout=60).json()
        units, props = [], []   # a single property also has its own luso/sfc total: units win, so nothing counts twice

        def walk(o):
            if isinstance(o, dict):
                if "lcd" in o and "dfcons" in o:
                    units.append((o["lcd"], float(str(o["dfcons"].get("stl") or 0).replace(",", "."))))
                elif "luso" in o and "sfc" in o:
                    props.append((o["luso"], float(str(o["sfc"]).replace(".", "").replace(",", "."))))
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(d)
        for use, m2 in units or props:
            uses[use] = uses.get(use, 0.0) + m2
            if _plain(use) in USE_LABELS[kind]:
                total += m2
    return round(total), {k: round(v) for k, v in uses.items()}


def covered_floor(refcats):
    """Covered floor area (m2) = sum of Catastro building parts' footprint x floors above ground (INSPIRE WFS).
    Used for sports centres, because Consulta_DNPRC's DEPORTIVO also counts open-air pitches and tracks
    (La Mar Bella: 29,430 m2 on a one-floor 5,803 m2 building). ASSUMPTION: the hall's kWh/m2 applies to covered floor."""
    from step01_select_host import catastro
    total = 0.0
    for ref in refcats:
        _, parts = catastro.buildings_for_refcat(ref)
        total += sum(p["footprint"].area * (p["floors_above_ground"] or 0) for p in parts if p["footprint"] is not None)
    return round(total)


def demand_floor(prop, kind):
    """Step 05's floor area -> (m2, DNPRC uses {use: m2}, floor_source, extra info fields).
    Consulta_DNPRC's area of the kind's uses, except: sports centres, and any building with 'floor': 'covered' in
    properties.json (13 Dec 2026: its DNPRC use is out of date), use the covered floor above ground (covered_floor)."""
    m2, uses = use_floor(prop["plots"], kind)
    plots = "+".join(prop["plots"])
    floor_source = f"Catastro Consulta_DNPRC {plots}, uses {' + '.join(sorted(USE_LABELS[kind]))} (3 Dec 2026)"
    extra = {}
    if kind == "sports":
        extra["dnprc_sports_m2"] = m2
        m2 = covered_floor(prop["plots"]) if m2 > 0 else 0
        floor_source = (f"Catastro INSPIRE building parts {plots}: covered floor = footprint x floors "
                        "(DNPRC DEPORTIVO also counts open-air pitches) (3 Dec 2026)")
    elif prop.get("floor") == "covered":
        extra = {"dnprc_use_m2": m2, "dnprc_total_m2": sum(uses.values())}
        m2 = covered_floor(prop["plots"])
        floor_source = (f"Catastro INSPIRE building parts {plots}: covered floor above ground = footprint x floors "
                        "(DNPRC use out of date) (13 Dec 2026)")
    return m2, uses, floor_source, extra


def roofs_of(prop):
    """[(roof name, footprint EPSG:25831)], terraces m2 from 1-floor parts, Catastro buildings."""
    from step01_select_host import catastro
    roofs, terraces = [], 0.0
    for ref in prop["plots"]:
        buildings, parts = catastro.buildings_for_refcat(ref)
        if prop.get("roofs") == "parts":
            tall = sorted([p for p in parts if (p["floors_above_ground"] or 0) >= 2 and p["footprint"] is not None],
                          key=lambda p: -p["footprint"].area)
            terraces += sum(p["footprint"].area for p in parts if p["floors_above_ground"] == 1 and p["footprint"] is not None)
            roofs += [(f"{ref[:7]}_{p['floors_above_ground']}f_{i + 1}", p["footprint"]) for i, p in enumerate(tall)]
        else:
            roofs += [(ref[:7] if len(buildings) == 1 else f"{ref[:7]}_{i + 1}", b["footprint"])
                      for i, b in enumerate(sorted(buildings, key=lambda b: -b["footprint"].area))]
    if not roofs:
        raise Pending("no Catastro building with a roof outline on the site's plots")
    return roofs, round(terraces, 1)


def host_outline_file(prop):
    """The host's Catastro building outlines (every plot of the site), EPSG:25831, for step 07's edge-to-edge
    distances -> path relative to Pipeline/."""
    from step01_select_host import catastro
    geoms = [b["footprint"] for ref in prop["plots"] for b in catastro.buildings_for_refcat(ref)[0]]
    path = f"data/neighbours/{prop['id']}_host_outline.geojson"
    write_geojson(HERE / path, geoms)
    return path


def write_geojson(path, geoms, wgs=False, props=None):
    import numpy as np
    import shapely
    from pyproj import Transformer
    from shapely.geometry import mapping
    to_wgs = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform
    feats = []
    for i, g in enumerate(geoms):
        if wgs:
            g = shapely.transform(g, lambda c: np.column_stack(to_wgs(c[:, 0], c[:, 1])).round(7))
        feats.append({"type": "Feature", "geometry": mapping(g), "properties": (props or [{}] * len(geoms))[i]})
    fc = {"type": "FeatureCollection", "features": feats}
    if not wgs:
        fc["crs"] = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25831"}}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(fc), encoding="utf-8")


def latlon_inside(geom):
    from pyproj import Transformer
    p = geom.representative_point()
    lon, lat = Transformer.from_crs("EPSG:25831", "EPSG:4326", always_xy=True).transform(p.x, p.y)
    return round(lat, 7), round(lon, 7)


def upsert_host_row(did, kind, m2, source, refs):
    """A school or sports centre's row in examples/hosts_demand_inputs.csv (read by use_demand.py)."""
    rows = list(csv.DictReader(HOST_INPUTS.open(encoding="utf-8"))) if HOST_INPUTS.exists() else []
    fields = ["building_id", "use_kind", "floor_m2", "floor_source", "refcat"]
    rows = [r for r in rows if r["building_id"] != did] + [
        {"building_id": did, "use_kind": kind, "floor_m2": m2, "floor_source": source, "refcat": "+".join(refs)}]
    with HOST_INPUTS.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def upsert_demand_row(did, m2, source, refs):
    rows = list(csv.DictReader(DEMAND_INPUTS.open(encoding="utf-8"))) if DEMAND_INPUTS.exists() else []
    fields = ["building_id", "office_floor_m2", "floor_source", "refcat", "owner_site_scale", "note"]
    rows = [r for r in rows if r["building_id"] != did] + [
        {"building_id": did, "office_floor_m2": m2, "floor_source": source, "refcat": "+".join(refs),
         "owner_site_scale": "", "note": "run_all_properties.py"}]
    with DEMAND_INPUTS.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in fields} for r in rows)


def site_text(name, m2, kind="office"):
    word = KIND_WORD[kind]
    if kind == "office":
        basis = f"Catastro office floor area ({m2:,.0f} m²) x 79 / 97 / 115 kWh/m² from another organisation's EMAS offices, not meters."
    elif kind == "school":
        basis = (f"Catastro teaching, sports and common floor area ({m2:,.0f} m²) x 19.54 / 40.69 / 50.84 kWh/m² "
                 "(ICAEN audited school), not meters.")
    else:
        basis = (f"Catastro covered floor area ({m2:,.0f} m²) x 40 / 50 / 60 kWh/m² (ASSUMPTION: sports hall "
                 "range, electricity share not confirmed), on a general non-home profile (no sports profile exists), not meters.")
    return {
        "host_label": f"{name} (host)", "host_kind": kind,
        "case_heading": f"THE {name.upper()} SCREENING STUDY",
        "shares_label": "assumed shares (host-first rule)",
        "sharing_copy": "Screening estimate: fixed shares from the host-first rule (an ASSUMPTION, not an agreement) applied "
                        f"to modelled solar and synthetic {word} demand for "
                        " {members} participant group(s). {guest_terms}",
        "members_note": "Neighbours were searched within 100 m only, for both routes (wider ranges are available on "
                        "request as a service). Host-first rule (ASSUMPTION): the host keeps the part of the solar it can use "
                        "itself; guests split the rest in proportion to their use in sunny hours. Distance is the only "
                        "rule checked for guests.",
        "small_print": f"Demand is the {{scenario}} scenario of a synthetic 2025 {word} profile: {basis}",
        "kwp_label": ("Screening estimate: synthetic demand, hypothetical panels, not measured. {kwp} kWp on the roof "
                      "treated as empty." if kind == "office" else
                      "Screening estimate: synthetic demand, roof treated as empty, not measured. {kwp} kWp of "
                      "hypothetical panels." + (" Sports electricity use per m² unconfirmed (ASSUMPTION)."
                                                if kind == "sports" else "")),
        "invest_note": "Based on {kwp} kWp of hypothetical panels and the {scenario} synthetic demand scenario.",
        "scenario_note": f"Demand scenario (synthetic {word} profile, 2025): low, base or high yearly use.",
    }


def mark_pending(prop, cand, reason, has_roof):
    """The website shows 'Pending: <reason>'. With a roof result the building keeps its Roof tab."""
    data = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    for b in data["buildings"]:
        if b["id"] == prop["id"]:
            b["pending"] = reason
    CANDIDATES.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    if not has_roof:   # no roof: the building stays a candidate pin, not a studied building
        bpath = WEB / "buildings.json"
        b = json.loads(bpath.read_text(encoding="utf-8"))
        b["buildings"] = [x for x in b["buildings"] if x["id"] != prop["id"]]
        bpath.write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")


def clear_pending(pid):
    data = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    for b in data["buildings"]:
        if b["id"] == pid:
            b.pop("pending", None)
    CANDIDATES.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def south_cmd(stem, name, footprint=None):
    """Step 03 South (--south-tilts) on the same roof inputs as the East-West run <stem>_yield.json (its point, usable
    area and, for runner-read roofs, footprint); writes <stem>_south_*."""
    y = json.loads((HERE / f"{stem}_yield.json").read_text(encoding="utf-8"))
    lat, lon = y["building"]["query"].split(",")
    return ["-m", "step03_simulate_generation.shade_yield", "--lat", lat, "--lon", lon,
            "--usable", str(y["usable_file"]).replace("\\", "/"), *(["--footprint", footprint] if footprint else []),
            "--panel", "cep9_540", "--compare-wp", "420,540", "--layout", "neat", "--south-tilts", "--name", name,
            "--out", f"{stem}_south"]


def south_variants(pv):
    """{"<W>_<option>_south": step 03 variant} of a building's South run ({} if none)."""
    path = HERE / f"{pv}_south_yield.json"
    if not path.exists():
        return {}
    return {f"{v['panel_wp']}_{v['option']}_south": v
            for v in json.loads(path.read_text(encoding="utf-8"))["variants"]}


def layout_tag(pid, key, main_key):
    """Data folder name of a layout's steps 04-08: the main layout keeps the building id (as before 3 Dec 2026)."""
    return pid if key == main_key else f"{pid}__{key}"


def money_steps(pid, did, tag, solar, kwp, kind, dataset, cand, prop, lat, lon, log, info, from_step=1, host_fp=None,
                routes="both", host_dataset=None, schedule="typical"):
    """Steps 04-08 of one layout (folders named after tag): replay, host tables, prices, guests within 100 m
    (Catastro search cached in CACHE, so another layout only rescores), battery, sharing, 25-year return.
    from_step 7: steps 04-06 are on disk; only the neighbours and what follows are run again.
    routes "legal": only the legal route's neighbours, shares and returns (the wired results on disk are kept).
    routes "hourly" (South layouts, 8 Dec 2026): the hourly-coefficient route only (no fixed shares, no wired)."""
    wired = routes not in ("legal", "hourly")
    fixed_route = routes != "hourly"
    fresh = from_step < 7
    host_dataset = host_dataset or dataset      # the host's year (closed_weekends: step05 owner_schedule's file)
    if fresh:
        run(["-m", "step04_read_host_demand.research_solar_replay", "--solar", solar, "--dataset", host_dataset,
             "--building-id", did, "--dest", f"data/research/{tag}_2025_replay",
             "--case", f"{cand['name']} screening {KIND_WORD[kind]}; synthetic demand, hypothetical panels"], log)
    for s in SCENARIOS if fresh else ():
        run(["-m", "step04_read_host_demand.host_table", "--solar",
             f"data/research/{tag}_2025_replay/hypothetical_solar_2025_replay.csv",
             # --host-kind only picks the proxy shape when the dataset lacks the building; sports has no proxy
             "--host-kind", "school" if kind == "school" else "office",
             "--building-id", did, "--dataset", host_dataset, "--dataset-id", did, "--dataset-scenario", s,
             "--allow-ineligible-demand", "--out", f"data/host/{tag}_{s}"], log)
    if fresh:
        run(["-m", "step06_prices_and_battery.replay_prices", "--host-dir", f"data/host/{tag}_base",
             "--out", f"data/prices/{tag}_2025"], log)
    excl = [a for r in prop["plots"][1:] for a in ("--exclude-refcat", r)]
    excl += ["--host-footprint", host_fp] if host_fp else []
    for s in SCENARIOS if wired else ():
        out = run(["-m", "step07_share_energy.candidates", "--host-dir", f"data/host/{tag}_{s}", "--lat", str(lat),
                   "--lon", str(lon), "--host-refcat", prop["plots"][0], *excl, "--catastro-cache", CACHE,
                   "--dataset", dataset, "--dataset-scenario", s, "--allow-ineligible-demand",
                   "--guest-schedule", schedule, "--out", f"data/neighbours/{tag}_{s}"], log)
        if s == "base":
            line = [x for x in out.splitlines() if "candidates," in x]
            info["guests_100m"] = line[-1].split(" ->")[0] if line else None
    for s in SCENARIOS if fresh else ():
        run(["-m", "step06_prices_and_battery.battery_size", "--host-dir", f"data/host/{tag}_{s}",
             "--prices-dir", f"data/prices/{tag}_2025", "--compare-types", "--out", f"data/battery/{tag}_{s}"], log)
    # legal route (4 Dec 2026): no member cap. Every candidate with a fit, best fit first; fixed_shares keeps adding
    # them until under LEGAL_GRID_SHARE of the solar goes to the grid. The wired route keeps its 5 closest (cables cost).
    run(["-m", "step07_share_energy.candidates", "--host-dir", f"data/host/{tag}_base", "--lat", str(lat),
         "--lon", str(lon), "--host-refcat", prop["plots"][0], *excl, "--catastro-cache", CACHE,
         "--dataset", dataset, "--dataset-scenario", "base", "--allow-ineligible-demand", "--shortlist", "0",
         "--guest-schedule", schedule,
         "--rank", "fit", "--out", f"data/neighbours/{tag}_base_legal"], log)
    # the website's "remove a partner" clicks (7 Dec 2026): every subset of the hourly route's chosen partners, on both
    # routes (step 07 --partner-subsets; step 08 values each). The fixed route needs them, so the hourly route runs first.
    top = f"data/sharing/{tag}_base_hourly/fixed_share_summary.json"
    # hourly coefficients (4 Dec 2026): every neighbour within 100 m counted, up to 5 partners picked greedily (stop under
    # 250 kWh a year), the 31 subsets of them, default N = all chosen; coefficients per day type x hour, frozen on base. The fixed route keeps its
    # own rule (best fit first until < 5% of the solar goes to the grid): both rules coexist, one per route
    sk = "school" if kind == "school" else "office"
    run(["-m", "step07_share_energy.fixed_shares", "--host-dir", f"data/host/{tag}_base", "--neighbours-dir",
         f"data/neighbours/{tag}_base_legal", "--prices-dir", f"data/prices/{tag}_2025", "--rule", "host_first_hourly",
         "--host-kind", sk, "--communities", "--partner-subsets", "self", "--out", f"data/sharing/{tag}_base_hourly"], log)
    for s in ("low", "high"):
        run(["-m", "step07_share_energy.fixed_shares", "--host-dir", f"data/host/{tag}_{s}", "--neighbours-dir",
             f"data/neighbours/{tag}_base_legal", "--prices-dir", f"data/prices/{tag}_2025", "--host-kind", sk,
             "--shares-from", f"data/sharing/{tag}_base_hourly/fixed_share_summary.json",
             "--partner-subsets", top, "--out", f"data/sharing/{tag}_{s}_hourly"], log)
    if fixed_route:
        run(["-m", "step07_share_energy.fixed_shares", "--host-dir", f"data/host/{tag}_base", "--neighbours-dir",
             f"data/neighbours/{tag}_base_legal", "--prices-dir", f"data/prices/{tag}_2025", "--rule", "host_first",
             "--grow-until", str(LEGAL_GRID_SHARE), "--partner-subsets", top, "--out", f"data/sharing/{tag}_base_fixed"], log)
    for s in ("low", "high") if fixed_route else ():
        # frozen shares: the legal route keeps the base scenario's members in low and high too
        run(["-m", "step07_share_energy.fixed_shares", "--host-dir", f"data/host/{tag}_{s}", "--neighbours-dir",
             f"data/neighbours/{tag}_base_legal", "--prices-dir", f"data/prices/{tag}_2025", "--shares-from",
             f"data/sharing/{tag}_base_fixed/fixed_share_summary.json", "--partner-subsets", top, "--out", f"data/sharing/{tag}_{s}_fixed"], log)
    for s in SCENARIOS if wired else ():
        run(["-m", "step07_share_energy.battery_agent", "--host-dir", f"data/host/{tag}_{s}", "--neighbours-dir",
             f"data/neighbours/{tag}_{s}", "--prices-dir", f"data/prices/{tag}_2025", "--out", f"data/sharing/{tag}_{s}"], log)
    for s in SCENARIOS:
        c = ["-m", "step08_compare_investment.roi", "--host-dir", f"data/host/{tag}_{s}", "--battery-dir",
             f"data/battery/{tag}_{s}", "--prices-dir", f"data/prices/{tag}_2025", "--kwp", str(kwp)]
        legal = c + ["--match-dir", f"data/neighbours/{tag}_base_legal"]     # the frozen members
        c = c + ["--match-dir", f"data/neighbours/{tag}_{s}"]
        if fixed_route:
            run(legal + ["--sharing-dir", f"data/sharing/{tag}_{s}_fixed", "--connection", "legal",
                         "--out", f"data/roi/{tag}_{s}_legal"], log)
        run(legal + ["--sharing-dir", f"data/sharing/{tag}_{s}_hourly", "--connection", "legal",
                     "--manager-fee-eur-per-member", "0", "--out", f"data/roi/{tag}_{s}_legal_hourly"], log)
        if wired:
            run(c + ["--sharing-dir", f"data/sharing/{tag}_{s}", "--connection", "wired",
                     "--out", f"data/roi/{tag}_{s}_wired"], log)


# ---------- one building ----------

def run_building(prop, cand, from_step, log, layouts=(), routes="both", schedules=tuple(SCHEDULE_SUFFIX), south=False):
    pid, did = prop["id"], prop["dataset_id"]
    kind = prop.get("kind", "office")
    dataset = DATASET if kind == "office" else HOST_DATASET
    info = {"id": pid, "name": cand["name"], "plots": prop["plots"], "steps": []}
    pv = prop.get("pv") or f"data/pv/{pid}_blocks"
    usable, roof_jsons = list(prop.get("usable", [])), list(prop.get("roof_json", []))
    terraces = 0.0
    roof_done = False
    try:
        # ----- 01-03: roofs -----
        roofs, part_terraces = roofs_of(prop)
        info["roofs"] = [n for n, _ in roofs]
        map_path = HERE / (prop.get("case_map") or f"step01_select_host/cases/{pid}_map.geojson")
        if not prop.get("case_map"):     # A160 keeps its own step 01 map (participants, checked by hand)
            write_geojson(map_path, [g for _, g in roofs], wgs=True,
                          props=[{"id": f"roof_{n}", "name": cand["name"], "role": "host", "refcat": prop["plots"][0],
                                  "footprint_source": "catastro"} for n, _ in roofs])
        if not prop.get("pv"):
            yields = []
            for n, g in roofs:
                tag = pid if len(roofs) == 1 else f"{pid}_{n}"
                fp = f"data/roof/{tag}_footprint.geojson"
                write_geojson(HERE / fp, [g])
                lat, lon = latlon_inside(g)
                if from_step <= 2:
                    run(["-m", "step02_pv_capacity.read_roof", "--lat", str(lat), "--lon", str(lon), "--footprint", fp,
                         "--name", tag, "--out", f"data/roof/{tag}", "--panel-wp", "540", "--roof-state", "empty",
                         "--no-existing-check"], log)
                r2 = json.loads((HERE / f"data/roof/{tag}.json").read_text(encoding="utf-8"))
                if not r2["roof"].get("usable_area_m2"):
                    cov = r2["lidar"].get("lidar_coverage")
                    raise Pending("no usable roof found (step 02)" + (
                        f": the ICGC LiDAR (2021-2023) has building points on only {cov:.0%} of the footprint, so the "
                        "building is probably newer than the scan" if cov is not None and cov < 0.5 else ""))
                if from_step <= 3:
                    run(["-m", "step03_simulate_generation.shade_yield", "--lat", str(lat), "--lon", str(lon),
                         "--footprint", fp, "--usable", f"data/roof/{tag}_usable.geojson", "--panel", "cep9_540",
                         "--compare-wp", "420,540", "--layout", "neat", "--orient", "eastwest", "--name", tag,
                         "--out", f"data/pv/{tag}_blocks"], log)
                usable.append(f"data/roof/{tag}_usable.geojson")
                roof_jsons.append(f"data/roof/{tag}.json")
                yields.append((n, f"data/pv/{tag}_blocks_yield.json"))
            if len(yields) > 1 and from_step <= 3:
                run(["-m", "step03_simulate_generation.combine_roofs",
                     *[a for n, y in yields for a in ("--roof", f"{n}={y}")], "--out", pv], log)
        for rj in roof_jsons:
            terraces += json.loads((HERE / rj).read_text(encoding="utf-8"))["lidar"].get("lower_roof_m2") or 0.0
        terraces = round(terraces + part_terraces, 1)
        y = json.loads((HERE / f"{pv}_yield.json").read_text(encoding="utf-8"))
        variants = {f"{v['panel_wp']}_{v['option']}": v for v in y["variants"]}
        main_key = MAIN if variants.get(MAIN, {}).get("panels") else "540_max"   # no neat block fits: "fill the roof"
        main = variants[main_key]
        info["main_layout"] = main_key
        info.update({"usable_m2": y.get("usable_area_m2"), "terraces_m2": terraces, "panels": main["panels"],
                     "kwp": main["kwp"], "yearly_kwh": main["yearly_kwh"], "kwh_per_kwp": main["kwh_per_kwp"],
                     "roof_source": y.get("roof_source") or "lidar"})
        roof_done = True
        info["steps"].append("01-03 roof")
        # Panel orientation South (7 Dec 2026): worked examples only, on the same roof inputs as East-West
        svariants = {}
        if prop.get("showcase"):
            fp1 = f"data/roof/{pid}_footprint.geojson"
            if south and (from_step <= 3 or not (HERE / f"{pv}_south_yield.json").exists()):
                run(south_cmd(pv, pid, fp1 if not prop.get("pv") and (HERE / fp1).exists() else None), log)
                info["steps"].append("03 South")
            svariants = south_variants(pv)
            if svariants:
                info["south_tilt_by_wp"] = json.loads((HERE / f"{pv}_south_yield.json").read_text(
                    encoding="utf-8"))["orientation"].get("tilt_by_wp")
        if not main["panels"]:
            raise Pending("no panel block fits on the roof (step 03)")

        # ----- 05: demand -----
        m2, uses, floor_source, extra = demand_floor(prop, kind)
        info.update(extra)
        if prop.get("floor") == "covered":
            print(f"{pid}: covered floor {m2:,} m2 (Catastro INSPIRE parts) against the plot's DNPRC total "
                  f"{extra['dnprc_total_m2']:,} m2 ({', '.join(f'{k.lower()} {v:,}' for k, v in uses.items()) or 'no units'}; "
                  f"{KIND_WORD[kind]} use {extra['dnprc_use_m2']:,} m2)", flush=True)
        info.update({"kind": kind, "floor_m2": m2, "catastro_uses_m2": uses})
        if kind == "office":
            info["office_floor_m2"] = m2
        if m2 <= 0:
            listed = ", ".join(f"{k.lower()} {v:,} m²" for k, v in uses.items()) or "no units"
            raise Pending(f"Catastro lists no {KIND_WORD[kind]} floor area on plot {' + '.join(prop['plots'])} ({listed}), "
                          "so there is no demand estimate yet (step 05)")
        if from_step >= 7:
            pass                       # the demand files on disk are reused
        elif kind != "office":
            upsert_host_row(did, kind, m2, floor_source, prop["plots"])
            run(["-m", "step05_forecast_demand.use_demand"], log)
        elif did != "P180":
            upsert_demand_row(did, m2, floor_source if prop.get("floor") == "covered" else
                              f"Catastro Consulta_DNPRC {'+'.join(prop['plots'])}, units OFICINA (3 Dec 2026)", prop["plots"])
            run(["-m", "step05_forecast_demand.office_demand"], log)
        # the owner's schedule (step 05, 4 Dec 2026): the host's synthetic year closed at weekends, yearly kWh kept
        sched_data = {"typical": dataset}
        if "closed_weekends" in schedules:
            sched_data["closed_weekends"] = f"{SCHED_DIR}/{did}_closed_weekends.csv"
            if from_step < 7 or not (HERE / sched_data["closed_weekends"]).exists():
                run(["-m", "step05_forecast_demand.owner_schedule", "--dataset", dataset, "--building-id", did,
                     "--kind", kind, "--out", sched_data["closed_weekends"]], log)
        info["steps"].append("05 demand")

        # ----- 04-08 for each layout the owner can pick (main first; the others with --layouts) -----
        lat, lon = cand["lat"], cand["lon"]
        host_fp = host_outline_file(prop)
        info["layouts"] = {}
        # every layout is listed (in LAYOUTS order, the website's): run the ones asked for (default: the main one only,
        # 4 Dec 2026; --all-layouts = all 4), reuse the others' results already on disk (so a main-only run keeps the
        # website's layout switch), mark the ones with no panel "does not fit"
        # --south alone runs the South layouts only: East-West results on disk are reused as they are
        wanted = list(layouts) or ([] if south else [main_key])
        if south:
            wanted += SOUTH_LAYOUTS
        for key in (LAYOUTS if main_key in LAYOUTS else [main_key]) + (SOUTH_LAYOUTS if svariants else []):
            v = variants.get(key) or svariants.get(key)
            if not v or not v.get("panels"):
                info["layouts"][key] = {"fits": False}
                continue
            tag = layout_tag(pid, key, main_key)
            # on disk = the full current set for every schedule (legal, legal_hourly, wired); a layout run before the
            # hourly route or the closed-weekends schedule is incomplete: not reused, left off the website (6 Dec 2026)
            on_disk = all((HERE / "data" / "roi" / f"{tag}{SCHEDULE_SUFFIX[sch]}_base_{r}" / "roi_summary.json").exists()
                          for sch in schedules for r in ("legal", "legal_hourly", "wired")) if key not in svariants else \
                (HERE / "data" / "roi" / f"{tag}__closed_base_legal_hourly" / "roi_summary.json").exists()   # South
            if key not in wanted and (key != main_key or on_disk):
                if not on_disk:
                    continue   # not asked for and never run: left off the website
            else:
                # South (8 Dec 2026): hourly-coefficient route, "closed at weekends" schedule only; step 05 is reused
                for sch in ([x for x in schedules if x == "closed_weekends"] if key in svariants else schedules):
                    solar = f"{pv}_south_hourly_{key[:-len('_south')]}.csv" if key in svariants else f"{pv}_hourly_{key}.csv"
                    # a South layout never run before needs steps 04-06 too (replay, host tables, prices, battery)
                    first = key in svariants and not (HERE / "data" / "host" / f"{tag}{SCHEDULE_SUFFIX[sch]}_base"
                                                      / "host_table.csv").exists()
                    money_steps(pid, did, tag + SCHEDULE_SUFFIX[sch], solar, v["kwp"], kind, dataset,
                                cand, prop, lat, lon, log, info if key == main_key and sch == "typical" else {},
                                min(from_step, 4) if first else from_step, host_fp,
                                "hourly" if key in svariants else routes, sched_data[sch], sch)
            if key in svariants:
                info["layouts"][key] = {"fits": True, "tag": tag, "panels": v["panels"], "kwp": v["kwp"],
                                        "yearly_kwh": v["yearly_kwh"], "tilt_deg": v.get("tilt_deg"),
                                        "routes": ["legal_hourly"], "schedules": {
                                            "closed_weekends": summarise_hourly(tag + SCHEDULE_SUFFIX["closed_weekends"])}}
                continue
            info["layouts"][key] = {"fits": True, "tag": tag, "panels": v["panels"], "kwp": v["kwp"],
                                    "yearly_kwh": v["yearly_kwh"], **summarise(tag),
                                    "schedules": {sch: summarise(tag + SCHEDULE_SUFFIX[sch]) for sch in schedules}}
        info["steps"].append("04-08 layouts " + ", ".join(k for k, x in info["layouts"].items() if x["fits"]))

        # ----- 09: website -----
        text_path = RUN_DIR / pid / "site_text.json"
        text_path.write_text(json.dumps(site_text(cand["name"], m2, kind), ensure_ascii=False, indent=1), encoding="utf-8")
        run(["-m", "step09_publish_report.export_owner_data", *owner_args(pid, cand, pv, map_path, usable, terraces),
             "--main-option", main_key.split("_")[1]], log)
        if svariants:      # the South layouts next to the East-West ones (export_owner_data rewrites the file)
            run(["-m", "step09_publish_report.add_south", "--id", pid, "--south-yield", f"{pv}_south_yield.json"], log)
        lay_args = [a for k, x in info["layouts"].items() for a in ("--layout", f"{k}={x['tag'] if x['fits'] else ''}")]
        # 4 Dec 2026: every building but CEP9 opens on "Closed at weekends" + "Legal, hourly coefficients"
        # every schedule with results on disk stays on the website (a run with --schedules closed_weekends keeps typical)
        on_web = [k for k, sx in SCHEDULE_SUFFIX.items() if k in schedules or (HERE / "data" / "roi" / f"{pid}{sx}_base_legal").exists()]
        conn = ["--default-conn", "legal_hourly", "--schedules", *on_web,
                "--default-schedule", "closed_weekends" if "closed_weekends" in on_web else "typical"]
        run(["-m", "step09_publish_report.update_roi", "--case", pid, "--scenarios", *SCENARIOS, "--default-scenario",
             "base", "--building", pid, "--text", str(text_path.relative_to(HERE)), *conn,
             *(lay_args if len(info["layouts"]) > 1 else [])], log)
        clear_pending(pid)
        info["steps"].append("09 website")
        info["status"] = "done"
        info.update(summarise(pid))
    except Exception as e:   # record why, show "Pending: <reason>" and go on with the next building
        reason = str(e) if isinstance(e, Pending) else f"the run stopped at {info['steps'][-1] if info['steps'] else 'the roof'}" \
                                                         f" step: {str(e)[:200]}"
        info.update({"status": "pending", "pending": reason})
        if roof_done:
            try:
                run(["-m", "step09_publish_report.export_owner_data",
                     *owner_args(pid, cand, pv, map_path, usable, terraces), "--pending", reason,
                     "--main-option", info.get("main_layout", MAIN).split("_")[1]], log)
            except Exception as e2:
                roof_done = False
                info["pending"] += f" (website roof export failed too: {str(e2)[:120]})"
        mark_pending(prop, cand, info["pending"], roof_done)
    return info


def owner_args(pid, cand, pv, map_path, usable, terraces):
    return ["--id", pid, "--name", cand["name"], "--address", cand["address"], "--kind", cand["kind"],
            "--lat", str(cand["lat"]), "--lon", str(cand["lon"]), "--yield", f"{pv}_yield.json",
            "--footprints", str(map_path.relative_to(HERE)), *[a for u in usable for a in ("--usable", u)],
            "--terraces-m2", str(terraces), "--treated-empty", "--note", NOTE]


def summarise(pid):
    """The numbers for the results table (base scenario) and the surplus left after the 100 m guests."""
    d = HERE / "data"
    hs = json.loads((d / "host" / f"{pid}_base" / "host_summary.json").read_text(encoding="utf-8"))
    agent = json.loads((d / "sharing" / f"{pid}_base" / "battery_agent_summary.json").read_text(encoding="utf-8"))
    wb = agent["price_years"]["typical"]["without_battery"]
    demand = {s: json.loads((d / "host" / f"{pid}_{s}" / "host_summary.json").read_text(encoding="utf-8"))["host_demand_kwh"]
              for s in SCENARIOS}
    fixed = json.loads((d / "sharing" / f"{pid}_base_fixed" / "fixed_share_summary.json").read_text(encoding="utf-8"))
    ftyp = fixed["price_years"]["typical"]["without_battery"]
    guests = {"legal": len(fixed["shares"]) - 1,
              "wired": len([k for k in agent.get("buildings", []) if k != "host"]) if isinstance(agent.get("buildings"), list) else 0,
              "legal_shared_kwh": round(sum(v["used_kwh"] for k, v in ftyp["per_building"].items() if k != "host")),
              "legal_left_kwh": round(ftyp["host_excess_kwh"] + ftyp["guests_excess_kwh"])}
    roi = {}
    for run_ in ("legal", "legal_hourly", "wired"):
        r = json.loads((d / "roi" / f"{pid}_base_{run_}" / "roi_summary.json").read_text(encoding="utf-8"))
        roi[run_] = {"recommended": r["recommended"],
                     "options": {k: {"npv_eur": round(v["npv_eur"]), "payback_y": v.get("simple_payback_y"),
                                     "discounted_payback_years": v.get("discounted_payback_years")}
                                 for k, v in r["options"].items()}}
    return {"demand_kwh": demand, "self_share_base": hs["self_consumption_ratio"], "surplus_base_kwh": hs["surplus_kwh"],
            "guests_kept": [k for k in agent.get("buildings", []) if k != "host"] if isinstance(agent.get("buildings"), list) else None,
            "left_after_100m_kwh": round(wb["exported_kwh"] + wb["curtailed_kwh"]), "guests": guests, "roi_base": roi}


def summarise_hourly(tag):
    """A South layout's results-table numbers (8 Dec 2026): base scenario, hourly-coefficient route only."""
    d = HERE / "data"
    path = d / "roi" / f"{tag}_base_legal_hourly" / "roi_summary.json"
    if not path.exists():
        return {"run": False}
    hs = json.loads((d / "host" / f"{tag}_base" / "host_summary.json").read_text(encoding="utf-8"))
    r = json.loads(path.read_text(encoding="utf-8"))
    return {"self_share_base": hs["self_consumption_ratio"], "surplus_base_kwh": hs["surplus_kwh"],
            "roi_base": {"legal_hourly": {"recommended": r["recommended"],
                                          "options": {k: {"npv_eur": round(v["npv_eur"]), "payback_y": v.get("simple_payback_y"),
                                                          "discounted_payback_years": v.get("discounted_payback_years")}
                                                      for k, v in r["options"].items()}}}}


# ---------- all ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--only", nargs="+", help="building ids (default: all in the config)")
    ap.add_argument("--showcase", action="store_true",
                    help="only the worked examples ('showcase': true in the config, 4 Dec 2026); CEP9 is real "
                         "published data and is never rerun here")
    ap.add_argument("--from-step", type=int, default=1, help="4 = reuse the roofs already read (steps 01-03); "
                                                                   "7 = also reuse steps 04-06 (rerun neighbours onwards)")
    ap.add_argument("--layouts", nargs="+", default=[], choices=["all", *LAYOUTS],
                    help="also run steps 04-08 for these layouts (all = the 4: 540/420 W neat and fill); "
                         "default: the main layout only")
    ap.add_argument("--all-layouts", action="store_true", help="the full grid: same as --layouts all")
    ap.add_argument("--schedules", nargs="+", choices=list(SCHEDULE_SUFFIX), default=list(SCHEDULE_SUFFIX),
                    help="owner schedules to run (step05 owner_schedule.py; default both, the website shows the switch)")
    ap.add_argument("--south", action="store_true",
                    help="Panel orientation South (7 Dec 2026), worked examples only: step 03 --south-tilts and steps "
                         "04-08 for its 4 layouts; CEP9: step 03 South and the Roof / Energy to spare what-if only")
    ap.add_argument("--routes", choices=["both", "legal"], default="both",
                    help="legal = rerun only the legal route's steps 07-08 (with --from-step 7)")
    a = ap.parse_args()
    if a.all_layouts:
        a.layouts = ["all"]
    props = json.loads(Path(a.config).read_text(encoding="utf-8"))["properties"]
    cands = {b["id"]: b for b in json.loads(CANDIDATES.read_text(encoding="utf-8"))["buildings"]}
    for b in json.loads((WEB / "buildings.json").read_text(encoding="utf-8"))["buildings"]:
        cands.setdefault(b["id"], b)     # A160 is not a screening pin: its name, address and pin are in buildings.json
    if a.only:
        only = {x.lower() for x in a.only}          # --only P180 = --only p180
        props = [p for p in props if p["id"].lower() in only]
    if a.showcase:
        props = [p for p in props if p.get("showcase")]
    for p in [p for p in props if p.get("real_case")]:
        print(f"{p['id']}: real published case, not rerun (examples/properties.json 'real_case')")
        if a.south and p["id"] in REAL_SOUTH:      # its South what-if only: nothing published is changed
            t0 = time.time()
            log = {"file": RUN_DIR / p["id"] / "south_log.txt", "commands": []}
            log["file"].parent.mkdir(parents=True, exist_ok=True)
            log["file"].write_text("", encoding="utf-8")
            run(south_cmd(REAL_SOUTH[p["id"]], p["id"]), log)
            run(["-m", "step09_publish_report.add_south", "--id", p["id"], "--south-yield",
                 f"{REAL_SOUTH[p['id']]}_south_yield.json", "--what-if"], log)
            (RUN_DIR / p["id"] / "south_commands.txt").write_text("\n".join(log["commands"]) + "\n", encoding="utf-8")
            print(f"{p['id']}: South what-if done in {(time.time() - t0) / 60:.1f} min", flush=True)
    props = [p for p in props if not p.get("real_case")]
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    status_path = RUN_DIR / "status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    for prop in props:
        t0 = time.time()
        (RUN_DIR / prop["id"]).mkdir(parents=True, exist_ok=True)
        log = {"file": RUN_DIR / prop["id"] / "log.txt", "commands": []}
        log["file"].write_text("", encoding="utf-8")
        info = run_building(prop, cands[prop["id"]], a.from_step, log,
                            LAYOUTS if "all" in a.layouts else a.layouts, a.routes, tuple(a.schedules), a.south)
        info["minutes"] = round((time.time() - t0) / 60, 1)
        (RUN_DIR / prop["id"] / "times.json").write_text(json.dumps(log.get("times", []), indent=0), encoding="utf-8")
        (RUN_DIR / prop["id"] / "commands.txt").write_text("\n".join(log["commands"]) + "\n", encoding="utf-8")
        status[prop["id"]] = info
        status_path.write_text(json.dumps(status, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{prop['id']}: {info['status']} in {info['minutes']} min"
              + (f" - {info['pending']}" if info.get("pending") else
                 f" - {info['panels']} panels, {info['kwp']} kWp, left after 100 m guests {info['left_after_100m_kwh']:,} kWh"),
              flush=True)
    from step09_publish_report import export_hourly, showcase
    showcase.main(a.config)
    export_hourly.main(["--config", str(a.config)])     # Sharing-tab hourly charts of the worked examples (6 Dec 2026)


if __name__ == "__main__":
    main()
