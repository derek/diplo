"""Pulsating-star check for DIPLO 0.2 (docs/PULSATION.md): the A/F-star samples of TTS-0078 and TTS-0082 (all 96 stars,
whole samples, no star picked by hand), searched real and upside down with periodic_gates_v7 (no pre-whitening) and
v8 (pre-whitening), plus planted planets drawn once (same draws for both versions).

    python3 pcheck.py stars   -> run/stars_v{7,8}.jsonl   (one line per star: real + upside-down triage)
    python3 pcheck.py fakes   -> run/fakes_v{7,8}.jsonl   (FAKES_PER_STAR planted planets per star)
    python3 pcheck.py summary -> summary.json + summary.md
Cutoffs from each version's own upside-down run (pipeline.null_cutoffs); signals via pipeline.candidate_rows, the
same rule for real and upside-down."""
import sys, os, json, glob, time
from multiprocessing import Pool
import numpy as np, pandas as pd

TT = os.environ.get('TT_ROOT', '/home/user/transit-trials')
LISTS = [f'{TT}/searches/TTS-0078/data/list_all.csv', f'{TT}/searches/TTS-0082/data/list_all.csv']
VERSIONS = (7, 8)
FAKES_PER_STAR = 1          # 3 planned; cut to 1 on 30 Nov 18:45Z before any fake ran (CVZ stars take ~5 min per search)
SEED = 20261130
SDE_FLOOR = 12.0          # vet every peak above the frozen per-season cutoff, as the two searches did
os.makedirs('run', exist_ok=True)


def tics():
    return sorted(set(int(x) for p in LISTS for x in pd.read_csv(p).tic))


def _star(args):
    tic, v = args
    import gates
    from transit import pipeline
    from transit.outcome import jsonable
    cal = gates.load('periodic_gates', v)          # sets (v8) or clears (v7) pre-whitening for this process
    t = time.time()
    rec = pipeline.search_star(tic); inv = pipeline.search_star(tic, invert=True)
    try:
        rows = pipeline.triage_star(rec, cal, sde_floor=SDE_FLOOR)
        irows = pipeline.triage_star(inv, cal, invert=True, sde_floor=SDE_FLOOR)
    except Exception as e:
        return jsonable(dict(tic=tic, v=v, error=f'{type(e).__name__}: {e}'))
    keep = lambda r: dict(tic=r.get('tic'), invert=r.get('invert'), verdict=r.get('verdict'), outcomes=r.get('outcomes'),
                          dup_of=(r.get('vet') or {}).get('dup_of'), error=r.get('error'),
                          vet={k: (r.get('vet') or {}).get(k) for k in ('P', 'sde', 'search_mode', 'depth', 'snr', 'dup_of', 't0', 'dur')})
    return jsonable(dict(tic=tic, v=v, seconds=round(time.time() - t), pulsation=rec.get('pulsation'),
                         pulsation_inv=inv.get('pulsation'), err_real=rec.get('error'), err_inv=inv.get('error'),
                         rows=[keep(r) for r in rows], inv_rows=[keep(r) for r in irows]))


def _draws():
    from transit import data
    rng = np.random.default_rng(SEED)
    out = []
    for tic in tics():
        for k in range(FAKES_PER_STAR):
            out.append(dict(tic=tic, k=k, u=rng.random(8).tolist()))
    return out


def _fake(args):
    d, v = args
    import gates
    from transit import data, periodic, inject, vet as _vet
    from transit.outcome import jsonable
    cal = gates.load('periodic_gates', v)
    tic = d['tic']
    try:
        L = data.load(tic); st = data.star(tic, gaia=False)
        rs = st.get('rad'); ms = st.get('mass')
        rs = rs if rs and np.isfinite(rs) else 1.5; ms = ms if ms and np.isfinite(ms) else 1.5
        rng = np.random.default_rng([SEED, tic, d['k']])        # the same draw for v7 and v8
        kw, info = inject.physical_draw(rng, rs, ms, pmin=0.5, pmax=50.0, rp_re=(1.0, 6.0))
        t0 = float(L['t'][0] + rng.uniform(0, kw['P']))
        L2 = inject.transit(L, t0=t0, **kw)
        r = periodic.search(L2, st)
        P = kw['P']; hit = None
        for p in sorted(r.get('peaks', []), key=lambda p: -p['sde']):
            if any(abs(p['P'] / (P * m) - 1) < 0.01 for m in (0.5, 1, 2)):
                hit = p; break
        row = dict(tic=tic, k=d['k'], v=v, t0=t0, **kw, **info, matched=hit is not None, pulsation=r.get('pulsation'))
        if hit is not None:
            V = _vet.measure(L2, st, hit, prepped=periodic.prep(L2, star=st))
            res = gates.evaluate(V, st, [], [], cal)
            fails = [o[0] for o in res.outcomes if o[1] != 'pass' and not o[0].startswith('G0')]
            row.update(sde=hit['sde'], mode=hit['mode'], fails=fails, gates_pass=not fails)
    except Exception as e:
        row = dict(tic=tic, k=d['k'], v=v, error=f'{type(e).__name__}: {e}')
    return jsonable(row)


def _run(fn, jobs, name):
    done = set()
    for v in VERSIONS:
        p = f'run/{name}_v{v}.jsonl'
        if os.path.exists(p):
            for l in open(p):
                x = json.loads(l); done.add((x['tic'], x.get('k'), v))
    todo = [j for j in jobs if ((j[0] if isinstance(j[0], int) else j[0]['tic']),
                                (None if isinstance(j[0], int) else j[0]['k']), j[1]) not in done]
    print(name, len(todo), 'to do', flush=True)
    fh = {v: open(f'run/{name}_v{v}.jsonl', 'a') for v in VERSIONS}
    with Pool(int(os.environ.get('NPROC', 4)), maxtasksperchild=4) as pool:
        for i, r in enumerate(pool.imap_unordered(fn, todo)):
            fh[r['v']].write(json.dumps(r) + '\n'); fh[r['v']].flush()
            print(name, i + 1, len(todo), time.strftime('%H:%M:%S'), r['tic'], r.get('error', ''), flush=True)


def _passes_other(r):
    o = [x for x in (r.get('outcomes') or []) if x[0] != 'G0_stat']
    return o and all(x[1] == 'pass' for x in o)


def summary():
    import gates
    from transit import pipeline
    out = {}
    for v in VERSIONS:
        cal = gates.load('periodic_gates', v)
        S = [json.loads(l) for l in open(f'run/stars_v{v}.jsonl')]
        S = [s for s in S if 'rows' in s]
        for s in S:                         # candidate_rows needs vet dicts with dup_of
            for r in s['rows'] + s['inv_rows']:
                r['vet'] = r.get('vet') or {}
        cuts, null_pass = pipeline.null_cutoffs([s['inv_rows'] for s in S], cal)
        real = [r for s in S for r in pipeline.candidate_rows(s['rows'])]
        above = [r for r in real if (r['vet'].get('sde') or 0) > cuts.get(r['vet'].get('search_mode'), 1e9)]
        real_pass = [r for r in above if _passes_other(r)]
        F = [json.loads(l) for l in open(f'run/fakes_v{v}.jsonl')] if os.path.exists(f'run/fakes_v{v}.jsonl') else []
        F = [f for f in F if 'error' not in f]
        found = [f for f in F if f.get('matched') and (f.get('sde') or 0) > cuts.get(f.get('mode'), 1e9)]
        fpass = [f for f in found if f.get('gates_pass')]
        npul = sum(1 for s in S if (s.get('pulsation') or {}).get('waves'))
        out[f'v{v}'] = dict(stars=len(S), stars_with_waves_removed=npul, cutoffs=cuts,
                            null_signals_passing_other_gates=len(null_pass),
                            real_signals_above_cut=len(above), real_signals_passing_every_gate=len(real_pass),
                            real_passing=[dict(tic=r['tic'], P=r['vet']['P'], sde=r['vet']['sde']) for r in real_pass],
                            fakes=len(F), fakes_found=len(found), fakes_found_and_passing=len(fpass),
                            fakes_found_by_size={b: f"{sum(1 for f in found if lo <= f['rp_re'] < hi)}/{sum(1 for f in F if lo <= f['rp_re'] < hi)}"
                                                 for b, lo, hi in (('1-2 Re', 1, 2), ('2-4 Re', 2, 4), ('4-6 Re', 4, 6.01))},
                            fakes_passing_by_size={b: f"{sum(1 for f in fpass if lo <= f['rp_re'] < hi)}/{sum(1 for f in F if lo <= f['rp_re'] < hi)}"
                                                   for b, lo, hi in (('1-2 Re', 1, 2), ('2-4 Re', 2, 4), ('4-6 Re', 4, 6.01))},
                            errors=sum(1 for l in open(f'run/stars_v{v}.jsonl') if '"error"' in l and '"rows"' not in l))
    json.dump(out, open('summary.json', 'w'), indent=1, default=str)
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    what = sys.argv[1]
    if what == 'stars':
        _run(_star, [(t, v) for t in tics() for v in VERSIONS], 'stars')
    elif what == 'fakes':
        _run(_fake, [(d, v) for d in _draws() for v in VERSIONS], 'fakes')
    else:
        summary()
