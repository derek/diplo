# Sample C: one transit fit per star, then the density test with the v10 star and the v12 star. Run as N workers:
#   python scripts/star_dust_sample_c_fit.py <k> <N>   (k = 0..N-1); reads sample.csv, writes res_<k>.jsonl in /tmp/val3
import sys, json, os, yaml, traceback, numpy as np, pandas as pd
from transit import data, star, periodic, pipeline, fit as _fit
from transit.paths import CAL_DIR
V10 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v10.yaml')))
V12 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v12.yaml')))
S = pd.read_csv('/tmp/val3/sample.csv')
k, n = int(sys.argv[1]), int(sys.argv[2])
out = open(f'/tmp/val3/res_{k}.jsonl', 'a')
for i, r in S.iterrows():
    if i % n != k: continue
    rec = dict(group=r['group'], tic=int(r['TIC ID']), toi=float(r['TOI']), disp=r['TFOPWG Disposition'], ebv=float(r['ebv']))
    try:
        L = data.load(int(r['TIC ID'])); st = data.star(int(r['TIC ID']))
        t, f, sd, _ = periodic.prep(L, star=st)
        s = pipeline._sectors_for(L, t)
        P, t0, dur = float(r['Period (days)']), float(r['Epoch (BJD)']) - 2457000.0, float(r['Duration (hours)']) / 24
        t0 = t0 + P * np.round((np.median(t) - t0) / P)
        fr = _fit.fit_periodic(t, f, s, sd, P, t0, dur, exposure=_fit.exposure_table(V10))
        so, sn = star.measure(st), star.measure(st, dust=V12['star_dust'])
        c10, c12 = star.density_check(fr, so, V10), star.density_check(fr, sn, V12)
        rec.update(fit_rho=(fr or {}).get('rho'), R10=so and so['R'], R12=sn and sn['R'], rho10=so and so['rho'], rho12=sn and sn['rho'],
                   v10=c10.outcome, v12=c12.outcome, why10=c10.reason[:160], why12=c12.reason[:160], tic_rad=st.get('rad'))
    except Exception as e:
        rec['error'] = f'{type(e).__name__}: {e}'[:200]
    out.write(json.dumps(rec, default=float) + '\n'); out.flush()
