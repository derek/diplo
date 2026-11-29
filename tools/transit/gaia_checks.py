"""Gaia DR3 companion and variability flags for signals that survive the cheap gates (calibration/gaia_flags_v1).

In plain words: Gaia measured almost every star TESS looks at. A few of its numbers hint that the "star" is
really two stars (a wobble, a blurred double image, a measured orbit, an eclipsing neighbour) or that it varies
on its own. This step reads them for the survivors only, so it costs the cheap search nothing:

- the star's own Gaia row is already in the shared cache (data.star -> lccache.gaia_for_tic): RUWE, image
  shape (ipd_*), the non-single-star flag, the RV scatter, the variability flag. No new query.
- only when Gaia flags the star do we look up its orbit (nss_two_body_orbit / nss_acceleration_astro) or its
  variability class: one small batched query, cached forever (lccache.gaia_table).
- one cached cone query for Gaia eclipsing binaries within 2 arcmin (lccache.gaia_eb_cone).

Version 1 is information only: every check is recorded with outcome 'info' (never 'pass', never 'fail'), and
extra['flag'] is True (flagged), False (looked, nothing seen) or None (not measured: missing data or an archive
error). pipeline.overall() ignores these, so verdicts are unchanged.

    from transit import gaia_checks
    checks = gaia_checks.run(st, P=11.7, depth=0.002)     # st = data.star(tic); P=None for a single dip
"""
import math, os

import yaml

from . import data as _data
from .outcome import Check, INFO, num, ok

HERE = os.path.dirname(os.path.abspath(__file__))
from .paths import CAL_DIR


def load(version=1):
    path = os.path.join(CAL_DIR, f'gaia_flags_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _snapshot_lc():
    """tools/lccache.py (the repo snapshot), loaded under its own name. Used only for look-ups the project's
    working copy in the shared folder does not have yet; it reads and writes the same cache folders."""
    import importlib.util
    path = os.path.join(os.path.dirname(HERE), 'lccache.py')
    spec = importlib.util.spec_from_file_location('lccache_snapshot', path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def _lc_fn(name):
    fn = getattr(_data.lc, name, None)
    return fn if fn is not None else getattr(_snapshot_lc(), name)


def _table_lookup(table):
    """gaia_table from whichever copy of lccache knows `table` (the shared working copy can lag the repo)."""
    if table in getattr(_data.lc, 'GAIA_TABLES', {}):
        return _data.lc.gaia_table
    return _snapshot_lc().gaia_table


def _vg():
    import sys
    sys.path.insert(0, os.path.dirname(HERE))
    import vetting_gates
    return vetting_gates


def _info(test, flag, value, cut, reason, **extra):
    """flag: True / False / None (not measured). Outcome is always INFO in gaia_flags_v1."""
    word = {True: 'FLAGGED', False: 'not flagged', None: 'not measured'}[flag]
    return Check(test, INFO, value, cut, f'{word}: {reason}', extra=dict(flag=flag, **extra))


def _period_match(P, Q, ratios, tol, Q_err=None):
    """True if orbit period Q is P times one of `ratios` (within tol, or 3 x Q_err if larger)."""
    if not (ok(P) and ok(Q) and P > 0 and Q > 0):
        return False
    for k in ratios:
        want = P * k
        slack = max(tol * want, 3 * num(Q_err) if ok(Q_err) else 0)
        if abs(Q - want) <= slack:
            return True
    return False


def companion_min_mass_mjup(orbit, star_mass):
    """Smallest mass (Jupiter masses) the companion in a Gaia DR3 spectroscopic orbit can have, from the star's
    speed swing K (km/s), the period, the eccentricity and the star's mass (solar masses):
    m sin i = K sqrt(1 - e^2) / 28.4329 m/s x (P / 1 yr)^(1/3) x M^(2/3). The light-companion approximation only
    makes this smaller than the truth, so 'above X' is a safe statement. NaN when K, P or M is missing.
    A double-lined orbit (SB2) means the companion's own light is seen: a star, returned as +inf."""
    if str(orbit.get('nss_solution_type') or '').startswith('SB2'):
        return math.inf
    K, P, e = (num(orbit.get(k)) for k in ('semi_amplitude_primary', 'period', 'eccentricity'))
    M = num(star_mass)
    if not (ok(K) and ok(P) and ok(M) and K > 0 and P > 0 and M > 0):
        return math.nan
    e = e if ok(e) and 0 <= e < 1 else 0.0
    return K * 1000 * math.sqrt(1 - e * e) / 28.4329 * (P / 365.25) ** (1 / 3) * M ** (2 / 3)


def matching_orbits(P, orbits, cal):
    """The Gaia DR3 orbits whose period matches the transit period P (gaia_flags_v1 ratios and tolerance)."""
    f = cal['flags']['nss_orbit']
    return [o for o in orbits or [] if P is not None and
            _period_match(P, num(o.get('period')), f['period_match_ratios'], f['period_match_tolerance'],
                          o.get('period_error'))]


def column_flag(row, name, cal):
    f = cal['flags'][name]
    cut = f"flag above {f['flag_above']}"
    v = num((row or {}).get(f['column']))
    if not ok(v):
        return _info(f['test'], None, None, cut, f"Gaia DR3 {f['column']} not available")
    return _info(f['test'], bool(v > f['flag_above']), v, cut, f"{f['column']} = {v:.4g}")


def nss_flag(row, P, cal, lookup=None):
    """gaia.companion: Gaia DR3 non-single-star flag, and whether any Gaia orbit matches the transit period."""
    f = cal['flags']['nss_orbit']
    nss = num((row or {}).get('non_single_star'))
    if not ok(nss):
        return _info(f['test'], None, None, 'non_single_star == 0', 'no Gaia DR3 row')
    if nss == 0:
        return _info(f['test'], False, 0, 'non_single_star == 0', 'Gaia found no orbit, acceleration or eclipse')
    lookup = lookup or _lc_fn('gaia_table')
    sid = str(int(row['source_id']))
    try:
        orbits = list(lookup(sid, 'nss_two_body_orbit')) + list(lookup(sid, 'nss_acceleration_astro'))
    except Exception as e:                        # archive error: the flag stands, the orbit is not measured
        return _info(f['test'], True, nss, 'non_single_star == 0',
                     f'non_single_star = {nss:.0f}; orbit look-up failed ({type(e).__name__})', orbits=None)
    kinds = sorted({str(o.get('nss_solution_type')) for o in orbits}) or ['(no solution row)']
    match = [o for o in orbits if P is not None and
             _period_match(P, num(o.get('period')), f['period_match_ratios'], f['period_match_tolerance'],
                           o.get('period_error'))]
    why = f"non_single_star = {nss:.0f} ({', '.join(kinds)})"
    if match:
        m = match[0]
        why += (f"; Gaia orbit period {num(m['period']):.4g} d matches the transit period {P:.4g} d"
                + (f", K = {num(m['semi_amplitude_primary']):.3g} km/s" if ok(m.get('semi_amplitude_primary')) else ''))
    return _info(f['test'], True, nss, 'non_single_star == 0', why, solutions=kinds,
                 period_match=bool(match), orbits=orbits[:3], matched=match[:3])


def eb_flags(row, P, depth, cal, vg_cal, cone=None):
    """gaia.eb_target and gaia.eb_neighbour from one cached cone of Gaia DR3 eclipsing binaries."""
    out = []
    if not row or not ok(row.get('ra')):
        return [_info('gaia.eb_target', None, None, '', 'no Gaia DR3 row'),
                _info('gaia.eb_neighbour', None, None, '', 'no Gaia DR3 row')]
    cone = cone or _lc_fn('gaia_eb_cone')
    try:
        ebs = cone(ra=float(row['ra']), dec=float(row['dec']),
                   radius_arcsec=vg_cal['gates']['gaia_eb_neighbour']['radius_arcsec'])
        ebs = ebs.to_dict('records') if hasattr(ebs, 'to_dict') else list(ebs)
    except Exception as e:
        why = f'Gaia EB cone failed ({type(e).__name__})'
        return [_info('gaia.eb_target', None, None, '', why), _info('gaia.eb_neighbour', None, None, '', why)]
    f = cal['flags']['eb_target']
    sid = int(row['source_id'])
    me = [e for e in ebs if int(e['source_id']) == sid]
    if P is None:
        out.append(_info('gaia.eb_target', bool(me), len(me), 'not in Gaia EB list',
                         'target is in the Gaia DR3 eclipsing-binary list' if me else 'target not in the Gaia DR3 eclipsing-binary list'))
    else:
        hit = [e for e in me if ok(e.get('frequency')) and e['frequency'] > 0 and
               _period_match(P, 1 / e['frequency'], f['ratios'], f['tolerance'])]
        out.append(_info('gaia.eb_target', bool(hit), len(me), 'no Gaia EB at the transit period',
                         (f"target is a Gaia DR3 eclipsing binary at P = {1 / hit[0]['frequency']:.4g} d" if hit else
                          'target is a Gaia DR3 eclipsing binary, at another period' if me else
                          'target not in the Gaia DR3 eclipsing-binary list')))
    if P is None:
        out.append(_info('gaia.eb_neighbour', None, None, '', 'needs a period (single dip)'))
        return out
    o, n, hits = _vg().gaia_eb_neighbour(P, depth, row.get('phot_g_mean_mag'), ebs, vg_cal)
    flag = {'fail': True, 'pass': False}.get(o)
    out.append(_info('gaia.eb_neighbour', flag, n, 'vetting_gates_v1 gaia_eb_neighbour',
                     (f"{len(hits)} Gaia EB(s) within 2' at the same period, bright enough" if flag else
                      f"{len(ebs)} Gaia EB(s) within 2', none matches" if flag is False else
                      'missing period, depth or target G'), hits=hits[:5]))
    return out


def rv_flag(row, vg_cal):
    o, s, why = _vg().gaia_rv_scatter(row, vg_cal)
    return _info('gaia.rv_epoch_scatter', {'fail': True, 'pass': False}.get(o), s, 'vetting_gates_v1 gaia_rv_scatter', why)


def variability_flag(row, lookup=None):
    v = (row or {}).get('phot_variable_flag')
    if v is None:
        return _info('gaia.variability', None, None, '', 'no Gaia DR3 row')
    if v != 'VARIABLE':
        return _info('gaia.variability', False, None, '', f'phot_variable_flag = {v}')
    lookup = lookup or _lc_fn('gaia_table')
    try:
        rows = lookup(str(int(row['source_id'])), 'vari_classifier_result')
    except Exception as e:
        return _info('gaia.variability', True, None, '', f'VARIABLE; class look-up failed ({type(e).__name__})')
    best = rows[0] if rows else {}
    cls, sc = best.get('best_class_name'), num(best.get('best_class_score'))
    return _info('gaia.variability', True, sc if ok(sc) else None, '',
                 f"VARIABLE; Gaia best class {cls} (score {sc:.2f})" if cls else 'VARIABLE; no class published',
                 gaia_class=cls)


def run(st, P=None, depth=None, cal=None, lookup=None, cone=None):
    """All Gaia flags for one survivor. st: data.star(tic) dict (with st['gaia']). Never raises on data problems."""
    cal = cal or load(1)
    vg = _vg(); vg_cal = vg.load(1)
    row = (st or {}).get('gaia')
    if not row:
        why = 'no Gaia DR3 row: ' + str((st or {}).get('gaia_error', 'not matched'))[:120]
        return [_info(cal['flags'][k]['test'], None, None, '', why) for k in cal['flags']]
    checks = [column_flag(row, k, cal) for k in ('ruwe', 'ipd_multi_peak', 'ipd_harmonic')]
    checks.append(nss_flag(row, P, cal, lookup=lookup))
    checks += eb_flags(row, P, depth, cal, vg_cal, cone=cone)
    checks.append(rv_flag(row, vg_cal))
    checks.append(variability_flag(row, lookup=lookup))
    return checks
