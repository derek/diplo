"""Build tests/data/single_dip/replay.csv.gz: every single-dip event (real and upside-down) and every planted fake of
the four single-dip searches so far, with the v2 measurements, so the scorecard can replay any gate rule offline.
A1 (SkyBoT) is filled for every event that passes all other gates with C10 switched off; others stay unqueried.
   python3 build_replay.py"""
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.abspath(_os.path.join(_HERE, '..', '..', '..', '..'))
_WORK = _os.environ.get('SD_WORK', '/tmp/single_dip_work')

import sys, json, gzip
sys.path.insert(0, _HERE)
sys.path.insert(0, _os.path.join(_ROOT, 'tools'))
import numpy as np, pandas as pd
from analyse import load_all, load_fakes, gate, bad_other, CAL2, TT
from transit import asteroid, data

MKEYS = ['cov_in', 'cov_L', 'cov_R', 'edge_d', 'n_badflag', 'bkg_z', 'cen_z', 'asym_z', 'flare_n', 'dep_z', 'depth', 'var_ratio']
E = load_all()
# TTS-0042 star parameters (P1/P2 need radius and mass)
for e in E:
    if e['st'] is None:
        s = data.star(e['tic'], gaia=False); e['st'] = dict(rad=s.get('rad'), mass=s.get('mass'), ra=s.get('ra'), dec=s.get('dec'))
# K-slice A1 results already queried by s03 (first_fail A1 = hit; pass_all = no hit)
for smp in ('TTS-0072', 'TTS-0081', 'TTS-0084', 'TTS-0089'):
    f = f'{TT}/searches/{smp}/data/events.csv'
    S = pd.read_csv(f, keep_default_na=False)
    got = {}
    for r in S.itertuples():
        k = (int(r.tic), 1 if r.kind == 'real' else -1, round(float(r.t), 4))
        if r.first_fail == 'A1':
            got[k] = ('stored_s03', [['hit']])
        elif str(r.pass_all_but_ses) == 'True':
            got[k] = ('stored_s03', [])
    for e in E:
        if e['sample'] == smp:
            e['a1'] = got.get((int(e['tic']), e['sign'], round(e['ev'][0], 4)))
rows, nq = [], 0
for e in E:
    ch = gate(e, CAL2, ('OK', []) if e['a1'] is None else e['a1'])
    b = [x for x in bad_other(ch) if x != 'C10']
    if not b and e['a1'] is None:
        st = e['st']
        if 'ra' not in st or st.get('ra') is None:
            s = data.star(e['tic'], gaia=False); st['ra'], st['dec'] = s.get('ra'), s.get('dec')
        e['a1'] = asteroid.near(st['ra'], st['dec'], e['m'].get('tc', e['ev'][0])); nq += 1
    a1 = e['a1']
    rows.append(dict(sample=e['sample'], what='event', sign=e['sign'], tic=e['tic'], t=e['ev'][0], dur_h=e['ev'][1], depth_box=e['ev'][2],
                     ses=e['ev'][3], sector=e['ev'][4], cm_p=e['cm'], known_host=e['kn'].get('host'), known_tce=e['kn'].get('tce_epoch'),
                     a1_status='' if a1 is None else a1[0], a1_hits=-1 if a1 is None or a1[1] is None else len(a1[1]),
                     rad=e['st'].get('rad'), mass=e['st'].get('mass'), ok=bool(e['m'].get('ok')), rp_re=np.nan,
                     **{k: e['m'].get(k) for k in MKEYS}))
for f in load_fakes():
    m = f.get('metrics') or {}
    ev = f.get('event') or [f['tc'], np.nan, np.nan, np.nan, -1]
    rows.append(dict(sample=f['sample'], what='fake', sign=1, tic=f['tic'], t=ev[0], dur_h=ev[1], depth_box=ev[2], ses=ev[3], sector=ev[4],
                     cm_p=1.0, known_host=(f.get('known') or {}).get('host'), known_tce=(f.get('known') or {}).get('tce_epoch'),
                     a1_status='OK_PLANTED' if m else '', a1_hits=0 if m else -1, rad=(f.get('star') or {}).get('rad'),
                     mass=(f.get('star') or {}).get('mass'), ok=bool(m.get('ok')), rp_re=f['rp_re'], found=bool(m),
                     **{k: m.get(k) for k in MKEYS}))
D = pd.DataFrame(rows)
D.to_csv(f'{TT}/tests/data/single_dip/replay.csv.gz', index=False, float_format='%.6g')
print(len(D), 'rows;', nq, 'new SkyBoT look-ups', D.groupby(['sample', 'what']).size().to_dict())
