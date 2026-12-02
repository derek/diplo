"""Score the held-out check (holdout.split_half) on settled signals and their upside-down twins, for two or more
deep_tests versions side by side on the same light curves (docs/HOLDOUT.md).

Ported from Transit Trials searches/TTS-0056/scripts/holdout_score.py (29 Nov 2026), which scored deep_tests_v6
before the toolkit moved to DIPLO. Same method:
  real   settled TOIs of an answer key (Transit Trials searches/TTS-0055/data/answer_key_small.jsonl.gz), at their
         known period. Known planets and known false positives both count as real dips.
  noise  the same stars turned upside down and searched as usual; the N strongest signals of each are noise.
Rows whose measurement wandered off the TOI period (alias_jump) are left out. The key is split into a development
and a locked half by a hash of the TIC number (the Transit Trials scorecard rule), so the split never depends on what
a star turned out to be; --half picks one. Nothing here is tuned: the settings come from the cutoff files named.

    python scripts/holdout_score.py run KEY OUT.jsonl --half dev --versions 8 9 [--workers 4]
    python scripts/holdout_score.py summary OUT.jsonl > summary.json
`run` is resumable: stars already in OUT.jsonl without an error are skipped.
"""
import argparse, gzip, hashlib, json, math, os, sys

N_NULL = 3


def dev_half(tic):
    return int(hashlib.sha256(str(int(tic)).encode()).hexdigest(), 16) % 2 == 0


def rows(key, half):
    out = []
    for line in gzip.open(key, 'rt') if key.endswith('.gz') else open(key):
        r = json.loads(line)
        if r.get('alias_jump') or 'V' not in r:
            continue
        if half == 'all' or dev_half(r['tic']) == (half == 'dev'):
            out.append(r)
    return out


def _res(check, det):
    ways = [det.get(k) for k in ('earlier_predicts_later', 'later_predicts_earlier') if isinstance(det.get(k), dict)]
    ok = [w for w in ways if w.get('ok')]
    return dict(outcome=check.outcome, reason=check.reason[:240], n_transits=det.get('n_transits'),
                snr_weaker=min((w['snr_heldout'] for w in ok), default=None),
                snr_expected=min((w['snr_expected'] for w in ok), default=None),
                timing_sigma_h=[w.get('timing_sigma_h') for w in ok] or None)


def _all_versions(t, f, sd, V, cfgs):
    from transit import holdout
    out = {}
    for v, cfg in cfgs.items():
        try:
            out[v] = _res(*holdout.run(t, f, sd, V, cfg))
        except Exception as e:                       # a check that cannot run is not measured, never a pass
            out[v] = dict(outcome='unmeasured', reason=f'{type(e).__name__}: {e}'[:240], error=True)
    return out


def one(args):
    r, versions = args
    import gates
    from transit import data, periodic, vet
    from transit.outcome import jsonable
    cfgs = {f'v{v}': gates.load('deep_tests', v)['holdout'] for v in versions}
    out = dict(tic=r['tic'], group=r['group'], toi=r['toi'], snr=r['V'].get('snr'), ntr=r['V'].get('ntr'))
    try:
        L = data.load(r['tic']); st = data.star(r['tic'], gaia=False)
        t, f, sd, _ = periodic.prep(L, star=st)
        out['real'] = _all_versions(t, f, sd, r['V'], cfgs)
        pin = periodic.prep(L, invert=True, star=st)          # the upside-down twin: same cleaning, same search
        res = periodic.search(L, st, invert=True, prepped=pin)
        out['noise'] = []
        for p in res['peaks'][:N_NULL]:
            try:
                V = vet.measure(L, st, p, prepped=pin, invert=True)
                o = _all_versions(pin[0], pin[1], pin[2], V, cfgs)
                o['signal'] = dict(P=V.get('P'), sde=V.get('sde'), snr=V.get('snr'), ntr=V.get('ntr'))
            except Exception as e:
                o = {k: dict(outcome='unmeasured', reason=f'{type(e).__name__}: {e}'[:240], error=True) for k in cfgs}
            out['noise'].append(o)
    except Exception as e:
        out['error'] = f'{type(e).__name__}: {e}'[:300]
    return jsonable(out)


def run(a):
    from multiprocessing import Pool
    done = set()
    if os.path.exists(a.out):
        for line in open(a.out):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if 'error' not in r:
                done.add(r['tic'])
    todo = [(r, a.versions) for r in rows(a.key, a.half) if r['tic'] not in done]
    print(f'{len(todo)} stars to score ({len(done)} already done)', file=sys.stderr)
    with Pool(a.workers, maxtasksperchild=4) as p, open(a.out, 'a') as fh:
        for i, r in enumerate(p.imap_unordered(one, todo, chunksize=1), 1):
            fh.write(json.dumps(r) + '\n'); fh.flush()
            print(f'{i}/{len(todo)} TIC {r["tic"]}' + (f' error: {r["error"]}' if 'error' in r else ''), file=sys.stderr, flush=True)


def wilson(k, n, z=1.96):
    """95% range of a fraction (Wilson interval)."""
    if not n:
        return [None, None]
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def tally(items):
    n = len(items); c = {o: sum(x['outcome'] == o for x in items) for o in ('pass', 'fail', 'unmeasured')}
    return dict(n=n, **c, **{f'{o}_range95': wilson(c[o], n) for o in c})


def summary(a):
    R = {}
    for line in open(a.out):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if 'error' not in r or r['tic'] not in R:
            R[r['tic']] = r
    good = [r for r in R.values() if 'error' not in r]
    versions = sorted(good[0]['real']) if good else []
    out = dict(source=a.out, stars=len(R), stars_not_measured=len(R) - len(good), versions=versions)
    for v in versions:
        out[v] = dict(real_planets=tally([r['real'][v] for r in good if r['group'] == 'planet']),
                      real_false_positives=tally([r['real'][v] for r in good if r['group'] == 'fp']),
                      real_all=tally([r['real'][v] for r in good]),
                      noise_strongest=tally([r['noise'][0][v] for r in good if r['noise']]),
                      noise_top3=tally([x[v] for r in good for x in r['noise']]),
                      real_fails=[dict(tic=r['tic'], toi=r['toi'], group=r['group'], reason=r['real'][v]['reason'])
                                  for r in good if r['real'][v]['outcome'] == 'fail'],
                      noise_passes=[dict(tic=r['tic'], **x.get('signal', {}), reason=x[v]['reason'])
                                    for r in good for x in r['noise'] if x[v]['outcome'] == 'pass'])
    if len(versions) == 2:                           # every star whose real-signal outcome moved, both ways
        a0, b0 = versions
        out['real_moved'] = [dict(tic=r['tic'], toi=r['toi'], group=r['group'], **{a0: r['real'][a0]['outcome'],
                             b0: r['real'][b0]['outcome']}) for r in good if r['real'][a0]['outcome'] != r['real'][b0]['outcome']]
    json.dump(out, sys.stdout, indent=1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run'); r.add_argument('key'); r.add_argument('out')
    r.add_argument('--half', choices=['dev', 'locked', 'all'], required=True)
    r.add_argument('--versions', type=int, nargs='+', default=[8, 9]); r.add_argument('--workers', type=int, default=4)
    s = sub.add_parser('summary'); s.add_argument('out')
    a = ap.parse_args()
    {'run': run, 'summary': summary}[a.cmd](a)
