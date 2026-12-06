"""Gaia vetting gates validated on settled TOIs (searches/TTS-0011/).

In plain words:
- gaia_eb_neighbour: Gaia, which separates stars TESS blurs together, lists 2.2 million eclipsing
  binaries. If one of them sits within 2 arcmin of the target, has the same period (or twice / half),
  and is bright enough to cause the dip, the dip is almost certainly that neighbour's eclipse.
  On the held-out half of the answer key it failed 0 of 623 planets. Works mainly for periods < 4 days.
- gaia_rv_scatter: Gaia measured the star's speed about 10-40 times. A planet can't swing it by
  more than ~1 km/s; a companion star can swing it by tens. Scatter above 8.4 km/s fails.

Both are fail-closed: missing inputs give 'unmeasured', never 'pass'.

    import vetting_gates as vg
    cal = vg.load(1)
    vg.gaia_eb_neighbour(P, depth, target_g, ebs, cal)   # ebs: rows with frequency, sep (arcsec), phot_g_mean_mag
    vg.gaia_rv_scatter(gaia_row, cal)                    # gaia_row: dict of Gaia DR3 gaia_source columns
    vg.query_eb_neighbours(ra, dec, cal)                 # the Gaia query used in the study (any lccache Gaia copy)
Each returns (outcome, value, detail).
"""
import io, math, os, urllib.parse, urllib.request
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
try:                                   # repo calibration/ or the copy shipped in an installed toolkit
    from transit.paths import CAL_DIR
except ImportError:                    # loaded by file path without tools/ on sys.path
    import sys
    sys.path.insert(0, HERE)
    from transit.paths import CAL_DIR
TAP = 'https://gaia.ari.uni-heidelberg.de/tap/sync'   # kept for old scripts; queries go through lccache's Gaia copies


def load(version=1):
    path = os.path.join(CAL_DIR, f'vetting_gates_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _num(x):
    if x is None or isinstance(x, bool):
        return math.nan
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def _ok(x):
    return x == x and not math.isinf(x)


def gaia_eb_neighbour(P, depth, target_g, ebs, cal):
    """('fail'|'pass'|'unmeasured', n_matches, matches). `ebs` None means the query was not made or failed."""
    g = cal['gates']['gaia_eb_neighbour']
    P, depth, Gt = _num(P), _num(depth), _num(target_g)
    if ebs is None or not (_ok(P) and P > 0 and _ok(depth) and depth > 0 and _ok(Gt)):
        return 'unmeasured', None, 'missing period, depth, target G or Gaia EB list'
    hits = []
    for e in ebs:
        f, sep, Gn = _num(e.get('frequency')), _num(e.get('sep')), _num(e.get('phot_g_mean_mag'))
        if not (_ok(f) and f > 0 and _ok(sep) and _ok(Gn)):
            continue
        if sep < g['min_sep_arcsec'] or sep > g['radius_arcsec']:
            continue
        Pg = 1.0 / f
        if not any(abs(P / Pg / k - 1) < g['tolerance'] for k in g['ratios']):
            continue
        if depth <= 10 ** (-0.4 * (Gn - Gt)):
            hits.append(dict(source_id=e.get('source_id'), sep=sep, P_gaia=Pg, G=Gn))
    return ('fail' if hits else 'pass'), float(len(hits)), hits


def gaia_rv_scatter(row, cal):
    """('fail'|'pass'|'unmeasured', scatter_kms, detail)."""
    g = cal['gates']['gaia_rv_scatter']
    if row is None or _num(row.get('rv_method_used')) != 1:
        return 'unmeasured', None, 'no Gaia RVS combined-spectrum RV (rv_method_used != 1)'
    e, n = _num(row.get('radial_velocity_error')), _num(row.get('rv_nb_transits'))
    if not (_ok(e) and e > 0 and _ok(n) and n > 0):
        return 'unmeasured', None, 'missing radial_velocity_error or rv_nb_transits'
    s = e * math.sqrt(2 * n / math.pi)
    return ('fail' if s > g['cut_kms'] else 'pass'), s, f"epoch scatter {s:.2f} km/s vs cut {g['cut_kms']}"


def gaia_rv_katz(row, cal):
    """Katz et al. (2023) variability cut. Informational in v1 (borderline planet loss)."""
    if row is None:
        return 'unmeasured', None, 'no Gaia row'
    p, gof, n = _num(row.get('rv_chisq_pvalue')), _num(row.get('rv_renormalised_gof')), _num(row.get('rv_nb_transits'))
    if not (_ok(p) and _ok(gof) and _ok(n)):
        return 'unmeasured', None, 'rv_chisq_pvalue / rv_renormalised_gof not published for this star'
    bad = p < 0.01 and gof > 4 and n >= 10
    return ('fail' if bad else 'pass'), p, f'p={p:.3g} gof={gof:.2f} n={n:.0f}'


def query_eb_neighbours(ra, dec, cal, timeout=120):
    """Gaia DR3 vari_eclipsing_binary sources within the radius, with separation in arcsec.
    Raises on network errors: record those as unmeasured, never as pass."""
    import pandas as pd
    r = cal['gates']['gaia_eb_neighbour']['radius_arcsec'] / 3600
    q = (f"SELECT e.source_id, e.frequency, g.phot_g_mean_mag, "
         f"DISTANCE(POINT('ICRS',g.ra,g.dec), POINT('ICRS',{ra},{dec}))*3600 AS sep "
         f"FROM gaiadr3.vari_eclipsing_binary AS e JOIN gaiadr3.gaia_source AS g ON e.source_id=g.source_id "
         f"WHERE CONTAINS(POINT('ICRS',g.ra,g.dec), CIRCLE('ICRS',{ra},{dec},{r}))=1")
    # through lccache's Gaia copies (6 Dec 2026): the Heidelberg copy this asked alone no longer holds Gaia DR3
    import lccache
    return lccache._tap_csv(lccache.GAIA_TAP, q, timeout=timeout).to_dict('records')
