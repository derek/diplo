"""Gate S1 (v5 sky check) for every stored REAL dip that passes every other v5 gate: writes column sky_z in
replay.csv.gz (empty = not measured). Cut-outs go to LCCACHE_BULK (use a scratch folder, see control.py).
   python3 sky_check.py"""
import os as _os, sys
_HERE = _os.path.dirname(_os.path.abspath(__file__))
sys.path.insert(0, _os.path.join(_os.path.abspath(_os.path.join(_HERE, '..', '..', '..', '..')), 'tools'))
import os, numpy as np
from multiprocessing import Pool
from transit import data, sgates, skyctl, sreplay

CAL = sgates.load(5)


def one(r):
    tic, t, dur = r
    try:
        L = data.load(tic)
        cut = data.lc.tesscut(int(tic), size=int(CAL['control']['cutout_size']))
        z, info = skyctl.sky_check(L, tic, t, dur, CAL['control'], cut)
    except Exception as e:
        z, info = None, dict(reason=f'{type(e).__name__}: {e}'[:200])
    return (tic, t, z, info)


if __name__ == '__main__':
    import multiprocessing as mp; mp.set_start_method('spawn')
    D = sreplay.load()
    if 'sky_z' not in D:
        D['sky_z'] = np.nan
    todo = []
    for i, r in enumerate(D.itertuples()):
        if r.what == 'event' and r.sign == 1:
            ch = sreplay._checks(r, CAL)
            if all(c.outcome == 'pass' for c in ch if c.test not in ('SES', 'S1')):
                todo.append((i, (int(r.tic), float(r.t), float(r.dur_h))))
    with Pool(int(os.environ.get('CONTROL_WORKERS', 4))) as p:
        res = p.map(one, [x[1] for x in todo], chunksize=1)
    for (i, _), (tic, t, z, info) in zip(todo, res):
        D.iat[i, D.columns.get_loc('sky_z')] = np.nan if z is None else z
        print(tic, round(t, 2), z, info, flush=True)
    D.to_csv(sreplay.REPLAY, index=False, float_format='%.6g')
    print('done', len(todo), flush=True)
