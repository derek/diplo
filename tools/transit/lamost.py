"""LAMOST spectra as a second opinion on a survivor's star (calibration/lamost_v1.yaml).

In plain words: LAMOST took low-resolution spectra of millions of northern stars. A spectrum measures the
temperature and the surface gravity (logg) directly. logg tells a small dwarf star from a big one: if the star
is really bigger than we think, the "planet" is bigger too. Spectra from several nights also show whether the
star's speed changes, which a companion star would cause. Runs for survivors only: one cached cone look-up
(lccache.lamost_cone) per star.

Version 1 is information only: outcome 'info', extra['flag'] True (disagree), False (agree) or None (not measured).

    from transit import lamost
    checks = lamost.run(st, sm)        # st = data.star(tic); sm = star.measure(st)
"""
import math, os

import yaml

from . import data as _data
from .outcome import Check, INFO, num, ok

HERE = os.path.dirname(os.path.abspath(__file__))
from .paths import CAL_DIR
TESTS = ('stellar.lamost_teff', 'stellar.lamost_logg', 'stellar.lamost_rv')


def load(version=1):
    path = os.path.join(CAL_DIR, f'lamost_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _info(test, flag, value, cut, reason, **extra):
    word = {True: 'FLAGGED', False: 'not flagged', None: 'not measured'}[flag]
    return Check(test, INFO, value, cut, f'{word}: {reason}', extra=dict(flag=flag, **extra))


def _cone():
    fn = getattr(_data.lc, 'lamost_cone', None)
    if fn is None:                              # the shared working copy can lag the repo
        from .gaia_checks import _snapshot_lc
        fn = _snapshot_lc().lamost_cone
    return fn


def our_logg(sm):
    """(logg, error) in cgs from transit/star.py's M and R (solar units), or (nan, nan)."""
    M, Me, R, Re = (num((sm or {}).get(k)) for k in ('M', 'M_e', 'R', 'R_e'))
    if not (ok(M) and ok(R) and M > 0 and R > 0):
        return math.nan, math.nan
    g = 4.438 + math.log10(M / R ** 2)
    e = math.hypot((Me if ok(Me) else 0.1 * M) / M, 2 * (Re if ok(Re) else 0.05 * R) / R) / math.log(10)
    return g, e


def teff_check(st, best, cal):
    c = cal['checks']['teff']
    T, Tl, Tle = num((st or {}).get('teff')), num(best.get('Teff')), num(best.get('e_Teff'))
    cut = f"within max({c['max_diff_k']} K, 3 sigma)"
    if not (ok(T) and ok(Tl)):
        return _info(c['test'], None, None, cut, 'no TIC or LAMOST temperature')
    lim = max(c['max_diff_k'], 3 * Tle if ok(Tle) else 0)
    d = abs(T - Tl)
    return _info(c['test'], bool(d > lim), Tl, cut, f'TIC {T:.0f} K vs LAMOST {Tl:.0f} K ({d:.0f} K apart)')


def logg_check(sm, best, cal):
    c = cal['checks']['logg']
    g, ge = our_logg(sm)
    gl, gle = num(best.get('logg')), num(best.get('e_logg'))
    cut = f"within {c['max_diff_dex']} dex or 3 sigma"
    if not ok(g):
        return _info(c['test'], None, None, cut, 'our star mass and radius were not measured')
    if not ok(gl):
        return _info(c['test'], None, None, cut, 'no LAMOST surface gravity')
    d = abs(g - gl)
    z = d / math.hypot(ge, gle if ok(gle) else 0.0) if ge > 0 else math.inf
    flag = bool(d > c['max_diff_dex'] and z > 3)
    hint = ' (LAMOST says a bigger star)' if flag and gl < g else ''
    return _info(c['test'], flag, gl, cut, f'ours {g:.2f} vs LAMOST {gl:.2f} ({d:.2f} dex, {z:.1f} sigma){hint}',
                 ours=g, lamost=gl)


def rv_check(rows, cal):
    c = cal['checks']['rv']
    cut = f"spread < max({c['min_kms']} km/s, 3 sigma)"
    v = [(num(r.get('HRV')), num(r.get('e_HRV'))) for r in rows]
    v = [(x, e) for x, e in v if ok(x) and ok(e) and e > 0]
    if len(v) < 2:
        return _info(c['test'], None, None, cut, f'{len(v)} usable LAMOST spectrum; needs 2 or more')
    hi = max(v, key=lambda p: p[0]); lo = min(v, key=lambda p: p[0])
    spread = hi[0] - lo[0]
    lim = max(c['min_kms'], 3 * math.hypot(hi[1], lo[1]))
    return _info(c['test'], bool(spread > lim), spread, cut,
                 f'{len(v)} LAMOST spectra, speeds differ by up to {spread:.1f} km/s (limit {lim:.1f})', n=len(v))


def run(st, sm, cal=None, cone=None):
    """All LAMOST checks for one survivor. Never raises on data problems: anything missing is 'not measured'."""
    cal = cal or load(1)
    row = (st or {}).get('gaia') or {}
    ra, dec = num(row.get('ra')), num(row.get('dec'))
    if not (ok(ra) and ok(dec)):
        return [_info(t, None, None, '', 'no Gaia DR3 position') for t in TESTS]
    if dec < -12:
        return [_info(t, None, None, '', f'outside the LAMOST sky (dec {dec:.1f})') for t in TESTS]
    cone = cone or _cone()
    try:
        df = cone(ra=ra, dec=dec, radius_arcsec=cal['match_radius_arcsec'])
        rows = df.to_dict('records') if hasattr(df, 'to_dict') else list(df)
    except Exception as e:
        return [_info(t, None, None, '', f'LAMOST look-up failed ({type(e).__name__})') for t in TESTS]
    rows = [r for r in rows if ok(r.get('snrg')) and r['snrg'] >= cal['min_snr_g']]
    if not rows:
        return [_info(t, None, None, '', 'no LAMOST DR5 spectrum with enough signal within '
                      f"{cal['match_radius_arcsec']} arcsec") for t in TESTS]
    best = max(rows, key=lambda r: r['snrg'])
    return [teff_check(st, best, cal), logg_check(sm, best, cal), rv_check(rows, cal)]
