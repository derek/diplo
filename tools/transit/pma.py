"""Hipparcos-Gaia proper-motion anomaly for a survivor (calibration/pma_v1.yaml).

In plain words: Hipparcos (about 1991) and Gaia (about 2016) both measured how bright stars move. A change in the
motion between them means an unseen companion on an orbit of years. Only Hipparcos stars (roughly V < 11) have
it. One batched, cached look-up per survivor (lccache.kervella_pma). Information only: outcome 'info',
extra['flag'] True (anomaly), False (none) or None (not measured).

    from transit import pma
    checks = pma.run(st)              # st = data.star(tic)
"""
import os

import yaml

from . import data as _data
from .outcome import Check, INFO, num, ok

HERE = os.path.dirname(os.path.abspath(__file__))
from .paths import CAL_DIR


def load(version=1):
    path = os.path.join(CAL_DIR, f'pma_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _info(test, flag, value, cut, reason, **extra):
    word = {True: 'FLAGGED', False: 'not flagged', None: 'not measured'}[flag]
    return Check(test, INFO, value, cut, f'{word}: {reason}', extra=dict(flag=flag, **extra))


def _lookup():
    fn = getattr(_data.lc, 'kervella_pma', None)
    if fn is None:                              # the shared working copy can lag the repo
        from .gaia_checks import _snapshot_lc
        fn = _snapshot_lc().kervella_pma
    return fn


def run(st, cal=None, lookup=None):
    cal = cal or load(1)
    c = cal['checks']['pm_anomaly']
    cut = f"S/N <= {c['snr_cut']}"
    row = (st or {}).get('gaia') or {}
    if row.get('source_id') is None:
        return [_info(c['test'], None, None, cut, 'no Gaia DR3 row')]
    lookup = lookup or _lookup()
    try:
        r = lookup(str(int(row['source_id'])))
    except Exception as e:
        return [_info(c['test'], None, None, cut, f'look-up failed ({type(e).__name__})')]
    if not r:
        return [_info(c['test'], None, None, cut, 'not a Hipparcos star (Kervella et al. 2022 lists only those)')]
    snr = num(r.get('snrPMaH2EG3b'))
    if not ok(snr):
        return [_info(c['test'], None, None, cut, 'no Hipparcos-Gaia anomaly published for this star')]
    m3, m5 = num(r.get('M23au')), num(r.get('M25au'))
    mass = (f'; a companion at 3 au would weigh about {m3:.3g} Jupiter masses' if ok(m3) else '')
    return [_info(c['test'], bool(snr > c['snr_cut']), snr, cut,
                  f'motion change S/N {snr:.2f}, tangential speed change {num(r.get("dVt")):.0f} m/s{mass}',
                  M23au=m3 if ok(m3) else None, M25au=m5 if ok(m5) else None)]
