# Sample C, second pass: one transit fit per star; saves the fit's density profile on a fixed grid so the density
# test can be judged offline in any variant (v10; dust only; dust + ratio error). Run: fitC2.py <k> <N> <sample.csv> <outdir>
import sys, json, os, numpy as np, pandas as pd
from transit import data, star, periodic, pipeline, fit as _fit
import yaml
from transit.paths import CAL_DIR
V10 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v10.yaml')))
GRID = np.linspace(-2, 3, 101)
S = pd.read_csv(sys.argv[3]); k, n, outdir = int(sys.argv[1]), int(sys.argv[2]), sys.argv[4]
out = open(f'{outdir}/fit_{k}.jsonl', 'a')
for i, r in S.iterrows():
    if i % n != k: continue
    rec = dict(group=r['group'], tic=int(r['TIC ID']), toi=float(r['TOI']), disp=r['TFOPWG Disposition'], ebv=float(r['ebv']))
    try:
        L = data.load(int(r['TIC ID']))
        st = data.star(int(r['TIC ID']))
        t, f, sd, _ = periodic.prep(L, star=st)
        s = pipeline._sectors_for(L, t)
        P, t0, dur = float(r['Period (days)']), float(r['Epoch (BJD)']) - 2457000.0, float(r['Duration (hours)']) / 24
        t0 = t0 + P * np.round((np.median(t) - t0) / P)
        fr = _fit.fit_periodic(t, f, s, sd, P, t0, dur, exposure=_fit.exposure_table(V10))
        if fr and fr.get('_model') is not None:
            prof = [float(x) for x in _fit.density_profile(fr, GRID)]
        else:
            prof = None
        rec.update(fit={k2: v for k2, v in (fr or {}).items() if not k2.startswith('_')}, profile=prof, st=st)
    except Exception as e:
        rec['error'] = f'{type(e).__name__}: {e}'[:200]
    out.write(json.dumps(rec, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o)) + '\n'); out.flush()
