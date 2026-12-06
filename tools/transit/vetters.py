"""Outside vetters, one call each: LEO-Vetter (Kunimoto et al. 2025) and TRICERATOPS (Giacalone et al.).

Both return a Check. Any exception, missing package or failed archive query is UNMEASURED.
LEO-Vetter is a second opinion, never the only vetter: it missed an injected V-shaped eclipse and a
large diluted eclipse that our own shape test caught (process guide, lesson 10).

TRICERATOPS needs two fixes in this environment, applied at call time (no edits to the package):
1. pytransit 2.12 removed `evaluate_pv`; a shim maps it to `evaluate(k, ldc, t0, p, a, i, e, w)`.
2. The ESA Gaia archive returns HTML (Nov 2026); the field-star query goes to the Heidelberg mirror.
Its FPP < 0.015 is the usual bar to *validate* a planet. Failing it does not rule a candidate out;
it means more evidence is needed (TIC 38699429.01: about 7%).
"""
import io, os, contextlib
import numpy as np

from .outcome import Check, PASS, FAIL, UNMEASURED, INFO
from . import data as _data


def leo(tic, t, f, e, P, t0, dur_d, sm, st):
    """sm: star.measure() output (or None -> TIC values); st: data.star()."""
    try:
        from leo_vetter.main import TCELightCurve
        from leo_vetter.stellar import quadratic_ldc
        from leo_vetter.thresholds import check_thresholds
        R = sm['R'] if sm else st['rad']; Re = sm['R_e'] if sm else 0.1 * st['rad']
        M = sm['M'] if sm else st['mass']; Me = sm['M_e'] if sm else 0.1 * st['mass']
        T = st.get('teff'); lg = st.get('logg')
        if not all(np.isfinite([R, M, T, lg])):
            return Check('vet.leo', UNMEASURED, None, 'no FA/FP flag', 'star parameters missing')
        u1, u2 = quadratic_ldc(float(T), float(lg))
        rho = M / R ** 3
        star = dict(tic=int(tic), rad=R, e_rad=Re, mass=M, e_mass=Me, Teff=float(T), e_Teff=150., logg=float(lg),
                    e_logg=0.1, rho=rho, e_rho=rho * np.hypot(Me / M, 3 * Re / R), u1=float(u1), u2=float(u2))
        o = np.argsort(t)
        tl = TCELightCurve(int(tic), t[o], f[o], f[o], e[o], P, t0, dur_d)
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            tl.compute_flux_metrics(star, verbose=False)
            fa = check_thresholds(tl.metrics, 'FA', verbose=False)
            fp = check_thresholds(tl.metrics, 'FP', verbose=False)
        keys = ['MES', 'N_transit', 'SHP', 'DMM', 'CHI', 'sig_pri', 'sig_sec', 'sig_oe', 'V_shape', 'Rp', 'rho']
        met = {k: float(tl.metrics[k]) for k in keys if k in tl.metrics and np.ndim(tl.metrics[k]) == 0}
        from .outcome import outage_in
        bad = outage_in(log.getvalue())
        if bad:
            return Check('vet.leo', UNMEASURED, None, 'no FA/FP flag', f'not measured: the tool\'s log says a service was down ("{bad}")')
        flagged = bool(fa) or bool(fp)
        return Check('vet.leo', FAIL if flagged else PASS, met.get('MES'), 'no FA/FP flag',
                     f"FA={bool(fa)} FP={bool(fp)}", extra=dict(metrics=met, FA=bool(fa), FP=bool(fp)))
    except Exception as ex:
        return Check('vet.leo', UNMEASURED, None, 'no FA/FP flag', f'{type(ex).__name__}: {ex}'[:300])


def _patch_triceratops():
    import pytransit
    for name in ('QuadraticModel', 'RoadRunnerModel'):
        cls = getattr(pytransit, name, None)
        if cls is not None and not hasattr(cls, 'evaluate_pv'):
            def evaluate_pv(self, pvp, ldc):
                pvp = np.atleast_2d(pvp)
                return self.evaluate(pvp[:, 0], ldc, pvp[:, 1], pvp[:, 2], pvp[:, 3], pvp[:, 4], pvp[:, 5], pvp[:, 6])
            cls.evaluate_pv = evaluate_pv
    import astroquery.gaia as aqg
    if getattr(aqg.Gaia, '_heidelberg_shim', False):
        _patch_tesscut()
        return

    class _Job:
        def __init__(self, tbl): self.tbl = tbl
        def get_results(self): return self.tbl

    class _Shim:
        _heidelberg_shim = True
        ROW_LIMIT = -1

        def launch_job(self, adql, verbose=False):
            from astropy.table import Table
            b = _data.lc.gaia_query_cached(adql)   # any Gaia copy; kept for offline replays
            if hasattr(b, 'columns'):          # lccache returns a DataFrame. Until 2026-11-27 this line called
                return _Job(Table.from_pandas(b))   # .encode() on it, the tool swallowed the error and every
            # run silently dropped the six background-star scenarios (DTP, DEB, DEBx2P, BTP, BEB, BEBx2P).
            return _Job(Table.read(io.BytesIO(b if isinstance(b, bytes) else b.encode()), format='csv'))
        launch_job_async = launch_job
    aqg.Gaia = _Shim()
    _patch_tesscut()                       # after the Gaia shim: importing the tool binds whichever Gaia is there


class _DirectTesscut:
    """Stands in for lightkurve's search result: download_all() fetches the cutout straight from MAST's TESScut service."""

    def __init__(self, target, sector):
        self.target, self.sector = target, sector

    def __len__(self):
        return 1

    def download_all(self, cutout_size=None, **kw):
        import types
        from astroquery.mast import Tesscut
        size = list(cutout_size) if cutout_size is not None else 15
        hdus = Tesscut.get_cutouts(coordinates=self.target, size=size, sector=int(self.sector))
        if not hdus:
            raise RuntimeError(f'TESScut has no cutout for sector {self.sector}')
        return [types.SimpleNamespace(hdu=hdus[0])]


class _LightkurveTesscutFallback:
    """TRICERATOPS gets each sector's TESS image with lightkurve.search_tesscut, which first asks MAST's general
    search service. When that search fails, the tool silently drops the sector, and DIPLO then got an IndexError
    (6 Dec 2026: TOI-270 sector 30, every time, on GitHub and in the cloud, while sectors 5 and 32 worked). The same
    cutout then comes straight from MAST's TESScut service (astroquery Tesscut.get_cutouts): the same images through
    another door, said in the log. Everything else is the real lightkurve module."""
    _tesscut_fallback = True

    def __init__(self, lk):
        self._lk = lk

    def __getattr__(self, name):
        return getattr(self._lk, name)

    def search_tesscut(self, target=None, sector=None, **kw):
        try:
            found = self._lk.search_tesscut(target=target, sector=sector, **kw)
            if len(found):
                return found
            why = 'found nothing'
        except Exception as ex:
            why = f'did not answer ({type(ex).__name__})'
        print(f'TESS image search for sector {sector} {why}; cutout taken from MAST TESScut directly')
        return _DirectTesscut(target, sector)


def _patch_tesscut():
    """Give TRICERATOPS the TESScut fallback above (its own module reference only; DIPLO's lightkurve is untouched)."""
    import triceratops.triceratops as tr
    if not getattr(tr.lightkurve, '_tesscut_fallback', False):
        tr.lightkurve = _LightkurveTesscutFallback(tr.lightkurve)


# What TRICERATOPS 1.1 prints when it could not get its star lists and quietly dropped scenarios.
TRICERATOPS_DEGRADED = ('TRILEGAL unavailable', 'No field-star population', 'Could not obtain a field-star population', 'will be skipped',
                        'returned no field stars', 'could not be characterized', 'raised exception. Ignoring')


class _RunSaver:
    """Saves each finished TRICERATOPS run to a file the moment it ends, and hands back the runs a lost machine had
    already finished (5 Dec 2026: on GitHub's runners every long TRICERATOPS job was lost, and all 20 runs with it).
    Off unless a folder is given (env DIPLO_TRICERATOPS_CHECKPOINT), so nothing changes by default. The file is named
    and checked by a fingerprint of everything that decides a run (star, period, depth, the light curve, the cadence,
    the neighbours dropped), so a saved run is only ever reused for the very same question. Every run is an
    independent random draw, so judging 7 saved plus 13 new runs is the same as judging 20 new runs. Only the main
    process writes: results are handed over here as they arrive from the process pool (run_many's on_done)."""

    def __init__(self, folder, key, store=None):
        import hashlib, json, tempfile
        self.path = None
        self.judged, self.raw = [], []
        self.store = store                            # ghstore: a copy that outlives the machine (DIPLO_STORE)
        if not folder and store is not None:
            folder = tempfile.mkdtemp(prefix='diplo-triceratops-checkpoints-')   # the store holds the lasting copy
        if not folder:
            return
        os.makedirs(folder, exist_ok=True)
        self._key = json.loads(json.dumps(key, sort_keys=True, default=str))
        self.path = os.path.join(folder, 'tri_' + hashlib.sha256(json.dumps(self._key, sort_keys=True).encode()).hexdigest()[:20] + '.json')
        if store is not None and not os.path.exists(self.path):    # a new machine: the lost one's saved runs
            from . import ghstore
            data = ghstore.safe_get(store, self._remote_name())
            if data:
                with open(self.path, 'wb') as fh:
                    fh.write(data)
        try:
            with open(self.path) as fh:
                d = json.load(fh)
            if d.get('key') == self._key:
                self.judged = [self._unpack(r) for r in d['judged']]
                self.raw = [self._unpack(r) for r in d['raw']]
        except (OSError, ValueError, KeyError, TypeError):
            self.judged, self.raw = [], []            # no file, or a damaged one: start again, never trust half a file

    @staticmethod
    def _pack(r):
        return [float(r[0]), float(r[1]), [float(x) for x in r[2]], r[3], r[4]]

    @staticmethod
    def _unpack(r):
        return (float(r[0]), float(r[1]), np.asarray(r[2], float), r[3], r[4])

    def _write(self):
        if not self.path:
            return
        import json
        tmp = self.path + '.tmp'
        with open(tmp, 'w') as fh:
            json.dump(dict(key=self._key, judged=[self._pack(r) for r in self.judged],
                           raw=[self._pack(r) for r in self.raw]), fh, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))
        os.replace(tmp, self.path)                    # a machine lost mid-write leaves the last good file
        if self.store is not None:
            from . import ghstore
            with open(self.path, 'rb') as fh:
                ghstore.safe_put(self.store, self._remote_name(), fh.read())

    def _remote_name(self):
        return 'triceratops/checkpoints/' + os.path.basename(self.path)

    def add_judged(self, r):
        self.judged.append(r)
        self._write()

    def set_all(self, judged, raw):
        self.judged, self.raw = list(judged), list(raw)
        self._write()


def triceratops(tic, sectors, phase, flux, flux_err, P, depth, apertures=None, ra=None, dec=None, validate_below=0.015,
                n_runs=1, nfpp_below=None, exptime=None, nsamples=None, parallel=False, inputs=None, pixel_exclusion=None,
                guard=None):
    """phase: time from mid-transit (days), flux near transit. Returns Check('fpp.triceratops').

    n_runs: calc_probs is repeated this many times on one target and the mean FPP and NFPP are judged
    (the tool's authors advise about 20; the scatter between runs is recorded). nfpp_below: validating also
    needs the mean NFPP below this (Giacalone et al. 2021: 0.001); None keeps the old FPP-only rule.
    exptime (days): the exposure time of the points given; None leaves the tool's 2-minute default.
    inputs: anything the caller wants written next to the score (which fit, which cadence ...).
    A captured log that shows the tool lost a star list, or any outage phrase, makes the result unmeasured.
    pixel_exclusion: dict(host=<pixel.host outcome>, pixels=<pixels.run details>, min_dchi2=..., match_arcsec=...,
    max_dmag=..., raw_runs=...) from deep_tests_v7. Neighbours our pixel test excluded are taken out of the tool's
    nearby-star scenarios (their required depth is set to 0 after calc_depths, so their light still dilutes the
    target) and the judged FPP/NFPP are the mean of n_runs with them out; raw_runs more runs with every
    neighbour in are recorded beside it. See pixel_drops() for when a star is dropped.
    guard: the `degenerate:` block of deep_tests_v10 (DIPLO 0.7; docs/TRICERATOPS_GUARD.md), None = off (older
    cutoff files give exactly their old results). With it on, the score is *not measured* when the tool's inputs
    were incomplete or its answer is the placeholder it gives then: see degenerate_answer()."""
    lab = f'FPP < {validate_below} validates (failing does not rule out)'
    if nfpp_below is not None:
        lab = f'FPP < {validate_below} and NFPP < {nfpp_below} validate (failing does not rule out)'
    rec = dict(depth=float(depth), P=float(P), n_points=int(len(phase)), flux_err=float(flux_err),
               sectors=[int(x) for x in sectors], n_runs=int(n_runs), parallel=bool(parallel),
               exptime_days=None if exptime is None else float(exptime), nsamples=nsamples, **(inputs or {}))
    log = io.StringIO()
    import hashlib
    from . import ghstore
    saver = _RunSaver(os.environ.get('DIPLO_TRICERATOPS_CHECKPOINT'), store=ghstore.backend(), key=dict(
        tic=int(tic), sectors=[int(x) for x in sectors], P=float(P), depth=float(depth), flux_err=float(flux_err),
        exptime=None if exptime is None else float(exptime), nsamples=nsamples, validate=[validate_below, nfpp_below],
        lc=hashlib.sha256(np.asarray(phase, float).tobytes() + np.asarray(flux, float).tobytes()).hexdigest(),
        px=None if pixel_exclusion is None else hashlib.sha256(repr(sorted((k, repr(v)) for k, v in pixel_exclusion.items())).encode()).hexdigest(),
        apertures=None if apertures is None else hashlib.sha256(repr([np.asarray(x).tolist() for x in apertures]).encode()).hexdigest()))
    try:
        if int(n_runs) < 1:
            raise ValueError('n_runs must be at least 1')
        with contextlib.redirect_stdout(io.StringIO()):     # display only: on import astroquery.gaia prints the
            _patch_triceratops()                          # Gaia archive's status page (a whole HTML page in
            import triceratops.triceratops as tr          # outages), and _patch_triceratops is its first import
        kw = {}
        if exptime is not None:
            kw['exptime'] = float(exptime)
        if nsamples is not None:
            kw['nsamples'] = int(nsamples)
        from .progress import note
        with contextlib.redirect_stdout(log):
            note('finding nearby stars in Gaia', step='triceratops')
            T, rec['setup'] = triceratops_target(tr, int(tic), sectors, search_radius=10)
            got = getattr(T, 'pix_coords', None)
            if got is not None and len(got) < len(sectors):     # a sector's TESS image could not be had at all
                return Check('fpp.triceratops', UNMEASURED, None, lab,
                             f'not measured: TRICERATOPS got TESS images for only {len(got)} of the '
                             f'{len(sectors)} sectors {list(map(int, sectors))}', extra=dict(inputs=rec))
            if apertures is None:
                apertures = []
                for i in range(len(sectors)):
                    tx, ty = T.pix_coords[i][0]
                    cx, cy = int(np.floor(tx + 0.5)), int(np.floor(ty + 0.5))
                    apertures.append(np.array([[cx + dx, cy + dy] for dx in range(-2, 3) for dy in range(-2, 3)
                                               if np.hypot(cx + dx - tx, cy + dy - ty) < 1.5]))
            if guard and guard.get('require_star'):     # deep_tests_v10 on: no score without the star's own numbers
                missing = missing_star_inputs(T.stars, guard['require_star'])
                if missing:
                    return Check('fpp.triceratops', UNMEASURED, None, lab,
                                 'not measured: TRICERATOPS has no ' + ', '.join(missing) + ' for the star (the TESS '
                                 'catalogue leaves it blank), and without it the tool only returns a placeholder answer '
                                 'with every scenario equally likely', extra=dict(inputs=rec, missing_star_inputs=missing))
            note('measuring how much light each nearby star adds', step='triceratops')
            T.calc_depths(tdepth=float(depth), all_ap_pixels=apertures)
            args = dict(time=np.asarray(phase), flux_0=np.asarray(flux), flux_err_0=float(flux_err), P_orb=float(P),
                        parallel=bool(parallel), **kw)
            workers = triceratops_workers()
            more, drop, raw_n = {}, [], 0
            if pixel_exclusion is not None:
                px = pixel_exclusion
                drop, more['pixel_exclusion'] = pixel_drops(T.stars, px.get('pixels'), px.get('host'), px['min_dchi2'],
                                                            px.get('match_arcsec', 2.0), px.get('max_dmag', 0.5))
                if drop:
                    raw_n = int(px.get('raw_runs', 0))
            have_raw = saver.raw if drop and len(saver.raw) >= raw_n else []       # runs a lost machine had finished
            have = saver.judged[:int(n_runs)]
            need, need_raw = int(n_runs) - len(have), 0 if have_raw else raw_n
            if have or have_raw:
                note(f'{len(have)} judged and {len(have_raw)} other runs were saved by an earlier attempt', step='triceratops')
            fan = _start_helpers(T, tic, sectors, depth, apertures, drop, need_raw, need, args) if need else None
            if drop:
                before = fan.copy_of(T) if fan else None
                raw = list(have_raw[:raw_n])
                for r in raw:
                    print(r[4], end='')
                raw += run_many(T, args, fan.mine(need_raw) if fan else need_raw, workers, label='run with every neighbour in')
                T.stars.loc[T.stars['ID'].astype(str).isin(drop), 'tdepth'] = 0.0
            for r in have:
                print(r[4], end='')
            judged = run_many(T, args, fan.mine(need) if fan else need, workers, on_done=saver.add_judged)
            if fan:
                got = fan.collect()
                if drop:
                    raw = raw[:len(have_raw)] + fan.complete(raw[len(have_raw):], got.get('raw', []), need_raw, lambda k: run_many(before, args, k, workers))
                judged = fan.complete(judged, got.get('judged', []), need, lambda k: run_many(T, args, k, workers))
                rec['helpers'] = fan.record()
            judged = have + judged
            saver.set_all(judged, raw if drop else [])
            if drop:
                more['pixel_exclusion']['raw_runs'] = [r[:2] for r in raw]
            runs = [r[:2] for r in judged]
            probs = [r[2] for r in judged]     # only the judged runs are checked for a placeholder answer
            rec['workers'] = workers
        if more.get('pixel_exclusion', {}).get('dropped'):
            lab += '; neighbours the pixel test excluded are left out'
        return _triceratops_result(runs, log.getvalue(), validate_below, nfpp_below, lab, rec, judged[-1][3],
                                   more=more, guard=guard, probs=probs)
    except Exception as ex:
        from .outcome import outage_in
        bad = outage_in(log.getvalue())     # e.g. ESA's Gaia archive answering "Archive down for maintenance"
        why = f'not measured: an archive the tool needs was down ("{bad}"); ' if bad else ''
        return Check('fpp.triceratops', UNMEASURED, None, lab, (why + f'{type(ex).__name__}: {ex}')[:300], extra=dict(inputs=rec))


# ---- Speed (DIPLO 0.7.1; ROADMAP "Speed work", batch 2). Neither changes a result: --------------------------------
# * The tool's star setup (TIC neighbours from MAST, TESScut images, the Gaia field-star list) is saved once per star
#   in the shared cache and replayed, so a re-score skips 1 to 5 minutes of look-ups and release checks can run with
#   the network off (it was the last thing they fetched live: diplo #70).
# * The runs (20 judged + 5 with every neighbour in) are independent random draws, so they run side by side in
#   separate processes, each on one core. One run already used every core for its slowest part, but about a quarter
#   of a run is single-core; on 4 cores, 4 runs took 301 s instead of 423 s (Ember-sized light curve, 5 Dec 2026).

_SETUP_FAIL = TRICERATOPS_DEGRADED + ('Gaia DR3 query failed',)


def _setup_path(tic, sectors, search_radius):
    import triceratops as _t
    from importlib.metadata import version
    ver = getattr(_t, '__version__', None) or version('triceratops')
    s = '-'.join(str(int(x)) for x in sectors)
    return _data.lc._p('triceratops', 'setup', f'{int(tic)}_s{s}_r{int(search_radius)}_tri{ver}.pkl')


def triceratops_target(tr, tic, sectors, search_radius=10):
    """The tool's target object for this star and these sectors, from the saved copy when there is one: (target,
    where it came from). A fresh setup is saved only when it is complete (its field-star list was found and the log
    shows no lost star list), so a failed look-up is never replayed. DIPLO_TRICERATOPS_SETUP_CACHE=0 turns it off."""
    import pickle, sys
    use = os.environ.get('DIPLO_TRICERATOPS_SETUP_CACHE', '1') != '0'
    path = None
    if use:
        try:
            path = _setup_path(tic, sectors, search_radius)
            if os.path.exists(path):
                with open(path, 'rb') as f:
                    saved = pickle.load(f)
                T = saved['target']
                if saved.get('background') is not None:     # the tool reads its field-star list from a file
                    import tempfile
                    d = tempfile.mkdtemp(prefix='diplo-triceratops-')
                    T.trilegal_fname = os.path.join(d, f'{int(tic)}_gaia_background.csv')
                    with open(T.trilegal_fname, 'wb') as f:
                        f.write(saved['background'])
                print(saved.get('log', ''), end='')     # what the setup printed, so the captured log is the same
                return T, 'saved copy'
        except Exception as ex:                     # unreadable or from another pandas: set up afresh
            print(f'TRICERATOPS saved setup not used ({type(ex).__name__}: {ex})', file=sys.stderr)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            T = tr.target(ID=int(tic), sectors=np.array(sectors), search_radius=search_radius)
    finally:
        print(out.getvalue(), end='')               # into the caller's captured log, as before (outages included)
    if path is not None:
        from .outcome import outage_in
        bg = getattr(T, 'trilegal_fname', None)
        if isinstance(bg, str) and os.path.exists(bg) and not outage_in(out.getvalue(), extra=_SETUP_FAIL):
            try:
                with open(bg, 'rb') as f:
                    blob = pickle.dumps(dict(target=T, background=f.read(), log=out.getvalue(), saved_utc=_data.lc._now()))
                _data.lc._atomic_write(path, blob)
            except Exception as ex:
                print(f'TRICERATOPS setup not saved ({type(ex).__name__}: {ex})', file=sys.stderr)
    return T, 'archives'


def triceratops_workers():
    """How many runs go side by side: DIPLO_TRICERATOPS_WORKERS if set, else the cores this job may use
    (NUMBA_NUM_THREADS when the caller limited it, else every core)."""
    for k in ('DIPLO_TRICERATOPS_WORKERS', 'NUMBA_NUM_THREADS'):
        v = os.environ.get(k)
        if v:
            return max(1, int(v))
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except AttributeError:
        return max(1, os.cpu_count() or 1)


def _one_run(T, args):
    """One calc_probs on target T: (FPP, NFPP, scenario probabilities, top five rows, printed log)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        T.calc_probs(**args)
    top = T.probs.sort_values('prob', ascending=False).head(5)[['ID', 'scenario', 'prob']].values.tolist()
    return float(T.FPP), float(T.NFPP), np.asarray(T.probs['prob'], float).copy(), top, out.getvalue()


def _child_run(blob, args):
    import pickle
    with contextlib.redirect_stdout(io.StringIO()):
        _patch_triceratops()
    return _one_run(pickle.loads(blob), args)


def _can_start_processes():
    """False inside a run process (no pools inside pools) and in a script whose top level is being re-run by a
    starting process (Python's 'spawn' start re-imports the main script; without an `if __name__ == '__main__':`
    guard it would start TRICERATOPS again). Then the runs simply go one after another."""
    import multiprocessing as mp
    if mp.current_process().name != 'MainProcess':
        return False
    try:
        from multiprocessing import spawn
        return not getattr(spawn, '_inheriting', False) and not getattr(mp.current_process(), '_inheriting', False)
    except Exception:
        return True


def run_many(T, args, n, workers, label='run', on_done=None):
    """n independent calc_probs runs on target T, in order: [(FPP, NFPP, probs, top, log)]. Each log is printed
    into the caller's captured log in run order, exactly as when the runs went one after another.
    on_done: called in this process with each run's result the moment it arrives (not in run order when side by side),
    so a caller can save it; the returned list is the same with or without it."""
    from .progress import note
    n = int(n)
    if n <= 0:
        return []
    workers = min(int(workers), n)
    if workers > 1 and not _can_start_processes():
        workers = 1
    if workers <= 1:
        out = []
        for k in range(n):
            so_far = f' (FPP so far {100 * np.mean([r[0] for r in out]):.2g}%)' if out else ''
            note(f'{label} {k + 1} of {n}{so_far}', done=k / n, step='triceratops')
            out.append(_one_run(T, args))
            if on_done:
                on_done(out[-1])
            print(out[-1][4], end='')
        return out
    import pickle, multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    try:
        blob = pickle.dumps(T)
    except Exception:                               # a target that cannot be copied: one after another, as before
        return run_many(T, args, n, 1, label, on_done)
    before = os.environ.get('NUMBA_NUM_THREADS')
    os.environ['NUMBA_NUM_THREADS'] = '1'           # one core per run; the children read it when they start
    try:
        ctx = mp.get_context(os.environ.get('DIPLO_MP_START', 'spawn'))
        note(f'{n} {label}s, {workers} side by side', done=0, step='triceratops')
        got = {}
        try:
            with ProcessPoolExecutor(workers, mp_context=ctx) as ex:
                futs = {ex.submit(_child_run, blob, args): k for k in range(n)}
                for fut in as_completed(futs):
                    got[futs[fut]] = fut.result()
                    if on_done:
                        on_done(got[futs[fut]])
                    note(f'{len(got)} of {n} {label}s done', done=len(got) / n, step='triceratops')
        except BrokenProcessPool:                   # a run process could not start or was killed (memory):
            got = None                              # the runs go one after another instead
    finally:
        if before is None:
            os.environ.pop('NUMBA_NUM_THREADS', None)
        else:
            os.environ['NUMBA_NUM_THREADS'] = before
    if got is None:
        return run_many(T, args, n, 1, label, on_done)
    out = [got[k] for k in range(n)]
    for r in out:
        print(r[4], end='')
    return out


class _Helpers:
    """One score's runs shared with helper machines (fanout.py); every run they do not deliver is run here."""

    def __init__(self, remote, helpers, sp, handle):
        self.remote, self.helpers, self.sp, self.handle = remote, helpers, sp, handle
        self.delivered, self.answers, self.refused, self.setups = {}, 0, {}, {}

    def mine(self, n):
        from . import fanout
        return fanout.shares(n, self.helpers + 1)[self.helpers]

    @staticmethod
    def copy_of(T):
        import pickle
        return pickle.loads(pickle.dumps(T))

    def collect(self):
        import time
        from . import fanout
        wait = 60 * float(os.environ.get('DIPLO_TRICERATOPS_HELPER_WAIT_MIN', '30'))
        answers = self.remote.collect(self.handle, self.handle['started'] + wait)
        if not answers:
            self.remote.cancel(self.handle)
        got = {}
        for a in answers:
            use = fanout.usable(a, self.sp)
            self.answers += bool(use)
            if a is not None and not use:               # why an answer was not used, for the record
                why = 'error' if a.get('error') else 'different setup'
                self.refused[why] = self.refused.get(why, 0) + 1
            if a is not None:
                self.setups[a.get('setup') or 'own'] = self.setups.get(a.get('setup') or 'own', 0) + 1
            for lab, runs in use.items():
                got.setdefault(lab, []).extend(runs)
        return got

    def complete(self, local, remote, n, run_here):
        """The local runs, then the helpers' (at most what was asked), then any still missing run here."""
        out = list(local) + list(remote)[:max(0, n - len(local))]
        self.delivered[len(self.delivered)] = len(out) - len(local)
        for r in out[len(local):]:          # the helpers' printed logs join the captured log, in run order
            print(r[4], end='')
        if len(out) < n:
            out += run_here(n - len(out))   # (run_many prints its own)
        return out

    def record(self):
        return dict(service=type(self.remote).__name__.lower(), helpers=self.helpers, answered=self.answers,
                    runs_from_helpers=sum(self.delivered.values()), run=self.handle.get('run'),
                    refused=self.refused, setups=self.setups, setup_shared=bool(self.sp.get('setup')))


def _start_helpers(T, tic, sectors, depth, apertures, drop, raw_n, n_runs, args):
    """Hand part of the runs to helper machines when DIPLO_TRICERATOPS_FANOUT names a service; else None."""
    import sys
    from . import fanout
    remote, helpers = fanout.backend()
    if remote is None or raw_n + n_runs < 2:
        return None
    try:
        after = _Helpers.copy_of(T)
        if drop:
            after.stars.loc[after.stars['ID'].astype(str).isin(drop), 'tdepth'] = 0.0
        phases = ([('raw', raw_n, [], fanout.fingerprint(T))] if raw_n else []) + \
                 [('judged', n_runs, list(drop), fanout.fingerprint(after))]
        from . import ghstore
        sp = fanout.spec(tic, sectors, 10, depth, apertures, phases, args,
                         setup=fanout.share_setup(T, ghstore.backend()))
        return _Helpers(remote, helpers, sp, remote.start(fanout.pack(sp), helpers))
    except Exception as ex:                         # no helpers: every run here, as before
        print(f'TRICERATOPS helpers not started ({type(ex).__name__}: {ex})', file=sys.stderr)
        return None


def missing_star_inputs(stars, need):
    """Which of the target's own numbers (row 0 of the tool's star table) TRICERATOPS lacks. Without them its
    calc_probs prints "Insufficient information to validate", skips every scenario and leaves them all equally likely
    (Mimic TOI-2265.01, Sidecar TOI-2670.01). Mass and radius must be positive; every column must be finite."""
    out = []
    for col in need:
        try:
            v = float(stars[col].values[0])
        except (KeyError, IndexError, TypeError, ValueError):
            v = float('nan')
        if not np.isfinite(v) or (col in ('mass', 'rad') and v <= 0):
            out.append({'mass': 'stellar mass', 'rad': 'stellar radius', 'Teff': 'temperature', 'plx': 'parallax'}.get(col, col))
    return out


# What TRICERATOPS prints when the target's own mass, radius, temperature or parallax is missing; it then returns
# a placeholder answer instead of stopping.
TRICERATOPS_NO_INPUT = ('Insufficient information to validate',)


def degenerate_answer(log, runs, probs, guard):
    """Why the tool's answer is a placeholder rather than a measurement, or None. guard: deep_tests_v10 `degenerate:`.
      - the log says the target's inputs were missing (the tool skips every scenario and carries on);
      - uniform_scenarios: every scenario came out equally likely (all spread below rel_tol of their mean);
      - identical_runs: two or more runs gave exactly the same scenario probabilities. Each run draws fresh random
        samples, so real runs always differ (every multi-run score stored in Transit Trials did, 3 Dec 2026), except
        when one scenario takes all the probability and the rest round to exactly 0."""
    for phrase in TRICERATOPS_NO_INPUT:
        if phrase.lower() in (log or '').lower():
            return f'the tool\'s log says the star\'s own numbers were missing ("{phrase}")'
    tol = float(guard.get('rel_tol', 1e-9))
    if guard.get('uniform_scenarios') and probs:
        p = np.asarray(probs[-1], float)
        if len(p) > 1 and np.all(np.isfinite(p)) and np.ptp(p) <= tol * max(abs(float(np.mean(p))), 1e-300):
            return f'every one of its {len(p)} scenarios came out equally likely (1 in {len(p)}), the answer it gives with no real input'
    if guard.get('identical_runs') and len(runs) > 1:
        same = all(r == runs[0] for r in runs)
        if same and probs and len(probs) == len(runs):      # and, when kept, the same probability for every scenario
            same = all(len(q) == len(probs[0]) and np.array_equal(q, probs[0]) for q in probs)
        # Exception: when one scenario takes all of the probability (every other one rounds to exactly 0), random
        # sampling cannot show in the answer, so identical runs prove nothing there.
        certain = (float(np.max(probs[-1])) == 1.0) if probs else (runs[0][0] in (0.0, 1.0))
        if same and not certain:
            return f'all {len(runs)} runs gave exactly the same answer, which random sampling never does'
    return None


def _triceratops_result(runs, log, validate_below, nfpp_below, lab, rec, top, more=None, guard=None, probs=None):
    """Turn the per-run (FPP, NFPP) pairs and the captured log into one Check. Split out so tests can reach it.
    more: extra fields to keep (the pixel_exclusion record), whatever the outcome. guard/probs: deep_tests_v10's
    placeholder-answer check and each judged run's scenario probabilities (None = off, the old behaviour)."""
    from .outcome import outage_in
    more = dict(more or {})
    bad = outage_in(log, extra=TRICERATOPS_DEGRADED)
    if bad:
        return Check('fpp.triceratops', UNMEASURED, None, lab,
                     f'not measured: the tool\'s log says a service was down or a star list was missing ("{bad}")',
                     extra=dict(inputs=rec, runs=runs, log_tail=log[-400:], **more))
    a = np.array(runs, float).reshape(-1, 2)
    if not len(a) or not np.all(np.isfinite(a)):
        return Check('fpp.triceratops', UNMEASURED, None, lab, 'FPP or NFPP not finite', extra=dict(inputs=rec, runs=runs, **more))
    if guard:
        deg = degenerate_answer(log, runs, probs or [], guard)
        if deg:
            return Check('fpp.triceratops', UNMEASURED, None, lab,
                         f'not measured: {deg} (FPP {a[:, 0].mean():.3g}, NFPP {a[:, 1].mean():.2g} is not a score)',
                         extra=dict(inputs=rec, runs=runs, top=top, degenerate=deg, log_tail=log[-400:], **more))
    fpp, nfpp = float(a[:, 0].mean()), float(a[:, 1].mean())
    sd = lambda v: float(np.std(v, ddof=1)) if len(v) > 1 else None
    good = fpp < validate_below and (nfpp_below is None or nfpp < nfpp_below)
    why = f'NFPP {nfpp:.2g}'
    if len(a) > 1:
        why = (f'mean of {len(a)} runs: FPP {fpp:.3g} (range {a[:, 0].min():.3g} to {a[:, 0].max():.3g}), '
               f'NFPP {nfpp:.2g} (range {a[:, 1].min():.2g} to {a[:, 1].max():.2g})')
    pe = more.get('pixel_exclusion')
    if pe:
        if pe.get('dropped'):
            why += f"; {len(pe['dropped'])} neighbour(s) the pixel test excluded left out"
            r = np.array(pe.get('raw_runs') or [], float).reshape(-1, 2)
            if len(r) and np.all(np.isfinite(r)):
                pe['raw_FPP'], pe['raw_NFPP'] = float(r[:, 0].mean()), float(r[:, 1].mean())
                why += f" (with every neighbour in: FPP {pe['raw_FPP']:.3g}, NFPP {pe['raw_NFPP']:.2g}, {len(r)} runs)"
        else:
            why += f"; no neighbour left out ({pe.get('reason')})"
    if not good:
        need = f'< {validate_below}' + ('' if nfpp_below is None else f' and NFPP < {nfpp_below}')
        why += f'; not validated (needs {need}); not a rejection'
    return Check('fpp.triceratops', PASS if good else INFO, fpp, lab, why,
                 extra=dict(NFPP=nfpp, top=top, runs=runs, FPP_sd=sd(a[:, 0]), NFPP_sd=sd(a[:, 1]),
                            FPP_range=[float(a[:, 0].min()), float(a[:, 0].max())],
                            NFPP_range=[float(a[:, 1].min()), float(a[:, 1].max())], inputs=rec, **more))


def _sep_arcsec(ra1, de1, ra2, de2):
    d1, d2 = np.radians(de1), np.radians(de2)
    a = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin(np.radians(ra2 - ra1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))) * 3600


def _at_epoch(r, years):
    """Gaia DR3 position (epoch 2016.0) moved by `years` with its proper motion; no motion known = not moved."""
    ra, de = float(r['ra']), float(r['dec'])
    pmra, pmde = r.get('pmra'), r.get('pmdec')
    if pmra is None or pmde is None or not np.isfinite(pmra) or not np.isfinite(pmde):
        return ra, de
    return (ra + pmra * years / 3.6e6 / max(np.cos(np.radians(de)), 1e-6), de + pmde * years / 3.6e6)


def pixel_drops(stars, pix, host, min_dchi2, match_arcsec=2.0, max_dmag=0.5, tic_epoch=2000.0):
    """Which of TRICERATOPS's nearby stars our pixel test has excluded as the dip's source.

    stars: the tool's T.stars after calc_depths (row 0 = target; TIC positions at epoch 2000.0, GAIAmag = DR2 G).
    pix: pixels.run details; host: the pixel.host outcome. Returns (TIC IDs to drop as str, record).
    A star is dropped only if all of these hold, otherwise it stays in (the tool's own judgement):
      - pixel.host PASSED (the dip is on the target and the planted control dip came back on the target);
      - the star is one the pixel test fitted as the sole source (pixels' inside_limit list) and fitted worse than
        the target by more than min_dchi2 (stricter than the test's own 9, so a borderline star stays in);
      - it is the same star: the Gaia DR3 position moved back to 2000.0 lies within match_arcsec of the TIC
        position, the two are each other's nearest match, and G agrees with the TIC's GAIAmag within max_dmag;
      - the tool would otherwise consider it (required depth > 0, i.e. bright enough to make the dip)."""
    rec = dict(applied=False, min_dchi2=float(min_dchi2), match_arcsec=float(match_arcsec), max_dmag=float(max_dmag),
               dropped=[], kept=[])
    if host != PASS:
        rec['reason'] = f'pixel test outcome is {host!r}, not pass'
        return [], rec
    gl = [g for g in (pix or {}).get('inside_limit', []) if g.get('ra') is not None and g.get('dec') is not None]
    if not gl:
        rec['reason'] = 'the pixel test lists no neighbour with a position'
        return [], rec
    yrs = tic_epoch - 2016.0
    gpos = np.array([_at_epoch(g, yrs) for g in gl])
    cand = stars.iloc[1:]
    cand = cand[cand['tdepth'] > 0] if 'tdepth' in cand else cand
    if not len(cand):
        rec['reason'] = 'the tool considers no neighbour'
        return [], rec
    tra, tde = cand['ra'].astype(float).values, cand['dec'].astype(float).values
    D = _sep_arcsec(gpos[:, 0][:, None], gpos[:, 1][:, None], tra[None, :], tde[None, :])   # gaia x tic
    drop = []
    for j, (_, row) in enumerate(cand.iterrows()):
        tid = str(row['ID'])
        i = int(np.argmin(D[:, j]))
        g = gl[i]
        gm = row.get('GAIAmag')
        info = dict(tic=tid, gaia=int(g['source_id']), match_arcsec=round(float(D[i, j]), 2), G=g.get('G'),
                    tic_G=None if gm is None or not np.isfinite(gm) else float(gm), sep=g.get('sep'),
                    dchi2_vs_target=float(g['dchi2_vs_target']), tdepth=float(row.get('tdepth', np.nan)))
        if D[i, j] > match_arcsec or int(np.argmin(D[i, :])) != j:
            continue                               # the pixel test never looked at this star: not ours to judge
        if info['tic_G'] is None or g.get('G') is None or abs(info['tic_G'] - float(g['G'])) > max_dmag:
            rec['kept'].append(dict(info, why='brightness does not match'))
        elif info['dchi2_vs_target'] > min_dchi2:
            drop.append(tid); rec['dropped'].append(info)
        else:
            rec['kept'].append(dict(info, why=f'pixel fit only {info["dchi2_vs_target"]:.1f} worse than the target'))
    rec['applied'] = bool(drop)
    rec['reason'] = f'{len(drop)} dropped' if drop else 'no excluded neighbour matched a star the tool considers'
    return drop, rec
