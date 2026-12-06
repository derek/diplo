"""Trackway, the release benchmark: the same fixed stars on every DIPLO release, science numbers plus seconds per step.

Think of Lighthouse CI: a fixed list of pages, scores plus timings, compared with the previous build. Here the
"pages" are the stars in benchmarks/set_v1.yaml, the scores are what DIPLO finds and lets through, and the timings
are how long each step of a run took. Nothing here changes a result: it only runs DIPLO and writes down what came
out (docs/TRACKWAY.md).

    # run two installed versions side by side on this machine (each python has its own DIPLO installed)
    python3 scripts/trackway.py run --python 0.2.0=old/bin/python --python 0.2.1=new/bin/python --out bench/
    # compare two result files: before/after table, budgets flagged (scripts/trackway.py gate decides what blocks)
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
DEFAULT_SET = os.path.join(ROOT, 'benchmarks', 'set_v2.yaml')
SETS = {1: os.path.join(ROOT, 'benchmarks', 'set_v1.yaml'), 2: DEFAULT_SET}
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
TRACKWAY_VERSION = 6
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
    5: '5 Dec 2026: benchmark set v2, harder on purpose (Derek: "a benchmark shouldn\'t always be at its max"): 100 runs '
       'with planets DIPLO misses today, planets around young spotted stars, long orbits, 8 false positives, 40 '
       'upside-down stars and a 32-fake size ladder down to barely visible. The previous release repeats only a speed '
       'subset; its science comes from its saved result. A science line only blocks when it moves beyond its 95% range.',
    6: '6 Dec 2026: runs on a saved data snapshot with the network off (Derek: "should use local data"), so the seconds '
       'of steps that used to download (the pixel step\'s TESScut images) and the tests that came out "not measured" '
       'after an archive hiccup no longer depend on the network. A star that asks for data the snapshot lacks fails '
       'loudly ("data missing") instead of counting as not measured.',
}

# Trackway 4: how heavy each kind of star is, to share the stars fairly between machines (a known planet runs the
# deep tests: 200-1,000 s; a search-only star about 2 min)
JOB_WEIGHT = dict(planet=5, long=1, upside_down=1, fake=1)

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
    'long_found':           (+1, 'long-orbit planets (20-100 days) found by a blind search'),
    'long_within':          (+1, 'long-orbit planets found with every quick test within its cutoff'),
}


# ---------------------------------------------------------------------------------------------- one star
def _load_set(path):
    import yaml
    with open(path) as fh:
        return yaml.safe_load(fh)


def jobs(bench):
    out = [dict(kind='planet', **p) for p in bench['planets']]
    out += [dict(kind='long', **p) for p in bench.get('long_orbits') or []]
    out += [dict(kind='upside_down', tic=t) for t in bench['upside_down']]
    out += [dict(kind='fake', **f) for f in bench['fakes']]
    return out


def _measured_seconds():
    """Seconds per star measured on earlier releases (benchmarks/job_seconds_v2.json), or {} if the file is not there."""
    try:
        return json.load(open(os.path.join(ROOT, 'benchmarks', 'job_seconds_v2.json')))['seconds']
    except (OSError, ValueError, KeyError):
        return {}


def job_weights(js, measured=None):
    """How heavy each star is: its measured seconds when an earlier release timed it, else the median of the measured
    ones (or, with nothing measured, the old guess by kind). 5 Dec 2026: guessing by kind left machines 1h46 to 3h10
    apart (upside-down stars take 100-400 s, not 'light')."""
    measured = _measured_seconds() if measured is None else measured
    known = sorted(v for v in measured.values() if v)
    typical = known[len(known) // 2] if known else None
    out = []
    for j in js:
        w = measured.get(_job_id(j)) or typical
        out.append(w if w else JOB_WEIGHT.get(j['kind'], 1))
    return out


def shard_jobs(js, i, n, measured=None):
    """The share of the stars for machine i of n: the heaviest stars are handed out first (by measured seconds), each
    to the machine with the least work so far (the same answer every time), and each share keeps the set's order."""
    w = job_weights(js, measured)
    load, owner = [0] * n, {}
    for k in sorted(range(len(js)), key=lambda k: (-w[k], k)):
        m = min(range(n), key=lambda m: (load[m], m))
        owner[k] = m; load[m] += w[k]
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
                if 'snr' in job:        # set v2: depth from the wanted signal strength and this light curve's noise
                    import numpy as np
                    f = np.asarray(L['f'], float); f = f[np.isfinite(f)]
                    noise = 1.4826 * float(np.median(np.abs(f - np.median(f))))
                    n_in = max(1.0, f.size * (2.0 / 24.0) / float(job['period']))
                    depth = float(job['snr']) * noise / n_in ** 0.5
                else:                   # set v1: depth from the planet size and the star's catalogue radius
                    rad = float(data.star(tic)['rad'])
                    depth = (job['rp_earth'] * EARTH_IN_SUN / rad) ** 2
                cache['v'] = (float(job['period']), float(L['t'][0] + job['phase'] * job['period']), 2.0, depth)
            return cache['v']
        data.load = load
    if kind in ('upside_down', 'fake', 'long'):
        # search and quick tests only: the deep tests read the TESS images, which hold no flipped or planted dip
        # (long orbits: a blind search, judged like the fakes)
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
    blas = _blas()
    if blas:
        row['blas'] = blas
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
    else:                           # a fake, or a long-orbit planet: found at its period?
        hits = [s for s in sigs if abs(float(s['vet']['P']) / float(job['period']) - 1) < PERIOD_TOL]
        row['found'] = bool(hits)
        row['within'] = any(_all_within(s) for s in hits)
    return row


def _blas():
    """Which maths library kernel numpy used (OpenBLAS picks one per processor; report only, 6 Dec 2026): a star whose
    numbers differ in the last digits between machines can then be linked to the kernel. None without threadpoolctl."""
    try:
        from threadpoolctl import threadpool_info
        return [{k: i.get(k) for k in ('internal_api', 'architecture', 'version', 'num_threads')}
                for i in threadpool_info() if i.get('user_api') == 'blas'] or None
    except Exception:
        return None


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


def cpu_model():
    """The processor's model name (0.8.1). GitHub gives different processor models under the same machine label, and the
    search's numbers can differ in the last digits between them (0.7.2's Trackway: two upside-down stars' signal lists
    followed the processor, not the DIPLO version), so a star's science is only compared like for like."""
    try:
        with open('/proc/cpuinfo') as f:
            for line in f:
                if line.lower().startswith('model name'):
                    return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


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


# ---------------------------------------------------------------------------------------------- saved data
def read_offline_log(path, start=0):
    """(requests logged after byte `start`, new offset) from scripts/offline_proxy.py's log."""
    sys.path.insert(0, HERE)
    from offline_proxy import read_log
    return read_log(path, start)


def mark_missing_data(row, asked):
    """A star that asked the network for data while Trackway ran offline: the saved snapshot lacks something it needs.
    It is not measured, and says so loudly (`missing_data`: the hosts it asked), so the gate can tell "rebuild the
    snapshot" apart from DIPLO failing to measure."""
    hosts = sorted({r.get('host') or '?' for r in asked})
    was = f'was: {row.get("result")}' + (f' ({row.get("why")})' if row.get('why') else '')
    row['measured'] = False
    row['missing_data'] = hosts
    row['requests_refused'] = len(asked)
    row['result'] = 'data missing'
    row['why'] = (f'asked the network {len(asked)} time(s) ({", ".join(hosts)}) for data the saved snapshot does not '
                  f'have; {was}')[:400]
    return row


def data_source():
    """Where this run's archive data came from (Trackway 6), from the workflow: TRACKWAY_DATA is "live" (the
    archives, network on) or the id of a saved snapshot (the run that saved it); TRACKWAY_DATA_CREATED its date."""
    d = os.environ.get('TRACKWAY_DATA') or 'live'
    out = dict(mode='live' if d == 'live' else 'snapshot')
    if d != 'live':
        out['snapshot'] = d
        if os.environ.get('TRACKWAY_DATA_CREATED'):
            out['created_utc'] = os.environ['TRACKWAY_DATA_CREATED']
    return out


def prefetch(js, log=print):
    """Fill the archive cache with what the deep tests of ANY version could ask for on these stars (Trackway 6, data
    refresh runs): TESScut cutouts and Gaia cones at every size and radius in the shipped deep-test cutoff files, and
    the Gaia match. Without it a snapshot holds only what the versions in that run asked for, so a new version whose
    quick tests let a star through to the pixel tests found the snapshot short (6 Dec 2026 test run 47618269377).
    Best effort: a failure here is only logged (the run itself then asks, and a miss shows as "data missing").
    Run it with a python that has DIPLO installed (it uses that DIPLO's archive cache)."""
    import re as _re
    import lccache as lc
    from transit.paths import CAL_DIR
    sizes, radii = {15}, {60.0}
    for f in sorted(glob.glob(os.path.join(CAL_DIR, 'deep_tests_v*.yaml'))):
        txt = open(f).read()
        sizes |= {int(x) for x in _re.findall(r'^\s*cutout_size:\s*(\d+)', txt, _re.M)}
        radii |= {float(x) for x in _re.findall(r'^\s*\w*radius_arcsec:\s*([\d.]+)', txt, _re.M)}
    tics = sorted({int(j['tic']) for j in js if j['kind'] in ('planet', 'long')})
    log(f'prefetch: {len(tics)} stars, cutout sizes {sorted(sizes)}, Gaia radii {sorted(radii)}')
    bad = 0
    for tic in tics:
        calls = [('gaia_for_tic', lambda: lc.gaia_for_tic(tic))]
        calls += [(f'tesscut {s}', (lambda s=s: lc.tesscut(tic, size=s))) for s in sorted(sizes)]
        calls += [(f'gaia_cone {r:g}', (lambda r=r: lc.gaia_cone(tic, radius_arcsec=r))) for r in sorted(radii)]
        for name, call in calls:
            try:
                call()
            except Exception as e:      # best effort only
                bad += 1
                log(f'prefetch: TIC {tic} {name}: {type(e).__name__}: {str(e)[:150]}')
    for fl in ('flush_packs', 'flush_index'):
        if hasattr(lc, fl):
            getattr(lc, fl)()
    log(f'prefetch: done, {bad} look-up(s) failed')
    return bad


SNAPSHOT_MAX_AGE_DAYS = 35         # an older snapshot is replaced (the workflow refreshes it on the 1st of each month)


def ready_name(set_version):
    """The artifact a data-filling run saves last, only when every machine saved its part (trackway.yml)."""
    return f'trackway-data-ready-set{set_version}'


def part_name(i, n):
    return f'trackway-data-part-{i}-of-{n}'


def find_snapshot(ready, parts_of, now=None, max_age_days=SNAPSHOT_MAX_AGE_DAYS):
    """The newest complete saved data snapshot, or None (then the run fetches live and saves one).

    ready: the "ready" artifacts (GitHub's artifact rows: workflow_run.id, created_at, expired), any order;
    parts_of(run id): the names of that run's artifacts that have not expired. A snapshot counts only if every
    machine's part is still there and it is younger than max_age_days."""
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    for a in sorted(ready, key=lambda a: a.get('created_at') or '', reverse=True):
        if a.get('expired'):
            continue
        made = datetime.fromisoformat(a['created_at'].replace('Z', '+00:00'))
        if (now - made).total_seconds() > max_age_days * 86400:
            continue
        run = (a.get('workflow_run') or {}).get('id')
        names = set(parts_of(run)) if run else set()
        ns = {int(x.rsplit('-', 1)[1]) for x in names if x.startswith('trackway-data-part-') and '-of-' in x}
        for n in sorted(ns):
            if all(part_name(i, n) in names for i in range(n)):
                return dict(run=str(run), created_utc=a['created_at'], parts=n)
    return None


def freshen(dirs, now=None):
    """Make a saved snapshot look freshly downloaded to the archive cache (lccache), so it never re-asks an archive just
    because its copy is old: the NASA lists are re-fetched after a day and the TESS sector lists after 30 days, by
    file date and by the time stored with each packed look-up. Every file is dated now (the cache picks between copies
    of a list by their names, not their dates); every packed time is moved forward by the same amount (the newest
    becomes now), so which packed row is newest does not change. Returns (files, rows)."""
    import sqlite3
    now = time.time() if now is None else now
    files, packs = [], []
    for top in dirs:
        for dp, _, fn in os.walk(top):
            for f in fn:
                p = os.path.join(dp, f)
                files.append(p)
                if f.endswith('.sqlite'):
                    packs.append(p)
    if not files:
        return 0, 0
    rows, newest = 0, None
    for p in packs:
        try:
            c = sqlite3.connect(p)
            t = c.execute('SELECT max(ts) FROM kv').fetchone()[0]
            c.close()
        except sqlite3.Error:
            continue
        if t is not None:
            newest = t if newest is None else max(newest, t)
    for p in packs:
        if newest is None:
            break
        try:
            c = sqlite3.connect(p)
            rows += c.execute('UPDATE kv SET ts = ts + ?', (now - newest,)).rowcount
            c.commit(); c.close()
        except sqlite3.Error:
            pass
    for p in files:
        os.utime(p, (now, now))
    return len(files), rows


# ---------------------------------------------------------------------------------------------- a whole run
def summarize(rows, label, bench_version, calibration=None, data=None):
    m = dict.fromkeys(METRICS, 0)
    unmeasured = [r['id'] for r in rows if not r.get('measured')]
    missing_data = [r['id'] for r in rows if r.get('missing_data')]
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
        elif r['kind'] == 'long':
            m['long_found'] += r['found']; m['long_within'] += r['within']
        else:
            m['fakes_found'] += r['found']; m['fakes_within'] += r['within']
    out_of = dict(planets_found=sum(r['kind'] == 'planet' and r.get('expect') == 'within' for r in rows),
                  false_positives_caught=sum(r['kind'] == 'planet' and r.get('expect') == 'outside' for r in rows),
                  fakes_found=sum(r['kind'] == 'fake' for r in rows), long_found=sum(r['kind'] == 'long' for r in rows))
    out_of['planets_within'], out_of['fakes_within'] = out_of['planets_found'], out_of['fakes_found']
    out_of['long_within'] = out_of['long_found']
    if not out_of['long_found']:                 # set v1 has no long orbits: no line, not a zero
        for k in ('long_found', 'long_within'):
            m.pop(k, None); out_of.pop(k, None)
    steps = {}
    for r in rows:
        for k, v in r.get('seconds', {}).items():
            steps[k] = round(steps.get(k, 0.0) + v, 1)
    per_star = [r['seconds_total'] - sum(r['seconds'].get(k, 0) for k in LOOKUP_STEPS) for r in rows if r.get('measured')]
    return dict(label=label, version=rows[0]['version'] if rows else None, benchmark_set=bench_version,
                upside_down_stars=sum(r['kind'] == 'upside_down' for r in rows),
                trackway=TRACKWAY_VERSION, data=data or data_source(),
                metrics=m, out_of=out_of, unmeasured=unmeasured, missing_data=missing_data,
                timing=dict(median_star_seconds=round(statistics.median(per_star), 1) if per_star else None,
                            total_seconds=round(sum(r['seconds_total'] for r in rows), 1),
                            total_without_lookups=round(sum(per_star), 1), steps=steps,
                            calibration_seconds=list(calibration or []), speed_index=speed_index(calibration)),
                machine=dict(cpus=os.cpu_count(), cpu=cpu_model(), system=platform.platform(), python=platform.python_version(),
                             runner=os.environ.get('RUNNER_NAME') or os.environ.get('RUNNER_OS') or 'local'),
                when_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), stars=rows)


def run_many(pythons, bench_path, out_dir, only=None, shard=None, subset=()):
    """pythons: [(label, python executable)]. Versions take turns star by star; each star in a fresh process.
    shard: (i, n) runs only machine i's share of the stars (Trackway 4); `merge` puts the shares back together.
    subset: labels that run only the set's `speed_subset` (Trackway 5: the previous release, whose science is reused
    from its saved result)."""
    bench = _load_set(bench_path)
    speed_ids = set(bench.get('speed_subset') or [])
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
    # which runs each version was meant to do on this machine, so `merge` can tell a machine that stopped early
    planned = {label: [_job_id(j) for j in js if label not in subset or _job_id(j) in speed_ids] for label, _ in pythons}
    work = tempfile.mkdtemp(prefix='diplo-bench-')
    # Trackway 6: with the network off (scripts/offline_proxy.py), every request a star makes is logged; a star that
    # asked for anything is "data missing" (the snapshot lacks it), never quietly "not measured"
    offline_log = os.environ.get('TRACKWAY_OFFLINE_LOG')
    log_at = read_offline_log(offline_log)[1] if offline_log else 0
    for i, job in enumerate(js):
        order = pythons if i % 2 == 0 else pythons[::-1]
        for label, py in order:
            if label in subset and _job_id(job) not in speed_ids:
                continue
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
            if offline_log:
                asked, log_at = read_offline_log(offline_log, log_at)
                if asked:
                    mark_missing_data(row, asked)
            rows[label].append(row)
            cal[label].append(calibrate())
            # a partial summary after every star, so a run that is stopped (time limit, cancel) still leaves its
            # numbers so far (in partial/, which is never saved to Strata)
            os.makedirs(os.path.join(out_dir, 'partial'), exist_ok=True)
            with open(os.path.join(out_dir, 'partial', f'{label}.json'), 'w') as fh:
                json.dump(_tag(summarize(rows[label], label, bench.get('version'), cal[label]), shard,
                               planned[label]), fh, indent=1)
            print(f"[{i + 1}/{len(js)}] {label:>10} {row['id']:<28} {row['seconds_total']:7.1f} s  {row.get('result')}",
                  flush=True)
    paths = []
    for label, _ in pythons:
        s = _tag(summarize(rows[label], label, bench.get('version'), cal[label]), shard, planned[label])
        path = os.path.join(out_dir, f'{label}.json')
        with open(path, 'w') as fh:
            json.dump(s, fh, indent=1)
        paths.append(path)
    return paths


def _tag(s, shard, planned=None):
    """Which run (all its versions ran on the same machines) and which share of the stars this is."""
    if planned is not None:
        s['planned'] = list(planned)
    s['run'] = os.environ.get('GITHUB_RUN_ID') or s['when_utc']
    s['shards'] = shard[1] if shard else 1
    s['machines'] = [dict(shard=shard[0] if shard else 0, speed_index=s['timing']['speed_index'],
                          seconds=s['timing']['total_without_lookups'], **s['machine'])]
    for r in s.get('stars') or []:       # which processor each star ran on, for why_changed() after merge()
        r.setdefault('cpu', s['machine'].get('cpu'))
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
        order = {_job_id(j): k for k, j in enumerate(jobs(_load_set(SETS[first.get('benchmark_set') or 1])))}
        rows.sort(key=lambda r: order.get(r['id'], len(order)))
        if all('planned' in p for p in parts):  # since Trackway 5 each machine says what it meant to run
            want = [i for p in parts for i in p['planned']]
        else:
            want = list(order) if first.get('benchmark_set') == 1 else []
        have = {r['id'] for r in rows}
        missing = [i for i in want if i not in have]
    except Exception:
        missing = []
    for i in missing:
        kind = i.split('-')[0]
        rows.append(dict(id=i, kind=kind, tic=int(i.split('-')[1]), measured=False, result='not measured',
                         why='its machine did not finish', seconds={}, seconds_total=0.0, version=None))
    cal = [c for p in parts for c in p['timing'].get('calibration_seconds', [])]
    s = summarize(rows, first['label'], first.get('benchmark_set'), cal, first.get('data') or {'mode': 'live'})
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


def why_changed(r, s):
    """A plain reason for a changed star (0.8.1, report only). Trackway fetches from the archives, so a look-up that
    failed in one run shows as a test with no value there; that is an outage, not DIPLO. Results measured on
    different processor models can also differ in the last digits of the search (0.7.2: two upside-down stars)."""
    def gaps(row):
        return {(i, c[0]) for i, g in enumerate(row.get('signals') or []) for c in g.get('checks', [])
                if c[1] in ('unmeasured', 'info') and c[2] is None}
    if gaps(r) != gaps(s) and [g.get('P') for g in r.get('signals') or []] == [g.get('P') for g in s.get('signals') or []]:
        return ('a test has a value in one run and not the other (on live data: an archive outage; on a saved '
                'snapshot: one version ran a test the other did not)')
    ca, cb = r.get('cpu'), s.get('cpu')
    if ca and cb and ca != cb:
        return f'different processors ({ca} / {cb})'
    return 'numbers moved'


def trackway_of(r):
    """The Trackway version a result was measured with (results from before versioning are 1)."""
    return int(r.get('trackway', 1))


def compare(a, b, speed_a=None):
    """Before (a) / after (b): metric rows, timing rows, flags, and the stars whose results changed.

    speed_a (Trackway 5): the previous release's speed-subset runs from this same run. Then a is its saved full result
    (science only), and the speed rows compare speed_a with the same runs of b, timed on the same machines."""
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
            if _beyond_noise(k, x, y, n or b.get('upside_down_stars')):
                flags.append(f'science: {words} went from {x} to {y}')
            else:
                flags.append(f'science within noise: {words} went from {x} to {y}, inside its 95% range (reported, not blocking)')
    changed = [r['id'] for r, s in zip(a['stars'], b['stars']) if r['id'] == s['id'] and _fingerprint(r) != _fingerprint(s)]
    missing = sorted(set(a.get('missing_data') or []) | set(b.get('missing_data') or [])
                     | set((speed_a or {}).get('missing_data') or []))
    if missing:
        # Trackway 6: listed first so it is the gate's one line: the fix is a new snapshot, not a change to DIPLO
        flags.insert(0, f'data missing: {len(missing)} star run(s) asked for data the saved snapshot does not have '
                        f'({", ".join(missing)}); rebuild the snapshot (trackway workflow, data = refresh)')
    da, db = a.get('data') or {}, b.get('data') or {}
    if speed_a is None and da.get('snapshot') != db.get('snapshot') and (da or db):
        flags.append(f"data: the two sides ran on different data ({_data_words(da)} / {_data_words(db)}); a changed "
                     'star can come from the data, not DIPLO')
    changed_why = {r['id']: why_changed(r, s) for r, s in zip(a['stars'], b['stars']) if r['id'] in changed}
    unmeasured = sorted(set(a['unmeasured']) | set(b['unmeasured']))
    if unmeasured:
        flags.append(f'not measured: {len(unmeasured)} star run(s) ({", ".join(unmeasured)}); this comparison cannot approve a release')
    ta0, tb0 = a, b
    if speed_a is not None:             # time only the runs both versions made, side by side on the same machines
        ids = {r['id'] for r in speed_a['stars']}
        tb0 = summarize([r for r in b['stars'] if r['id'] in ids], b['label'], b.get('benchmark_set'),
                        b['timing'].get('calibration_seconds'), b.get('data'))
        tb0['run'] = b.get('run')
        ta0 = speed_a
        missing = sorted(i for i in ids if i not in {r['id'] for r in b['stars']})
        if missing or speed_a.get('unmeasured'):
            flags.append(f"not measured: speed subset incomplete ({', '.join(missing + list(speed_a.get('unmeasured') or []))})")
    ma, sa, ka = adjusted_timing(ta0)
    mb, sb, kb = adjusted_timing(tb0)
    same_machines = bool(ta0.get('run')) and ta0.get('run') == tb0.get('run')
    adjusted = bool(ka and kb) and not same_machines
    if not adjusted:                    # both raw, so the two are measured the same way
        ma, sa, mb, sb = ta0['timing']['median_star_seconds'], ta0['timing']['steps'], tb0['timing']['median_star_seconds'], tb0['timing']['steps']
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
        sa_ = {r['id']: r for r in ta0['stars'] if r.get('measured')}
        ch = []
        for r in tb0['stars']:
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
                changed_stars=changed, changed_why=changed_why, flags=flags, speed_index=(ka, kb), adjusted=adjusted,
                same_machines=same_machines, data=db)


def _data_words(d):
    """Plain words for a result's data source (Trackway 6)."""
    if not d:
        return 'the live archives (before Trackway 6)'
    if d.get('mode') == 'live':
        return 'the live archives'
    return f"saved snapshot {d.get('snapshot')}" + (f" from {d['created_utc'][:10]}" if d.get('created_utc') else '')


def _beyond_noise(k, x, y, n):
    """Set v2's lines are not at their maximum, so one star moving is ordinary noise. A worse number blocks only when it
    falls outside the 95% range of the previous one (approved by Derek, 5 Dec 2026). Lines with no count to judge by
    (and set v1's small lines) keep the old rule: any worse number blocks."""
    if not n or n < 10:
        return True
    lo, hi = wilson(x, n)
    return not (lo <= y / n <= hi)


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
    """('success' | 'failure', one line): the release gate. Blocks on a worse science number, a star not measured or
    a changed benchmark (Derek, 5 Dec 2026), and on a median time per star more than 20% slower (Derek, 5 Dec 2026,
    after the noise check showed same-run noise of about 1%). A single step slower than its budget is still only
    reported."""
    bad = [f for f in c['flags'] if f.startswith(('data missing:', 'science:', 'not measured:', 'benchmark changed:', 'speed: median time per star'))]
    if bad:
        return 'failure', bad[0][:120]
    return 'success', 'science the same or better, nothing unmeasured, median time per star within budget'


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
    why = c.get('changed_why') or {}
    lines += ['', f"Stars whose results changed: {len(c['changed_stars'])}"
              + (f" ({', '.join(x + (f': {why[x]}' if x in why else '') for x in c['changed_stars'])})"
                 if c['changed_stars'] else ' (identical results)'), '']
    lines += (['**Flags** (science, not measured and median speed flags block a release; the rest are reported):'] + [f'- {f}' for f in c['flags']]) if c['flags'] else ['No flags.']
    d = c.get('data') or {}
    if d.get('mode') == 'snapshot':
        lines += ['', f"_Data: {_data_words(d)}, with the network off: no star waited on an archive. Archive lookups "
                  '(light curves, Gaia, Kepler, NASA lists) are still left out of the time per star and the speed budgets._']
    else:
        lines += ['', '_Data: the live archives (no saved snapshot yet; this run saved one for the next run). Archive '
                  'lookups (light curves, Gaia, Kepler, NASA lists) depend on the archives and the cache, not on '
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


def strata_html(paths, dora=None):
    """Strata as a web page (index.html, for GitHub Pages): the newest release's numbers on top, then a science
    chart and a speed chart across releases, then the layers table. The data is written into the page, so it
    needs no server; the charts use Chart.js from cdnjs. `dora` (scripts/dora.py metrics) adds the delivery section."""
    rs = [r for _, g in _by_trackway(paths) for r in g]
    data = [dict(label=r['label'], when=r['when_utc'][:10], trackway=trackway_of(r), metrics=r['metrics'], out_of=r['out_of'],
                 unmeasured=len(r['unmeasured']), median=adjusted_timing(r)[0], index=adjusted_timing(r)[2],
                 total=r['timing'].get('total_without_lookups', r['timing'].get('total_without_download')),
                 steps={k: v for k, v in adjusted_timing(r)[1].items() if k not in LOOKUP_STEPS},
                 machine=r['machine'], gaps=known_gaps(r)) for r in rs]
    words = {k: w for k, (_, w) in METRICS.items()}
    better = {k: d for k, (d, _) in METRICS.items()}
    changes = {str(k): v for k, v in TRACKWAY_CHANGES.items()}
    return (STRATA_PAGE.replace('__DORA__', json.dumps(dora)).replace('__DATA__', json.dumps(data)).replace('__WORDS__', json.dumps(words))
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
.minis { display:grid; grid-template-columns:repeat(auto-fill, minmax(280px, 1fr)); gap:12px }
.mini { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:10px 12px }
.mini h3 { font-size:.9rem; font-weight:600; margin:0 0 6px; display:flex; justify-content:space-between; gap:8px }
.mini .dir { font-size:.75rem; font-weight:500; color:var(--good); white-space:nowrap } .mini .mc { height:170px }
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
  <p class="pick"><label><input type="checkbox" id="rcs"> Show release candidates (rc)</label></p>
  <h2>Science: one chart per test</h2>
  <div class="minis" id="scigrid"></div>
  <h2>Speed: one chart per step (seconds)</h2>
  <div class="minis" id="spdgrid"></div>
  <h2>Delivery: how fast a change reaches users (DORA)</h2>
  <p class="lead" id="doralead"></p>
  <div class="cards" id="doracards"></div>
  <div class="minis" id="doragrid" style="margin-top:12px"></div>
  <p class="lead" id="doranote"></p>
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
const DORA = __DORA__;
const ALL = __DATA__, W = __WORDS__, B = __BETTER__, CH = __CHANGES__;
// only results measured with the same (newest) Trackway version are drawn side by side
const TW = ALL.length ? Math.max(...ALL.map(d => d.trackway)) : 0;
const D = ALL.filter(d => d.trackway === TW), OLD = ALL.filter(d => d.trackway !== TW);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
// only the lines the newest benchmark has (set v1 had no long-orbit line)
const keys = Object.keys(W).filter(k => !D.length || D.some(d => d.metrics[k] !== undefined));
const SHORTS = { planets_found: 'planets found', planets_within: 'planets within', false_positives_caught: 'false positives caught', fakes_found: 'fakes found', fakes_within: 'fakes within', long_found: 'long orbits found', long_within: 'long orbits within' };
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
    last.gaps.map(esc).join('; ') + ' (checks that could not be measured).' : '');
}
const labels = D.map(d => d.label), pal = ['--a','--b','--c','--d','--e','--f'].map(css);
const grid = { color: css('--line') }, tick = { color: css('--muted') };
Chart.defaults.color = css('--muted'); Chart.defaults.font.family = 'system-ui, sans-serif';
const SHORT = { planets_found: 'planets found', planets_within: 'planets passing every test',
  false_positives_caught: 'false positives caught', upside_down_false_alarms: 'upside-down false alarms (fewer is better)',
  fakes_found: 'fakes found', fakes_within: 'fakes passing every test',
  long_found: 'long-orbit planets found', long_within: 'long-orbit planets passing every test' };
// one colour per release, oldest (light) to newest (dark), so the bars of a test read left to right in time
const ramp = i => `hsl(215, 70%, ${80 - 50 * (D.length < 2 ? 1 : i / (D.length - 1))}%)`;
const legend = { position: 'bottom', labels: { boxWidth: 10, font: { size: 11 } } };
// small charts, one per test and one per speed step: one bar per release, oldest (light) to newest (dark).
// Release candidates are hidden unless the switch is on. Each chart says which way is better.
const isRC = d => /rc\d*$/.test(d.label);
let charts = [];
function mini(grid, rows, title, values, better, top, whole) {
  const box = document.createElement('div'); box.className = 'mini';
  const dir = better > 0 ? '↑ higher is better' : '↓ lower is better';
  box.innerHTML = `<h3><span>${esc(title)}</span><span class="dir">${dir}</span></h3><div class="mc"><canvas></canvas></div>`;
  document.getElementById(grid).appendChild(box);
  const shade = i => `hsl(215, 70%, ${80 - 50 * (rows.length < 2 ? 1 : i / (rows.length - 1))}%)`;
  charts.push(new Chart(box.querySelector('canvas'), { type: 'bar',
    data: { labels: rows.map(d => d.label), datasets: [{ data: values, backgroundColor: rows.map((d, i) => shade(i)) }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { grid: { display: false }, ticks: { color: css('--muted'), autoSkip: true, maxRotation: 0, font: { size: 10 } } },
                y: { beginAtZero: true, max: top || undefined, grid: { color: css('--line') },
                     ticks: { color: css('--muted'), precision: whole ? 0 : undefined, font: { size: 10 } } } } } }));
}
function drawMinis() {
  charts.forEach(c => c.destroy()); charts = [];
  for (const g of ['scigrid', 'spdgrid', 'doragrid']) document.getElementById(g).innerHTML = '';
  const rows = document.getElementById('rcs').checked ? D : D.filter(d => !isRC(d));
  for (const k of keys) {
    const top = Math.max(0, ...rows.map(d => d.out_of[k] || 0));
    mini('scigrid', rows, (SHORT[k] || W[k]).replace(' (fewer is better)', '') + (top ? ` (out of ${top})` : ''),
         rows.map(d => d.metrics[k]), B[k] || -1, top || 1, true);
  }
  mini('spdgrid', rows, 'median seconds per star', rows.map(d => d.median), -1);
  const stepNames = [...new Set(rows.flatMap(d => Object.keys(d.steps)))].sort((a, b) =>
    Math.max(...rows.map(d => d.steps[b] || 0)) - Math.max(...rows.map(d => d.steps[a] || 0)));
  for (const st of stepNames) mini('spdgrid', rows, st + ' (all stars)', rows.map(d => d.steps[st] || 0), -1);
}
document.getElementById('rcs').onchange = drawMinis; drawMinis();
// DORA: the four delivery numbers (scripts/dora.py, docs/DORA.md). "Deploy" = an official release on PyPI.
function drawDora() {
  const lead = document.getElementById('doralead'), cards = document.getElementById('doracards');
  if (!DORA) { lead.textContent = 'Delivery numbers: not measured yet (the data has not been collected).'; return; }
  const fmtH = h => h === null || h === undefined ? 'n/a' : (h < 48 ? `${h.toFixed(1)} h` : `${(h / 24).toFixed(1)} days`);
  lead.innerHTML = 'DORA is the standard way to ask how well a team ships. Here a "deploy" is an official DIPLO release reaching PyPI, minor (0.7.0) and patch (0.7.1) alike. ' +
    `Counted from git, GitHub and PyPI, as of ${esc(DORA.as_of.slice(0, 16).replace('T', ' '))} UTC. ` +
    '<a href="https://github.com/derek/diplo/blob/main/docs/DORA.md">What each number means</a>.';
  const f = DORA.failure, pct = x => Math.round(100 * x) + '%';
  const card = (n, w) => `<div class="card"><div class="n">${n}</div><div class="w">${w}</div></div>`;
  cards.innerHTML =
    card(DORA.deploy.per_week === null ? 'n/a' : DORA.deploy.per_week, `official releases per week (${DORA.deploy.official} so far, plus ${DORA.deploy.candidates} release candidates)`) +
    card(fmtH(DORA.lead.median_h), `median lead time: a change merging to it being in an official release (${DORA.lead.changes} changes)`) +
    card(f.rate === null ? 'n/a' : `${pct(f.rate)} <span class="w">(${f.blocked} of ${f.attempts})</span>`, `release attempts blocked by a failed check; 95% range ${f.range ? pct(f.range[0]) + ' to ' + pct(f.range[1]) : 'n/a'}`) +
    card(fmtH(DORA.restore.median_h), `median time to restore (${DORA.restore.incidents.length} incidents)`) +
    card(`${DORA.lead.waiting.changes}`, `changes merged but not yet in an official release (oldest ${fmtH(DORA.lead.waiting.oldest_h)}; ${DORA.lead.waiting.science} of them science)`);
  const bar = (title, rows, vals, better, whole) => mini('doragrid', rows, title, vals, better, undefined, whole);
  const g = DORA.deploy.gaps.map(x => ({ label: x.label }));
  if (g.length) bar('days since the previous official release', g, DORA.deploy.gaps.map(x => x.days), -1);
  const L = DORA.lead.per_release;
  if (L.length) {
    bar('lead time to the official release, median (hours)', L, L.map(x => x.median_h), -1);
    bar('lead time to the first PyPI upload (a candidate), median (hours)', L, L.map(x => x.first_pypi_median_h), -1);
    const S = L.filter(x => x.science_median_h !== null);
    if (S.length) bar('science changes: lead time to the official release (hours)', S, S.map(x => x.science_median_h), -1);
  }
  const P = f.per_release;
  if (P.length) bar('release attempts blocked by a failed check (count)', P, P.map(x => x.blocked), -1, true);
  const I = DORA.restore.incidents;
  if (I.length) bar('time to restore, per incident (hours)', I, I.map(x => x.hours), -1);
  document.getElementById('doranote').innerHTML = '<b>Not measured, left out:</b> ' + DORA.left_out.map(esc).join('; ') + '.';
}
drawDora();
let t = '<tr><th>Version</th>' + keys.map(k => `<th title="${esc(W[k])}">${esc(W[k].split(' ').slice(0, 3).join(' '))}…</th>`).join('') + '<th>Median s/star</th><th>Not measured</th><th>Measured</th></tr>';
for (const d of [...D].reverse()) t += `<tr><td>${esc(d.label)}</td>` + keys.map(k => `<td>${d.metrics[k] === undefined ? '–' : d.metrics[k] + (d.out_of[k] ? '/' + d.out_of[k] : '')}</td>`).join('') + `<td>${Math.round(d.median)}</td><td>${d.unmeasured}</td><td>${esc(d.when)}</td></tr>`;
document.getElementById('layers').innerHTML = t;
if (TW) document.getElementById('twv').textContent = `Every result below was measured with Trackway ${TW}.`;
const olds = [...new Set(OLD.map(d => d.trackway))].sort((a, b) => b - a);
let o = '';
for (const v of olds) {
  o += `<h2>Older benchmark: Trackway ${v}</h2><p class="lead">${esc(CH[v + 1] || 'The benchmark changed after this version.')} These results are kept as they were measured, but are not compared with the ones above.</p><div class="tablewrap"><table>`;
  o += '<tr><th>Version</th>' + keys.map(k => `<th title="${esc(W[k])}">${esc(W[k].split(' ').slice(0, 3).join(' '))}…</th>`).join('') + '<th>Median s/star</th><th>Not measured</th><th>Measured</th></tr>';
  for (const d of OLD.filter(d => d.trackway === v).reverse()) o += `<tr><td>${esc(d.label)}</td>` + keys.map(k => `<td>${d.metrics[k] === undefined ? '–' : d.metrics[k] + (d.out_of[k] ? '/' + d.out_of[k] : '')}</td>`).join('') + `<td>${Math.round(d.median)}</td><td>${d.unmeasured}</td><td>${esc(d.when)}</td></tr>`;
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
    r.add_argument('--subset', action='append', default=[], metavar='LABEL',
                   help='this version runs only the set\'s speed_subset (its science comes from its saved result)')
    g = sub.add_parser('merge', help='join one version\'s results from each machine into one result file')
    g.add_argument('parts', nargs='+'); g.add_argument('--out', required=True)
    c = sub.add_parser('compare', help='before/after table of two result files')
    c.add_argument('before'); c.add_argument('after'); c.add_argument('--markdown', action='store_true')
    c.add_argument('--speed-before', help='the before version\'s speed-subset runs from this run (before = its saved result)')
    q = sub.add_parser('gate', help='release gate for two result files: prints "state|one line"; exit 1 if blocked')
    q.add_argument('before'); q.add_argument('after'); q.add_argument('--speed-before')
    nz = sub.add_parser('noise', help='speed noise: the same version run twice in one run')
    nz.add_argument('first'); nz.add_argument('second')
    fd = sub.add_parser('find-data', help='the newest complete saved data snapshot on GitHub (JSON, or "null")')
    fd.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY', 'derek/diplo'))
    pf = sub.add_parser('prefetch', help='(data refresh) fill the archive cache with what any version could ask for')
    pf.add_argument('--set', default=DEFAULT_SET); pf.add_argument('--shard')
    fr = sub.add_parser('freshen', help='make an unpacked data snapshot look freshly downloaded to the archive cache')
    fr.add_argument('dirs', nargs='+')
    h = sub.add_parser('strata', help='write the Strata history page (STRATA.md) from result files')
    h.add_argument('results', nargs='+'); h.add_argument('--out', required=True)
    h.add_argument('--html', help='also write the web page version (index.html, for GitHub Pages)')
    h.add_argument('--dora', help='delivery numbers (scripts/dora.py metrics output) to show on the web page')
    a = ap.parse_args(argv)
    if a.cmd == 'one':
        os.makedirs(a.work, exist_ok=True)
        row = run_one(json.loads(a.job), a.work)
        with open(a.out, 'w') as fh:
            json.dump(row, fh)
    elif a.cmd == 'run':
        pys = [tuple(x.split('=', 1)) for x in a.python]
        shard = tuple(int(x) for x in a.shard.split('/')) if a.shard else None
        for p in run_many(pys, a.set, a.out, a.only, shard, set(a.subset)):
            print('wrote', p)
    elif a.cmd == 'merge':
        res = merge([json.load(open(p)) for p in a.parts])
        with open(a.out, 'w') as fh:
            json.dump(res, fh, indent=1)
        print('wrote', a.out)
    elif a.cmd == 'compare':
        sp = json.load(open(a.speed_before)) if a.speed_before else None
        res = compare(json.load(open(a.before)), json.load(open(a.after)), sp)
        print(markdown(res) if a.markdown else json.dumps(res, indent=1))
    elif a.cmd == 'noise':
        print(noise_markdown(noise(json.load(open(a.first)), json.load(open(a.second)))))
    elif a.cmd == 'gate':
        sp = json.load(open(a.speed_before)) if a.speed_before else None
        state, text = gate(compare(json.load(open(a.before)), json.load(open(a.after)), sp))
        print(f'{state}|{text}')
        return 0 if state == 'success' else 1
    elif a.cmd == 'find-data':
        def gh(path):
            p = subprocess.run(['gh', 'api', path], capture_output=True, text=True)
            return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else {}
        bench = _load_set(DEFAULT_SET)
        ready = gh(f'repos/{a.repo}/actions/artifacts?name={ready_name(bench["version"])}&per_page=30').get('artifacts') or []

        def parts_of(run):
            return [x['name'] for x in gh(f'repos/{a.repo}/actions/runs/{run}/artifacts?per_page=100').get('artifacts') or []
                    if not x.get('expired')]
        print(json.dumps(find_snapshot(ready, parts_of)))
    elif a.cmd == 'prefetch':
        js = jobs(_load_set(a.set))
        if a.shard:
            js = shard_jobs(js, *(int(x) for x in a.shard.split('/')))
        prefetch(js)
    elif a.cmd == 'freshen':
        n, rows = freshen(a.dirs)
        print(f'freshened {n} files and {rows} packed look-ups')
    elif a.cmd == 'strata':
        paths = sorted(p for x in a.results for p in glob.glob(x))
        with open(a.out, 'w') as fh:
            fh.write(strata(paths))
        print('wrote', a.out)
        if a.html:
            with open(a.html, 'w') as fh:
                dora = json.load(open(a.dora)) if a.dora and os.path.exists(a.dora) else None
                fh.write(strata_html(paths, dora))
            print('wrote', a.html)


if __name__ == '__main__':
    sys.exit(main())
