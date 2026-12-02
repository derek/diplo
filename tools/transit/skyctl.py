"""Empty-sky control for the single-dip search: a second noise test that keeps dips as dips.

In plain words: the upside-down (null) search shows how big a lone "dip" plain noise can make, but only for noise
that pushes the light up and down alike. Some problems only ever make dips: scattered light, a pointing jump, a
neighbour's eclipse leaking in, the background being over-subtracted. Flipping the light curve turns those into
bumps, so the null never sees them. The control does: it measures a patch of empty sky next to the star, at the same
times and with the same camera, and searches it exactly like the star. A planet cannot dim empty sky, so every dip
the control finds is a camera or background effect. The single-dip cutoff then becomes the higher of the
upside-down maximum and the control maximum (single_transit_gates_v5.yaml).

How one control light curve is made (settings in the `control:` block of single_transit_gates_v5.yaml, fixed before
any result was looked at, docs/SINGLE_DIP_CONTROL.md):
1. TESScut image cut-out of each sector (lccache.tesscut), bad cadences dropped.
2. Background per cadence = median of the faintest quarter of the cut-out's pixels (as aperture.py), so the sky
   patch gets the same kind of background subtraction as the star.
3. Target aperture: circle of `radius_px` on the target pixel. Sky aperture: the same circle, at the position of
   `n_angles` on a ring `ring_px` from the target whose median (background-subtracted) flux is lowest, i.e. the
   emptiest patch. Its flux, divided by the target aperture's median flux, is the sky's contribution in units of
   the star's brightness.
4. The sky patch has no star, so it lacks the star's own photon noise. White noise is added to bring its
   cadence-to-cadence scatter up to the star's (seeded by TIC and sector, so it is repeatable). Without that, a sky
   wiggle would score higher than the same wiggle in the star, and the control would be too strict.
5. Everything else (times, quality flags, background and centroid columns, camera) is the star's own, so every
   single-dip gate runs on the control exactly as on the star (AGENTS.md: real and null treated alike).

    Lc = skyctl.control_lc(L, tic, cal['control'], cutouts)   # same dict layout as data.load(); NoControl = unmeasured
    ev = single.search(Lc, 1, thr=7.0)                           # sky dips, searched like real dips (the pool)
    z, info = skyctl.sky_check(L, tic, tc, dur_h, cal['control'])  # gate S1 for one dip that passed everything else
"""
import numpy as np

from . import data as _data
from .aperture import soft_circle


class NoControl(RuntimeError):
    """No usable cut-out: the control is not measured for this star (never counts as clean)."""


def _cube(path):
    from astropy.io import fits
    with fits.open(path) as h:
        d = h[1].data
        t = np.asarray(d['TIME'], float); fl = np.asarray(d['FLUX'], float); q = np.asarray(d['QUALITY'])
    ok = (q == 0) & np.isfinite(t) & np.all(np.isfinite(fl), axis=(1, 2))
    return t[ok], fl[ok]


def apertures(med, c):
    """(target weights, sky weights, sky centre) for a median background-subtracted image `med`."""
    ny, nx = med.shape
    y0, x0 = (ny - 1) / 2.0, (nx - 1) / 2.0         # TESScut centres the cut-out on the target
    r = float(c['radius_px']); R = float(c['ring_px']); n = int(c['n_angles'])
    wt = soft_circle(med.shape, x0, y0, r)
    best = None
    for a in np.arange(n) * 2 * np.pi / n:
        xs, ys = x0 + R * np.cos(a), y0 + R * np.sin(a)
        if xs - r < 0 or ys - r < 0 or xs + r > nx - 1 or ys + r > ny - 1:
            continue
        w = soft_circle(med.shape, xs, ys, r)
        v = float((med * w).sum())
        if best is None or v < best[0]:
            best = (v, w, (float(xs), float(ys)))
    if best is None:
        raise NoControl('cut-out too small for the sky ring')
    return wt, best[1], best[2]


def sector_series(path, c):
    """(t, sky/target flux ratio minus its median, target median flux, sky centre) for one cut-out."""
    t, fl = _cube(path)
    if len(t) < 100:
        raise NoControl('fewer than 100 good cut-out cadences')
    flat = fl.reshape(len(t), -1)
    bkg = np.median(np.sort(flat, axis=1)[:, :max(1, flat.shape[1] // 4)], axis=1)
    sub = fl - bkg[:, None, None]
    med = np.median(sub, axis=0)
    wt, ws, xy = apertures(med, c)
    F = np.median((sub * wt).sum(axis=(1, 2)))
    if not F > 0:
        raise NoControl('target not measurable in the cut-out')
    sky = (sub * ws).sum(axis=(1, 2)) / F
    return t, sky - np.median(sky), float(F), xy


def _p2p(x):
    x = x[np.isfinite(x)]
    if len(x) < 20:
        return np.nan
    d = np.diff(x)
    return float(1.4826 * np.median(np.abs(d - np.median(d))) / np.sqrt(2))


def control_lc(L, tic, c, cutouts=None):
    """Control light curve in the layout of data.load(): the star's times, flags, background, centroids and camera,
    with the flux replaced by 1 + sky + noise fill. Sectors without a usable cut-out get NaN flux (not searched).
    Raises NoControl when no sector is usable."""
    if cutouts is None:
        cutouts = _data.lc.tesscut(int(tic), size=int(c['cutout_size']))
    f = np.full(len(L['t']), np.nan)
    info = {}
    for s in np.unique(L['s']):
        path = cutouts.get(int(s)) or cutouts.get(str(int(s)))
        if not path:
            info[int(s)] = 'no cut-out'; continue
        try:
            ts, r, F, xy = sector_series(path, c)
        except NoControl as e:
            info[int(s)] = str(e); continue
        except Exception as e:                     # unreadable file: unmeasured, never clean
            info[int(s)] = f'{type(e).__name__}: {e}'[:120]; continue
        m = L['s'] == s
        tt = L['t'][m]
        cad = np.median(np.diff(ts))
        j = np.clip(np.searchsorted(ts, tt), 1, len(ts) - 1)
        j = np.where(np.abs(ts[j - 1] - tt) < np.abs(ts[j] - tt), j - 1, j)
        rr = np.where(np.abs(ts[j] - tt) <= 0.5 * cad, r[j], np.nan)
        good = (L['q'][m] == 0) & np.isfinite(L['f'][m])
        s_star, s_sky = _p2p(L['f'][m][good]), _p2p(rr[good])
        fill = np.sqrt(max(0.0, s_star ** 2 - s_sky ** 2)) if s_star == s_star and s_sky == s_sky else np.nan
        if not fill == fill:
            info[int(s)] = 'noise not measurable'; continue
        rng = np.random.default_rng(int(tic) * 1000 + int(s) + int(c['seed_offset']))
        f[m] = 1.0 + rr + rng.normal(0.0, fill, m.sum())
        info[int(s)] = dict(sky_xy=xy, target_flux=round(F, 1), star_p2p=s_star, sky_p2p=s_sky)
    if not np.isfinite(f).any():
        raise NoControl('no sector with a usable cut-out: ' + '; '.join(f'{k}: {v}' for k, v in info.items())[:300])
    Lc = {k: v for k, v in L.items()}
    Lc['f'] = f
    Lc['control_info'] = info
    return Lc


def sky_check(L, tic, tc, dur_h, c, cutouts=None):
    """Gate S1 measurement for one dip: (sky_z, details). sky_z is the local depth significance of the empty sky
    next to the star at the dip's time, on the star's own noise scale (single.metrics dep_z on the control light
    curve). A sky dip there means the camera or background made the dip. None when not measurable (never a pass)."""
    from . import single
    try:
        Lc = control_lc(L, tic, c, cutouts)
    except NoControl as e:
        return None, dict(reason=str(e))
    m = single.metrics(Lc, tc, dur_h, 1)
    z = m.get('dep_z') if m.get('ok') else None
    z = float(z) if z is not None and np.isfinite(z) else None
    s = int(m['sector']) if m.get('ok') else None
    return z, dict(sector=s, sky=Lc['control_info'].get(s) if s is not None else None)


def search(Lc, thr=7.0):
    """Control dips (t, dur_h, depth, ses, sector), searched exactly like real dips (sign +1)."""
    from . import single
    return single.search(Lc, 1, thr=thr)
