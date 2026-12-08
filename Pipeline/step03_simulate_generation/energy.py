"""Hour-by-hour electricity from each panel, after shade, heat and system losses.

For every hour of the typical year:
    sun on the panel = direct sun (if not shaded) + diffuse sky light x open sky
                       + light reflected from the roof
    AC output       = sun on the panel x panel size x heat factor x (1 - system losses)
"""
import numpy as np

from step02_pv_capacity.layout import PANEL_WP

from .horizon import is_lit, sky_view
from .sun import sun_position

ALBEDO = 0.2              # light reflected by the roof around the panels
SYSTEM_LOSSES = 0.14      # inverter, cables, dirt, mismatch. ASSUMPTION: the value in PVGIS's own example request (PVGIS has no default; see Project Notes/references/SOURCES.md)
TEMP_COEFF = -0.0035      # power change per degree C of cell temperature. ASSUMPTION: typical crystalline-silicon datasheet value
NOCT_RISE = 25.0          # cell is this many degrees above air at 800 W/m2. ASSUMPTION: typical NOCT of about 45 C


def plane_of_array(weather, sun_elev, sun_az, lit, svf, tilt_deg, azimuth_deg):
    """Sun on the tilted panel, W/m2: array (n_panels, n_hours).
    azimuth_deg: one azimuth for every panel, or one per panel (East-West layouts: each half its own)."""
    t = np.deg2rad(tilt_deg)
    a = np.deg2rad(np.asarray(azimuth_deg, float))
    if a.ndim:
        a = a[:, None]                              # (n_panels, 1): each panel its own direction
    e, z = np.deg2rad(sun_elev), np.deg2rad(sun_az)
    cos_inc = np.sin(e) * np.cos(t) + np.cos(e) * np.sin(t) * np.cos(z - a)
    up = sun_elev > 0
    beam = np.atleast_2d(np.where(up, weather.dni * np.clip(cos_inc, 0, None), 0.0))
    diffuse = weather.dhi * (1 + np.cos(t)) / 2
    ground = weather.ghi * ALBEDO * (1 - np.cos(t)) / 2
    return beam * lit + svf[:, None] * diffuse[None, :] + ground[None, :]


def panel_output(poa, temp, wp=PANEL_WP):
    """AC kWh per panel per hour from sun on the panel (W/m2), air temperature and panel watts."""
    cell = temp[None, :] + poa / 800.0 * NOCT_RISE
    heat = 1 + TEMP_COEFF * (cell - 25.0)
    return poa / 1000.0 * wp / 1000.0 * heat * (1 - SYSTEM_LOSSES)


def yield_for_layout(layout, horizon, weather, lat, lon, max_shade_loss=None, max_panels=None,
                     per_panel=False):
    """Returns per-panel yearly kWh, per-panel shade loss (0-1), the roof's hourly kWh and
    which panels are kept. Panels losing more than max_shade_loss of their sun are left
    out of the hourly total (None keeps them all). max_panels keeps only that many of the
    remaining panels, the best-producing first (to try a smaller system in step 08).
    per_panel=True also returns the (n_panels, n_hours) kWh array, for the layout options."""
    elev, az = sun_position(weather.times, lat, lon)
    n = horizon.shape[0]
    svf = sky_view(horizon)
    lit = is_lit(horizon, elev, az)
    panel_az = layout.panel_azimuths() if hasattr(layout, "panel_azimuths") else layout.azimuth_deg
    poa = plane_of_array(weather, elev, az, lit, svf, layout.tilt_deg, panel_az)
    open_poa = plane_of_array(weather, elev, az, np.ones_like(lit), np.ones(n), layout.tilt_deg, panel_az)
    kwh = panel_output(poa, weather.temp, layout.module.wp)
    shade_loss = 1 - poa.sum(axis=1) / np.maximum(open_poa.sum(axis=1), 1e-9)
    keep = np.ones(n, bool) if max_shade_loss is None else shade_loss <= max_shade_loss
    yearly = kwh.sum(axis=1)
    if max_panels is not None and keep.sum() > max_panels:
        ranked = [i for i in np.argsort(-yearly) if keep[i]]
        keep = np.zeros(n, bool)
        keep[ranked[:max_panels]] = True
    if per_panel:
        return kwh.sum(axis=1), shade_loss, kwh[keep].sum(axis=0), keep, kwh
    return kwh.sum(axis=1), shade_loss, kwh[keep].sum(axis=0), keep
