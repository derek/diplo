"""Empty-sky control (DIPLO 0.5, tools/transit/skyctl.py) for the stored single-dip samples.

   python3 control.py measure <TT search folder> <out_dir>    # one sample: TESScut cut-outs, control dips above SES 7
   python3 control.py add <out_dir> [<out_dir> ...]            # append them to replay.csv.gz (sign 0) + control_coverage.csv

Settings come from the `control:` block of calibration/single_transit_gates_v5.yaml, fixed before any run. Every
control dip gets the same measurements, common-mode table, known-object look-up and (if it passes every other gate)
SkyBoT look-up as the sample's real dips and upside-down bumps (regate.py, build_replay.py).
Cut-outs are large (often 10-40 MB per sector): set LCCACHE_BULK to a scratch folder for this run, not the shared
cache, and delete it afterwards. A star whose control fails is written with `error` and counts as not measured.
"""
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_ROOT = _os.path.abspath(_os.path.join(_HERE, '..', '..', '..', '..'))

import sys, os, json, gzip
sys.path.insert(0, _os.path.join(_ROOT, 'tools'))
import numpy as np
from transit import data, single, sgates, skyctl, known
from transit.outcome import jsonable

CAL = sgates.load(5)
CTL = CAL['control']
SAMPLE_OF = lambda folder: os.path.basename(os.path.normpath(folder))


def _stars(src):
    R = {}
    with gzip.open(os.path.join(src, 'data', 'search.jsonl.gz'), 'rt') as fh:
        for l in fh:
            r = json.loads(l); R[r['tic']] = r
    R = [r for r in R.values() if 'dip' in r]
    cams = {r['tic']: {int(s): c for s, c in r['cams'].items()} for r in R}
    table = single.camera_events({r['tic']: [tuple(e) for k in ('dip', 'inv') for e in r[k]] for r in R}, cams)
    return R, cams, table


def one(args):
    r, cams, table = args
    tic = r['tic']
    cut = None
    try:
        L = data.load(tic)
        cut = data.lc.tesscut(int(tic), size=int(CTL['cutout_size']))
        Lc = skyctl.control_lc(L, tic, CTL, cut)
        st = data.star(tic, gaia=False); kn = known.for_star(tic)
    except Exception as e:
        return [dict(tic=tic, error=f'{type(e).__name__}: {e}'[:300])]
    finally:
        if cut and os.environ.get('CONTROL_DELETE_CUTOUTS') == '1':     # scratch LCCACHE_BULK only, never the shared cache
            for f in cut.values():
                try:
                    os.remove(f)
                except OSError:
                    pass
    out = [dict(tic=tic, measured=True, info=Lc['control_info'])]
    for e in skyctl.search(Lc, thr=float(CTL['search_threshold'])):
        m = single.metrics(Lc, e[0], e[1], 1)
        cm = single.common_mode_p(table, tic, e[0], e[4], cams[tic].get(e[4]))
        knd = dict(host=kn['host'], tce_epoch=known.tce_transit_near(kn['tce_epochs'], e[0]))
        out.append(dict(what='event', tic=tic, sign=0, event=e, metrics=m, cm_p=cm, known=knd,
                        star=dict(rad=st.get('rad'), mass=st.get('mass'), ra=st.get('ra'), dec=st.get('dec'))))
    return out


def measure(src, out):
    from multiprocessing import Pool
    os.makedirs(out, exist_ok=True)
    R, cams, table = _stars(src)
    path = os.path.join(out, 'control.jsonl')
    done = set()
    if os.path.exists(path):                       # resume
        for l in open(path):
            done.add(json.loads(l)['tic'])
    todo = [(r, cams, table) for r in R if r['tic'] not in done]
    with Pool(int(os.environ.get('CONTROL_WORKERS', 4))) as p, open(path, 'a') as fh:
        for rows in p.imap_unordered(one, todo, chunksize=1):
            for x in rows:
                fh.write(json.dumps(jsonable(x)) + '\n'); fh.flush()
    with open(os.path.join(out, 'sample.json'), 'w') as fh:
        json.dump(dict(sample=SAMPLE_OF(src), n_stars=len(R)), fh)
    print('done', SAMPLE_OF(src), len(R), flush=True)


def add(outs):
    import pandas as pd
    from transit import asteroid, sreplay
    D = sreplay.load()
    D = D[~((D['what'] == 'event') & (D['sign'] == 0) & D['sample'].isin([json.load(open(os.path.join(o, 'sample.json')))['sample'] for o in outs]))]
    cov = sreplay.control_coverage()
    rows = []
    for o in outs:
        smp = json.load(open(os.path.join(o, 'sample.json')))['sample']
        X = [json.loads(l) for l in open(os.path.join(o, 'control.jsonl'))]
        cov[smp] = len({x['tic'] for x in X if x.get('measured')})
        for x in X:
            if x.get('what') != 'event':
                continue
            m, e = x['metrics'], x['event']
            ch = sgates.evaluate(m, e, x['star'], x['cm_p'], x['known'], ('OK', []), CAL)
            others = [c for c in ch if c.test not in ('SES', 'C10', 'A1') and c.outcome != 'pass']
            a1 = asteroid.near(x['star']['ra'], x['star']['dec'], m.get('tc', e[0])) if not others else None
            rows.append(dict(sample=smp, what='event', sign=0, tic=x['tic'], t=e[0], dur_h=e[1], depth_box=e[2], ses=e[3],
                             sector=e[4], cm_p=x['cm_p'], known_host=x['known'].get('host'), known_tce=x['known'].get('tce_epoch'),
                             a1_status='' if a1 is None else a1[0], a1_hits=-1 if a1 is None or a1[1] is None else len(a1[1]),
                             rad=x['star'].get('rad'), mass=x['star'].get('mass'), ok=bool(m.get('ok')), rp_re=np.nan,
                             **{k: m.get(k) for k in sreplay.MKEYS}))
    D = pd.concat([D, pd.DataFrame(rows)], ignore_index=True)
    D.to_csv(sreplay.REPLAY, index=False, float_format='%.6g')
    pd.DataFrame(sorted(cov.items()), columns=['sample', 'n_measured']).to_csv(sreplay.COVERAGE, index=False)
    print(len(rows), 'control rows added;', cov)


if __name__ == '__main__':
    import multiprocessing as mp; mp.set_start_method('spawn')
    if sys.argv[1] == 'measure':
        measure(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'add':
        add(sys.argv[2:])
    else:
        raise SystemExit(__doc__)
