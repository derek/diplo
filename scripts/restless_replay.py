"""Restless-star replay (DIPLO 0.9, docs/RESTLESS.md): the same noise-sized fake planets and the same upside-down
stars, searched and vetted under today's code and each 0.9 candidate, so the candidates are compared on identical
inputs.

    python scripts/restless_replay.py fakes OUT GROUP STARFILE HALF K N NPER SEED   # worker K of N
    python scripts/restless_replay.py null  OUT GROUP STARFILE HALF K N              # worker K of N

GROUP is a label ('bench' or 'control'); HALF is 'design' (even TIC) or 'sealed' (odd TIC), fixed before any run.
Each worker takes its stars in TIC order. A fake's numbers are drawn once (fixed seed, today's cleaning sizes it:
dip 7-30 x the 15-minute noise, period 0.5-30 days, impact parameter 0-0.9) and the same fake is searched under
every variant. Measurement only: nothing here changes how a signal is judged.
"""
import json, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import gates
from transit import data, periodic, inject, vet as _vet, pipeline
from transit.outcome import jsonable

CAL = gates.load('periodic_gates', 10)          # today's gates (0.8); sets the deep-dip and mirror switches
VARIANTS = {'v10': {}, 'B1_0.8': {'DIPLO_NOTCH_CHOICE': 'dip_scale:0.8'},
            'B1_0.9': {'DIPLO_NOTCH_CHOICE': 'dip_scale:0.9'}, 'A1': {'DIPLO_SCORE_RED': '1'}}
VARIANTS.update({'C0': {'DIPLO_NOTCH_FILL': '1'},
                 'C1': {'DIPLO_NOTCH_FILL': '1', 'DIPLO_NOTCH_CHOICE': 'dip_scale:0.9'}})    # round 2 (docs/RESTLESS.md)
DEEP_RANGE = (30.0, 300.0)                      # round 2: one deep fake per star (fake index i = NPER)
# The design half ran all four (commit 57a6c59, where A1's code lives). A1 was not chosen and its code was taken out;
# the sealed half runs today's code and the chosen variant only (REPLAY_VARIANTS='v10 B1_0.9').
if os.environ.get('REPLAY_VARIANTS'):
    VARIANTS = {k: VARIANTS[k] for k in os.environ['REPLAY_VARIANTS'].split()}
SNR_RANGE = (7.0, 30.0)
NULL_FLOOR = 8.0                                # upside-down peaks vetted above this score, as the hunts do
KN = dict(known_periods=[], tce_periods=[])     # catalogue gates are left out of every count


def use(variant):
    for k in ('DIPLO_NOTCH_CHOICE', 'DIPLO_SCORE_RED', 'DIPLO_NOTCH_FILL'):
        os.environ.pop(k, None)
    os.environ.update(VARIANTS[variant])


def stars(path, half):
    t = sorted({int(x) for x in open(path).read().split()})
    if half == 'all':                           # round 2: every star in the file
        return t
    return [x for x in t if (x % 2 == 0) == (half == 'design')]


def expected_snr(t, sd, kw):
    d = 1 - inject.transit(dict(t=t, f=np.ones_like(t)), **kw)['f']
    return float(np.sqrt(np.sum(d * d)) / sd)


def draw(L, st, rng, snr=None):
    """Transit Trials tools/snr_fakes.draw, sized on today's cleaned light curve."""
    R, M = st.get('rad'), st.get('mass')
    if R is None or not np.isfinite(R):
        raise ValueError('no TIC radius')
    M = M if M is not None and np.isfinite(M) else R
    use('v10')
    t, f, sd, _ = periodic.prep(L, star=st)
    top = min(30.0, periodic.max_period(t))
    if top <= 0.5:
        raise ValueError('light curve too short')
    P = float(np.exp(rng.uniform(np.log(0.5), np.log(top))))
    b = float(rng.uniform(0, 0.9))
    a_rs = float(4.2066 * P ** (2 / 3) * M ** (1 / 3) / R)
    t0 = float(rng.uniform(t[0], t[0] + P))
    target = float(np.exp(rng.uniform(*np.log(snr or SNR_RANGE))))
    kw = dict(P=P, t0=t0, rp_rs=0.02, a_rs=a_rs, b=b)
    for _ in range(4):
        now = expected_snr(t, sd, kw)
        if now <= 0:
            raise ValueError('no data inside the planted dips')
        kw['rp_rs'] = float(kw['rp_rs'] * np.sqrt(target / now))
    return kw, dict(planned_snr=target, rp_re=float(kw['rp_rs'] * R * 109.1), sd=float(sd))


def wander(L):
    """6-hour wander in ppm (Transit Trials TTS-0195 wander.py definition)."""
    g = data.good(L)
    t, f = L['t'][g], L['f'][g] / np.nanmedian(L['f'][g])
    cuts = np.where(np.diff(t) > 5)[0] + 1
    vals = []
    for tt, ff in zip(np.split(t, cuts), np.split(f, cuts)):
        if len(tt) < 300:
            continue
        ff = ff / np.median(ff)
        pt = 1.4826 * np.median(np.abs(np.diff(ff) - np.median(np.diff(ff)))) / np.sqrt(2)
        bb = np.floor((tt - tt[0]) * 4).astype(int)
        n = np.bincount(bb); s = np.bincount(bb, weights=ff); keep = n >= 10
        if keep.sum() < 8:
            continue
        m = s[keep] / n[keep]
        sd = 1.4826 * np.median(np.abs(m - np.median(m)))
        vals.append(np.sqrt(max(sd ** 2 - (pt / np.sqrt(np.median(n[keep]))) ** 2, 0.0)))
    return float(np.median(vals) * 1e6) if vals else float('nan')


def vet_one(L, st, p, inv=False):
    base = periodic.prep_base(L, invert=inv, star=st)
    pre = periodic.prep(L, invert=inv, star=st, base=base)
    mir = periodic.prep(L, invert=not inv, star=st)
    V = _vet.measure(L, st, p, prepped=pre, invert=inv, base=base, mirror=mir)
    res = gates.evaluate(V, st, [], [], CAL)
    return dict(sde=p['sde'], mode=p['mode'], P=p['P'], cleaning=pre[3].get('cleaning'),
                snr=V.get('snr'), red_beta=V.get('red_beta'),
                outcomes=[list(o) for o in res.outcomes])


def done(path, key):
    """Rows already written (a restarted worker carries on where it stopped)."""
    if not os.path.exists(path):
        return set()
    return {key(json.loads(l)) for l in open(path) if l.strip()}


def fakes(out, group, starfile, half, K, N, NPER, SEED):
    tics = stars(starfile, half)[K::N]
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f'fakes_{group}_{half}_{K}.jsonl')
    have = done(path, lambda r: (r['tic'], r['i']))
    fh = open(path, 'a')
    for tic in tics:
        for i in range(NPER + (1 if os.environ.get('REPLAY_DEEP') else 0)):
            if (tic, i) in have:
                continue
            rng = np.random.default_rng([SEED, tic, i])
            row = dict(tic=tic, i=i, group=group, half=half)
            try:
                L = data.load(tic); st = data.star(tic, gaia=False)
                deep = i == NPER
                kw, info = draw(L, st, rng, DEEP_RANGE if deep else None)
                row['deep'] = deep
                row.update(kw=kw, **info)
                L2 = inject.transit(L, **kw)
                for v in VARIANTS:
                    t1 = time.time()
                    use(v)
                    r = periodic.search(L2, st)
                    hit = next((p for p in sorted(r.get('peaks', []), key=lambda p: -p['sde'])
                                if any(abs(p['P'] / (kw['P'] * x) - 1) < 0.01 for x in (0.5, 1, 2))), None)
                    res = dict(matched=hit is not None)
                    if hit is not None:
                        res.update(vet_one(L2, st, hit))
                    res['seconds'] = round(time.time() - t1, 1)
                    row[v] = res
            except ValueError as e:
                row['skipped'] = str(e)
            except Exception as e:
                row['error'] = f'{type(e).__name__}: {e}'
            fh.write(json.dumps(jsonable(row)) + '\n'); fh.flush()
            print(K, tic, i, {v: row.get(v, {}).get('matched') for v in VARIANTS}, flush=True)


def null(out, group, starfile, half, K, N):
    tics = stars(starfile, half)[K::N]
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f'null_{group}_{half}_{K}.jsonl')
    have = done(path, lambda r: r['tic'])
    fh = open(path, 'a')
    for tic in tics:
        if tic in have:
            continue
        row = dict(tic=tic, group=group, half=half)
        try:
            L = data.load(tic)
            row['wander_ppm'] = wander(L)
            for v in VARIANTS:
                t1 = time.time()
                use(v)
                st = data.star(tic)
                r = periodic.search(L, st, invert=True)
                rec = dict(tic=tic, peaks=r.get('peaks', []))
                rows = pipeline.triage_star(rec, CAL, invert=True, sde_floor=NULL_FLOOR, kn=KN)
                cands = pipeline.candidate_rows(rows)
                row[v] = dict(rows=[dict(sde=c['vet'].get('sde'), mode=c['vet'].get('search_mode'), P=c['vet'].get('P'),
                                         outcomes=c['outcomes']) for c in cands],
                              cleaning=periodic.prep(L, invert=True, star=st)[3].get('cleaning'),
                              seconds=round(time.time() - t1, 1))
        except Exception as e:
            row['error'] = f'{type(e).__name__}: {e}'
        fh.write(json.dumps(jsonable(row)) + '\n'); fh.flush()
        print(K, tic, {v: len(row.get(v, {}).get('rows', [])) for v in VARIANTS}, flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'fakes':
        fakes(a[1], a[2], a[3], a[4], *map(int, a[5:9]))
    else:
        null(a[1], a[2], a[3], a[4], *map(int, a[5:7]))
