"""Mirror test (periodic_gates v9, docs/MIRROR.md): re-vet a stored Transit Trials search under v8 and v9.

v9 is v8 plus one gate (G1_mirror) and the same cleaning, so each signal is vetted ONCE with v9 and its v8 result is
the same outcomes without G1_mirror: an exactly paired comparison. Each kind of search is replayed with its own steps
(docs/MIRROR.md, addendum):

    python scripts/mirror_replay.py signals SEARCH_DIR OUT_DIR [--kind planet|eb|heartbeat] [--procs 4]
        stored real and upside-down search peaks -> OUT_DIR/rows.jsonl.gz
        planet:    data/search(.jsonl.gz) + data/search_inv, own light curve, every periodic gate, peaks above SDE 8
        eb:        data/search_real + search_null; the pair's eclipses removed with the search's own
                   scripts/s02_search.residual; peaks not at n/m of the pair's period and above the frozen floor;
                   the search's gate subset; mirror over its 0.3-40 d periods
        heartbeat: data/run/bright_* (real, looks for brightenings, so vetted upside down) and data/run/dip_*
                   (null); 2 strongest peaks per score above the frozen floor; floor 12; mirror over 1-40 d
    python scripts/mirror_replay.py fakes-subgiant SEARCH_DIR OUT_DIR K N NPER SEED
        replays TTS-0092/0096's inject_run.py draw for draw (same RNG order), searches each planted light curve
        with today's code and vets the strongest matching peak -> OUT_DIR/fakes_K.jsonl
    python scripts/mirror_replay.py fakes-rows SEARCH_DIR OUT_DIR K N
        planted planets whose full settings are stored (data/injections_raw.jsonl: TTS-0078/0082), every N-th from K
    python scripts/mirror_replay.py summary OUT_DIR [--kind ...] [--search SEARCH_DIR]
        (eb: planted second pairs re-scored from their stored scores, data/inject.jsonl;
         heartbeat: planted heartbeats from data/injections.jsonl, reported only)
"""
import copy, glob, gzip, importlib.util, json, math, os, sys
from multiprocessing import Pool

import numpy as np

import gates
from transit import data, periodic, pipeline, inject, vet as _vet
from transit.outcome import jsonable

V9 = gates.load('periodic_gates', 9)
V8 = gates.load('periodic_gates', 8)
NEW = 'G1_mirror'
FROZEN = dict(next(g for g in V8['gates'] if g['id'] == 'G0_stat')['cut_by']['cuts'])
EB_KEEP = {'G0_stat', 'G1_depth', 'G1_snr', 'G1_single', 'G1b_consistency', 'G1_seasons', 'G1_rot', 'G1_echo', NEW}
KIND = dict(planet=dict(pmin=0.5, pmax=periodic.PMAX), eb=dict(pmin=0.3, pmax=40.0), heartbeat=dict(pmin=1.0, pmax=40.0))


def _open(p):
    return gzip.open(p, 'rt') if p.endswith('.gz') else open(p)


def _find(d, names):
    for n in names:
        for base in (d, os.path.join(d, 'data')):
            p = os.path.join(base, n)
            if os.path.exists(p):
                return p
    raise FileNotFoundError(f'{d}: none of {names}')


def _cal(kind):
    if kind != 'eb':
        return V9
    c = copy.deepcopy(V9)
    c['gates'] = [g for g in c['gates'] if g['id'] in EB_KEEP]
    return c


_S = None


def _eb_module(sdir):
    """The search's own s02_search (residual(), targets T), loaded once per process."""
    global _S
    if _S is None:
        p = os.path.join(sdir, 'scripts', 's02_search.py')
        spec = importlib.util.spec_from_file_location('s02_search', p)
        _S = importlib.util.module_from_spec(spec); spec.loader.exec_module(_S)
    return _S


def _harmonic(P2, P1, nmax=10, tol=0.003):
    return any(abs(P2 / P1 - n / m) < tol * n / m for n in range(1, nmax + 1) for m in range(1, nmax + 1))


def _triage(a):
    rec, inv, role, kind, sdir = a
    tic = rec.get('tic')
    try:
        if 'error' in rec:
            return [dict(tic=tic, invert=inv, role=role, error=rec['error'], verdict='UNMEASURED')]
        cal = _cal(kind)
        mkw = KIND[kind]
        pk = rec.get('peaks', [])
        if kind == 'planet':
            pk = [p for p in pk if p['sde'] > 8.0]
        elif kind == 'eb':
            pk = [p for p in pk if not _harmonic(p['P'], rec['P1']) and p['sde'] > FROZEN[p['mode']]]
        else:
            keep = []
            for m in FROZEN:
                keep += sorted([p for p in pk if p['mode'] == m and p['sde'] > FROZEN[m]], key=lambda p: -p['sde'])[:2]
            pk = [p for p in keep if p['sde'] > 12.0]
        if not pk:
            return [dict(tic=tic, invert=inv, role=role, empty=True)]
        L = data.load(int(tic)); st = data.star(int(tic))
        if kind == 'eb':
            S = _eb_module(sdir)
            L, _ = S.residual(L, S.T[S.T.tess_id == tic].iloc[0])
        prepped = periodic.prep(L, invert=inv, star=st)
        try:
            mirror = periodic.prep(L, invert=not inv, star=st)
        except data.Unavailable:
            mirror = None
        kn = dict(known_periods=[], tce_periods=[])
        if kind == 'planet' and not inv:
            kn = pipeline._known.for_star(int(tic))
        out = []
        for p in pk:
            V = _vet.measure(L, st, p, prepped=prepped, invert=inv, mirror=mirror, mirror_kw=mkw)
            res = gates.evaluate(V, st, kn['tce_periods'], kn['known_periods'], cal)
            out.append(dict(tic=tic, invert=inv, role=role, peak=p, vet=V, verdict=res.verdict,
                            outcomes=[list(o) for o in res.outcomes]))
        return pipeline.mark_duplicates(out, prepped[0])
    except Exception as e:                       # recorded, never a pass
        return [dict(tic=tic, invert=inv, role=role, error=f'{type(e).__name__}: {e}', verdict='UNMEASURED')]


def signals(sdir, out, kind='planet', procs=4):
    if kind == 'planet':
        files = [(_find(sdir, ['search.jsonl.gz', 'search.jsonl']), False, 'real'),
                 (_find(sdir, ['search_inv.jsonl.gz', 'search_inv.jsonl']), True, 'null')]
    elif kind == 'eb':
        files = [(_find(sdir, ['search_real.jsonl.gz', 'search_real.jsonl']), False, 'real'),
                 (_find(sdir, ['search_null.jsonl.gz', 'search_null.jsonl']), True, 'null')]
    else:
        run = os.path.join(sdir, 'data', 'run')
        files = [(p, True, 'real') for p in sorted(glob.glob(os.path.join(run, 'bright_*.jsonl*')))] + \
                [(p, False, 'null') for p in sorted(glob.glob(os.path.join(run, 'dip_*.jsonl*')))]
    jobs = [(json.loads(l), inv, role, kind, sdir) for p, inv, role in files for l in _open(p) if l.strip()]
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, 'rows.jsonl.gz')
    done = set()
    if os.path.exists(path):                     # resume: stars already vetted are skipped (a stopped run goes on)
        try:
            for l in gzip.open(path, 'rt'):
                rows = json.loads(l)['rows']
                if rows:
                    done.add((rows[0].get('tic'), rows[0].get('role')))
        except (EOFError, OSError, json.JSONDecodeError):
            pass                                 # a cut-off last line: that star is vetted again
    jobs = [j for j in jobs if (j[0].get('tic'), j[2]) not in done]
    print(len(done), 'done,', len(jobs), 'to go', flush=True)
    with Pool(procs) as pool, gzip.open(path, 'at') as fh:
        for i, rows in enumerate(pool.imap_unordered(_triage, jobs)):
            fh.write(json.dumps(jsonable(dict(rows=rows))) + '\n'); fh.flush()
            if i % 10 == 0:
                print(i + 1, '/', len(jobs), flush=True)


def as_version(r, version):
    """The row as v8 (G1_mirror dropped) or v9 would judge it."""
    oc = [o for o in r.get('outcomes', []) if version == 9 or o[0] != NEW]
    labels = {g['id']: g['label'] for g in V9['gates']}
    first = next((o[0] for o in oc if o[1] != 'pass'), None)
    return dict(r, outcomes=oc, verdict='PASS' if (first is None and oc) else (labels.get(first, 'UNMEASURED')))


def _vet_fake(L2, st, hit, row):
    prepped = periodic.prep(L2, star=st)
    mirror = periodic.prep(L2, invert=True, star=st)
    V = _vet.measure(L2, st, hit, prepped=prepped, mirror=mirror)
    res = gates.evaluate(V, st, [], [], V9)
    row.update(sde=hit['sde'], mode=hit['mode'], mirror_sde=V.get('mirror_sde'), outcomes=[list(o) for o in res.outcomes])


def _hit(L2, st, P):
    r = periodic.search(L2, st)
    return next((p for p in sorted(r.get('peaks', []), key=lambda p: -p['sde'])
                 if any(abs(p['P'] / (P * f) - 1) < 0.01 for f in (0.5, 1, 2))), None)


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
            hit = _hit(L2, st, P)
            row = dict(tic=tic, P=P, rp=info['rp_re'], depth=info['depth'], t0=t0, matched=hit is not None)
            if hit is not None:
                _vet_fake(L2, st, hit, row)
        except Exception as e:
            row = dict(tic=tic, error=f'{type(e).__name__}: {e}')
        fh.write(json.dumps(jsonable(row)) + '\n'); fh.flush()
        print(K, i, row.get('matched'), row.get('mirror_sde'), flush=True)


def fakes_rows(sdir, out, K, N):
    """Planted planets whose settings were stored in full (TTS-0078/0082 injections_raw.jsonl)."""
    rows = [json.loads(l) for l in _open(_find(sdir, ['injections_raw.jsonl']))][K::N]
    os.makedirs(out, exist_ok=True)
    fh = open(os.path.join(out, f'fakes_{K}.jsonl'), 'a')
    for i, r in enumerate(rows):
        tic = int(r['tic'])
        try:
            L = data.load(tic); st = data.star(tic, gaia=False)
            L2 = inject.transit(L, P=r['P'], t0=r['t0'], rp_rs=r['rp_rs'], a_rs=r['a_rs'], b=r['b'])
            hit = _hit(L2, st, r['P'])
            row = dict(tic=tic, P=r['P'], rp=r.get('rp_re'), t0=r['t0'], matched=hit is not None)
            if hit is not None:
                _vet_fake(L2, st, hit, row)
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


def _role(rows):
    r = rows[0]
    return r.get('role') or ('null' if r.get('invert') else 'real')


def summary(out, kind='planet', sdir=None):
    stars = [json.loads(l)['rows'] for l in gzip.open(os.path.join(out, 'rows.jsonl.gz'), 'rt')]
    stars = [[r for r in rows if not r.get('empty')] for rows in stars if rows]
    res = dict(kind=kind)
    for v in (8, 9):
        S = [[as_version(r, v) if 'outcomes' in r else r for r in rows] for rows in stars]
        inv = [rows for rows in S if rows and _role(rows) == 'null']
        real = [rows for rows in S if rows and _role(rows) == 'real']
        cuts, passers = pipeline.null_cutoffs(inv, V9)
        cand = [c for rows in real for c in pipeline.candidate_rows(rows)]
        fa = [c for rows in inv for c in pipeline.candidate_rows(rows)
              if all(o[1] == 'pass' for o in c['outcomes'] if o[0] != 'G0_stat')
              and (c['vet'].get('sde') or 0) > FROZEN.get(c['vet'].get('search_mode'), math.inf)]
        def passes(c):
            return all(o[1] == 'pass' for o in c['outcomes'] if o[0] != 'G0_stat') and \
                (c['vet'].get('sde') or 0) > cuts.get(c['vet'].get('search_mode'), math.inf)
        res[v] = dict(cutoffs=cuts,
                      null_pass_other_gates=[dict(tic=p['tic'], P=p['vet']['P'], sde=p['vet']['sde'],
                                                  mode=p['vet']['search_mode']) for p in passers],
                      false_alarms_at_frozen_cut=len(fa),
                      null_stars=len(inv), real_stars=len(real), real_signals=len(cand),
                      real_pass=[dict(tic=c['tic'], P=c['vet']['P'], sde=c['vet']['sde'],
                                      catalogue=[o[1] for o in c['outcomes'] if o[0].startswith('G0b')])
                                 for c in cand if passes(c)],
                      errors=sum(1 for rows in S for r in rows if 'error' in r))
    lost = []
    for rows in stars:
        for c in pipeline.candidate_rows([as_version(r, 9) for r in rows if 'outcomes' in r]):
            if any(o[0] == NEW and o[1] != 'pass' for o in c['outcomes']) and \
                    all(o[1] == 'pass' for o in c['outcomes'] if o[0] not in (NEW, 'G0_stat')):
                lost.append(dict(tic=c['tic'], role=c.get('role'), P=c['vet']['P'], sde=c['vet']['sde'],
                                 mirror_sde=c['vet'].get('mirror_sde'), mode=c['vet']['search_mode'],
                                 mirror=[o[1] for o in c['outcomes'] if o[0] == NEW][0]))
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
    if kind == 'eb' and sdir:                    # found = stored best score above the cutoff (that design's rule)
        inj = [json.loads(l) for l in _open(_find(sdir, ['inject.jsonl']))]
        for v in (8, 9):
            c = res[v]['cutoffs']
            ok = [r for r in inj if 'error' not in r and not r.get('harmonic_of_P1')]
            # best_sde was the strongest matching peak above the frozen floor, any score; judged against the lower
            # of the two score cutoffs would overstate, so against the higher one (a fake counted found only if it
            # beats both)
            found = [r for r in ok if r.get('best_sde') is not None and r['best_sde'] > max(c.values())]
            res[v]['planted_pairs'] = dict(planted=len(ok), found=len(found), found_95=_wilson(len(found), len(ok)))
    if kind == 'heartbeat' and sdir:
        inj = [json.loads(l) for l in _open(_find(sdir, ['injections.jsonl']))]
        for v in (8, 9):
            c = res[v]['cutoffs']
            ok = [r for r in inj if 'error' not in r]
            found = [r for r in ok if r.get('found') and (r.get('sde') or 0) > c.get(r.get('mode'), math.inf)]
            res[v]['planted_heartbeats_found_score_only'] = dict(planted=len(ok), found=len(found),
                                                                 found_95=_wilson(len(found), len(ok)))
    json.dump(jsonable(res), open(os.path.join(out, 'summary.json'), 'w'), indent=1)
    print(json.dumps(jsonable(res), indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
    if a[0] == 'signals':
        signals(a[1], a[2], kind=opt('--kind', 'planet'), procs=opt('--procs', 4))
    elif a[0] == 'fakes-subgiant':
        fakes_subgiant(a[1], a[2], *map(int, a[3:7]))
    elif a[0] == 'fakes-rows':
        fakes_rows(a[1], a[2], *map(int, a[3:5]))
    elif a[0] == 'summary':
        summary(a[1], kind=opt('--kind', 'planet'), sdir=opt('--search', ''))
