"""Recompute single-dip metrics (v2 code, unchanged) for every event of a search folder and for its fakes, so gate
rules can be replayed offline. A1 is not queried here.
   python3 regate.py <search_folder> <out_dir>"""
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.abspath(_os.path.join(_HERE, '..', '..', '..', '..'))
_WORK = _os.environ.get('SD_WORK', '/tmp/single_dip_work')

import sys, os, json, gzip
sys.path.insert(0, _os.path.join(_ROOT, 'tools'))
import numpy as np
from multiprocessing import Pool
from transit import data, single, sgates, inject, known
from transit.outcome import jsonable
CAL = sgates.load(2)
SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
R = {}
with gzip.open(os.path.join(SRC, 'data', 'search.jsonl.gz'), 'rt') as fh:
    for l in fh:
        r = json.loads(l); R[r['tic']] = r
R = [r for r in R.values() if 'dip' in r]
cams = {r['tic']: {int(s): c for s, c in r['cams'].items()} for r in R}
TABLE = single.camera_events({r['tic']: [tuple(e) for k in ('dip', 'inv') for e in r[k]] for r in R}, cams)
INJ = [json.loads(l) for l in open(os.path.join(SRC, 'data', 'inject.jsonl'))]
BY = {}
for j in INJ:
    BY.setdefault(j['tic'], []).append(j)


def one(r):
    tic = r['tic']; out = []
    evs = [(1, e) for e in r['dip'] if e[3] > 7.0] + [(-1, e) for e in r['inv'] if e[3] > 7.0]
    try:
        L = data.load(tic); st = data.star(tic, gaia=False); kn = known.for_star(tic)
    except Exception as e:
        return [dict(tic=tic, error=f'{type(e).__name__}: {e}')]
    for sign, e in evs:
        m = single.metrics(L, e[0], e[1], sign)
        cm = single.common_mode_p(TABLE, tic, e[0], e[4], cams[tic].get(e[4]))
        knd = dict(host=kn['host'], tce_epoch=known.tce_transit_near(kn['tce_epochs'], e[0]))
        out.append(dict(what='event', tic=tic, sign=sign, event=e, metrics=m, cm_p=cm, known=knd,
                        star=dict(rad=st.get('rad'), mass=st.get('mass'), ra=st.get('ra'), dec=st.get('dec'), tmag=st.get('tmag'))))
    for j in BY.get(tic, []):
        if not j.get('found'):
            out.append(dict(what='fake', **j)); continue
        L2 = inject.single(L, j['tc'], j['dur_h'], j['depth'])
        ev = [e for e in single.search(L2, 1, thr=5.0) if abs(e[0] - j['tc']) < max(0.5, j['dur_h'] / 24)]
        if not ev:
            out.append(dict(what='fake', **j, refound=False)); continue
        e = ev[0]; m = single.metrics(L2, e[0], e[1], 1)
        knd = dict(host=kn['host'], tce_epoch=known.tce_transit_near(kn['tce_epochs'], e[0]))
        out.append(dict(what='fake', **j, event=e, metrics=m, known=knd, star=dict(rad=st.get('rad'), mass=st.get('mass'))))
    return out


if __name__ == '__main__':
    import multiprocessing as mp; mp.set_start_method('spawn')
    with Pool(4) as p, open(os.path.join(OUT, 'regated.jsonl'), 'w') as fh:
        for rows in p.imap_unordered(one, R, chunksize=1):
            for x in rows:
                fh.write(json.dumps(jsonable(x)) + '\n'); fh.flush()
    print('done', len(R), flush=True)
