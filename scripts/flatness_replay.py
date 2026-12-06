"""Flatness replay (DIPLO 0.8, docs/FLATNESS.md): plant fakes on big stars, keep every number the flatness gate
(G1_oot) looks at, so a new rule can be tried on the stored numbers without searching again.

    python scripts/flatness_replay.py fakes OUT K N NPER SEED     # worker K of N; fakes on subgiants, real way up
    python scripts/flatness_replay.py null  OUT K N               # worker K of N; the same stars, no fakes, upside down

Stars: the subgiant samples of Transit Trials searches TTS-0092 to TTS-0113 (STARS list file). Split fixed before
any result was looked at: even TIC = design half, odd TIC = sealed half. A fake's draw order is fixed by SEED.
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import gates
from transit import data, periodic, inject, vet as _vet
from transit.outcome import jsonable

V9 = gates.load('periodic_gates', 9)
KEEP = ['P', 't0', 'dur_h', 'depth_ppm', 'snr', 'sd', 'sde', 'search_mode', 'oot_chi2', 'oot_chi2_red', 'red_beta',
        'ntr', 'rotP', 'rotPow']


def stars(path):
    return sorted({int(x) for x in open(path).read().split()})


def _vet_peak(L, st, p, inv, prepped=None, mirror=None):
    prepped = prepped or periodic.prep(L, invert=inv, star=st)
    mirror = mirror or periodic.prep(L, invert=not inv, star=st)
    V = _vet.measure(L, st, p, prepped=prepped, invert=inv, mirror=mirror)
    res = gates.evaluate(V, st, [], [], V9)
    return {k: V.get(k) for k in KEEP}, [list(o) for o in res.outcomes]


def fakes(out, K, N, NPER, SEED, starfile):
    tics = stars(starfile)[K::N]
    rng = np.random.default_rng(SEED * 100 + K)
    os.makedirs(out, exist_ok=True)
    fh = open(os.path.join(out, f'fakes_{K}.jsonl'), 'a')
    for i in range(NPER):
        tic = int(rng.choice(tics))
        try:
            L = data.load(tic); st = data.star(tic, gaia=False)
            rs = st.get('rad'); ms = st.get('mass')
            rs = rs if rs and np.isfinite(rs) else 2.0
            ms = ms if ms and np.isfinite(ms) else 1.2
            kw, info = inject.physical_draw(rng, rs, ms, pmin=2.0, pmax=60.0, rp_re=(2.0, 12.0), bmax=0.9)
            P = kw['P']; t0 = float(rng.uniform(L['t'][0], L['t'][0] + P))
            L2 = inject.transit(L, t0=t0, **kw)
            r = periodic.search(L2, st)
            hit = next((p for p in sorted(r.get('peaks', []), key=lambda p: -p['sde'])
                        if any(abs(p['P'] / (P * f) - 1) < 0.01 for f in (0.5, 1, 2))), None)
            row = dict(tic=tic, half='design' if tic % 2 == 0 else 'sealed', P=P, rp=info['rp_re'], depth=info['depth'],
                       dur_h=info.get('dur_h'), b=kw.get('b'), rs=rs, matched=hit is not None)
            if hit is not None:
                v, oc = _vet_peak(L2, st, hit, False)
                row.update(vet=v, outcomes=oc)
        except Exception as e:
            row = dict(tic=tic, error=f'{type(e).__name__}: {e}')
        fh.write(json.dumps(jsonable(row)) + '\n'); fh.flush()
        print(K, i, row.get('matched'), flush=True)


def null(out, K, N, starfile):
    tics = stars(starfile)[K::N]
    os.makedirs(out, exist_ok=True)
    fh = open(os.path.join(out, f'null_{K}.jsonl'), 'a')
    for tic in tics:
        try:
            L = data.load(tic); st = data.star(tic, gaia=False)
            r = periodic.search(L, st, invert=True)
            rows = []
            pk = [p for p in r.get('peaks', []) if p['sde'] > 8.0]
            pre = periodic.prep(L, invert=True, star=st) if pk else None
            mir = periodic.prep(L, invert=False, star=st) if pk else None
            for p in pk:
                v, oc = _vet_peak(L, st, p, True, pre, mir)
                rows.append(dict(vet=v, outcomes=oc))
            row = dict(tic=tic, half='design' if tic % 2 == 0 else 'sealed', rows=rows)
        except Exception as e:
            row = dict(tic=tic, error=f'{type(e).__name__}: {e}')
        fh.write(json.dumps(jsonable(row)) + '\n'); fh.flush()
        print(K, tic, len(row.get('rows', [])), flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    sf = os.environ['STARS']
    if a[0] == 'fakes':
        fakes(a[1], *map(int, a[2:6]), sf)
    else:
        null(a[1], *map(int, a[2:4]), sf)
