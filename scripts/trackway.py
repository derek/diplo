"""Trackway, the release benchmark: the same fixed stars on every DIPLO release, science numbers plus seconds per step.

Think of Lighthouse CI: a fixed list of pages, scores plus timings, compared with the previous build. Here the
"pages" are the stars in benchmarks/set_v1.yaml, the scores are what DIPLO finds and lets through, and the timings
are how long each step of a run took. Nothing here changes a result: it only runs DIPLO and writes down what came
out (docs/TRACKWAY.md).

    # run two installed versions side by side on this machine (each python has its own DIPLO installed)
    python3 scripts/trackway.py run --python 0.2.0=old/bin/python --python 0.2.1=new/bin/python --out bench/
    # compare two result files: before/after table, budgets flagged (report only for now)
    python3 scripts/trackway.py compare bench/0.2.0.json bench/0.2.1.json --markdown
    # Strata: one row per version, with charts (the history page)
    python3 scripts/trackway.py strata results/*.json --out STRATA.md

How a run works: every star is run in a fresh process (like a person typing `diplo`), once per version, and the
versions take turns star by star (old, new, then new, old), so a busy or slow moment on the machine hits both.
Light curves and catalogue lookups are fetched once and cached, and the steps that wait on archives are
reported but left out of the speed comparison: the archive's speed is not DIPLO's.

What counts (an outage, crash or missing value is "not measured", never a pass, and a run with any star not
measured cannot approve a release):
  planets      known answers at their known period, with the version's own `quick` config (search, quick
               tests, deep tests; no TRICERATOPS): found again? every test within its cutoff (within) or at least
               one outside (outside), as expected?
  upside_down  quiet stars searched upside down: signals above the star's chance level with every quick test
               within its cutoff are false alarms
  fakes        fake planets planted in the same quiet stars: found at the planted period (within 0.3%)? and with
               every quick test within its cutoff?
"""
import argparse, glob, inspect, json, os, platform, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_SET = os.path.join(ROOT, 'benchmarks', 'set_v1.yaml')
PERIOD_TOL = 0.003                  # a fake counts as found within 0.3% of its period (the deep scorecard's rule)
EARTH_IN_SUN = 6371e3 / 6.957e8
# Steps that mostly wait on outside archives (light curves, Gaia, Kepler, NASA's lists). They are cached after the
# first run, so their time says more about the archive and the cache than about DIPLO: reported, but left out of
# the time per star and the speed budgets.
LOOKUP_STEPS = ('download', 'gaia_flags', 'kepler', 'ffi_tce')

# The version of Trackway itself (the benchmark, not DIPLO). Bump it whenever a change would make a new result
# differ from an old one for the same DIPLO: the star set, which steps are timed and how, or how a science number
# is counted. Wording, charts and the page don't bump it. Results record it (`trackway`; files from before
# versioning are 1), results are kept per Trackway version, Strata only puts results of the same Trackway version
# side by side, and a comparison across versions is flagged. After a bump, past releases are measured again on
# the new version (docs/TRACKWAY.md).
TRACKWAY_VERSION = 4
TRACKWAY_CHANGES = {
    1: '1 Dec 2026: first version (benchmark set v1, 6 science numbers, seconds per DIPLO step).',
    2: '1 Dec 2026: checking the search signals ("vetting") is timed as its own step; before, it was counted '
       'inside "search_null" with the upside-down search, which hid the 0.2.1 speed-up.',
    3: '1 Dec 2026: a machine-speed index, like Lighthouse\'s benchmark index: each machine times a small fixed task '
       'after every star, and speeds are adjusted to a reference machine, because GitHub machines differed by up to '
       '65% in speed.',
    4: '2 Dec 2026: the stars are split across machines instead of the versions: each machine runs every version on '
       'its share of the stars, taking turns, so every star of every version is timed on the same machine. The speed '
       'index (Trackway 3) only narrowed a 40% machine gap to 14%; a release comparison now needs no index at all '
       '(the index stays for Strata, which compares runs made on other days).',
}

# Trackway 4: how heavy each kind of star is, to share the stars fairly between machines (a known planet runs the
# deep tests: 200-1,000 s; a search-only star about 2 min)
JOB_WEIGHT = dict(planet=5, upside_down=1, fake=1)

# The machine-speed index (Trackway 3). CALIBRATION_REFERENCE is how long calibrate() takes on the reference machine
# (the 4-core cloud machine it was written on, 1 Dec 2026, numpy 2.5.3): fixed for this Trackway version, so every
# result is in the same "reference seconds". index = reference / this machine's median time: 1.0 is the reference
# machine, 0.8 a machine 20% slower. Adjusted seconds = raw seconds x index.
CALIBRATION_REFERENCE = 1.35

# Budgets (docs/TRACKWAY.md). Report only until Derek switches them on (decided 1 Dec 2026: a few releases
# first, to learn the normal run-to-run spread of the timings).
BUDGET_STAR_SLOWER = 0.20           # median seconds per star, without archive lookups: more than 20% slower is flagged
BUDGET_STEP_SLOWER = 0.50           # any single step's total: more than 50% slower is flagged
BUDGET_MIN_SECONDS = 30             # ...if that step takes at least this long in total (tiny steps are all noise)

# metric -> (direction, plain words). +1: more is better; -1: fewer is better.
METRICS = {
    'planets_found':        (+1, 'known planets found again at their period'),
    'planets_within':       (+1, 'known planets with every test within its cutoff'),
    'false_positives_caught': (+1, 'known false positives with a test outside its cutoff'),
    'upside_down_false_alarms': (-1, 'upside-down signals that pass every quick test: false alarms'),
    'fakes_found':          (+1, 'planted fake planets found'),
    'fakes_within':         (+1, 'planted fakes found with every quick test within its cutoff'),
}


# ---------------------------------------------------------------------------------------------- one star
def _load_set(path):
    import yaml
    with open(path) as fh:
        return yaml.safe_load(fh)


def jobs(bench):
    out = [dict(kind='planet', **p) for p in bench['planets']]
    out += [dict(kind='upside_down', tic=t) for t in bench['upside_down']]
    out += [dict(kind='fake', **f) for f in bench['fakes']]
    return out


def shard_jobs(js, i, n):
    """The share of the stars for machine i of n: the heaviest stars are handed out first, each to the machine with
    the least work so far (the same answer every time), and each share keeps the set's order."""
    load, owner = [0] * n, {}
    for k in sorted(range(len(js)), key=lambda k: (-JOB_WEIGHT.get(js[k]['kind'], 1), k)):
        m = min(range(n), key=lambda m: (load[m], m))
        owner[k] = m; load[m] += JOB_WEIGHT.get(js[k]['kind'], 1)
    return [j for k, j in enumerate(js) if owner[k] == i]


def _job_id(j):
    return f"{j['kind']}-{j['tic']}" + (f"-{j['period']}" if j['kind'] != 'upside_down' else '')


def _checks(sig):
    """[(test, outcome, value)] of a signal's checks, from either a live result (Check objects) or JSON."""
    out = []
    for c in sig.get('checks') or []:
        if isinstance(c, (list, tuple)):        # already in this form (a stored row)
            c = dict(zip(('test', 'outcome', 'value'), c))
        get = (lambda k: c.get(k)) if isinstance(c, dict) else (lambda k: getattr(c, k, None))
        v = get('value')
        out.append((get('test'), get('outcome'), round(float(v), 6) if isinstance(v, (int, float)) and v == v else None))
    return out


def _all_within(sig):
    """True only if the signal is above the star's chance level and every judged test is within its cutoff:
    anything not measured counts against it, never for it."""
    judged = [(t, o) for t, o, _ in _checks(sig) if o != 'info' and t != 'search.sde']
    return bool(sig.get('above_cut')) and bool(judged) and all(o == 'pass' for _, o in judged)


def _any_outside(sig):
    return any(o == 'fail' for t, o, _ in _checks(sig) if t != 'search.sde')


def run_one(job, workdir):
    """Run one star in this process with whatever DIPLO is installed; returns a JSON-able row."""
    t_start = time.time()
    import transit
    from transit import cli, data, inject, pipeline, progress as _progress
    startup = time.time() - t_start
    hide = getattr(_progress, 'hide_library_notices', None)
    if hide:
        hide()

    class Stopwatch(_progress.Progress):
        """A progress display that shows nothing and writes down how long each step took."""
        def __init__(self):
            super().__init__(enabled=False)
            self.seconds = {}

        def done(self, name, *a, **k):
            self.seconds[name] = round(self.seconds.get(name, 0.0) + time.time() - self.step_start, 2)
            return super().done(name, *a, **k)

    # Trackway v2: time the vetting of search signals (pipeline.triage_star, real and upside-down) on its own.
    # DIPLO reports it inside the "search_null" step, so it is taken out of that step again below. Every DIPLO
    # release so far has triage_star; one without it simply has no "vetting" step.
    vetting = [0.0]
    triage0 = getattr(pipeline, 'triage_star', None)
    if triage0 is not None:
        def triage_star(*a, **k):
            t0 = time.time()
            try:
                return triage0(*a, **k)
            finally:
                vetting[0] += time.time() - t0
        pipeline.triage_star = triage_star

    kind, tic = job['kind'], int(job['tic'])
    truth = None
    if kind in ('upside_down', 'fake'):
        load0 = data.load

        def load(t, *a, **k):
            L = load0(t, *a, **k)
            if int(t) != tic:
                return L
            if kind == 'upside_down':
                L = dict(L); L['f'] = 2.0 - L['f']
                return L
            return inject.periodic(L, *truth_for(L))
        cache = {}

        def truth_for(L):
            if 'v' not in cache:
                rad = float(data.star(tic)['rad'])
                depth = (job['rp_earth'] * EARTH_IN_SUN / rad) ** 2
                cache['v'] = (float(job['period']), float(L['t'][0] + job['phase'] * job['period']), 2.0, depth)
            return cache['v']
        data.load = load
        # search and quick tests only: the deep tests read the TESS images, which hold no flipped or planted dip
        pipeline.deep_periodic = lambda *a, **k: ([], {})
    watch = Stopwatch()
    params = inspect.signature(cli.run).parameters
    opts = dict(config='quick') if 'config' in params else dict(quick=True)    # 0.1.x had no configs
    out = os.path.join(workdir, _job_id(job))
    clock = time.time()
    err = None
    try:
        res = cli.run(tic, period=job.get('period') if kind == 'planet' else None, out=out, log=lambda *_: None,
                      progress=watch, **opts)
    except Exception as e:          # a crash is "not measured", never a pass
        res, err = {}, f'{type(e).__name__}: {e}'[:300]
    total = time.time() - clock
    row = dict(id=_job_id(job), kind=kind, tic=tic, version=transit.__version__, seconds=dict(watch.seconds),
               seconds_total=round(total, 2), seconds_startup=round(startup, 2))
    if vetting[0] and 'search_null' in row['seconds']:
        row['seconds']['vetting'] = round(vetting[0], 2)
        row['seconds']['search_null'] = round(max(0.0, row['seconds']['search_null'] - vetting[0]), 2)
    row['seconds']['report'] = round(max(0.0, total - sum(row['seconds'].values())), 2)
    result = res.get('result')
    row['result'] = result if not err else 'not measured'
    row['why'] = err or res.get('why')
    if err or result == 'not measured':
        row['measured'] = False
        return row
    row['measured'] = True
    sigs = res.get('signals') or []
    row['signals'] = [dict(P=round(float(s['vet']['P']), 6), above_cut=bool(s.get('above_cut')), checks=_checks(s))
                      for s in sigs]
    if kind == 'planet':
        lead = sigs[0] if sigs and result not in ('not found', 'no signal') else None
        row['found'] = lead is not None
        row['within'] = bool(lead) and _all_within(lead)
        row['outside'] = bool(lead) and _any_outside(lead)
        row['expect'] = job['expect']
    elif kind == 'upside_down':
        row['false_alarms'] = sum(_all_within(s) for s in sigs)
    else:
        hits = [s for s in sigs if abs(float(s['vet']['P']) / float(job['period']) - 1) < PERIOD_TOL]
        row['found'] = bool(hits)
        row['within'] = any(_all_within(s) for s in hits)
    return row


# ---------------------------------------------------------------------------------------------- machine speed
def calibrate():
    """A small fixed task, about 1.4 s, the same on every machine and for every DIPLO version (it uses only numpy,
    installed with the driver, not DIPLO): running medians, folding a light curve at many periods (like the dip
    search), and FFTs. Returns the seconds it took, or None without numpy (then no index: not measured)."""
    try:
        import numpy as np
        from numpy.lib.stride_tricks import sliding_window_view
    except ImportError:
        return None
    rng = np.random.default_rng(20261201)
    t0 = time.perf_counter()
    x = rng.normal(size=40_000)
    for _ in range(3):
        np.median(sliding_window_view(x, 61), axis=1)
    t = np.sort(rng.uniform(0, 27, 200_000)); f = rng.normal(size=t.size)
    for P in np.linspace(0.5, 13, 300):
        ph = ((t / P) % 1 * 400).astype(int)
        np.bincount(ph, f, 400); np.bincount(ph, None, 400)
    for _ in range(20):
        np.fft.rfft(rng.normal(size=1 << 18))
    return round(time.perf_counter() - t0, 4)


def speed_index(cal_seconds):
    """Median calibration time -> index (1.0 = reference machine; lower = slower machine). None if not measured."""
    cs = [c for c in cal_seconds or [] if c]
    return round(CALIBRATION_REFERENCE / statistics.median(cs), 4) if cs else None


def adjusted_timing(r):
    """(median seconds per star, steps) in reference-machine seconds when the result has a speed index, else raw.
    Returns also the index (None = raw seconds)."""
    t = r['timing']
    k = t.get('speed_index')
    if not k:
        return t['median_star_seconds'], t['steps'], None
    return (round(t['median_star_seconds'] * k, 1) if t['median_star_seconds'] else None,
            {s: round(v * k, 1) for s, v in t['steps'].items()}, k)


# ---------------------------------------------------------------------------------------------- a whole run
def summarize(rows, label, bench_version, calibration=None):
    m = dict.fromkeys(METRICS, 0)
    unmeasured = [r['id'] for r in rows if not r.get('measured')]
    for r in rows:
        if not r.get('measured'):
            continue
        if r['kind'] == 'planet':
            if r['expect'] == 'within':
                m['planets_found'] += r['found']; m['planets_within'] += r['within']
            else:
                m['false_positives_caught'] += r['outside']
        elif r['kind'] == 'upside_down':
            m['upside_down_false_alarms'] += r['false_alarms']
        else:
            m['fakes_found'] += r['found']; m['fakes_within'] += r['within']
    out_of = dict(planets_found=sum(r['kind'] == 'planet' and r.get('expect') == 'within' for r in rows),
                  false_positives_caught=sum(r['kind'] == 'planet' and r.get('expect') == 'outside' for r in rows),
                  fakes_found=sum(r['kind'] == 'fake' for r in rows))
    out_of['planets_within'], out_of['fakes_within'] = out_of['planets_found'], out_of['fakes_found']
    steps = {}
    for r in rows:
        for k, v in r.get('seconds', {}).items():
            steps[k] = round(steps.get(k, 0.0) + v, 1)
    per_star = [r['seconds_total'] - sum(r['seconds'].get(k, 0) for k in LOOKUP_STEPS) for r in rows if r.get('measured')]
    return dict(label=label, version=rows[0]['version'] if rows else None, benchmark_set=bench_version,
                trackway=TRACKWAY_VERSION,
                metrics=m, out_of=out_of, unmeasured=unmeasured,
                timing=dict(median_star_seconds=round(statistics.median(per_star), 1) if per_star else None,
                            total_seconds=round(sum(r['seconds_total'] for r in rows), 1),
                            total_without_lookups=round(sum(per_star), 1), steps=steps,
                            calibration_seconds=list(calibration or []), speed_index=speed_index(calibration)),
                machine=dict(cpus=os.cpu_count(), system=platform.platform(), python=platform.python_version(),
                             runner=os.environ.get('RUNNER_NAME') or os.environ.get('RUNNER_OS') or 'local'),
                when_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), stars=rows)


def run_many(pythons, bench_path, out_dir, only=None, shard=None):
    """pythons: [(label, python executable)]. Versions take turns star by star; each star in a fresh process.
    shard: (i, n) runs only machine i's share of the stars (Trackway 4); `merge` puts the shares back together."""
    bench = _load_set(bench_path)
    js = jobs(bench)
    if only:
        js = js[:only]
    if shard:
        js = shard_jobs(js, *shard)
    os.makedirs(out_dir, exist_ok=True)
    rows = {label: [] for label, _ in pythons}
    # machine speed (Trackway 3): once before the first star, then after every star, so a machine that slows down
    # or speeds up during the run is caught; the median is used
    cal = {label: [] for label, _ in pythons}
    c0 = calibrate()
    for label in cal:
        cal[label].append(c0)
    work = tempfile.mkdtemp(prefix='diplo-bench-')
    for i, job in enumerate(js):
        order = pythons if i % 2 == 0 else pythons[::-1]
        for label, py in order:
            out = os.path.join(work, f'{label}-{_job_id(job)}.json')
            cmd = [py, os.path.abspath(__file__), 'one', '--job', json.dumps(job), '--work', os.path.join(work, label),
                   '--out', out]
            t = time.time()
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode == 0 and os.path.exists(out):
                row = json.load(open(out))
            else:
                row = dict(id=_job_id(job), kind=job['kind'], tic=job['tic'], measured=False, result='not measured',
                           why=f'run failed (exit {p.returncode}): ' + (p.stderr or '')[-300:], seconds={},
                           seconds_total=round(time.time() - t, 2), version=None)
            row['shard'] = shard[0] if shard else 0
            rows[label].append(row)
            cal[label].append(calibrate())
            # a partial summary after every star, so a run that is stopped (time limit, cancel) still leaves its
            # numbers so far (in partial/, which is never saved to Strata)
            os.makedirs(os.path.join(out_dir, 'partial'), exist_ok=True)
            with open(os.path.join(out_dir, 'partial', f'{label}.json'), 'w') as fh:
                json.dump(_tag(summarize(rows[label], label, bench.get('version'), cal[label]), shard), fh, indent=1)
            print(f"[{i + 1}/{len(js)}] {label:>10} {row['id']:<28} {row['seconds_total']:7.1f} s  {row.get('result')}",
                  flush=True)
    paths = []
    for label, _ in pythons:
        s = _tag(summarize(rows[label], label, bench.get('version'), cal[label]), shard)
        path = os.path.join(out_dir, f'{label}.json')
        with open(path, 'w') as fh:
            json.dump(s, fh, indent=1)
        paths.append(path)
    return paths


def _tag(s, shard):
    """Which run (all its versions ran on the same machines) and which share of the stars this is."""
    s['run'] = os.environ.get('GITHUB_RUN_ID') or s['when_utc']
    s['shards'] = shard[1] if shard else 1
    s['machines'] = [dict(shard=shard[0] if shard else 0, speed_index=s['timing']['speed_index'],
                          seconds=s['timing']['total_without_lookups'], **s['machine'])]
    return s


def merge(parts):
    """One version's result from each machine's share of the stars (Trackway 4) -> the whole set's result. Stars
    come back in the set's order; a star missing from every share is not measured. The speed index of the whole is
    each machine's index weighted by its seconds, so adjusted seconds stay the sum of each machine's adjusted ones."""
    parts = sorted(parts, key=lambda p: p['machines'][0]['shard'])
    first = parts[0]
    labels = {p['label'] for p in parts}
    if len(labels) != 1 or len({p['run'] for p in parts}) != 1:
        raise ValueError(f'merge: parts of different versions or runs ({sorted(labels)})')
    rows = [r for p in parts for r in p['stars']]
    try:
        order = {_job_id(j): k for k, j in enumerate(jobs(_load_set(DEFAULT_SET)))}
        rows.sort(key=lambda r: order.get(r['id'], len(order)))
        missing = [i for i in order if i not in {r['id'] for r in rows}] if first.get('benchmark_set') == 1 else []
    except Exception:
        missing = []
    for i in missing:
        kind = i.split('-')[0]
        rows.append(dict(id=i, kind=kind, tic=int(i.split('-')[1]), measured=False, result='not measured',
                         why='its machine did not finish', seconds={}, seconds_total=0.0, version=None))
    cal = [c for p in parts for c in p['timing'].get('calibration_seconds', [])]
    s = summarize(rows, first['label'], first.get('benchmark_set'), cal)
    raw = sum(m['seconds'] for p in parts for m in p['machines'])
    adj = sum(m['seconds'] * (m['speed_index'] or 0) for p in parts for m in p['machines'])
    ok = all(m['speed_index'] for p in parts for m in p['machines'])
    s['timing']['speed_index'] = round(adj / raw, 4) if (raw and ok) else None
    s['run'], s['shards'] = first['run'], first['shards']
    s['machines'] = [m for p in parts for m in p['machines']]
    s['machine'] = first['machine']
    return s


# ---------------------------------------------------------------------------------------------- comparing
def _fingerprint(row):
    """What a star's result is, for "did it change": the result, and each signal's period and test outcomes and
    values. The values of `info` checks are left out: they are archive lookups shown for information (for example
    a NASA list that answered "none" once and could not be reached the next time), not DIPLO's judgement."""
    sigs = [dict(s, checks=[[c[0], c[1], None if c[1] == 'info' else c[2]] for c in s.get('checks', [])])
            for s in row.get('signals') or []]
    return json.dumps([row.get('result'), sigs], sort_keys=True)


def trackway_of(r):
    """The Trackway version a result was measured with (results from before versioning are 1)."""
    return int(r.get('trackway', 1))


def compare(a, b):
    """Before (a) / after (b): metric rows, timing rows, flags, and the stars whose results changed."""
    rows, flags = [], []
    ta_, tb_ = trackway_of(a), trackway_of(b)
    if ta_ != tb_ or a.get('benchmark_set') != b.get('benchmark_set'):
        flags.append(f"benchmark changed: {a['label']} was measured with Trackway {ta_} (set v{a.get('benchmark_set')}), "
                     f"{b['label']} with Trackway {tb_} (set v{b.get('benchmark_set')}); differences can come from the "
                     'benchmark, not DIPLO: measure both with the same Trackway version')
    for k, (direction, words) in METRICS.items():
        x, y = a['metrics'].get(k), b['metrics'].get(k)
        worse = x is not None and y is not None and (y - x) * direction < 0
        n = b['out_of'].get(k)
        rows.append(dict(metric=k, words=words, before=x, after=y, out_of=n,
                         change='worse' if worse else ('better' if x != y else 'same')))
        if worse:
            flags.append(f'science: {words} went from {x} to {y}')
    changed = [r['id'] for r, s in zip(a['stars'], b['stars']) if r['id'] == s['id'] and _fingerprint(r) != _fingerprint(s)]
    unmeasured = sorted(set(a['unmeasured']) | set(b['unmeasured']))
    if unmeasured:
        flags.append(f'not measured: {len(unmeasured)} star run(s) ({", ".join(unmeasured)}); this comparison cannot approve a release')
    ma, sa, ka = adjusted_timing(a)
    mb, sb, kb = adjusted_timing(b)
    same_machines = bool(a.get('run')) and a.get('run') == b.get('run')
    adjusted = bool(ka and kb) and not same_machines
    if not adjusted:                    # both raw, so the two are measured the same way
        ma, sa, mb, sb = a['timing']['median_star_seconds'], a['timing']['steps'], b['timing']['median_star_seconds'], b['timing']['steps']
    ta, tb = dict(median_star_seconds=ma, steps=sa), dict(median_star_seconds=mb, steps=sb)
    trows = []

    def slower(x, y):
        return (y - x) / x if x else 0.0
    if ta['median_star_seconds'] and tb['median_star_seconds']:
        s = slower(ta['median_star_seconds'], tb['median_star_seconds'])
        trows.append(dict(step='median seconds per star (without archive lookups)', before=ta['median_star_seconds'],
                          after=tb['median_star_seconds'], change=s))
        if s > BUDGET_STAR_SLOWER:
            flags.append(f'speed: median time per star {100 * s:.0f}% slower (budget {100 * BUDGET_STAR_SLOWER:.0f}%)')
    if same_machines:
        # every star of both versions ran on the same machine, taking turns: the change star by star is the
        # fairest single speed number (a few slow stars can't hide what happened to the rest)
        sa_ = {r['id']: r for r in a['stars'] if r.get('measured')}
        ch = []
        for r in b['stars']:
            x = sa_.get(r['id'])
            if r.get('measured') and x:
                bx = x['seconds_total'] - sum(x['seconds'].get(k, 0) for k in LOOKUP_STEPS)
                by = r['seconds_total'] - sum(r['seconds'].get(k, 0) for k in LOOKUP_STEPS)
                if bx > 0:
                    ch.append(by / bx - 1)
        if ch:
            trows.append(dict(step='change star by star, same machine (median)', before=None, after=None,
                              change=statistics.median(ch)))
    for step in sorted(set(ta['steps']) | set(tb['steps']), key=lambda k: -max(ta['steps'].get(k, 0), tb['steps'].get(k, 0))):
        x, y = ta['steps'].get(step, 0.0), tb['steps'].get(step, 0.0)
        s = slower(x, y)
        trows.append(dict(step=step + (' (archive lookup)' if step in LOOKUP_STEPS else ''), before=x, after=y, change=s))
        if step not in LOOKUP_STEPS and max(x, y) >= BUDGET_MIN_SECONDS and s > BUDGET_STEP_SLOWER:
            flags.append(f'speed: step "{step}" {100 * s:.0f}% slower in total (budget {100 * BUDGET_STEP_SLOWER:.0f}%)')
    return dict(before=a['label'], after=b['label'], trackway=(ta_, tb_), metrics=rows, timing=trows,
                changed_stars=changed, flags=flags, speed_index=(ka, kb), adjusted=adjusted,
                same_machines=same_machines)


def wilson(k, n, z=1.96):
    """95% range (Wilson interval) for k out of n, as (low, high) fractions. Few trials mean a wide range: 4 of 4 is
    only known to be 51% to 100%. (Transit Trials rule: quote the range with every fraction from under 200 trials.)"""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def known_gaps(r):
    """Known planets that should pass every test but have a test that could not be measured, in plain words. They
    look like a score of 2/4 but are checks that have never run in any version."""
    return [f"TIC {s['tic']} ({s['why'].split(', ', 1)[-1]})" for s in r['stars']
            if s.get('expect') == 'within' and s.get('measured') and not s.get('within') and 'not measured' in (s.get('why') or '')]


def noise(a, b):
    """Speed noise: the same version run twice in one run, on the same machines, taking turns. How far apart can two
    identical runs be? That is the floor under any speed budget (a slowdown smaller than this is not a finding)."""
    sb = {r['id']: r for r in b['stars'] if r.get('measured')}
    ch = []
    for r in a['stars']:
        y = sb.get(r['id'])
        if r.get('measured') and y:
            x_ = r['seconds_total'] - sum(r['seconds'].get(k, 0) for k in LOOKUP_STEPS)
            y_ = y['seconds_total'] - sum(y['seconds'].get(k, 0) for k in LOOKUP_STEPS)
            if x_ > 0:
                ch.append(y_ / x_ - 1)
    if len(ch) < 4:
        return None
    ch.sort()
    q = lambda f: ch[min(len(ch) - 1, int(f * len(ch)))]
    steps = {k: (b['timing']['steps'].get(k, 0) / v - 1) for k, v in a['timing']['steps'].items()
             if k not in LOOKUP_STEPS and v >= BUDGET_MIN_SECONDS}
    return dict(stars=len(ch), median_change=statistics.median(ch), p10=q(0.1), p90=q(0.9),
                worst_step=max(steps.items(), key=lambda kv: abs(kv[1])) if steps else None,
                total_change=b['timing']['total_without_lookups'] / a['timing']['total_without_lookups'] - 1)


def noise_markdown(n):
    if not n:
        return '_Noise check: too few stars measured in both runs._'
    w = n['worst_step']
    return ('### Speed noise: the same version run twice\n\n'
            f"Over {n['stars']} stars the median change star by star was {100 * n['median_change']:+.1f}% (80% of stars "
            f"within {100 * n['p10']:+.0f}% to {100 * n['p90']:+.0f}%); the whole set changed {100 * n['total_change']:+.1f}%"
            + (f"; the noisiest step was {w[0]} at {100 * w[1]:+.0f}%." if w else '.')
            + ' A speed change smaller than this is machine noise, not a finding.')


def gate(c):
    """('success' | 'failure', one line): the release gate (Derek, 5 Dec 2026). Only the science numbers block: a
    worse science number, a star not measured, or a changed benchmark. Speed flags are still only reported."""
    bad = [f for f in c['flags'] if f.startswith(('science:', 'not measured:', 'benchmark changed:'))]
    if bad:
        return 'failure', bad[0][:120]
    return 'success', 'science numbers the same or better, nothing unmeasured'


def markdown(c):
    tw = c.get('trackway', (1, 1))
    lines = [f"### Release benchmark: {c['before']} → {c['after']}",
             f"_Trackway {tw[0]}_" if tw[0] == tw[1] else f"_Trackway {tw[0]} → {tw[1]} (benchmark changed)_", '',
             '| Science | ' + c['before'] + ' | ' + c['after'] + ' | |', '|---|---:|---:|---|']
    mark = dict(worse='❌ worse', better='✅ better', same='')
    for r in c['metrics']:
        of = f" of {r['out_of']}" if r['out_of'] else ''
        lines.append(f"| {r['words']} | {r['before']}{of} | {r['after']}{of} | {mark[r['change']]} |")
    ka, kb = c.get('speed_index', (None, None))
    if c.get('same_machines'):
        lines += ['', 'Both versions ran in the same run, every star of both on the same machine, taking turns: '
                  'seconds as measured, no adjusting needed.']
    elif c.get('adjusted'):
        lines += ['', f'Machine-speed index: {ka:.2f} ({c["before"]}) and {kb:.2f} ({c["after"]}); 1.00 is the reference '
                  'machine. The seconds below are adjusted to the reference machine.']
    else:
        lines += ['', 'Seconds are as measured: no machine-speed index for both versions, so part of a difference can be '
                  'the machines.']
    lines += ['', '| Seconds (all stars) | ' + c['before'] + ' | ' + c['after'] + ' | change |', '|---|---:|---:|---:|']
    for r in c['timing']:
        if r['before'] is None:
            lines.append(f"| {r['step']} | | | {100 * r['change']:+.0f}% |")
            continue
        ch = f"{100 * r['change']:+.0f}%" if r['before'] else ''
        lines.append(f"| {r['step']} | {r['before']:.0f} | {r['after']:.0f} | {ch} |")
    lines += ['', f"Stars whose results changed: {len(c['changed_stars'])}"
              + (f" ({', '.join(c['changed_stars'])})" if c['changed_stars'] else ' (identical results)'), '']
    lines += (['**Flags (report only for now):**'] + [f'- {f}' for f in c['flags']]) if c['flags'] else ['No flags.']
    lines += ['', '_Archive lookups (light curves, Gaia, Kepler, NASA lists) depend on the archives and the cache, not on '
              'DIPLO, and are left out of the time per star and the speed budgets._']
    return '\n'.join(lines)


# ---------------------------------------------------------------------------------------------- history
def _vkey(v):
    from packaging.version import Version
    return Version(str(v))


def _by_trackway(paths):
    """Results grouped by Trackway version, newest Trackway first; inside each, releases oldest first."""
    groups = {}
    for p in paths:
        r = json.load(open(p))
        groups.setdefault(trackway_of(r), []).append(r)
    return [(tw, sorted(groups[tw], key=lambda r: _vkey(r['label']))) for tw in sorted(groups, reverse=True)]


_LAYER_HEAD = ['| Version | Planets found | Planets within | False positives caught | Upside-down false alarms | Fakes found | Fakes within | Median s/star | Total s | Not measured | Measured |',
               '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']


def strata(paths):
    """Strata (STRATA.md): one row per version, oldest at the bottom like rock layers, with two charts GitHub
    draws itself (mermaid). Only results of the newest Trackway version are charted together; results of older
    Trackway versions are listed below, apart, because the benchmark itself was different."""
    groups = _by_trackway(paths)
    tw, rs = groups[0] if groups else (TRACKWAY_VERSION, [])
    vs = [r['label'] for r in rs]
    lines = ['# Strata: Trackway results, release by release', '',
             'Written by `scripts/trackway.py strata`; do not edit by hand. One row per DIPLO release, all measured '
             f"with Trackway {tw} on benchmark set v{rs[-1]['benchmark_set'] if rs else '?'} "
             '([docs/TRACKWAY.md](../docs/TRACKWAY.md)). '
             'Seconds are for the whole set without archive lookups' + (
                 ', adjusted to the reference machine with each machine\'s speed index.' if tw >= 3 else
                 ', as measured on each machine (no speed index before Trackway 3).'), ''] + _LAYER_HEAD
    lines += _layer_rows(rs)
    if rs:
        xs = '[' + ', '.join(f'"{v}"' for v in vs) + ']'
        found = [r['metrics']['planets_within'] + r['metrics']['fakes_within'] for r in rs]
        lines += ['', '## Science: planets and fakes passing every test (more is better)', '', '```mermaid', 'xychart-beta',
                  f'  x-axis {xs}', '  y-axis "passing every test"', f'  bar {found}', '```',
                  '', '## Speed: median seconds per star, without archive lookups (less is better)', '', '```mermaid',
                  'xychart-beta', f'  x-axis {xs}', '  y-axis "seconds"',
                  f"  bar {[_adj_median(r) for r in rs]}", '```']
    for otw, ors in groups[1:]:
        lines += ['', f'## Older benchmark: Trackway {otw}', '',
                  f"{TRACKWAY_CHANGES.get(otw + 1, 'The benchmark changed after this version.')} These results are "
                  'kept as they were measured, but are not compared with the ones above.', ''] + _LAYER_HEAD
        lines += _layer_rows(ors)
    return '\n'.join(lines) + '\n'


def _adj_median(r):
    return adjusted_timing(r)[0]


def _adj_total(r):
    k = r['timing'].get('speed_index') or 1.0
    return r['timing']['total_without_lookups'] * k


def _layer_rows(rs):
    lines = []
    for r in reversed(rs):          # newest layer on top
        m, o = r['metrics'], r['out_of']
        lines.append(f"| {r['label']} | {m['planets_found']}/{o['planets_found']} | {m['planets_within']}/{o['planets_within']} | "
                     f"{m['false_positives_caught']}/{o['false_positives_caught']} | {m['upside_down_false_alarms']} | "
                     f"{m['fakes_found']}/{o['fakes_found']} | {m['fakes_within']}/{o['fakes_within']} | "
                     f"{_adj_median(r)} | {_adj_total(r):.0f} | "
                     f"{len(r['unmeasured'])} | {r['when_utc'][:10]} |")
    return lines


def strata_html(paths):
    """Strata as a web page (index.html, for GitHub Pages): the newest release's numbers on top, then a science
    chart and a speed chart across releases, then the layers table. The data is written into the page, so it
    needs no server; the charts use Chart.js from cdnjs."""
    rs = [r for _, g in _by_trackway(paths) for r in g]
    data = [dict(label=r['label'], when=r['when_utc'][:10], trackway=trackway_of(r), metrics=r['metrics'], out_of=r['out_of'],
                 unmeasured=len(r['unmeasured']), median=adjusted_timing(r)[0], index=adjusted_timing(r)[2],
                 total=r['timing'].get('total_without_lookups', r['timing'].get('total_without_download')),
                 steps={k: v for k, v in adjusted_timing(r)[1].items() if k not in LOOKUP_STEPS},
                 machine=r['machine'], gaps=known_gaps(r)) for r in rs]
    words = {k: w for k, (_, w) in METRICS.items()}
    better = {k: d for k, (d, _) in METRICS.items()}
    changes = {str(k): v for k, v in TRACKWAY_CHANGES.items()}
    return (STRATA_PAGE.replace('__DATA__', json.dumps(data)).replace('__WORDS__', json.dumps(words))
            .replace('__BETTER__', json.dumps(better)).replace('__CHANGES__', json.dumps(changes)))


STRATA_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DIPLO Strata</title>
<meta name="description" content="Trackway results for every DIPLO release: what it finds and how fast it runs.">
<style>
:root { --bg:#fbfaf7; --card:#fff; --ink:#1d1f23; --muted:#5d6470; --line:#e4e1da; --good:#1f8a4c; --bad:#c0392b;
        --a:#3b6fd4; --b:#d08a1c; --c:#2a9d8f; --d:#9b59b6; --e:#c0392b; --f:#7f8c8d; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg:#15171b; --card:#1d2026; --ink:#eceae4;
        --muted:#a3a9b3; --line:#30343c; --good:#4cc38a; --bad:#ef6f5e; } }
* { box-sizing:border-box }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width:960px; margin:0 auto; padding:24px 16px 48px }
h1 { font-size:1.7rem; margin:0 0 4px } h2 { font-size:1.15rem; margin:32px 0 8px }
p.lead { color:var(--muted); margin:0 0 20px }
.cards { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px }
.card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px }
.card .n { font-size:1.6rem; font-weight:650 } .card .w { color:var(--muted); font-size:.86rem }
.delta { font-size:.85rem; margin-left:6px } .up { color:var(--good) } .down { color:var(--bad) }
.chart { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:12px; height:320px }
.tablewrap { overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:12px }
table { border-collapse:collapse; width:100%; font-size:.9rem } th, td { padding:8px 10px; border-bottom:1px solid var(--line); text-align:right; white-space:nowrap }
th:first-child, td:first-child { text-align:left } th { color:var(--muted); font-weight:600 }
.pick { display:flex; gap:16px; flex-wrap:wrap; margin:0 0 10px } .pick select { font:inherit; margin-left:6px; padding:4px 8px;
        border-radius:8px; border:1px solid var(--line); background:var(--card); color:var(--ink) }
footer { color:var(--muted); font-size:.85rem; margin-top:28px } a { color:var(--a) }
</style>
</head>
<body>
<main>
  <p style="margin:0 0 8px"><a href="../">← DIPLO</a></p>
  <h1>Strata</h1>
  <p class="lead">Trackway results for every DIPLO release, newest first. The same fixed stars every time: what DIPLO
  finds, and how fast it runs. <a href="https://github.com/derek/diplo/blob/main/docs/TRACKWAY.md">How it works</a>.
  <span id="twv"></span></p>
  <div id="latest"></div>
  <p class="lead" id="ranges"></p>
  <h2>One test across releases</h2>
  <div class="pick"><label>Show <select id="one"></select></label></div>
  <div class="chart"><canvas id="onec"></canvas></div>
  <h2>Science by test: one bar per release, oldest to newest</h2>
  <div class="chart"><canvas id="sci"></canvas></div>
  <h2>Speed by step: one bar per release, oldest to newest (seconds for the whole set, less is better)</h2>
  <div class="chart"><canvas id="speed"></canvas></div>
  <h2>Compare two releases</h2>
  <div class="pick"><label>Before <select id="pa"></select></label><label>After <select id="pb"></select></label></div>
  <div class="tablewrap"><table id="cmp"></table></div>
  <h2>Layers</h2>
  <div class="tablewrap"><table id="layers"></table></div>
  <div id="older"></div>
  <footer>Archive lookups (light curves, Gaia, Kepler, NASA lists) are left out of the times: they measure the archives
  and the cache, not DIPLO. Since Trackway 3, every machine times a small fixed task, and seconds are adjusted to a
  reference machine (like Lighthouse's benchmark index). A star that could not be measured
  never counts as a pass.</footer>
</main>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<script>
const ALL = __DATA__, W = __WORDS__, B = __BETTER__, CH = __CHANGES__;
// only results measured with the same (newest) Trackway version are drawn side by side
const TW = ALL.length ? Math.max(...ALL.map(d => d.trackway)) : 0;
const D = ALL.filter(d => d.trackway === TW), OLD = ALL.filter(d => d.trackway !== TW);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const keys = Object.keys(W);
const SHORTS = { planets_found: 'planets found', planets_within: 'planets within', false_positives_caught: 'false positives caught', fakes_found: 'fakes found', fakes_within: 'fakes within' };
const last = D[D.length - 1], prev = D[D.length - 2];
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function delta(k, a, b) {
  if (a === undefined || a === b) return '';
  const good = (b - a) * (B[k] || -1) > 0;
  return `<span class="delta ${good ? 'up' : 'down'}">${b > a ? '+' : ''}${(b - a).toFixed(k === 'median' ? 0 : 0)}</span>`;
}
if (last) {
  let h = `<h2>Newest: ${esc(last.label)} <span class="w" style="font-weight:400;color:var(--muted)">(measured ${esc(last.when)}${prev ? ', change vs ' + esc(prev.label) : ''})</span></h2><div class="cards">`;
  for (const k of keys) {
    const of = last.out_of[k] ? ` <span class="w">of ${last.out_of[k]}</span>` : '';
    h += `<div class="card"><div class="n">${last.metrics[k]}${of}${prev ? delta(k, prev.metrics[k], last.metrics[k]) : ''}</div><div class="w">${esc(W[k])}</div></div>`;
  }
  const t = prev && prev.median ? Math.round(100 * (last.median - prev.median) / prev.median) : null;
  h += `<div class="card"><div class="n">${Math.round(last.median)} s${t !== null ? `<span class="delta ${t <= 0 ? 'up' : 'down'}">${t > 0 ? '+' : ''}${t}%</span>` : ''}</div><div class="w">median time per star</div></div></div>`;
  document.getElementById('latest').innerHTML = h;
  // 95% ranges (Wilson): with this few stars a perfect score is still a wide range
  const wil = (k, n) => { const p = k / n, z = 1.96, d = 1 + z * z / n, m = (p + z * z / (2 * n)) / d,
    hf = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d; return [Math.max(0, m - hf), Math.min(1, m + hf)]; };
  const rng = keys.filter(k => last.out_of[k]).map(k => { const [lo, hi] = wil(last.metrics[k], last.out_of[k]);
    return `${esc(SHORTS[k] || k)} ${last.metrics[k]}/${last.out_of[k]}: ${Math.round(100 * lo)}% to ${Math.round(100 * hi)}%`; });
  document.getElementById('ranges').innerHTML = '<b>How sure is a score this small?</b> 95% ranges for the true rate: ' + rng.join('; ') +
    '. A change of one star is inside these ranges.' + (last.gaps && last.gaps.length ? '<br><b>Known gaps:</b> a "planets within 2/4" is not a score of half: ' +
    last.gaps.map(esc).join('; ') + ' (not measured in any version since 0.1.0).' : '');
}
const labels = D.map(d => d.label), pal = ['--a','--b','--c','--d','--e','--f'].map(css);
const grid = { color: css('--line') }, tick = { color: css('--muted') };
Chart.defaults.color = css('--muted'); Chart.defaults.font.family = 'system-ui, sans-serif';
const SHORT = { planets_found: 'planets found', planets_within: 'planets passing every test',
  false_positives_caught: 'false positives caught', upside_down_false_alarms: 'upside-down false alarms (fewer is better)',
  fakes_found: 'fakes found', fakes_within: 'fakes passing every test' };
// one colour per release, oldest (light) to newest (dark), so the bars of a test read left to right in time
const ramp = i => `hsl(215, 70%, ${80 - 50 * (D.length < 2 ? 1 : i / (D.length - 1))}%)`;
const legend = { position: 'bottom', labels: { boxWidth: 10, font: { size: 11 } } };
// the picker: one test (or one speed step) on its own, one bar per release
const stepNames = [...new Set(D.flatMap(d => Object.keys(d.steps)))].sort((a, b) =>
  Math.max(...D.map(d => d.steps[b] || 0)) - Math.max(...D.map(d => d.steps[a] || 0)));
const OPTS = [...keys.map(k => ({ id: 'm:' + k, text: 'Science: ' + (SHORT[k] || W[k]) })),
  { id: 'median', text: 'Speed: median seconds per star' }, { id: 'total', text: 'Speed: total seconds, whole set' },
  ...stepNames.map(s => ({ id: 's:' + s, text: 'Speed step: ' + s + ' (seconds, whole set)' }))];
const one = document.getElementById('one');
one.innerHTML = OPTS.map(o => `<option value="${esc(o.id)}">${esc(o.text)}</option>`).join('');
const val = (d, id) => id.startsWith('m:') ? d.metrics[id.slice(2)] : id === 'median' ? d.median : id === 'total' ? d.total : (d.steps[id.slice(2)] || 0);
let oneChart;
function drawOne() {
  const id = one.value, o = OPTS.find(x => x.id === id), sci = id.startsWith('m:');
  const top = sci ? Math.max(0, ...D.map(d => d.out_of[id.slice(2)] || 0)) : undefined;
  if (oneChart) oneChart.destroy();
  oneChart = new Chart(document.getElementById('onec'), { type: 'bar',
    data: { labels, datasets: [{ label: o.text, data: D.map(d => val(d, id)), backgroundColor: D.map((d, i) => ramp(i)) }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false }, title: { display: true, text: o.text + (sci ? ' (out of ' + top + ')' : '') + ', by release' } },
      scales: { x: { grid, ticks: tick }, y: { beginAtZero: true, max: sci && top ? top : undefined, grid, ticks: { ...tick, precision: sci ? 0 : undefined } } } } });
}
one.onchange = drawOne; drawOne();
// science: one group of bars per test, one bar per release inside it
new Chart(document.getElementById('sci'), { type: 'bar', data: { labels: keys.map(k => SHORT[k] || W[k]), datasets: D.map((d, i) => ({
    label: d.label, data: keys.map(k => d.metrics[k]), backgroundColor: ramp(i) })) },
  options: { maintainAspectRatio: false, scales: { x: { grid, ticks: tick }, y: { beginAtZero: true, grid, ticks: { ...tick, precision: 0 } } },
    plugins: { legend } } });
// speed: one group of bars per step, one bar per release inside it
const steps = [...new Set(D.flatMap(d => Object.keys(d.steps)))].sort((a, b) =>
  Math.max(...D.map(d => d.steps[b] || 0)) - Math.max(...D.map(d => d.steps[a] || 0)));
const big = steps.slice(0, 6), rest = steps.slice(6);
const stepSecs = (d, s) => s === 'other steps' ? rest.reduce((a, x) => a + (d.steps[x] || 0), 0) : (d.steps[s] || 0);
const groups = rest.length ? [...big, 'other steps'] : big;
new Chart(document.getElementById('speed'), { type: 'bar', data: { labels: groups, datasets: D.map((d, i) => ({
    label: d.label, data: groups.map(s => stepSecs(d, s)), backgroundColor: ramp(i) })) },
  options: { maintainAspectRatio: false, scales: { x: { grid, ticks: tick }, y: { beginAtZero: true, grid, ticks: tick, title: { display: true, text: 'seconds' } } },
    plugins: { legend } } });
let t = '<tr><th>Version</th>' + keys.map(k => `<th title="${esc(W[k])}">${esc(W[k].split(' ').slice(0, 3).join(' '))}…</th>`).join('') + '<th>Median s/star</th><th>Not measured</th><th>Measured</th></tr>';
for (const d of [...D].reverse()) t += `<tr><td>${esc(d.label)}</td>` + keys.map(k => `<td>${d.metrics[k]}${d.out_of[k] ? '/' + d.out_of[k] : ''}</td>`).join('') + `<td>${Math.round(d.median)}</td><td>${d.unmeasured}</td><td>${esc(d.when)}</td></tr>`;
document.getElementById('layers').innerHTML = t;
if (TW) document.getElementById('twv').textContent = `Every result below was measured with Trackway ${TW}.`;
const olds = [...new Set(OLD.map(d => d.trackway))].sort((a, b) => b - a);
let o = '';
for (const v of olds) {
  o += `<h2>Older benchmark: Trackway ${v}</h2><p class="lead">${esc(CH[v + 1] || 'The benchmark changed after this version.')} These results are kept as they were measured, but are not compared with the ones above.</p><div class="tablewrap"><table>`;
  o += '<tr><th>Version</th>' + keys.map(k => `<th title="${esc(W[k])}">${esc(W[k].split(' ').slice(0, 3).join(' '))}…</th>`).join('') + '<th>Median s/star</th><th>Not measured</th><th>Measured</th></tr>';
  for (const d of OLD.filter(d => d.trackway === v).reverse()) o += `<tr><td>${esc(d.label)}</td>` + keys.map(k => `<td>${d.metrics[k]}${d.out_of[k] ? '/' + d.out_of[k] : ''}</td>`).join('') + `<td>${Math.round(d.median)}</td><td>${d.unmeasured}</td><td>${esc(d.when)}</td></tr>`;
  o += '</table></div>';
}
document.getElementById('older').innerHTML = o;
const pa = document.getElementById('pa'), pb = document.getElementById('pb');
for (const sel of [pa, pb]) sel.innerHTML = D.map((d, i) => `<option value="${i}">${esc(d.label)}</option>`).join('');
pa.value = Math.max(0, D.length - 2); pb.value = Math.max(0, D.length - 1);
function cmp() {
  const a = D[+pa.value], b = D[+pb.value];
  if (!a || !b) return;
  const mark = (k, x, y) => x === y ? '' : ((y - x) * (B[k] || -1) > 0 ? '<span class="up">better</span>' : '<span class="down">worse</span>');
  let h = `<tr><th></th><th>${esc(a.label)}</th><th>${esc(b.label)}</th><th></th></tr>`;
  for (const k of keys) h += `<tr><td>${esc(W[k])}</td><td>${a.metrics[k]}</td><td>${b.metrics[k]}</td><td>${mark(k, a.metrics[k], b.metrics[k])}</td></tr>`;
  const pct = (x, y) => x ? `${y > x ? '+' : ''}${Math.round(100 * (y - x) / x)}%` : '';
  const cls = (x, y) => y > x * 1.2 ? 'down' : (y < x ? 'up' : '');
  h += `<tr><td><b>median seconds per star</b></td><td>${Math.round(a.median)}</td><td>${Math.round(b.median)}</td><td class="${cls(a.median, b.median)}">${pct(a.median, b.median)}</td></tr>`;
  const st = [...new Set([...Object.keys(a.steps), ...Object.keys(b.steps)])].sort((x, y) => (b.steps[y] || 0) - (b.steps[x] || 0));
  for (const k of st) { const x = a.steps[k] || 0, y = b.steps[k] || 0;
    h += `<tr><td>&nbsp;&nbsp;${esc(k)} (all stars)</td><td>${Math.round(x)}</td><td>${Math.round(y)}</td><td class="${cls(x, y)}">${pct(x, y)}</td></tr>`; }
  if (a.index && b.index)
    h += `<tr><td colspan="4">Seconds adjusted to the reference machine (machine-speed index ${a.index.toFixed(2)} and ${b.index.toFixed(2)}; 1.00 = reference).</td></tr>`;
  else if (a.machine.cpus !== b.machine.cpus || a.machine.runner !== b.machine.runner)
    h += `<tr><td colspan="4" class="down">Measured on different machines without a speed index: compare speeds with care.</td></tr>`;
  document.getElementById('cmp').innerHTML = h;
}
pa.onchange = pb.onchange = cmp; cmp();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------------------------- command line
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    o = sub.add_parser('one', help='(internal) run one star with the DIPLO installed in this python')
    o.add_argument('--job', required=True); o.add_argument('--work', required=True); o.add_argument('--out', required=True)
    r = sub.add_parser('run', help='run the benchmark set with one or more installed versions, taking turns')
    r.add_argument('--python', action='append', required=True, metavar='LABEL=PYTHON')
    r.add_argument('--set', default=DEFAULT_SET); r.add_argument('--out', required=True)
    r.add_argument('--only', type=int, help='only the first N stars (a smoke test, never a result)')
    r.add_argument('--shard', help='I/N: only machine I of N\'s share of the stars (0-based; join them with merge)')
    g = sub.add_parser('merge', help='join one version\'s results from each machine into one result file')
    g.add_argument('parts', nargs='+'); g.add_argument('--out', required=True)
    c = sub.add_parser('compare', help='before/after table of two result files')
    c.add_argument('before'); c.add_argument('after'); c.add_argument('--markdown', action='store_true')
    q = sub.add_parser('gate', help='release gate for two result files: prints "state|one line"; exit 1 if blocked')
    q.add_argument('before'); q.add_argument('after')
    nz = sub.add_parser('noise', help='speed noise: the same version run twice in one run')
    nz.add_argument('first'); nz.add_argument('second')
    h = sub.add_parser('strata', help='write the Strata history page (STRATA.md) from result files')
    h.add_argument('results', nargs='+'); h.add_argument('--out', required=True)
    h.add_argument('--html', help='also write the web page version (index.html, for GitHub Pages)')
    a = ap.parse_args(argv)
    if a.cmd == 'one':
        os.makedirs(a.work, exist_ok=True)
        row = run_one(json.loads(a.job), a.work)
        with open(a.out, 'w') as fh:
            json.dump(row, fh)
    elif a.cmd == 'run':
        pys = [tuple(x.split('=', 1)) for x in a.python]
        shard = tuple(int(x) for x in a.shard.split('/')) if a.shard else None
        for p in run_many(pys, a.set, a.out, a.only, shard):
            print('wrote', p)
    elif a.cmd == 'merge':
        res = merge([json.load(open(p)) for p in a.parts])
        with open(a.out, 'w') as fh:
            json.dump(res, fh, indent=1)
        print('wrote', a.out)
    elif a.cmd == 'compare':
        res = compare(json.load(open(a.before)), json.load(open(a.after)))
        print(markdown(res) if a.markdown else json.dumps(res, indent=1))
    elif a.cmd == 'noise':
        print(noise_markdown(noise(json.load(open(a.first)), json.load(open(a.second)))))
    elif a.cmd == 'gate':
        state, text = gate(compare(json.load(open(a.before)), json.load(open(a.after))))
        print(f'{state}|{text}')
        return 0 if state == 'success' else 1
    elif a.cmd == 'strata':
        paths = sorted(p for x in a.results for p in glob.glob(x))
        with open(a.out, 'w') as fh:
            fh.write(strata(paths))
        print('wrote', a.out)
        if a.html:
            with open(a.html, 'w') as fh:
                fh.write(strata_html(paths))
            print('wrote', a.html)


if __name__ == '__main__':
    sys.exit(main())
