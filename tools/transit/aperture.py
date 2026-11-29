"""Aperture-size test: is the missing light where the target is, or a pixel or more away?

In plain words: we do our own photometry on the raw TESS images, in a small circle (1 pixel) and a larger
circle (2.5 pixels) centred on the target, and measure how much light goes missing during the transit in
each. If the dimming star is the target, about half of the missing light is already inside the small circle.
If the dimming star is a pixel or more away, the small circle holds much less of it.

    concentration = missing light inside 1 px / missing light inside 2.5 px

What the concentration should be is not assumed: a fake dip of the same size is planted on the target and
one pixel away (using the image sharpness fitted for each sector), at times with no transit, and measured
the same way. The score puts the real dip on that scale:

    score = (real - one_pixel_away) / (on_target - one_pixel_away)      1 = on target, 0 = one pixel away

Error bars are the scatter of the same measurement at transit-free times (white-noise errors are too small
for pixel-level numbers). The test passes only when the score is clearly above the half-way point (by
`decide_sigma` error bars) and fails only when it is clearly below. In between it is UNMEASURED, never a
pass; so is a dip too weak in our own photometry, or too few measurable transit-free times. It is blind to sources closer than about two-thirds of a pixel (14");
the difference-image host fit (pixels.py) covers those.

Started as searches/TTS-0023/scripts/apdepth.py + apcal.py. Cutoffs: the `aperture`
block of calibration/deep_tests_vN.yaml.
"""
import numpy as np
from scipy.ndimage import median_filter

from .outcome import Check, PASS, FAIL, UNMEASURED, INFO
from . import data as _data, pixels as _pix

TEST = 'pixel.aperture_growth'
NBR_TEST = 'pixel.neighbour_aperture'


def soft_circle(shape, x0, y0, r, n=5):
    """Weights (0..1) of a circle of radius r pixels with sub-pixel sampled edges."""
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    w = np.zeros(shape)
    for dy in (np.arange(n) + 0.5) / n - 0.5:
        for dx in (np.arange(n) + 0.5) / n - 0.5:
            w += ((xx + dx - x0) ** 2 + (yy + dy - y0) ** 2 <= r * r)
    return w / (n * n)


def share(shape, ox, oy, sigma, wt):
    """Share of a star-shaped dip centred at (ox, oy) that falls inside the circle with weights wt."""
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    G = _pix.psf(xx, yy, ox, oy, sigma)
    return float((G / G.sum() * wt).sum())


def shifted(eph, k):
    """The same ephemeris moved to a transit-free time: k is a phase (periodic) or days (single dip)."""
    e = dict(eph)
    if eph['kind'] == 'single':
        e['tc'] = eph['tc'] + k
    else:
        e['t0'] = eph['t0'] + k * eph['P']
    return e


def load_cutout(path, bin_s):
    """(wcs, t, flux cube) with bad cadences dropped and fast cadences binned to bin_s seconds, or None."""
    from astropy.io import fits
    from astropy.wcs import WCS
    with fits.open(path) as h:
        d = h[1].data; w = WCS(h[2].header)
        t = np.asarray(d['TIME'], float); fl = np.asarray(d['FLUX'], float); q = np.asarray(d['QUALITY'])
    ok = (q == 0) & np.isfinite(t) & np.all(np.isfinite(fl), axis=(1, 2))
    t, fl = t[ok], fl[ok]
    if len(t) < 50:
        return None
    cad = np.median(np.diff(t)) * 86400
    if cad < 0.8 * bin_s:
        gi = np.floor((t - t[0]) * 86400 / bin_s).astype(int)
        u, inv, cnt = np.unique(gi, return_inverse=True, return_counts=True)
        tb = np.zeros(len(u)); fb = np.zeros((len(u),) + fl.shape[1:])
        np.add.at(tb, inv, t); np.add.at(fb, inv, fl)
        full = cnt >= 0.6 * cnt.max()
        t, fl = (tb / cnt)[full], (fb / cnt[:, None, None])[full]
    return w, t, fl


def missing_light(t, f, eph, win_d):
    """(missing light out - in, white-noise error) for one sector's aperture light curve, or None."""
    cad = np.median(np.diff(t)); k = int(win_d / cad) | 1
    m_in = _pix.in_transit(t, eph, 0.75); core = _pix.in_transit(t, eph, 0.35)
    if core.sum() < 3:
        return None
    good = ~m_in
    if good.sum() < 10:
        return None
    idx = np.arange(len(t))
    base = np.interp(idx, idx[good], median_filter(f[good], size=k, mode='nearest'))
    res = f - base
    near = _pix.in_transit(t, eph, 3.0) & ~m_in
    if near.sum() < 10:
        return None
    sig = 1.4826 * np.median(np.abs(res[near] - np.median(res[near])))
    if not np.isfinite(sig) or sig <= 0:
        return None
    return float(np.median(res[near]) - np.mean(res[core])), float(sig / np.sqrt(core.sum()))


def combine(vals, clip):
    """Weighted mean over sectors of (value, error) pairs. Sectors more than `clip` robust sigma from the
    sector median are dropped first (one bad sector, like the Sector 4 instrument anomaly, otherwise swamps
    the mean). Returns (mean, n_used) or None."""
    v = np.array([x for x in vals if x is not None and np.isfinite(x[0]) and np.isfinite(x[1]) and x[1] > 0], float)
    if not len(v):
        return None
    if len(v) >= 5:
        med = np.median(v[:, 0]); mad = 1.4826 * np.median(np.abs(v[:, 0] - med))
        v = v[np.abs(v[:, 0] - med) <= clip * max(mad, np.median(v[:, 1]))]
    wt = 1 / v[:, 1] ** 2
    return float((v[:, 0] * wt).sum() / wt.sum()), len(v)


def _sector(path, g, scene, tid, c, eph):
    """Aperture light curves and plant fractions for one cutout. Returns a dict, 'blank', 'registration' or None."""
    lo = load_cutout(path, c['bin_seconds_short'] if eph['dur'] < c['short_transit_days'] else c['bin_seconds'])
    if lo is None:
        return None
    w, t, fl = lo
    O = np.median(fl, axis=0)
    if not np.isfinite(O).all() or np.ptp(O) <= 0:
        return 'blank'                                   # TESScut sometimes returns all zeros: unmeasured
    year = _pix._year(np.median(t))
    reg = _pix.register(dict(O=O, wcs=w, year=year), scene, tid, c['max_registration_shift_pix'], c['scene_max_stars'])
    if reg is None:
        return 'registration'
    _, dx, dy, s_fit = reg
    s = s_fit * c['psf_sigma_scale']      # a Gaussian fitted to the star's core is sharper than the real TESS image
    ra, de = _pix._sky(g['ra'], g['dec'], g.get('pmra'), g.get('pmdec'), year)
    x0, y0 = [float(v) for v in w.world_to_pixel_values(ra, de)]
    x0 += dx; y0 += dy
    ny, nx = O.shape
    if not (c['r_out_pix'] < x0 < nx - 1 - c['r_out_pix'] and c['r_out_pix'] < y0 < ny - 1 - c['r_out_pix']):
        return None
    faint = O <= np.percentile(O, 25)                    # background per cadence: the faintest quarter of pixels
    fl = fl - np.median(fl[:, faint], axis=1)[:, None, None]
    radii = dict(inner=c['r_in_pix'], outer=c['r_out_pix'])
    wts = {k: soft_circle(O.shape, x0, y0, r) for k, r in radii.items()}
    lcs = {k: (fl * wt[None]).sum(axis=(1, 2)) for k, wt in wts.items()}
    if np.median(lcs['outer']) < c['min_target_flux']:
        return 'blank'

    off = c['plant_offset_pix']
    ring = [(x0 + off, y0), (x0 - off, y0), (x0, y0 + off), (x0, y0 - off)]
    med = {k: float(np.median(v)) for k, v in lcs.items()}
    return dict(t=t, lcs=lcs, fl=fl, wcs=w, year=year, dx=dx, dy=dy, psf_sigma=float(s), psf_sigma_fit=float(s_fit),
                xy=(x0, y0), wts=wts, image_ratio=med['inner'] / med['outer'] if med['outer'] > 0 else np.nan,
                on={k: share(O.shape, x0, y0, s, wt) for k, wt in wts.items()},
                away={k: float(np.mean([share(O.shape, ox, oy, s, wt) for ox, oy in ring])) for k, wt in wts.items()})


def _measure(secs, eph, c, key, plant=None, total=0.0, real=None):
    """Combined missing light over sectors in aperture `key` at ephemeris `eph`. plant='on'|'away' first removes
    a fake dip of `total` e-/s (its share inside this circle) from the in-transit points. `real` is the real
    ephemeris when `eph` is a transit-free time: the real transits are cut out first, so they cannot leak into
    the baseline of a neighbouring phase (short periods)."""
    win = max(c['baseline_window_days'], 4 * eph['dur'])
    vals = []
    for S in secs:
        t, f = S['t'], S['lcs'][key]
        if plant:
            f = f.copy(); f[_pix.in_transit(t, eph, 0.5)] -= total * S[plant][key]
        if real is not None:
            keep = ~_pix.in_transit(t, real, 1.0); t, f = t[keep], f[keep]
        vals.append(missing_light(t, f, eph, win) if len(t) > 20 else None)
    return combine(vals, c['sector_clip_sigma'])


def robust_sd(x):
    """Scatter from the median absolute deviation: one wild transit-free time does not set the error bar."""
    x = np.asarray(x, float)
    return float(1.4826 * np.median(np.abs(x - np.median(x))))


def _unmeasured(why, extra=None):
    return (Check(TEST, UNMEASURED, None, '', why, extra=extra or {}),
            Check(NBR_TEST, UNMEASURED, None, '', why), extra or {})


def run(tic, eph, depth, st, cal, cutouts=None):
    """Returns (Check pixel.aperture_growth, Check pixel.neighbour_aperture, details).
    eph: dict(kind='periodic', P, t0, dur) or dict(kind='single', tc, dur), days. depth: fractional dip."""
    c = cal['aperture']
    lab = (f"score at least {c['decide_sigma']} sigma above {c['score_cut']} "
           f"(1 = on target, 0 = {c['plant_offset_pix']} px away)")
    g = st.get('gaia')
    if not g:
        return _unmeasured('no Gaia match for the target')
    import pandas as pd
    try:
        cutouts = cutouts if cutouts is not None else _data.lc.tesscut(int(tic), size=c['cutout_size'])
        sc = pd.DataFrame(_data.lc.gaia_cone(int(tic), radius_arcsec=c['scene_radius_arcsec']))
    except Exception as ex:
        return _unmeasured(f'cutout/Gaia fetch failed: {ex}'[:200])
    tid = int(g['source_id'])
    if len(sc):
        sc['source_id'] = sc['source_id'].astype('int64')
    if not len(sc) or tid not in set(sc['source_id']):
        sc = pd.concat([sc, pd.DataFrame([{k: g.get(k) for k in ('source_id', 'ra', 'dec', 'pmra', 'pmdec', 'phot_g_mean_mag')}])])
        sc['source_id'] = sc['source_id'].astype('int64')
    scene = sc[(sc['phot_g_mean_mag'] <= c['scene_gmax']) | (sc['source_id'] == tid)]

    secs, blank, badreg = [], [], []
    for sec, path in sorted(cutouts.items()):
        try:
            S = _sector(path, g, scene, tid, c, eph)
        except Exception:
            S = None
        if S == 'blank':
            blank.append(int(sec))
        elif S == 'registration':
            badreg.append(int(sec))
        elif S is not None and _pix.in_transit(S['t'], eph, 0.35).sum() >= 3:
            S['sector'] = int(sec); secs.append(S)
    det = dict(sectors_used=[S['sector'] for S in secs], sectors_blank=blank, sectors_bad_registration=badreg)
    if not secs:
        return _unmeasured('no sector with usable in-transit cutout data', det)

    real = {k: _measure(secs, eph, c, k) for k in ('inner', 'outer')}
    if real['inner'] is None or real['outer'] is None:
        return _unmeasured('transit not measurable in the cutouts', det)
    d_in, d_out = real['inner'][0], real['outer'][0]
    wsum = float(np.mean([S['on']['outer'] for S in secs]))
    total = d_out / wsum                                  # the whole dip, e-/s
    ks = c['null_days_single'] if eph['kind'] == 'single' else c['null_phases']
    null = []
    for k in ks:
        e = shifted(eph, k)
        base = {key: _measure(secs, e, c, key, real=eph) for key in ('inner', 'outer')}
        if base['inner'] is None or base['outer'] is None:
            continue
        rec = dict(k=k, inner=base['inner'][0], outer=base['outer'][0])
        for where in ('on', 'away'):
            p = {key: _measure(secs, e, c, key, plant=where, total=total, real=eph) for key in ('inner', 'outer')}
            rec[where] = p['inner'][0] / p['outer'][0] if p['inner'] and p['outer'] and p['outer'][0] != 0 else np.nan
        null.append(rec)
    det.update(missing_inner=d_in, missing_outer=d_out, total_dip=total, null=null,
               psf_sigma=float(np.median([S['psf_sigma'] for S in secs])),
               psf_sigma_fit=float(np.median([S['psf_sigma_fit'] for S in secs])),
               image_concentration=float(np.nanmedian([S['image_ratio'] for S in secs])))
    good = [n for n in null if np.isfinite(n['on']) and np.isfinite(n['away'])]
    if len(good) < c['min_null_points']:
        return _unmeasured(f"only {len(good)} transit-free times could be measured (need {c['min_null_points']})", det)
    sd_out = robust_sd([n['outer'] for n in good]); sd_in = robust_sd([n['inner'] for n in good])
    cands = [d / sd for d, sd in ((d_out, sd_out), (d_in, sd_in)) if sd > 0 and np.isfinite(d / sd)]
    snr = max(cands) if cands else np.nan
    on = float(np.median([n['on'] for n in good])); away = float(np.median([n['away'] for n in good]))
    sd_on = max(robust_sd([n['on'] for n in good]), robust_sd([n['away'] for n in good]))
    det.update(snr=snr, null_scatter_outer=sd_out, concentration_on_target=on, concentration_away=away,
               concentration_scatter=sd_on)
    if not np.isfinite(snr) or snr < c['min_snr']:
        return _unmeasured(f"dip too weak in our own photometry ({snr:.1f} times the transit-free scatter; need {c['min_snr']})", det)
    conc = d_in / d_out
    span = on - away
    if not np.isfinite(span) or span <= 0:
        return _unmeasured('planted dips on and off the target cannot be told apart', det)
    score = (conc - away) / span; sig = sd_on / span
    det.update(concentration=conc, score=score, score_sigma=sig)
    nbr = _neighbours(secs, eph, depth, g, sc, tid, c, total, ks)
    det['neighbours'] = nbr.extra.get('stars', []) if isinstance(nbr.extra, dict) else []
    why = (f"{conc:.2f} of the missing light is inside {c['r_in_pix']} px; a planted dip gives {on:.2f} on the target "
           f"and {away:.2f} one pixel away (score {score:.2f} +- {sig:.2f}, {len(secs)} sectors)")
    z = (score - c['score_cut']) / sig if np.isfinite(sig) and sig > 0 else np.nan
    det['score_z'] = z
    if not np.isfinite(z) or abs(z) < c['decide_sigma']:
        return (Check(TEST, UNMEASURED, score, lab, f"cannot tell on-target from {c['plant_offset_pix']} px away: the score is "
                      f"within {c['decide_sigma']} sigma of the cut. " + why, extra=det), nbr, det)
    return Check(TEST, PASS if z > 0 else FAIL, score, lab, why, extra=det), nbr, det


def _neighbours(secs, eph, depth, g, sc, tid, c, total, ks):
    """For each catalogued star bright enough to cause the dip and far enough to have its own circle: the
    missing light in a circle centred on it, against what that circle would hold if it were the source."""
    gt = float(g.get('phot_g_mean_mag') or np.nan)
    dmag_max = -2.5 * np.log10(depth) if depth and depth > 0 else np.nan
    if not (np.isfinite(gt) and np.isfinite(dmag_max)) or 'sep_arcsec' not in sc:
        return Check(NBR_TEST, UNMEASURED, None, '', 'target brightness, depth or neighbour list missing')
    cand = sc[(sc['source_id'] != tid) & (sc['sep_arcsec'] >= c['neighbour_min_sep_pix'] * _pix.ARCSEC_PER_PIX)
              & (sc['sep_arcsec'] <= c['neighbour_radius_arcsec']) & (sc['phot_g_mean_mag'] - gt <= dmag_max)]
    cand = cand.sort_values('phot_g_mean_mag').head(c['neighbour_max_stars'])
    win = max(c['baseline_window_days'], 4 * eph['dur'])
    rows = []
    for _, r in cand.iterrows():
        lcs = []
        for S in secs:
            ra, de = _pix._sky(r['ra'], r['dec'], r.get('pmra'), r.get('pmdec'), S['year'])
            x, y = [float(v) for v in S['wcs'].world_to_pixel_values(ra, de)]
            x += S['dx']; y += S['dy']
            ny, nx = S['fl'].shape[1:]
            rr = c['neighbour_r_pix']
            if not (rr < x < nx - 1 - rr and rr < y < ny - 1 - rr):
                continue
            wt = soft_circle((ny, nx), x, y, rr)
            yy, xx = np.mgrid[:ny, :nx]
            G = _pix.psf(xx, yy, x, y, S['psf_sigma']); G /= G.sum()
            lcs.append((S['t'], (S['fl'] * wt[None]).sum(axis=(1, 2)), float((G * wt).sum())))
        if not lcs:
            continue

        def at(e, real=None):
            out = []
            for t, f, _ in lcs:
                if real is not None:
                    keep = ~_pix.in_transit(t, real, 1.0); t, f = t[keep], f[keep]
                out.append(missing_light(t, f, e, win) if len(t) > 20 else None)
            return combine(out, c['sector_clip_sigma'])
        m = at(eph)
        nulls = [x[0] for x in (at(shifted(eph, k), eph) for k in ks) if x is not None]
        if m is None or len(nulls) < c['min_null_points']:
            continue
        sd = robust_sd(nulls); expect = total * float(np.mean([q for _, _, q in lcs]))
        rows.append(dict(source_id=int(r['source_id']), G=float(r['phot_g_mean_mag']), sep=float(r['sep_arcsec']),
                         missing=m[0], scatter=sd, expected_if_source=expect,
                         excluded=bool(sd > 0 and (expect - m[0]) / sd > c['neighbour_exclude_sigma'])))
    notex = [x for x in rows if not x['excluded']]
    return Check(NBR_TEST, INFO, len(notex), '0',
                 f"{len(rows)} neighbours bright enough to cause the dip and at least {c['neighbour_min_sep_pix']} px away "
                 f"were measured; {len(notex)} not excluded by a circle centred on them", extra=dict(stars=rows))
