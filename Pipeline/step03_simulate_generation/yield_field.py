"""Sunlight over the whole usable roof, for judging blocks before any panel is placed (30 Nov 2026).

The block-first placement (step02_pv_capacity/blocks.py) needs each candidate panel's yield to judge a block's
mean against the roof's best. Computing the horizon of every candidate panel on every lattice offset would be
slow, so the hour-by-hour model of energy.py is run once on points FIELD_SPACING_M apart over the usable area,
for each panel direction, and a candidate panel takes the value of the nearest point. The panels finally placed
are then computed exactly (energy.yield_for_layout), so the reported kWh do not depend on this field.

share = point yield / 90th-percentile point yield of the same direction (East-West halves are judged against their
own direction, as before); loss = share of the sun lost to shade.
"""
from dataclasses import dataclass

import numpy as np
import shapely
from scipy.spatial import cKDTree

from .energy import panel_output, plane_of_array
from .horizon import horizons, is_lit, sky_view
from .sun import sun_position

FIELD_SPACING_M = 1.0     # ASSUMPTION: about half a panel; shade from parapets and plant rooms changes over metres
REFERENCE_PERCENTILE = 90  # "the roof's best panel", as in options.py
CHUNK = 300


@dataclass
class YieldField:
    xy: np.ndarray            # (n, 2) points
    kwh: dict                 # azimuth -> (n,) yearly kWh of a 1 kWp panel at that point
    loss: dict                # azimuth -> (n,) shade loss
    p90: dict                 # azimuth -> 90th-percentile kWh
    tree: cKDTree = None

    def __call__(self, x, y, az):
        """(share, loss) for panels centred at x, y facing az (the nearest computed direction)."""
        a = min(self.kwh, key=lambda k: abs(((k - az) + 180) % 360 - 180))
        _, idx = self.tree.query(np.column_stack([np.ravel(x), np.ravel(y)]))
        return self.kwh[a][idx] / self.p90[a], self.loss[a][idx]


def build(lroof, usable, surface, weather, lat, lon, tilt_deg, azimuths, spacing=FIELD_SPACING_M, heights=None):
    """The field on points `spacing` apart inside `usable`. surface = (grid, dsm) from horizon.surface_model;
    heights(xy) -> panel heights (shade_yield.panel_heights). azimuths: the panel directions to compute."""
    minx, miny, maxx, maxy = usable.bounds
    xs, ys = np.meshgrid(np.arange(minx + spacing / 2, maxx, spacing), np.arange(miny + spacing / 2, maxy, spacing))
    inside = shapely.contains_xy(usable, xs, ys)
    xy = np.column_stack([xs[inside], ys[inside]])
    if not len(xy):
        xy = np.array([[usable.centroid.x, usable.centroid.y]])
    z = heights(xy)
    grid, dsm = surface
    elev, sun_az = sun_position(weather.times, lat, lon)
    kwh = {a: np.zeros(len(xy)) for a in azimuths}
    loss = {a: np.zeros(len(xy)) for a in azimuths}
    for s in range(0, len(xy), CHUNK):
        sl = slice(s, s + CHUNK)
        hz = horizons(grid, dsm, xy[sl, 0], xy[sl, 1], z[sl])
        lit = is_lit(hz, elev, sun_az)
        svf = sky_view(hz)
        n = len(hz)
        for a in azimuths:
            poa = plane_of_array(weather, elev, sun_az, lit, svf, tilt_deg, a)
            open_poa = plane_of_array(weather, elev, sun_az, np.ones_like(lit), np.ones(n), tilt_deg, a)
            kwh[a][sl] = panel_output(poa, weather.temp, 1000).sum(axis=1)
            loss[a][sl] = 1 - poa.sum(axis=1) / np.maximum(open_poa.sum(axis=1), 1e-9)
    p90 = {a: max(float(np.percentile(kwh[a], REFERENCE_PERCENTILE)), 1e-9) for a in azimuths}
    return YieldField(xy, kwh, loss, p90, cKDTree(xy))
