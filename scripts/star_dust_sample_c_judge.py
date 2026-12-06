# Sample C, step 2: judge saved fits offline, three ways. python scripts/star_dust_sample_c_judge.py <folder with fit_*.jsonl>
# Judge sample C offline in three variants from saved fit profiles: A = v10 (dust ignored, plain error);
# B = v12 star with the plain error (dust only); C = v12 as shipped (dust + ratio error).
import json, glob, copy, os, sys, math, collections, numpy as np, yaml
from transit import star
from transit.paths import CAL_DIR
V10 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v10.yaml')))
V12 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v12.yaml')))
PLAIN = copy.deepcopy(V12); PLAIN['density_match'].pop('star_log')
GRID = np.linspace(-2, 3, 101)
def wil(k, n, z=1.96):
    if n == 0: return '-'
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f'{100*max(0,c-h):.0f}-{100*min(1,c+h):.0f}%'
R = [json.loads(l) for f in glob.glob(sys.argv[1] + '/fit_*.jsonl') for l in open(f)]
rows = []
for r in R:
    if 'error' in r or not r.get('profile'):
        rows.append(dict(r, A='', B='', C='', note=r.get('error', 'no profile'))); continue
    prof = np.array(r['profile'], float)
    star._profile = lambda fit, lg, prof=prof: np.interp(lg, GRID, prof)     # the fit's own profile, saved
    fit = dict(r['fit']); st = r['st']
    so, sn = star.measure(st), star.measure(st, dust=V12['star_dust'])
    out = {}
    for lab, sm, cal in (('A', so, V10), ('B', sn, PLAIN), ('C', sn, V12)):
        out[lab] = star.density_check(fit, sm, cal).outcome
    rows.append(dict(r, **out, R10=so and so['R'], R12=sn and sn['R'], rho_fit=fit.get('rho'), rho10=so and so['rho'],
                     rho12=sn and sn['rho'], logrho_e=sn and sn['logrho_e'], dust=sn and sn.get('dust_check'), note=''))
json.dump([{k: v for k, v in x.items() if k not in ('profile', 'st', 'fit')} for x in rows], open(sys.argv[1] + '/eval.json', 'w'), default=float, indent=0)
for g in ('planet', 'fp', 'named'):
    m = [x for x in rows if x['group'] == g and x['A']]
    print(f'== {g}: {len([x for x in rows if x["group"]==g])} stars, {len(m)} measured')
    for lab in 'ABC':
        c = collections.Counter(x[lab] for x in m)
        print(f'  {lab}: pass {c["pass"]} ({wil(c["pass"],len(m))}) fail {c["fail"]} ({wil(c["fail"],len(m))}) unmeasured {c["unmeasured"]}')
    for x in m:
        if len({x['A'], x['B'], x['C']}) > 1:
            print(f"  {x['toi']} TIC {x['tic']} {x['disp']} E(B-V) {x['ebv']:.2f}: {x['A']} -> {x['B']} -> {x['C']} | R {x['R10'] and round(x['R10'],2)} -> {x['R12'] and round(x['R12'],2)} | fit rho {x['rho_fit'] and round(x['rho_fit'],2)}, star {x['rho10'] and round(x['rho10'],2)} -> {x['rho12'] and round(x['rho12'],2)}")
