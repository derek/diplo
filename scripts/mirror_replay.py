"""Mirror test (periodic_gates v9, docs/MIRROR.md): re-vet a stored Transit Trials search under v8 and v9.

v9 is v8 plus one gate (G1_mirror) and the same cleaning, so each signal is vetted ONCE with v9 and its v8 result is
the same outcomes without G1_mirror: an exactly paired comparison.

    python scripts/mirror_replay.py signals SEARCH_DIR OUT_DIR [--floor 8] [--procs 4]
        stored real and upside-down search peaks (data/search.jsonl.gz, data/search_inv.jsonl.gz, or the
        search_real/search_null names) -> OUT_DIR/rows.jsonl.gz
    python scripts/mirror_replay.py fakes-subgiant SEARCH_DIR OUT_DIR K N NPER SEED
        replays TTS-0092/0096's inject_run.py draw for draw (same RNG order), searches each planted light curve
        with today's code and vets the strongest matching peak -> OUT_DIR/fakes_K.jsonl
    python scripts/mirror_replay.py summary OUT_DIR [--known-cut coherent=14.86,semi=12.0]
"""
import glob, gzip, json, math, os, sys
from multiprocessing import Pool

import numpy as np

import gates
from transit import data, periodic, pipeline, inject, vet as _vet
from transit.outcome import jsonable

V9 = gates.load('periodic_gates', 9)
V8 = gates.load('periodic_gates', 8)
NEW = 'G1_mirror'


def _open(p):
    return gzip.open(p, 'rt') if p.endswith('.gz') else open(p)


def _find(d, names):
    for n in names:
        for base in (d, os.path.join(d, 'data')):
            p = os.path.join(base, n)
            if os.path.exists(p):
                return p
    raise FileNotFoundError(f'{d}: none of {names}')


def _one(a):
    rec, inv, floor = a
    try:
        return pipeline.triage_star(rec, V9, invert=inv, sde_floor=floor)
    except Exception as e:                       # recorded, never a pass
        return [dict(tic=rec.get('tic'), invert=inv, error=f'{type(e).__name__}: {e}', verdict='UNMEASURED')]


def signals(sdir, out, floor=8.0, procs=4):
    real = _find(sdir, ['search.jsonl.gz', 'search_real.jsonl.gz', 'search.jsonl'])
    null = _find(sdir, ['search_inv.jsonl.gz', 'search_null.jsonl.gz', 'search_inv.jsonl'])
    jobs = [(json.loads(l), inv, floor) for inv, p in ((False, real), (True, null)) for l in _open(p) if l.strip()]
    os.makedirs(out, exist_ok=True)
    with Pool(procs) as pool, gzip.open(os.path.join(out, 'rows.jsonl.gz'), 'wt') as fh:
        for i, rows in enumerate(pool.imap_unordered(_one, jobs)):
            fh.write(json.dumps(jsonable(dict(rows=rows))) + '\n')
            if i % 10 == 0:
                print(i + 1, '/', len(jobs), flush=True)


def as_version(r, version):
    """The row as v8 (G1_mirror dropped) or v9 would judge it."""
    oc = [o for o in r.get('outcomes', []) if version == 9 or o[0] != NEW]
    labels = {g['id']: g['label'] for g in V9['gates']}
    first = next((o[0] for o in oc if o[1] != 'pass'), None)
    return dict(r, outcomes=oc, verdict='PASS' if (first is None and oc) else (labels.get(first, 'UNMEASURED')))


def fakes_subgiant(sdir, out, K, N, NPER, SEED):
    """inject_run.py of TTS-0092/0096, with today's code; the draw order is unchanged so the same fakes come back."""
    import pandas as pd
    tics = pd.read_csv(_find(sdir, ['sample.csv'])).ID.astype(int).tolist()[K::N]
    rng = np.random.default_rng(SEED * 100 + K)
    os.makedirs(out, exist_ok=True)
    fh = open(os.path.join(out, f'fakes_{K}.jsonl'), 'a')
    for i in range(NPER):
        tic = int(rng.choice(tics))
        try:
            L = data.load(tic); st = data.star(tic, gaia=False)
            rs = st.get('rad') or 2.0; ms = st.get('mass') or 1.2
            if not np.isfinite(rs): rs = 2.0
            if not np.isfinite(ms): ms = 1.2
            kw, info = inject.physical_draw(rng, rs, ms, pmin=3.0, pmax=80.0, rp_re=(3.0, 12.0), bmax=0.9)
            P = kw['P']; t0 = float(rng.uniform(L['t'][0], L['t'][0] + P))
            L2 = inject.transit(L, t0=t0, **kw)
            r = periodic.search(L2, st)
            hit = next((p for p in sorted(r.get('peaks', []), key=lambda p: -p['sde'])
                        if any(abs(p['P'] / (P * f) - 1) < 0.01 for f in (0.5, 1, 2))), None)
            row = dict(tic=tic, P=P, rp=info['rp_re'], depth=info['depth'], t0=t0, matched=hit is not None)
            if hit is not None:
                prepped = periodic.prep(L2, star=st)
                mirror = periodic.prep(L2, invert=True, star=st)
                V = _vet.measure(L2, st, hit, prepped=prepped, mirror=mirror)
                res = gates.evaluate(V, st, [], [], V9)
                row.update(sde=hit['sde'], mode=hit['mode'], mirror_sde=V.get('mirror_sde'),
                           outcomes=[list(o) for o in res.outcomes])
        except Exception as e:
            row = dict(tic=tic, error=f'{type(e).__name__}: {e}')
        fh.write(json.dumps(jsonable(row)) + '\n'); fh.flush()
        print(K, i, row.get('matched'), row.get('mirror_sde'), flush=True)


def _wilson(k, n, z=1.96):
    if n == 0:
        return (math.nan, math.nan)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(100 * max(0, c - h), 1), round(100 * min(1, c + h), 1))


def summary(out):
    stars = [json.loads(l)['rows'] for l in gzip.open(os.path.join(out, 'rows.jsonl.gz'), 'rt')]
    res = {}
    for v in (8, 9):
        S = [[as_version(r, v) if 'outcomes' in r else r for r in rows] for rows in stars]
        inv = [rows for rows in S if rows and rows[0].get('invert')]
        real = [rows for rows in S if rows and not rows[0].get('invert')]
        cuts, passers = pipeline.null_cutoffs(inv, V9)
        cand = [c for rows in real for c in pipeline.candidate_rows(rows)]
        def passes(c):
            return all(o[1] == 'pass' for o in c['outcomes'] if o[0] != 'G0_stat') and \
                (c['vet'].get('sde') or 0) > cuts.get(c['vet'].get('search_mode'), math.inf)
        res[v] = dict(cutoffs=cuts,
                      null_pass_other_gates=[dict(tic=p['tic'], P=p['vet']['P'], sde=p['vet']['sde'],
                                                  mode=p['vet']['search_mode']) for p in passers],
                      real_signals=len(cand),
                      real_pass=[dict(tic=c['tic'], P=c['vet']['P'], sde=c['vet']['sde'],
                                      known=[o[1] for o in c['outcomes'] if o[0].startswith('G0b')])
                                 for c in cand if passes(c)],
                      errors=sum(1 for rows in S for r in rows if 'error' in r))
    lost = []
    for rows in stars:
        for c in pipeline.candidate_rows([as_version(r, 9) for r in rows if 'outcomes' in r]):
            if any(o[0] == NEW and o[1] == 'fail' for o in c['outcomes']) and \
                    all(o[1] == 'pass' for o in c['outcomes'] if o[0] not in (NEW, 'G0_stat')):
                lost.append(dict(tic=c['tic'], invert=c.get('invert'), P=c['vet']['P'], sde=c['vet']['sde'],
                                 mirror_sde=c['vet'].get('mirror_sde'), mode=c['vet']['search_mode']))
    res['failed_only_by_mirror'] = lost
    fk = [json.loads(l) for f in sorted(glob.glob(os.path.join(out, 'fakes_*.jsonl'))) for l in open(f)]
    if fk:
        for v in (8, 9):
            c = res[v]['cutoffs']
            ok = [r for r in fk if r.get('matched') and r.get('outcomes')]
            above = [r for r in ok if r['sde'] > c.get(r['mode'], math.inf)]
            gp = [r for r in above if all(o[1] == 'pass' for o in as_version(r, v)['outcomes'] if o[0] != 'G0_stat'
                                          and not o[0].startswith('G0b'))]
            res[v]['fakes'] = dict(planted=len(fk), errors=sum('error' in r for r in fk), found=len(above),
                                   found_95=_wilson(len(above), len(fk)), pass_all=len(gp),
                                   pass_all_95=_wilson(len(gp), len(fk)))
        res['fakes_failed_by_mirror'] = [dict(tic=r['tic'], P=r['P'], sde=r['sde'], mirror_sde=r.get('mirror_sde'))
                                         for r in fk if any(o[0] == NEW and o[1] != 'pass' for o in r.get('outcomes', []))]
    json.dump(jsonable(res), open(os.path.join(out, 'summary.json'), 'w'), indent=1)
    print(json.dumps(jsonable(res), indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
    if a[0] == 'signals':
        signals(a[1], a[2], floor=opt('--floor', 8.0), procs=opt('--procs', 4))
    elif a[0] == 'fakes-subgiant':
        fakes_subgiant(a[1], a[2], *map(int, a[3:7]))
    elif a[0] == 'summary':
        summary(a[1])
