#!/usr/bin/env python3
"""How small a moon do the cheap screens find? Runs the seeded fake-moon grid (tools/transit/moons.py) through the
three cheap screens (tools/transit/moon_screens.py) and writes docs/moons/ (tables) and docs/MOON_SENSITIVITY.md.

    python scripts/moon_sensitivity.py [--reps 100] [--nulls 2000] [--controls 200] [--seed 2026] [--jobs 4]

Order, so the grade cannot lean on the answer: (1) the answer key is made and its sha256 recorded; (2) cutoffs are set
only from planet-only fakes (first half of each null set); (3) the second half of the null set measures the false-alarm
rate; (4) only then are moon fakes graded. A star that gives fewer than 4 usable transits is "not measured" and counts
as a miss, never a find.
"""
import argparse, concurrent.futures as cf, csv, hashlib, os, sys, time
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
from transit import moons, moon_screens as ms   # noqa: E402

STATS = ('timing', 'duration', 'extra_stack', 'extra_single')
FAP = 0.01        # the false-alarm rate we accept for "any screen fires" on a planet with no moon


def run_case(args):
    i, c = args
    try:
        L, tr = moons.simulate(c)
        g = moons._geometry(c)
        r = ms.screens(L, tr['tc'], g['dur_d'], moons.planet_template(c), moons.window_half_days(c))
    except Exception as e:                                   # a failed run is not measured, never a pass
        return i, dict(error=repr(e)), None
    r = {k: (None if v is None else float(v)) for k, v in r.items()}
    return i, r, dict(ttv_amp_min=tr['ttv_amp_min'], moon_depth=tr['moon_depth'], dur_change_rms=tr['dur_change_rms'])


def wilson(k, n, z=1.96):
    if n == 0:
        return (float('nan'), float('nan'))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def crossing(radii, rec, level):
    """Smallest radius where recovery reaches `level`, by straight lines between grid points. Strings mark the ends."""
    if rec[0] >= level:
        return '<%g' % radii[0]
    for j in range(1, len(radii)):
        if rec[j] >= level:
            r0, r1, p0, p1 = radii[j - 1], radii[j], rec[j - 1], rec[j]
            return '%.1f' % (r0 + (level - p0) / (p1 - p0) * (r1 - r0))
    return '>%g' % radii[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--reps', type=int, default=100)
    ap.add_argument('--nulls', type=int, default=2000)
    ap.add_argument('--controls', type=int, default=200)
    ap.add_argument('--seed', type=int, default=2026)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--density', type=float, default=0.8, help='moon density relative to Earth (mass = density x radius^3)')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs'))
    a = ap.parse_args()
    cases = moons.grid(seed=a.seed, reps=a.reps, nulls=a.nulls, controls=a.controls, density=a.density)
    key, sha = moons.key_csv(cases)
    print('cases', len(cases), 'answer key sha256', sha, flush=True)
    t0 = time.time()
    res = {}
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        for n, (i, r, _) in enumerate(ex.map(run_case, list(enumerate(cases)), chunksize=50)):
            res[i] = r
            if n % 5000 == 0:
                print(n, '%.0fs' % (time.time() - t0), flush=True)
    elapsed = time.time() - t0
    # --- group
    grp = defaultdict(list)
    for i, c in enumerate(cases):
        grp[(c.host, c.noise, c.kind)].append(i)

    def val(i, s):
        v = res[i].get(s)
        return v   # None = not measured

    cut, null_fap, rows, ctrl = {}, {}, [], []
    for host, noise in moons.HOST_NOISE:
        nulls = grp[(host, noise, 'none')]
        half = len(nulls) // 2
        setting, check = nulls[:half], nulls[half:]
        alpha = 1 - (1 - FAP) ** (1 / len(STATS))
        cuts = {}
        for s in STATS:
            v = [val(i, s) for i in setting if val(i, s) is not None]
            cuts[s] = float(np.quantile(v, 1 - alpha)) if len(v) > 50 else float('inf')   # no data = nothing can pass
        cut[(host, noise)] = cuts

        def fires(i):
            return {s: (val(i, s) is not None and val(i, s) > cuts[s]) for s in STATS}

        def any_fire(i):
            return any(fires(i).values())
        nm = sum(1 for i in check if res[i].get('timing') is None)
        fa = sum(any_fire(i) for i in check)
        null_fap[(host, noise)] = (fa, len(check), nm)
        for kind in ('neighbour', 'spot'):
            ids = grp[(host, noise, kind)]
            ctrl.append((host, noise, kind, len(ids), sum(any_fire(i) for i in ids),
                         {s: sum(fires(i)[s] for i in ids) for s in STATS}))
        for c_i in [i for (h, n, k), v in grp.items() if (h, n, k) == (host, noise, 'moon') for i in v]:
            pass
        ids = grp[(host, noise, 'moon')]
        by = defaultdict(list)
        for i in ids:
            c = cases[i]
            if moons.physical(c):
                by[(c.sep_bin, c.moon_re)].append(i)
        for (sep, rad), lst in sorted(by.items()):
            f = [fires(i) for i in lst]
            n = len(lst)
            row = dict(host=host, noise=noise, sep_hill=sep, moon_re=rad, n=n,
                       not_measured=sum(1 for i in lst if res[i].get('timing') is None),
                       any=sum(any(x.values()) for x in f))
            for s in STATS:
                row[s] = sum(x[s] for x in f)
            row['any_lo'], row['any_hi'] = wilson(row['any'], n)
            rows.append(row)
    # --- thresholds per host/noise/sep
    thr = []
    for host, noise in moons.HOST_NOISE:
        for sep in moons.SEPARATIONS:
            rs = sorted([r for r in rows if (r['host'], r['noise'], r['sep_hill']) == (host, noise, sep)], key=lambda r: r['moon_re'])
            if not rs:
                continue
            rad = [r['moon_re'] for r in rs]
            rec = [r['any'] / r['n'] for r in rs]
            top = max(moons.MOON_RADII)
            thr.append(dict(host=host, noise=noise, sep_hill=sep, r50=crossing(rad, rec, 0.5), r90=crossing(rad, rec, 0.9),
                            largest_physical='%g' % max(rad), n_radii=len(rad)))
    # --- write
    d = os.path.join(a.out, 'moons', 'density_%g' % a.density)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'recovery.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    with open(os.path.join(d, 'thresholds.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(thr[0].keys()))
        w.writeheader()
        w.writerows(thr)
    with open(os.path.join(d, 'cutoffs.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['host', 'noise'] + list(STATS) + ['null_false_alarms', 'null_checked', 'null_not_measured'])
        for (h, n), cuts in cut.items():
            fa, nn, nm = null_fap[(h, n)]
            w.writerow([h, n] + [round(cuts[s], 3) for s in STATS] + [fa, nn, nm])
    with open(os.path.join(d, 'controls.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['host', 'noise', 'kind', 'n', 'any_fired'] + list(STATS))
        for h, n, k, nn, anyf, per in ctrl:
            w.writerow([h, n, k, nn, anyf] + [per[s] for s in STATS])
    with open(os.path.join(d, 'answer_key.sha256'), 'w') as fh:
        fh.write('%s  seed=%d reps=%d nulls=%d controls=%d density=%g (moons.key_csv of moons.grid)\n' % (sha, a.seed, a.reps, a.nulls, a.controls, a.density))
    print('done', '%.0fs' % elapsed, 'wrote', d)


if __name__ == '__main__':
    main()
