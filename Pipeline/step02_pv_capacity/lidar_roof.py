"""Step 2a: read the roof from LiDAR alone, with rules (no AI).

This is the baseline the AI model is measured against. It follows the
plane-growing idea of Awrangjeb & Fraser (2014, Remote Sensing 6(5) 3716), in
raster form:

1. Make a 0.5 m height grid of the roof (highest building point per cell).
2. Grow surfaces: neighbouring cells join when their heights differ by at
   most 0.15 m (the paper's plane-distance tolerance). Surfaces steeper than
   10 degrees overall are dropped.
3. Surfaces of at least 20 m2 are usable roof levels (main terrace, set-back
   top floor). Everything else on the roof is an obstacle: stair housings,
   lift rooms, tanks, AC units, parapets.
4. Lower roofs: surfaces more than LOWER_ROOF_DROP_M below the main roof level
   (the highest surface holding at least 10% of the flat area) are marked
   "lower". In the Eixample these are mostly single-storey shops, garages and
   extensions in the inner block that belong to the same plot. They are not
   counted as usable by default (shaded, hard to reach, and the city may want
   them back as courtyards), but their area is reported so that is a choice.
5. Usable area = main-level surfaces (the LiDAR "good zone"). Since 30 Nov 2026 no extra strip
   along the roof edge and no extra clearance around obstacles is taken off by default: panels may
   go anywhere in the good zone. Both stay as parameters (edge_setback, clearance) for places with
   a fire-access or maintenance rule (CTE DB-SI, local rules).

LiDAR misses objects under about 0.5 m2 and things that barely stick out
(skylights, existing panels). That gap is what the photo model fills.
"""
from dataclasses import dataclass, field

import laspy
import numpy as np
import shapely
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from step01_select_host import lidar as step1_lidar

from .grid import Grid

# ICGC classes: 6 = building, 77 = "other building" (structures above the roof,
# e.g. stair housings and tanks). Both belong to the roof reading.
ROOF_CLASSES = (6, 77)
GRID_RES = 0.5            # metres per LiDAR cell
FLAT_SLOPE_DEG = 10.0     # surfaces steeper than this overall are ramps or pitched parts
HEIGHT_TOL = 0.15         # max height step between neighbours in one surface
MIN_SURFACE_M2 = 20.0     # smaller raised flat areas (stair housing tops) count as obstacles
MIN_OBSTACLE_M2 = 0.5     # smaller blobs are listed as noise, but still not usable
EDGE_SETBACK_M = 0.0      # extra distance from the roof edge (was 1.0 until 30 Nov 2026; no source for 1 m was found).
                          # A real project may need one (fire access, CTE DB-SI / local rules): --edge-setback.
OBSTACLE_CLEARANCE_M = 0.0  # extra clearance around LiDAR obstacles (was 0.5 until 30 Nov 2026): --obstacle-clearance
PANEL_WIDTH_M = 1.0       # usable strips narrower than a panel are dropped
MIN_PATCH_M2 = 2.0        # usable pieces smaller than one panel are dropped
LOWER_ROOF_DROP_M = 7.0   # surfaces this far (about 2 floors) below the main roof are "lower roofs"
INCLUDE_LOWER_ROOFS = False
# Roofs checked by hand and already in use (sports courts, gardens, terraces):
# a CSV with columns refcat,reason. Their usable area is set to zero.
EXCLUSIONS_PATH = "data/roof_exclusions.csv"


@dataclass
class LidarRoof:
    grid: Grid
    roof: np.ndarray            # bool: cell inside the footprint
    dsm: np.ndarray             # float: roof height (NaN = no points)
    surface_id: np.ndarray      # int: -1 = not a usable surface
    obstacle: np.ndarray        # bool: on the roof but not on a surface
    usable: np.ndarray          # bool: surface after edge setback and clearances
    summary: dict = field(default_factory=dict)
    lower: np.ndarray = None    # bool: cells on a lower roof (see LOWER_ROOF_DROP_M)


def rasterise_max(points, grid):
    dsm = np.full((grid.height, grid.width), np.nan)
    if len(points) == 0:
        return dsm
    r, c = grid.rowcol(points[:, 0], points[:, 1])
    ok = (r >= 0) & (r < grid.height) & (c >= 0) & (c < grid.width)
    r, c, z = r[ok], c[ok], points[ok, 2]
    order = np.argsort(z)  # lowest first, so the highest point per cell wins
    dsm[r[order], c[order]] = z[order]
    return dsm


def grow_surfaces(dsm, res, flat_slope_deg=FLAT_SLOPE_DEG, tol=HEIGHT_TOL):
    """Label connected areas whose neighbouring cells differ by <= tol in height.

    An area whose best-fit plane is steeper than flat_slope_deg, or that is not
    one plane (fit error above tol), is dropped (-1). Per-cell slopes are not used, because they
    blur every wall into the cells next to it and make obstacles look bigger.
    """
    h, w = dsm.shape
    has = ~np.isnan(dsm)
    idx = np.arange(h * w).reshape(h, w)
    rows, cols = [], []
    for a, b in (((slice(None), slice(None, -1)), (slice(None), slice(1, None))),   # right
                 ((slice(None, -1), slice(None)), (slice(1, None), slice(None)))):  # down
        ok = has[a] & has[b] & (np.abs(dsm[a] - dsm[b]) <= tol)
        rows.append(idx[a][ok])
        cols.append(idx[b][ok])
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    graph = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(h * w, h * w))
    _, labels = connected_components(graph, directed=False)
    labels = labels.reshape(h, w)
    labels[~has] = -1

    rr, cc = np.indices((h, w))
    ids, counts = np.unique(labels[labels >= 0], return_counts=True)
    for lab in ids[counts >= 3]:
        cells = labels == lab
        A = np.column_stack([cc[cells] * res, rr[cells] * res, np.ones(cells.sum())])
        coef, *_ = np.linalg.lstsq(A, dsm[cells], rcond=None)
        rms = np.sqrt(np.mean((A @ coef - dsm[cells]) ** 2))
        if np.degrees(np.arctan(np.hypot(coef[0], coef[1]))) > flat_slope_deg or rms > tol:
            labels[cells] = -1  # a ramp, or not one plane at all (e.g. a low-pitched gable)
    return labels


def lower_surfaces(surfaces, drop_m=LOWER_ROOF_DROP_M):
    """Indices of surfaces more than drop_m below the main roof level."""
    if not surfaces:
        return []
    total = sum(x["area_m2"] for x in surfaces)
    main = max(x["height_m"] for x in surfaces if x["area_m2"] >= 0.1 * total)
    return [i for i, x in enumerate(surfaces) if x["height_m"] < main - drop_m]


def read_roof_lidar(footprint, points, res=GRID_RES, include_lower=None,
                    edge_setback=None, clearance=None):
    """footprint: shapely polygon (EPSG:25831); points: N x 3 building points."""
    grid = Grid.around(footprint, res)
    roof = grid.mask(footprint)
    dsm = rasterise_max(points, grid)
    dsm[~roof] = np.nan
    has = ~np.isnan(dsm)

    labels = grow_surfaces(dsm, res)
    surface_id = np.full(labels.shape, -1)
    surfaces = []
    ids, counts = np.unique(labels[labels >= 0], return_counts=True)
    for k, (lab, n) in enumerate(sorted(zip(ids, counts), key=lambda t: -t[1])):
        if n * grid.cell_area < MIN_SURFACE_M2:
            break
        cells = labels == lab
        surface_id[cells] = len(surfaces)
        surfaces.append({"height_m": round(float(np.median(dsm[cells])), 2),
                         "area_m2": round(float(n * grid.cell_area), 1)})

    low_ids = lower_surfaces(surfaces)
    for i, x in enumerate(surfaces):
        x["level"] = "lower" if i in low_ids else "main"
    lower = np.isin(surface_id, low_ids)
    obstacle = has & roof & (surface_id < 0)
    on_surface = surface_id >= 0
    obstacles, noise_m2 = [], 0.0
    blobs, n_blobs = ndimage.label(obstacle, structure=np.ones((3, 3)))
    for b in range(1, n_blobs + 1):
        cells = blobs == b
        area = float(cells.sum() * grid.cell_area)
        if area < MIN_OBSTACLE_M2:
            noise_m2 += area
            continue
        ring = ndimage.binary_dilation(cells, iterations=2) & on_surface
        base = np.median(dsm[ring]) if ring.any() else np.nanmin(dsm)
        rr, cc = np.nonzero(cells)
        x, y = grid.x0 + (cc.mean() + 0.5) * res, grid.y1 - (rr.mean() + 0.5) * res
        obstacles.append({"area_m2": round(area, 2),
                          "height_m": round(float(np.nanmax(dsm[cells]) - base), 2),
                          "x": round(float(x), 2), "y": round(float(y), 2)})

    include_lower = INCLUDE_LOWER_ROOFS if include_lower is None else include_lower
    usable = usable_mask(roof, on_surface if include_lower else on_surface & ~lower, obstacle, res,
                         EDGE_SETBACK_M if edge_setback is None else edge_setback,
                         OBSTACLE_CLEARANCE_M if clearance is None else clearance)
    roof_cells = int(roof.sum())
    summary = {
        "roof_area_m2": round(roof_cells * grid.cell_area, 1),
        "lidar_coverage": round(float(has[roof].mean()), 3) if roof_cells else 0.0,
        "surfaces": surfaces,
        "obstacles": sorted(obstacles, key=lambda o: -o["area_m2"]),
        "obstacle_area_m2": round(float(obstacle.sum() * grid.cell_area), 1),
        "noise_area_m2": round(noise_m2, 1),
        "free_area_m2": round(float(on_surface.sum() * grid.cell_area), 1),
        "usable_area_m2": round(float(usable.sum() * grid.cell_area), 1),
        "lower_roof_m2": round(float(lower.sum() * grid.cell_area), 1),
        "lower_roofs_included": bool(include_lower),
    }
    return LidarRoof(grid, roof, dsm, surface_id, obstacle, usable, summary, lower)


def usable_mask(roof, free, obstacle, res,
                edge_setback=None, clearance=None):
    """Free cells at least edge_setback from the roof edge and clearance from obstacles,
    keeping only pieces where a panel actually fits (at least PANEL_WIDTH_M wide
    and MIN_PATCH_M2 in area). None = the module defaults EDGE_SETBACK_M / OBSTACLE_CLEARANCE_M (0 since 30 Nov 2026).
    With 0 and 0 every free cell is usable, so a panel can touch the edge of the good zone."""
    edge_setback = EDGE_SETBACK_M if edge_setback is None else edge_setback
    clearance = OBSTACLE_CLEARANCE_M if clearance is None else clearance
    # distance from a cell centre to the nearest outside / obstacle cell, minus half a cell
    to_edge = (ndimage.distance_transform_edt(roof) - 0.5) * res
    to_obstacle = (ndimage.distance_transform_edt(~obstacle) - 0.5) * res if obstacle.any() \
        else np.full(roof.shape, np.inf)
    usable = free & roof & (to_edge > edge_setback) & (to_obstacle > clearance)
    k = max(1, int(np.ceil(PANEL_WIDTH_M / res)))
    usable = ndimage.binary_opening(usable, structure=np.ones((k, k)))
    pieces, n = ndimage.label(usable)
    if n:
        sizes = ndimage.sum(usable, pieces, index=np.arange(1, n + 1)) * res * res
        usable &= np.isin(pieces, np.flatnonzero(sizes >= MIN_PATCH_M2) + 1)
    return usable


def roof_points(footprint, tiles, classes=ROOF_CLASSES):
    """Points of the given classes inside the footprint, as N x 3 (x, y, z)."""
    chunks = []
    minx, miny, maxx, maxy = footprint.bounds
    for path in tiles:
        las = laspy.read(path)
        x, y, z = np.asarray(las.x), np.asarray(las.y), np.asarray(las.z)
        keep = step1_lidar.class_mask(las, classes, path)
        keep &= (x >= minx) & (x <= maxx) & (y >= miny) & (y <= maxy)
        x, y, z = x[keep], y[keep], z[keep]
        inside = shapely.contains_xy(footprint, x, y)
        chunks.append(np.column_stack([x[inside], y[inside], z[inside]]))
    return np.vstack(chunks) if chunks else np.empty((0, 3))


def load_exclusions(path=EXCLUSIONS_PATH):
    """{refcat (14 characters): reason} from the hand-checked exclusion list, if it exists."""
    import csv
    from pathlib import Path
    if not path or not Path(path).exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {r["refcat"].strip()[:14].upper(): (r.get("reason") or "excluded").strip()
                for r in csv.DictReader(f) if r.get("refcat", "").strip()}


def apply_exclusion(lroof, refcat, exclusions):
    """Zero the usable area of a roof on the exclusion list (keeps the rest of the reading)."""
    reason = exclusions.get((refcat or "")[:14].upper())
    if reason and lroof is not None:
        lroof.usable = np.zeros_like(lroof.usable)
        lroof.summary["usable_area_m2"] = 0.0
        lroof.summary["excluded"] = reason
    return lroof


def read_roof_from_tiles(footprint, laz_dir, refcat=None, exclusions_path=EXCLUSIONS_PATH,
                         edge_setback=None, clearance=None):
    tiles = step1_lidar.find_tiles(footprint, laz_dir)
    if not tiles:
        return None
    lroof = read_roof_lidar(footprint, roof_points(footprint, tiles), edge_setback=edge_setback, clearance=clearance)
    return apply_exclusion(lroof, refcat, load_exclusions(exclusions_path))
