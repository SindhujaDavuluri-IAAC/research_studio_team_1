"""The client layout options for one roof: fill the roof and neat blocks ("best blocks" removed 30 Nov 2026).

Real installers build neat rectangular blocks of panels on the best part of a
roof. They leave out single panels in corners, ragged row ends and shaded spots.
On the CEP9 school, the real system is about 108 panels in tidy rows. Our "fill
the roof" layout also puts scattered panels on the cluttered south roof.

The client options (default, block-first: FILL_RULES and NEAT_RULES at the end of this file):

    max   Fill the roof   every whole East-West pair or row that fits (block shade loss at most 40%)
    neat  Neat blocks     NEAT_RULES: blocks of at least 31 m2 of panels, at least 2 panels or 4.5 m long
                          (whichever is shorter), 0.6 m walkway around plant rooms and skylights,
                          block mean yield at least 75% of the roof's best

The legacy method (--placement legacy) keeps its own grid rules in OPTIONS below (its neat option's minimum area and
yield cut-off are --neat-min-area and --neat-min-share); its rule text is written from those values.

A block is judged the same whichever way it runs: 2 x 3 and 3 x 2 panels are the same
block, and a single row (1 x 8) is never a block. Its size is an area, not a panel count,
so a bigger 540 W panel needs fewer panels to make the same block. "The roof's best" is the 90th-percentile panel (so one
lucky panel doesn't set the bar). East-West layouts: a single column of whole back-to-back pairs
counts as 2 panels wide (the two halves of a pair), so a narrow strip one panel long beside a
courtyard or parapet is kept; a lone half-row panel or a single panel never is. The areas, side
lengths and the yield cut-off are
ASSUMPTIONS, chosen to look like real rooftop systems. They are not from a standard.
Change them in NEAT_RULES (block-first) or OPTIONS (legacy) below.

How the blocks are found: the panels sit on a grid (rows along the building).
The code repeatedly takes the biggest rectangle of grid cells that are all
good panels, keeps it as one block, and removes it. It stops when no
rectangle is big enough. `classify` also says why each other panel was left out:
"weak" (below the cut-off) or "loose" (good, but not inside a big enough block).
"""
import numpy as np

from step02_pv_capacity.layout import DEFAULT_MODULE

OPTIONS = [
    {"id": "max", "name": "Fill the roof", "min_share": None, "min_area_m2": 0, "min_short": 1, "min_long": 1,
     "rule": "every panel that fits and loses at most 40% of its sun to shade"},
    # legacy placement only (--placement legacy); the default Neat blocks are NEAT_RULES below (12 Dec 2026: the rule
    # text is written from the values, so no typed copy of them can disagree with the code)
    {"id": "neat", "name": "Neat blocks", "min_share": 0.75, "min_area_m2": 6, "min_short": 2, "min_long": 2},
]


def _legacy_neat_rule(area, share):
    return (f"legacy placement: rectangles of at least {area:g} m² of panels, at least 2 panels wide both ways "
            f"(an East-West pair counts as 2), each panel at least {share:.0%} of the roof's best")


OPTIONS[1]["rule"] = _legacy_neat_rule(OPTIONS[1]["min_area_m2"], OPTIONS[1]["min_share"])
NEAT_MIN_SHARE = OPTIONS[1]["min_share"]       # 0.75, ASSUMPTION (30 Nov 2026, was 0.85): 70/75/80/85% table in the step 03 README
NEAT_MIN_AREA_M2 = OPTIONS[1]["min_area_m2"]   # 6 m2, ASSUMPTION (30 Nov 2026, was 12): 6 vs 12 m2 table in the step 03 README


def make_options(neat_min_share=None, neat_min_area_m2=None):
    """OPTIONS with the neat rule's yield cut-off and minimum block area changed (None keeps the default)."""
    out = []
    for o in OPTIONS:
        o = dict(o)
        if o["id"] == "neat":
            share = o["min_share"] if neat_min_share is None else float(neat_min_share)
            area = o["min_area_m2"] if neat_min_area_m2 is None else float(neat_min_area_m2)
            o.update(min_share=share, min_area_m2=area, rule=_legacy_neat_rule(area, share))
        out.append(o)
    return out


ONE_DEEP_MIN_PANELS = 4    # with --one-deep-rows: a single row of at least this many panels also counts as a block.
                            # ASSUMPTION (Breno, 27 Nov 2026): real CEP9 strips (blocks 3 and 5) are one row deep.
                            # In East-West layouts a grid row is one half, so a back-to-back pair is already 2 deep.
REFERENCE_PERCENTILE = 90   # "the roof's best panel" = this percentile of yearly kWh per panel
DEFAULT_PANEL_M2 = DEFAULT_MODULE.area_m2   # from the panel catalogue (step02_pv_capacity/panels.csv)


def min_cells(option, panel_m2=DEFAULT_PANEL_M2):
    """Fewest panels that make the option's minimum block area (never fewer than its two side lengths allow)."""
    return max(option["min_short"] * option["min_long"] if option["min_area_m2"] else 1,
               int(round(option["min_area_m2"] / panel_m2)))


def largest_block(grid, min_short, min_long, min_panels, one_deep_min=None, pair_parity=None):
    """Biggest all-True rectangle in a 2-D bool array whose shorter side is at least min_short,
    longer side at least min_long and area at least min_panels cells, whichever way it runs.
    With one_deep_min, a single row (or column) of at least one_deep_min cells also counts.
    pair_parity (East-West layouts, grid rows = half-rows): row r is the first half of a pair when
    r + pair_parity is even. Then a single column of whole pairs (starting on a first half, an even
    number of rows) also counts, because a back-to-back pair is 2 panels across the ridge.
    Returns (r0, r1, c0, c1) inclusive-exclusive, or None."""
    n_rows, n_cols = grid.shape
    best, best_area = None, 0
    for r0 in range(n_rows):
        full = np.ones(n_cols, bool)
        for r1 in range(r0, n_rows):
            full &= grid[r1]
            if not full.any():
                break
            run = 0
            for c in range(n_cols + 1):
                if c < n_cols and full[c]:
                    run += 1
                    continue
                if run:
                    h = r1 - r0 + 1
                    area = h * run
                    block = min(h, run) >= min_short and max(h, run) >= min_long and area >= min_panels
                    strip = bool(one_deep_min) and min(h, run) == 1 and max(h, run) >= one_deep_min
                    pairs = (pair_parity is not None and run == 1 and h >= 2 and h % 2 == 0
                             and (r0 + pair_parity) % 2 == 0 and h >= min_long and area >= min_panels)
                    if (block or strip or pairs) and area > best_area:
                        best, best_area = (r0, r1 + 1, c - run, c), area
                run = 0
    return best


def blocks(cells, good, min_short, min_long, min_panels, one_deep_min=None, pairs=False):
    """Split the good panels into neat rectangular blocks.

    cells: (row, col) of every panel; good: bool per panel. pairs=True: East-West layout, where an
    even row is the first half of a pair (layout.lay_out_ew), so a single column of whole pairs counts.
    Returns a list of blocks, each a list of panel indices."""
    if not len(cells):
        return []
    cells = np.asarray(cells)
    rows, cols = cells[:, 0] - cells[:, 0].min(), cells[:, 1] - cells[:, 1].min()
    index = -np.ones((rows.max() + 1, cols.max() + 1), int)
    index[rows, cols] = np.arange(len(cells))
    grid = np.zeros(index.shape, bool)
    grid[rows[good], cols[good]] = True
    found = []
    parity = int(cells[:, 0].min()) % 2 if pairs else None   # rows were shifted to start at 0 above
    while True:
        b = largest_block(grid, min_short, min_long, min_panels, one_deep_min, parity)
        if b is None:
            return found
        r0, r1, c0, c1 = b
        found.append(sorted(int(i) for i in index[r0:r1, c0:c1].ravel()))
        grid[r0:r1, c0:c1] = False


def reference_kwh(yearly_kwh, azimuths=None):
    """'The roof's best panel' for each panel: the REFERENCE_PERCENTILE of the panels facing the same way.
    With azimuths (East-West layouts), each half is judged against its own direction, so the half that faces
    away from the sun by design is not called 'weak' (27 Nov 2026); without, one value for the whole roof."""
    yearly_kwh = np.asarray(yearly_kwh, float)
    if azimuths is None:
        return np.full(len(yearly_kwh), np.percentile(yearly_kwh, REFERENCE_PERCENTILE))
    az = np.round(np.asarray(azimuths, float), 1)
    ref = np.zeros(len(yearly_kwh))
    for a in np.unique(az):
        m = az == a
        ref[m] = np.percentile(yearly_kwh[m], REFERENCE_PERCENTILE)
    return ref


def classify(cells, yearly_kwh, option, panel_m2=DEFAULT_PANEL_M2, one_deep_min=None, azimuths=None, pairs=None):
    """Which panels an option keeps and why the others go.
    azimuths: each panel's own direction (East-West halves, or South rows on building parts at different angles), to
    judge it against the panels facing the same way. pairs: the rows are East-West half-rows (default: whenever
    azimuths are given); False for South rows.
    Returns (keep mask, number of blocks or None, weak mask): weak = below the option's
    cut-off; a panel that is neither kept nor weak is 'loose' (good, but in no big block)."""
    yearly_kwh = np.asarray(yearly_kwh, float)
    n = len(yearly_kwh)
    if option["min_share"] is None or n == 0:
        return np.ones(n, bool), None, np.zeros(n, bool)
    good = yearly_kwh >= option["min_share"] * reference_kwh(yearly_kwh, azimuths)
    keep = np.zeros(n, bool)
    found = blocks(cells, good, option["min_short"], option["min_long"], min_cells(option, panel_m2), one_deep_min,
                   pairs=(azimuths is not None if pairs is None else pairs) and option.get("pair_columns", True))
    for b in found:
        keep[b] = True
    return keep, len(found), ~good


def choose(cells, yearly_kwh, option, panel_m2=DEFAULT_PANEL_M2):
    """Which panels an option keeps. Returns (bool array, number of blocks)."""
    keep, n, _ = classify(cells, yearly_kwh, option, panel_m2)
    return keep, n


def all_options(cells, yearly_kwh, panel_m2=DEFAULT_PANEL_M2, one_deep_min=None, azimuths=None, options=None,
                pairs=None):
    """{option id: (keep mask, number of blocks, weak mask)} for every option in OPTIONS (or `options`,
    e.g. from make_options). one_deep_min: also accept single rows of at least this many panels as blocks
    (None = off). azimuths: per-panel azimuths (judged per direction); pairs: an East-West layout, so pair columns are
    kept (None = whenever azimuths are given)."""
    return {o["id"]: classify(cells, yearly_kwh, o, panel_m2, one_deep_min, azimuths, pairs) for o in (options or OPTIONS)}


# ---- block-first placement (30 Nov 2026): the two client options as block rules ---------------------------
# Every option places whole East-West pairs (or whole south rows) in rectangles on one shared grid
# (step02_pv_capacity/blocks.py). Only the strictness changes. All rules are in metres / m2 of panel surface, so
# they mean the same with 420 W (1.72 m) and 540 W (2.28 m) panels. NEAT_RULES was TUNED ON CEP9 (grid searches of
# step03_simulate_generation/calibrate_blocks.py against the real plant; step 03 README). Everything here is an
# ASSUMPTION; A160 is the independent test. The "best blocks" option was removed on 30 Nov 2026 (Breno).
from step02_pv_capacity.blocks import BlockRules  # noqa: E402

FILL_RULES = BlockRules(max_shade=0.4)            # smallest blocks (1 pair / 2 panels), no yield cut
# NEAT_RULES (second CEP9 round, 30 Nov 2026; data/pv/calibration/cep9_round2.json). TUNED ON CEP9: min_area_m2,
# walkway_m (plant rooms, 0.6 m kept from round 1) and skylight_walkway_m. General rules, not tuned: min length
# "2 panels or 4.5 m, whichever is shorter", a tail of 1 row of whole pairs, per-block shift when it gains a row or
# column. NOT tuned (no effect on CEP9): min_depth_m 0, access_path_m 0, min_share 0.75.
NEAT_RULES = BlockRules(min_area_m2=31.0, min_depth_m=0.0, min_length_m=4.5, min_length_panels=2, walkway_m=0.6,
                        skylight_walkway_m=0.6, access_path_m=0.0, min_share=0.75, max_shade=0.4, tail_rows=1)


def block_rule_text(r):
    parts = []
    if r.min_area_m2:
        parts.append(f"at least {r.min_area_m2:g} m² of panels")
    if r.min_depth_m:
        parts.append(f"at least {r.min_depth_m:g} m deep")
    if r.min_length_m and r.min_length_panels:
        parts.append(f"at least {r.min_length_panels} panels or {r.min_length_m:g} m long, whichever is shorter")
    elif r.min_length_m:
        parts.append(f"at least {r.min_length_m:g} m long")
    sky = r.walkway_m if r.skylight_walkway_m is None else r.skylight_walkway_m
    if r.walkway_m or sky:
        parts.append(f"{r.walkway_m:g} m walkway around plant rooms, {sky:g} m around skylights")
    if r.access_path_m:
        parts.append(f"{r.access_path_m:g} m access path around every block")
    if r.tail_rows:
        parts.append(f"a block may continue its columns by up to {r.tail_rows} row of whole pairs")
    parts.append(f"block yield at least {r.min_share:.0%} of the roof's best" if r.min_share is not None
                 else "no yield cut")
    if r.max_shade is not None:
        parts.append(f"block shade loss at most {r.max_shade:.0%}")
    return "rectangles of whole East-West pairs or whole rows on one shared grid, never single panels; " + ", ".join(parts)


def make_block_options(neat=None):
    """[{id, name, rules, rule}] for the two client options, fill the roof and neat blocks.
    neat: BlockRules replacing NEAT_RULES (e.g. from the command line)."""
    n = neat or NEAT_RULES
    return [{"id": oid, "name": name, "rules": r, "rule": block_rule_text(r)}
            for oid, name, r in (("max", "Fill the roof", FILL_RULES), ("neat", "Neat blocks", n))]
