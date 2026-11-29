"""Get a star's light curve and basic numbers, always through the shared cache (lccache).

    from transit import data
    L = data.load(38699429)        # dict of numpy arrays, or raises data.Unavailable
    L['t'], L['f']                  # BTJD days, PDCSAP flux normalised to 1 in each sector
    S = data.star(38699429)         # TIC radius/mass/Teff + the Gaia DR3 row (DR2->DR3 resolved)

An archive outage (lc.FetchError) or a star with no data raises `Unavailable`; callers record that
star as UNMEASURED, never as a pass or a fail.
"""
import os, sys
import numpy as np

SHARED = os.environ.get('LCCACHE_DIR', '/mnt/project-files/shared-data')
if os.path.isdir(SHARED) and SHARED not in sys.path:
    sys.path.insert(0, SHARED)
try:
    import lccache as lc                     # the project's working copy
except ImportError:                          # fall back to the snapshot in tools/
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import lccache as lc

KEYS = ('t', 'f', 'e', 'q', 'b', 'c1', 'c2', 's', 'cam', 'ccd')


class Unavailable(RuntimeError):
    """No usable data (outage, nothing observed, all flagged). Record as unmeasured."""


def from_bundle(d):
    """lccache LightCurve -> plain arrays, PDCSAP flux and background normalised per sector."""
    t = np.asarray(d['time'], float)
    g = np.isfinite(t)
    sec = np.asarray(d['sector'])[g]
    f = np.asarray(d['pdcsap_flux'], float)[g]
    e = np.asarray(d['pdcsap_flux_err'], float)[g]
    q = np.asarray(d['quality'])[g].astype(np.int64)
    b = np.asarray(d['sap_bkg'], float)[g]
    c1 = np.asarray(d['mom_centr1'], float)[g]
    c2 = np.asarray(d['mom_centr2'], float)[g]
    t = t[g]
    cam = np.zeros(len(t), np.int16); ccd = np.zeros(len(t), np.int16)
    per = d.meta.get('per_sector', {}) if hasattr(d, 'meta') else {}
    fn = np.full(len(t), np.nan); en = np.full(len(t), np.nan); bn = np.full(len(t), np.nan)
    for s in np.unique(sec):
        m = sec == s
        good = m & (q == 0) & np.isfinite(f)
        if good.sum() < 10:
            continue
        med = np.nanmedian(f[good])
        fn[m] = f[m] / med; en[m] = e[m] / med; bn[m] = b[m] / med
        h = per.get(int(s), per.get(str(int(s)), {}))
        cam[m] = int(h.get('CAMERA', 0) or 0); ccd[m] = int(h.get('CCD', 0) or 0)
    o = np.argsort(t, kind='stable')
    L = dict(t=t[o], f=fn[o], e=en[o], q=q[o], b=bn[o], c1=c1[o], c2=c2[o], s=sec[o].astype(np.int16),
             cam=cam[o], ccd=ccd[o])
    if not np.isfinite(L['f']).any():
        raise Unavailable('no sector with enough good cadences')
    return L


def load(tic, source='tess-spoc', sectors=None):
    try:
        d = lc.lightcurve(int(tic), source, sectors=sectors)
    except lc.FetchError as e:
        raise Unavailable(f'archive error: {e}') from e
    if d is None or len(d.get('time', [])) == 0:
        raise Unavailable('no light curve in the archive')
    return from_bundle(d)


def good(L):
    """Mask of usable cadences: QUALITY == 0 and finite flux."""
    return (L['q'] == 0) & np.isfinite(L['f']) & np.isfinite(L['t'])


def subset(L, mask):
    return {k: (v[mask] if isinstance(v, np.ndarray) and len(v) == len(mask) else v) for k, v in L.items()}


def star(tic, gaia=True):
    """TIC row values the gates need, plus (gaia=True) the Gaia DR3 row. Missing values are NaN (-> unmeasured).
    The search itself needs no Gaia row; skipping it avoids a slow archive call per star."""
    out = dict(tic=int(tic))
    try:
        r = lc.tic_info(int(tic))
    except lc.FetchError as e:
        raise Unavailable(f'TIC look-up failed: {e}') from e
    r = r if isinstance(r, dict) else dict(r)
    f = lambda k: float(r[k]) if r.get(k) is not None else np.nan
    out.update(rad=f('rad'), mass=f('mass'), teff=f('Teff'), logg=f('logg'), tmag=f('Tmag'), kmag=f('Kmag'),
               e_kmag=f('e_Kmag'), ra=f('ra'), dec=f('dec'), contratio=f('contratio'), d=f('d'))
    if not gaia:
        out['gaia'] = None
        return out
    import time
    for k in range(3):                           # the Gaia mirror drops connections now and then
        try:
            g = lc.gaia_for_tic(int(tic))
            out['gaia'] = dict(g) if g is not None else None
            out.pop('gaia_error', None)
            break
        except Exception as e:                   # outage or no match: leave unmeasured
            out['gaia'] = None; out['gaia_error'] = str(e)
            time.sleep(5 * (k + 1))
    return out
