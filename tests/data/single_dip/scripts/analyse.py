"""Replay single-dip gates on stored measurements of every pooled sample. Prints, for a C10 rule, the null survivors
per sample (SES by class) and the fakes that pass.
   python3 analyse.py"""
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.abspath(_os.path.join(_HERE, '..', '..', '..', '..'))
_WORK = _os.environ.get('SD_WORK', '/tmp/single_dip_work')

import sys, json, gzip, copy
sys.path.insert(0, _os.path.join(_ROOT, 'tools'))
import numpy as np, pandas as pd
from transit import sgates

TT = _ROOT
CAL2 = sgates.load(2)
K_SLICES = [(f'TTS-00{n}', _os.path.join(_WORK, f'rg{n}', 'regated.jsonl')) for n in (72, 81, 84, 89)]


def load_all():
    E = []    # dict(sample, sign, ev, m, st, cm, kn, a1)
    d = pd.concat([pd.read_csv(f'{TT}/searches/TTS-0013/data/single_events.csv'),
                   pd.read_csv(f'{TT}/searches/TTS-0013/data/single_events_long.csv')])
    d = d[d.run != 'ERR']
    T = pd.read_csv(f'{TT}/cases/TTC-0012/data/targets.csv').set_index('tic')
    a1 = pd.concat([pd.read_csv(f'{TT}/searches/TTS-0013/data/single_a1.csv'), pd.read_csv(f'{TT}/searches/TTS-0013/data/single_a1_long.csv')])
    A = {(int(r.tic), round(r.t, 4)): (r.a1_status, eval(r.a1_hits) if isinstance(r.a1_hits, str) else None) for r in a1.itertuples()}
    for r in d.itertuples():
        m = {k[3:]: getattr(r, k) for k in d.columns if k.startswith('v2_')}; m['ok'] = True
        m['flare_n'] = int(m['flare_n']) if m['flare_n'] == m['flare_n'] else -1
        E.append(dict(sample='TTS-0013', sign=1 if r.run == 'dip' else -1, ev=(r.t, r.dur_h, r.depth_box, r.ses, r.sector), m=m,
                      st=dict(rad=T.rad.get(r.tic, np.nan), mass=T.mass.get(r.tic, np.nan)), cm=r.cm_p,
                      kn=dict(host=r.fail_v2 == 'K0', tce_epoch=r.fail_v2 == 'K1'), a1=A.get((int(r.tic), round(r.t, 4))), tic=int(r.tic)))
    for l in gzip.open(f'{TT}/searches/TTS-0042/data/run/single_gated.jsonl.gz', 'rt'):
        r = json.loads(l)
        ch = {c['test']: c for c in r['checks']}
        kn = dict(host=ch['K0']['value'], tce_epoch=ch['K1']['value'])
        a = ch['A1']
        a1 = None if a['outcome'] == 'unmeasured' else (a['reason'], (a.get('extra') or {}).get('hits', []) if a['outcome'] == 'fail' else [])
        st = dict(rad=np.nan, mass=np.nan)
        rp = r.get('rp_re'); dep = r['metrics'].get('depth')
        # star radius back from rp_re (P1 only) ; P2 needs rho: keep the stored P1/P2 outcomes
        E.append(dict(sample='TTS-0042', sign=r['sign'], ev=tuple(r['event']), m=r['metrics'], st=None, cm=ch['C1']['value'], kn=kn,
                      a1=a1, tic=r['tic'], stored=ch))
    for smp, f in K_SLICES:
        for l in open(f):
            r = json.loads(l)
            if r.get('what') != 'event':
                continue
            E.append(dict(sample=smp, sign=r['sign'], ev=tuple(r['event']), m=r['metrics'], st=r['star'], cm=r['cm_p'], kn=r['known'],
                          a1=None, tic=r['tic']))
    return E


def load_fakes():
    F = []
    for smp, f in K_SLICES:
        for l in open(f):
            r = json.loads(l)
            if r.get('what') == 'fake':
                F.append(dict(sample=smp, **r))
    return F


def gate(e, cal, ast):
    if e['st'] is None:     # TTS-0042: P1/P2 from the stored checks
        ch = sgates.evaluate(e['m'], e['ev'], dict(rad=1.0, mass=1.0), e['cm'], e['kn'], ast, cal)
        for c in ch:
            if c.test in ('P1', 'P2'):
                c.outcome = e['stored'][c.test]['outcome']
        return ch
    return sgates.evaluate(e['m'], e['ev'], e['st'], e['cm'], e['kn'], ast, cal)


def bad_other(ch):
    return [c.test for c in ch if c.outcome != 'pass' and c.test not in ('SES', 'A1')]
