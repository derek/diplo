"""A second opinion on the star's size and temperature from Gaia DR3's own estimates (calibration/star_params_v1).

In plain words: the planet's size is the dip depth times the star's size, so a wrong star size makes a wrong
planet. transit/star.py measures the radius itself. Gaia DR3 publishes its own radius (FLAME) and
temperatures (GSP-Phot from the prisms; GSP-Spec from the spectrometer, bright stars only). This step shows
where they disagree. It runs for survivors only: one batched, cached look-up (lccache.gaia_table).

Version 1 is information only: outcome 'info', extra['flag'] True (disagree), False (agree) or None (not measured).

    from transit import star_params
    checks = star_params.run(st, sm)     # st = data.star(tic); sm = star.measure(st)
"""
import math, os

import yaml

from .outcome import Check, INFO, num, ok
from .gaia_checks import _table_lookup

HERE = os.path.dirname(os.path.abspath(__file__))
from .paths import CAL_DIR


def load(version=1):
    path = os.path.join(CAL_DIR, f'star_params_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _info(test, flag, value, cut, reason, **extra):
    word = {True: 'FLAGGED', False: 'not flagged', None: 'not measured'}[flag]
    return Check(test, INFO, value, cut, f'{word}: {reason}', extra=dict(flag=flag, **extra))


def _half_range(lo, hi):
    lo, hi = num(lo), num(hi)
    return 0.5 * (hi - lo) if ok(lo) and ok(hi) and hi > lo else math.nan


def gaia_teff(ap, n_flags):
    """(Teff, error, which) from a Gaia astrophysical_parameters row: GSP-Spec if its quality flags are clean."""
    fl = str(ap.get('flags_gspspec') or '')
    t = num(ap.get('teff_gspspec'))
    if ok(t) and len(fl) >= n_flags and set(fl[:n_flags]) == {'0'}:
        return t, _half_range(ap.get('teff_gspspec_lower'), ap.get('teff_gspspec_upper')), 'GSP-Spec'
    t = num(ap.get('teff_gspphot'))
    if ok(t):
        return t, _half_range(ap.get('teff_gspphot_lower'), ap.get('teff_gspphot_upper')), 'GSP-Phot'
    return math.nan, math.nan, ''


def radius_check(sm, ap, cal):
    c = cal['checks']['gaia_radius']
    cut = f"within {c['max_sigma']} sigma or {c['min_frac']:.0%}"
    R, Re = num((sm or {}).get('R')), num((sm or {}).get('R_e'))
    Rf = num(ap.get('radius_flame'))
    Rfe = _half_range(ap.get('radius_flame_lower'), ap.get('radius_flame_upper'))
    if not (ok(R) and R > 0):
        return _info(c['test'], None, None, cut, 'our star radius was not measured')
    if not (ok(Rf) and Rf > 0):
        return _info(c['test'], None, None, cut, 'Gaia DR3 publishes no FLAME radius for this star')
    e = math.hypot(Re if ok(Re) else 0.0, Rfe if ok(Rfe) else 0.0)
    frac = abs(R - Rf) / Rf
    z = abs(R - Rf) / e if e > 0 else math.inf
    flag = bool(z > c['max_sigma'] and frac > c['min_frac'])
    return _info(c['test'], flag, Rf, cut, f'our radius {R:.3g} vs Gaia FLAME {Rf:.3g} solar radii '
                 f'({frac:.0%} apart, {z:.1f} sigma)', ours=R, gaia=Rf, sigma=z, frac=frac)


def teff_check(st, ap, cal):
    c = cal['checks']['gaia_teff']
    cut = f"within {c['max_diff_k']} K"
    T = num((st or {}).get('teff'))
    Tg, Tge, which = gaia_teff(ap, c['gspspec_good_flag_chars'])
    if not ok(T):
        return _info(c['test'], None, None, cut, 'no TIC temperature')
    if not ok(Tg):
        return _info(c['test'], None, None, cut, 'Gaia DR3 publishes no usable temperature for this star')
    d = abs(T - Tg)
    return _info(c['test'], bool(d > c['max_diff_k']), Tg, cut,
                 f'TIC {T:.0f} K vs Gaia {which} {Tg:.0f} K ({d:.0f} K apart)', source=which, tic=T, gaia=Tg)


def run(st, sm, cal=None, lookup=None):
    """Both checks for one survivor. Never raises on data problems: anything missing is 'not measured'."""
    cal = cal or load(1)
    tests = [cal['checks'][k]['test'] for k in ('gaia_radius', 'gaia_teff')]
    row = (st or {}).get('gaia')
    if not row or row.get('source_id') is None:
        return [_info(t, None, None, '', 'no Gaia DR3 row') for t in tests]
    lookup = lookup or _table_lookup('astrophysical_parameters')
    try:
        rows = lookup(str(int(row['source_id'])), 'astrophysical_parameters')
    except Exception as e:
        return [_info(t, None, None, '', f'Gaia look-up failed ({type(e).__name__})') for t in tests]
    if not rows:
        return [_info(t, None, None, '', 'star not in Gaia DR3 astrophysical_parameters') for t in tests]
    ap = rows[0]
    return [radius_check(sm, ap, cal), teff_check(st, ap, cal)]
