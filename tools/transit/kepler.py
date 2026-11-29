"""Kepler and K2 light curves as a second look at a survivor (calibration/kepler_v2.yaml; v1 kept for the record).

In plain words: Kepler (2009-2013) and its second mission K2 (2014-2018) watched a few per cent of the stars TESS
looks at, with pixels five times sharper. For a survivor they also watched, we look for the same dips in the old
data, at the TESS period (allowed to drift a little over the years in between) and at the TESS duration:

- kepler.transit: is the dip there, and as deep? A dip that should be easy to see but is missing, or one much
  shallower in Kepler's sharper pixels, points to a neighbouring star.
- kepler.secondary: a second, smaller dip half an orbit later points to an eclipsing pair of stars.
- kepler.odd_even: alternating deep and shallow dips mean the period is really twice as long: an eclipsing pair.

Versions 1 and 2 are information only: outcome 'info', extra['flag'] True (flagged), False (looked, fine) or None (not
measured, including "Kepler and K2 never watched this star"). Runs for survivors only; the archive look-up is one
cached query per star, and light curves are downloaded only for the few stars Kepler or K2 watched.

    from transit import kepler
    checks = kepler.run(tic, P=11.7, t0=1326.0, dur=0.12, depth=0.002)
"""
import math, os

import numpy as np
import yaml

from . import data as _data
from .outcome import Check, INFO, ok
from .periodic import detrend

HERE = os.path.dirname(os.path.abspath(__file__))
from .paths import CAL_DIR
TESTS = ('kepler.transit', 'kepler.secondary', 'kepler.odd_even')


def load(version=2):
    path = os.path.join(CAL_DIR, f'kepler_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _info(test, flag, value, cut, reason, **extra):
    word = {True: 'FLAGGED', False: 'not flagged', None: 'not measured'}[flag]
    return Check(test, INFO, value, cut, f'{word}: {reason}', extra=dict(flag=flag, **extra))


def _lc_fn():
    fn = getattr(_data.lc, 'kepler_lc', None)
    if fn is None:                                   # the shared working copy can lag the repo
        from .gaia_checks import _snapshot_lc
        fn = _snapshot_lc().kepler_lc
    return fn


def prepare(d, dur, cal):
    """Good points, detrended per stretch of data. Returns t (BTJD), f (relative flux), sd (robust scatter)."""
    t, f, q = np.asarray(d['time'], float), np.asarray(d['flux'], float), np.asarray(d['quality'])
    m = (q == 0) & np.isfinite(t) & np.isfinite(f)
    t, f, seg = t[m], f[m], np.asarray(d['segment'])[m]
    if len(t) < 50:
        return t, f, math.nan
    win = max(cal['search']['detrend_window_durations'] * dur, cal['search']['detrend_window_min_days'])
    out = np.full_like(f, np.nan)
    for s in np.unique(seg):                         # Kepler quarters / K2 campaigns are detrended separately
        k = seg == s
        cad = np.median(np.diff(t[k])) if k.sum() > 2 else 0.0204
        out[k] = detrend(t[k], f[k], win, cad)
    g = np.isfinite(out)
    t, f = t[g], out[g] - 1.0
    sd = 1.4826 * np.median(np.abs(f - np.median(f)))
    return t, f, sd


def box(t, f, P, t0, dur, phase=0.0):
    """Mean drop (positive = dip) and number of points inside a box of width dur centred at `phase` of P."""
    ph = (((t - t0) / P - phase) + 0.5) % 1 - 0.5
    m = np.abs(ph * P) < dur / 2
    return (-float(np.mean(f[m])) if m.any() else math.nan), int(m.sum()), m


def best_ephemeris(t, f, sd, P, t0, dur, cal):
    """Strongest box dip within +-period_range_frac of P, any phase. Returns (S/N, P, t0, depth, n_in)."""
    span = t.max() - t.min()
    step_ph = cal['search']['phase_step_frac'] * dur
    n_cyc = max(span / P, 1.0)
    dP = step_ph / n_cyc
    rng = cal['search']['period_range_frac'] * P
    periods = np.arange(P - rng, P + rng + dP / 2, dP)
    best = (-math.inf, P, t0, math.nan, 0)
    for Pk in periods:
        nb = max(int(round(Pk / step_ph)), 8)
        idx = (((t - t0) / Pk) % 1 * nb).astype(np.int64) % nb
        s = np.bincount(idx, f, nb); c = np.bincount(idx, minlength=nb).astype(float)
        w = max(int(round(dur / (Pk / nb))), 1)
        ker = np.ones(w)
        ss = np.convolve(np.concatenate([s, s[:w - 1]]), ker, 'valid')[:nb]
        cc = np.convolve(np.concatenate([c, c[:w - 1]]), ker, 'valid')[:nb]
        with np.errstate(invalid='ignore', divide='ignore'):
            snr = np.where(cc > 0, -ss / cc / (sd / np.sqrt(np.maximum(cc, 1))), -np.inf)
        j = int(np.argmax(snr))
        if snr[j] > best[0]:
            centre = t0 + ((j + w / 2) / nb) * Pk
            best = (float(snr[j]), float(Pk), float(centre), float(-ss[j] / cc[j]), int(cc[j]))
    return best


def run(tic, P=None, t0=None, dur=None, depth=None, cal=None, lc_fn=None):
    """All Kepler/K2 checks for one survivor. Never raises on data problems: anything missing is 'not measured'."""
    cal = cal or load()
    c = cal['checks']
    nm = lambda why: [_info(t, None, None, '', why) for t in TESTS]
    try:
        d = (lc_fn or _lc_fn())(int(tic))
    except Exception as e:
        return nm(f'Kepler/K2 look-up failed ({type(e).__name__})')
    if d is None:
        return nm('Kepler and K2 never watched this star')
    if P is None or not (ok(P) and ok(dur) and ok(depth)) or P <= 0 or dur <= 0:
        return nm('needs a period, duration and depth (single dips are not checked yet)')
    t, f, sd = prepare(d, dur, cal)
    if not ok(sd) or sd <= 0:
        return nm('too few good Kepler/K2 points')
    missions = sorted({p['mission'] for p in d.meta.get('products', [])})
    where = '/'.join(missions) or 'Kepler'
    snr, Pk, tk, dk, nin = best_ephemeris(t, f, sd, P, t0 if ok(t0) else t.min(), dur, cal)
    if nin < cal['search']['min_points_in_transit']:
        return nm(f'only {nin} good {where} points inside the dips')
    e_dk = sd / math.sqrt(nin)
    exp_snr = depth / e_dk
    ct = c['transit']
    if snr >= ct['detect_snr'] and ct.get('core_frac'):   # v2: depth from the middle of the dip, like TESS's fit
        dcore, ncore, _ = box(t, f, Pk, tk, ct['core_frac'] * dur)
        if ncore >= cal['search']['min_points_in_transit'] // 2 and ok(dcore):
            dk, e_dk = dcore, sd / math.sqrt(ncore)
    ratio = dk / depth
    seen = snr >= ct['detect_snr']
    if not seen:
        flag = bool(exp_snr >= ct['expect_snr_for_missing'] and snr < ct['missing_snr'])
        out = [_info(ct['test'], flag, ratio, f"seen at S/N >= {ct['detect_snr']}",
                     f'no clear dip in {where} at the TESS period (best S/N {snr:.1f}; TESS depth would give '
                     f'S/N {exp_snr:.0f})' + (': the dips may come from a neighbour TESS blends in' if flag else ''),
                     snr=snr, expected_snr=exp_snr, mission=where)]
        return out + [_info(t, None, None, '', f'no clear dip in {where} to compare') for t in TESTS[1:]]
    low = ratio < ct['depth_ratio_low'] and (depth - dk) / e_dk > ct['sigma']
    out = [_info(ct['test'], bool(low), ratio, f"depth ratio >= {ct['depth_ratio_low']} (or within {ct['sigma']} sigma)",
                 f'{where} sees the dip at P = {Pk:.6g} d, S/N {snr:.0f}, depth {dk * 1e6:.0f} ppm vs TESS '
                 f'{depth * 1e6:.0f} ppm (ratio {ratio:.2f})' + (': much shallower in sharper pixels, a sign of a '
                                                                  'neighbour' if low else ''),
                 snr=snr, P=Pk, t0_btjd=tk, depth=dk, depth_err=e_dk, mission=where)]
    d2, n2, _ = box(t, f, Pk, tk, dur, phase=0.5)
    s2 = d2 / (sd / math.sqrt(n2)) if n2 else math.nan
    cs = c['secondary']
    mfp = cs.get('min_frac_of_primary', 0.0)
    sec_flag = bool(ok(s2) and s2 > cs['snr'] and d2 > mfp * dk) if n2 else None
    out.append(_info(cs['test'], sec_flag, d2 if n2 else None,
                     f"S/N <= {cs['snr']} or below {mfp:.0%} of the main dip, at phase 0.5",
                     f'dip half an orbit later: {d2 * 1e6:.0f} ppm, S/N {s2:.1f}' if n2 else 'no points at phase 0.5',
                     snr=s2))
    ph = (t - tk) / Pk
    cyc = np.round(ph).astype(np.int64)
    inb = np.abs((ph - cyc) * Pk) < dur / 2
    od, ev = inb & (cyc % 2 == 1), inb & (cyc % 2 == 0)
    co = c['odd_even']
    if od.sum() >= 5 and ev.sum() >= 5:
        a, b = -f[od].mean(), -f[ev].mean()
        z = abs(a - b) / (sd * math.sqrt(1 / od.sum() + 1 / ev.sum()))
        frac = abs(a - b) / max(abs(a), abs(b), 1e-12)
        mf = co.get('min_frac', 0.0)
        out.append(_info(co['test'], bool(z > co['sigma'] and frac > mf), z,
                         f"odd and even dips within {co['sigma']} sigma or {mf:.0%}",
                         f'odd dips {a * 1e6:.0f} ppm, even {b * 1e6:.0f} ppm ({z:.1f} sigma, {frac:.0%} apart)',
                         odd=a, even=b))
    else:
        out.append(_info(co['test'], None, None, '', 'too few points in odd or even dips'))
    return out
