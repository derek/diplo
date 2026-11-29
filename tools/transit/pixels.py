"""Which star in the image actually dims? Difference images, host fit and faint-neighbour limit.

For each TESS sector (TESScut cutout through lccache):
1. detrend every pixel with a running median that skips the transits;
2. difference image = out-of-transit minus in-transit, with per-pixel noise from the out-of-transit
   scatter;
3. fit a star-shaped blob (Gaussian PSF) placed at EVERY Gaia star within `radius` (positions moved to
   the observation date with proper motion, and tied to where the target really sits in that image,
   which cancels small WCS errors); sum chi2 over sectors. The best-fitting position is the host;
4. control: plant a fake dip of the same depth on the target at other times and run the same fit. It
   must come back on the target, or the test has no power (then UNMEASURED).
Faint-neighbour limit: a neighbour can only cause the dip if it is bright enough to lose the missing
light, dmag <= -2.5 log10(depth). Every catalogued star inside that limit is listed with the test that
excludes it (here: its chi2 penalty against the target).

Ported from run 2's diffcen.py + hostfit.py (run 1's pix.py had a variable bug; not reused).
"""
import numpy as np
from scipy.optimize import least_squares, nnls
from scipy.ndimage import median_filter

from .outcome import Check, PASS, FAIL, UNMEASURED, INFO
from . import data as _data

ARCSEC_PER_PIX = 21.0


def psf(xx, yy, x0, y0, s):
    return np.exp(-((xx - x0) ** 2 + (yy - y0) ** 2) / (2 * s * s))


def _year(btjd):
    return 2000.0 + (btjd + 2457000 - 2451544.5) / 365.25


def _sky(ra, dec, pmra, pmdec, yr):
    dt = yr - 2016.0
    pmra = 0.0 if pmra is None or pmra != pmra else pmra
    pmdec = 0.0 if pmdec is None or pmdec != pmdec else pmdec
    return ra + pmra * dt / 3.6e6 / np.cos(np.radians(dec)), dec + pmdec * dt / 3.6e6


def in_transit(t, eph, frac):
    if eph['kind'] == 'single':
        return np.abs(t - eph['tc']) < frac * eph['dur']
    x = (((t - eph['t0']) / eph['P'] + 0.5) % 1 - 0.5) * eph['P']
    return np.abs(x) < frac * eph['dur']


def shifted(eph):
    """Ephemeris for the control: same shape, at times with no real transit."""
    e = dict(eph)
    if eph['kind'] == 'single':
        e['tc'] = eph['tc'] + 2.0
    else:
        e['t0'] = eph['t0'] + 0.5 * eph['P']
    return e


def sector_images(path, eph, inject=None):
    """Difference image etc. for one cutout. inject=(depth, x, y, sigma, amp) plants a fake dip on the target."""
    from astropy.io import fits
    from astropy.wcs import WCS
    with fits.open(path) as h:
        d = h[1].data; w = WCS(h[2].header)
        t = np.asarray(d['TIME'], float); fl = np.asarray(d['FLUX'], float); q = np.asarray(d['QUALITY'])
    g = (q == 0) & np.isfinite(t) & np.all(np.isfinite(fl), axis=(1, 2))
    t, fl = t[g], fl[g]
    if len(t) < 50:
        return None
    core = in_transit(t, eph, 0.35); intr = in_transit(t, eph, 0.7)
    if core.sum() < 3:
        return None
    if inject is not None:
        depth, x0, y0, s, amp = inject
        yy, xx = np.mgrid[:fl.shape[1], :fl.shape[2]]
        fl = fl.copy(); fl[intr] -= depth * amp * psf(xx, yy, x0, y0, s)[None]
    cad = np.median(np.diff(t)); n = int(max(0.5, 3 * eph['dur']) / cad) | 1
    R = np.full_like(fl, np.nan)
    for seg in np.split(np.arange(len(t)), np.where(np.diff(t) > 0.3)[0] + 1):
        m = intr[seg]
        if len(seg) < n // 2 or m.all() or (~m).sum() < 5:
            continue
        y = fl[seg].copy(); tt = t[seg]
        if m.any():
            flat = y.reshape(len(seg), -1)
            for j in range(flat.shape[1]):
                flat[m, j] = np.interp(tt[m], tt[~m], flat[~m, j])
            y = flat.reshape(y.shape)
        R[seg] = fl[seg] - median_filter(y, size=(n, 1, 1), mode='nearest')
    ok = np.all(np.isfinite(R), axis=(1, 2)); oot = ok & ~intr; a = ok & core
    if a.sum() < 3 or oot.sum() < 20:
        return None
    Dimg = -R[a].mean(0); E = R[oot].std(0) / np.sqrt(a.sum())
    O = np.median(fl[oot], 0)
    return dict(t=t, Dimg=Dimg, E=np.maximum(E, 1e-9), O=O, wcs=w, n_in=int(a.sum()), year=_year(np.median(t)))


def _fit_target(img, px, py):
    """Old single-star centring (kept for reference): locks onto a brighter neighbour when the target is
    faint, so it is no longer used. See register()."""
    O = img['O']; yy, xx = np.mgrid[:O.shape[0], :O.shape[1]]
    box = (np.abs(xx - px) <= 2.5) & (np.abs(yy - py) <= 2.5)
    r = least_squares(lambda p: (p[0] * psf(xx, yy, p[1], p[2], p[3]) + p[4] - O)[box],
                      [max(O[box].max(), 1), px, py, 0.8, np.median(O)],
                      bounds=([0, px - 1.5, py - 1.5, 0.4, -np.inf], [np.inf, px + 1.5, py + 1.5, 2.0, np.inf]))
    return r.x   # amp, x, y, sigma, bg


def register(img, scene, target_id, max_shift, max_stars=25):
    """Fit the median image with a PSF at every bright Gaia star in the cutout (free fluxes, one common
    shift dx, dy and width). Tying the shift to the whole scene stops a faint target from being
    'centred' on a brighter neighbour. Returns (target_flux, dx, dy, sigma) or None if the shift is
    larger than max_shift pixels (then the WCS cannot be trusted for this sector)."""
    O = img['O']; ny, nx = O.shape; yy, xx = np.mgrid[:ny, :nx]
    pos = []
    for _, r in scene.iterrows():
        ra, de = _sky(r['ra'], r['dec'], r.get('pmra'), r.get('pmdec'), img['year'])
        x, y = [float(v) for v in img['wcs'].world_to_pixel_values(ra, de)]
        if -2 <= x <= nx + 1 and -2 <= y <= ny + 1:
            pos.append((int(r['source_id']), x, y, float(r.get('phot_g_mean_mag') or 99)))
    # only the brightest stars shape the image; hundreds of faint ones (crowded fields) make the flux fit
    # degenerate (seen on TIC 193980106: 180 stars, target flux fitted as 0)
    pos = sorted(pos, key=lambda p: p[3])[:max_stars] + [p for p in sorted(pos, key=lambda p: p[3])[max_stars:] if p[0] == target_id]
    ids = [p[0] for p in pos]
    if target_id not in ids:
        return None
    P = np.array([[p[1], p[2]] for p in pos]); w = 1.0 / np.sqrt(np.maximum(O, 1.0)).ravel()

    def design(dx, dy, s):
        return np.vstack([psf(xx, yy, P[i, 0] + dx, P[i, 1] + dy, s).ravel() for i in range(len(P))] + [np.ones(O.size)]).T

    def solve(M):           # star fluxes >= 0 (nnls); background free (+1 and -1 columns)
        A = np.hstack([M, -M[:, -1:]])
        a, _ = nnls(A, O.ravel() * w)
        return A, a

    def resid(q):
        A, a = solve(design(*q) * w[:, None])
        return A @ a - O.ravel() * w

    best = None
    for s0 in (0.8, 1.2):
        r = least_squares(resid, [0.0, 0.0, s0], bounds=([-2, -2, 0.4], [2, 2, 2.0]))
        if best is None or r.cost < best.cost:
            best = r
    dx, dy, s = best.x
    if np.hypot(dx, dy) > max_shift:
        return None
    A, a = solve(design(dx, dy, s) * w[:, None])
    if a[ids.index(target_id)] <= 0:
        return None                  # target not seen in the image: positions cannot be trusted
    return float(a[ids.index(target_id)]), float(dx), float(dy), float(s)


def host_fit(images, stars, target_id):
    """chi2 of the summed difference images for a single PSF at each candidate star."""
    tot = {sid: 0.0 for sid in stars['source_id']}; null = 0.0; used = 0
    for img in images:
        if img['psf_sigma'] > 1.5:
            continue
        used += 1
        D, E = img['Dimg'], img['E']; yy, xx = np.mgrid[:D.shape[0], :D.shape[1]]
        b = (D / E).ravel()
        for _, r in stars.iterrows():
            ra, de = _sky(r['ra'], r['dec'], r.get('pmra'), r.get('pmdec'), img['year'])
            x, y = [float(v) for v in img['wcs'].world_to_pixel_values(ra, de)]
            x += img['dx']; y += img['dy']
            M = np.vstack([psf(xx, yy, x, y, img['psf_sigma']).ravel(), np.ones(D.size)]).T / E.ravel()[:, None]
            a, *_ = np.linalg.lstsq(M, b, rcond=None)
            tot[r['source_id']] += float(np.sum((b - M @ a) ** 2))
        null += float(np.sum((b - b.mean()) ** 2))
    if not used:
        return None
    s = stars.copy()
    s['chi2'] = s['source_id'].map(tot)
    s['dchi2_vs_target'] = s['chi2'] - tot[target_id]
    s['dchi2_vs_nodip'] = null - s['chi2']
    return s.sort_values('chi2'), used


def _position(r):
    """ra, dec (deg, Gaia DR3 epoch 2016.0) and proper motion (mas/yr) of a ranked star, None where missing."""
    out = {}
    for k in ('ra', 'dec', 'pmra', 'pmdec'):
        try:
            v = float(r[k])
            out[k] = v if np.isfinite(v) else None
        except (KeyError, TypeError, ValueError):
            out[k] = None
    return out


def run(tic, eph, depth, st, cal, cutouts=None, radius=None):
    """Returns (Check pixel.host, Check pixel.centroid, details dict)."""
    c = cal['pixels']
    radius = radius or c['radius_arcsec']
    lab = f"target best host; others dchi2 > {c['min_dchi2_others']}; control on target"
    g = st.get('gaia')
    if not g:
        return (Check('pixel.host', UNMEASURED, None, lab, 'no Gaia match for the target'),
                Check('pixel.centroid', UNMEASURED, None, '', ''), {})
    try:
        from .progress import note
        if cutouts is None:
            note('downloading TESS image cut-outs (slow the first time)')
        cutouts = cutouts if cutouts is not None else _data.lc.tesscut(int(tic), size=c['cutout_size'])
        note('looking up nearby stars in Gaia')
        cone = _data.lc.gaia_cone(int(tic), radius_arcsec=radius)
        note(f'fitting the dip in {len(cutouts)} sector images')
    except Exception as ex:
        return (Check('pixel.host', UNMEASURED, None, lab, f'cutout/Gaia fetch failed: {ex}'[:200]),
                Check('pixel.centroid', UNMEASURED, None, '', ''), {})
    import pandas as pd
    cone = pd.DataFrame(cone)
    cone['source_id'] = cone['source_id'].astype('int64')
    tid = int(g['source_id'])
    if tid not in set(cone['source_id']):
        cone = pd.concat([cone, pd.DataFrame([{k: g.get(k) for k in ('source_id', 'ra', 'dec', 'pmra', 'pmdec', 'phot_g_mean_mag')}])])
        cone['source_id'] = cone['source_id'].astype('int64')
    sepcol = 'sep_arcsec' if 'sep_arcsec' in cone else None
    stars = cone if sepcol is None else cone[cone[sepcol] <= radius]

    try:
        sc = pd.DataFrame(_data.lc.gaia_cone(int(tic), radius_arcsec=c['scene_radius_arcsec']))
        sc['source_id'] = sc['source_id'].astype('int64')
        sc = sc[(sc['phot_g_mean_mag'] <= c['scene_gmax']) | (sc['source_id'] == tid)]
        if tid not in set(sc['source_id']):
            sc = pd.concat([sc, stars[stars['source_id'] == tid]])
    except Exception as ex:
        return (Check('pixel.host', UNMEASURED, None, lab, f'Gaia scene fetch failed: {ex}'[:200]),
                Check('pixel.centroid', UNMEASURED, None, '', ''), {})
    skipped = {'registration': 0}

    def build(e, inject_depth=None):
        out = []
        for sec, path in sorted(cutouts.items()):
            try:
                img = sector_images(path, e)
                if img is None:
                    continue
                reg = register(img, sc, tid, c['max_registration_shift_pix'], c.get('scene_max_stars', 25))
                if reg is None:
                    skipped['registration'] += inject_depth is None
                    continue
                amp, dx, dy, s = reg
                ra, de = _sky(g['ra'], g['dec'], g.get('pmra'), g.get('pmdec'), img['year'])
                px, py = [float(v) for v in img['wcs'].world_to_pixel_values(ra, de)]
                ox, oy = px + dx, py + dy
                if inject_depth is not None:
                    img = sector_images(path, e, inject=(inject_depth, ox, oy, s, amp))
                    if img is None:
                        continue
                img.update(sector=int(sec), dx=dx, dy=dy, psf_sigma=float(s), amp=float(amp), ox=ox, oy=oy)
                out.append(img)
            except Exception:
                continue
        return out

    imgs = build(eph)
    if not imgs:
        return (Check('pixel.host', UNMEASURED, None, lab, 'no sector with in-transit cutout data'),
                Check('pixel.centroid', UNMEASURED, None, '', ''), {})
    hf = host_fit(imgs, stars, tid)
    ctrl = host_fit(build(shifted(eph), inject_depth=depth), stars, tid)
    if hf is None:
        return (Check('pixel.host', UNMEASURED, None, lab, 'all sectors had a broad PSF'),
                Check('pixel.centroid', UNMEASURED, None, '', ''), {})
    res, used = hf
    best = int(res.iloc[0]['source_id'])
    trow = res[res['source_id'] == tid].iloc[0]
    others = res[res['source_id'] != tid]
    det = float(trow['dchi2_vs_nodip'])
    ctrl_best = int(ctrl[0].iloc[0]['source_id']) if ctrl else None
    gt = float(g.get('phot_g_mean_mag') or np.nan)
    dmag_max = -2.5 * np.log10(depth) if depth > 0 else np.nan
    gcol = 'phot_g_mean_mag'
    inside = others[(others[gcol] - gt) <= dmag_max] if gcol in others and dmag_max == dmag_max else others.iloc[:0]
    details = dict(best_host=best, target=tid, sectors_used=used, sectors_bad_registration=skipped['registration'],
                   shifts_pix=[round(float(np.hypot(i['dx'], i['dy'])), 2) for i in imgs], target_dchi2_vs_nodip=det,
                   control_best=ctrl_best, dmag_max=float(dmag_max),
                   ranking=res.head(8)[['source_id', gcol] + ([sepcol] if sepcol else []) + ['chi2', 'dchi2_vs_target', 'dchi2_vs_nodip']].to_dict('records'),
                   inside_limit=[dict(source_id=int(r['source_id']), G=float(r[gcol]), sep=float(r[sepcol]) if sepcol else None,
                                      **_position(r),           # Gaia DR3 (epoch 2016) position: lets TRICERATOPS find the star
                                      dchi2_vs_target=float(r['dchi2_vs_target']),
                                      excluded=bool(r['dchi2_vs_target'] > c['min_dchi2_others'])) for _, r in inside.iterrows()])
    if det < c['min_detection_dchi2']:
        host = Check('pixel.host', UNMEASURED, det, lab, 'dip too weak in the pixels to locate', extra=details)
    elif ctrl_best != tid:
        host = Check('pixel.host', UNMEASURED, det, lab, 'control (fake dip on target) not recovered on target', extra=details)
    elif best != tid:
        r0 = res.iloc[0]
        sep = f", {float(r0[sepcol]):.1f}\" away" if sepcol else ''
        host = Check('pixel.host', FAIL, float(-res.iloc[0]['dchi2_vs_target']), lab,
                     f"dip is on Gaia DR3 {best} (G={float(r0[gcol]):.1f}{sep}), not the target", extra=details)
    else:
        m = float(others['dchi2_vs_target'].min()) if len(others) else np.inf
        host = Check('pixel.host', PASS if m > c['min_dchi2_others'] else FAIL, m, lab,
                     'target is the best host' + ('' if m > c['min_dchi2_others'] else '; a neighbour fits almost as well'),
                     extra=details)
    # free-position offset of the difference image from the target (arcsec), weighted over sectors
    offs = []
    for img in imgs:
        D, E = img['Dimg'], img['E']; yy, xx = np.mgrid[:D.shape[0], :D.shape[1]]
        try:
            r = least_squares(lambda p: ((p[0] * psf(xx, yy, p[1], p[2], img['psf_sigma']) + p[3] - D) / E).ravel(),
                              [max(D.max(), 1e-3), img['ox'], img['oy'], 0],
                              bounds=([-np.inf, img['ox'] - 4, img['oy'] - 4, -np.inf], [np.inf, img['ox'] + 4, img['oy'] + 4, np.inf]))
            J = r.jac; cov = np.linalg.pinv(J.T @ J) * max(np.sum(r.fun ** 2) / (r.fun.size - 4), 1)
            e = np.sqrt((cov[1, 1] + cov[2, 2]) / 2) * ARCSEC_PER_PIX
            offs.append((np.hypot(r.x[1] - img['ox'], r.x[2] - img['oy']) * ARCSEC_PER_PIX, e))
        except Exception:
            pass
    if offs:
        # median, not an inverse-variance mean: one sector whose fit never moved (offset 0, tiny error)
        # would otherwise dominate (seen on TIC 38699429: weighted mean 1e-8")
        cen = Check('pixel.centroid', INFO, float(np.median([o for o, _ in offs])), 'arcsec',
                    f'median offset over {len(offs)} sectors; median single-sector error {np.median([e for _, e in offs]):.1f}"')
    else:
        cen = Check('pixel.centroid', UNMEASURED, None, 'arcsec', 'no free fit converged')
    return host, cen, details
