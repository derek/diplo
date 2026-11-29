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
        return

    class _Job:
        def __init__(self, tbl): self.tbl = tbl
        def get_results(self): return self.tbl

    class _Shim:
        _heidelberg_shim = True
        ROW_LIMIT = -1

        def launch_job(self, adql, verbose=False):
            from astropy.table import Table
            b = _data.lc._tap_csv(_data.lc.GAIA_TAP, adql)
            if hasattr(b, 'columns'):          # lccache returns a DataFrame. Until 2026-11-27 this line called
                return _Job(Table.from_pandas(b))   # .encode() on it, the tool swallowed the error and every
            # run silently dropped the six background-star scenarios (DTP, DEB, DEBx2P, BTP, BEB, BEBx2P).
            return _Job(Table.read(io.BytesIO(b if isinstance(b, bytes) else b.encode()), format='csv'))
        launch_job_async = launch_job
    aqg.Gaia = _Shim()


# What TRICERATOPS 1.1 prints when it could not get its star lists and quietly dropped scenarios.
TRICERATOPS_DEGRADED = ('TRILEGAL unavailable', 'No field-star population', 'Could not obtain a field-star population', 'will be skipped',
                        'returned no field stars', 'could not be characterized', 'raised exception. Ignoring')


def triceratops(tic, sectors, phase, flux, flux_err, P, depth, apertures=None, ra=None, dec=None, validate_below=0.015,
                n_runs=1, nfpp_below=None, exptime=None, nsamples=None, parallel=False, inputs=None):
    """phase: time from mid-transit (days), flux near transit. Returns Check('fpp.triceratops').

    n_runs: calc_probs is repeated this many times on one target and the mean FPP and NFPP are judged
    (the tool's authors advise about 20; the scatter between runs is recorded). nfpp_below: validating also
    needs the mean NFPP below this (Giacalone et al. 2021: 0.001); None keeps the old FPP-only rule.
    exptime (days): the exposure time of the points given; None leaves the tool's 2-minute default.
    inputs: anything the caller wants written next to the score (which fit, which cadence ...).
    A captured log that shows the tool lost a star list, or any outage phrase, makes the result unmeasured."""
    lab = f'FPP < {validate_below} validates (failing does not rule out)'
    if nfpp_below is not None:
        lab = f'FPP < {validate_below} and NFPP < {nfpp_below} validate (failing does not rule out)'
    rec = dict(depth=float(depth), P=float(P), n_points=int(len(phase)), flux_err=float(flux_err),
               sectors=[int(x) for x in sectors], n_runs=int(n_runs), parallel=bool(parallel),
               exptime_days=None if exptime is None else float(exptime), nsamples=nsamples, **(inputs or {}))
    log = io.StringIO()
    try:
        if int(n_runs) < 1:
            raise ValueError('n_runs must be at least 1')
        _patch_triceratops()
        with contextlib.redirect_stdout(io.StringIO()):     # display only: on import astroquery prints the Gaia
            import triceratops.triceratops as tr          # archive's status page (a whole HTML page in outages)
        kw = {}
        if exptime is not None:
            kw['exptime'] = float(exptime)
        if nsamples is not None:
            kw['nsamples'] = int(nsamples)
        runs = []
        from .progress import note
        with contextlib.redirect_stdout(log):
            note('finding nearby stars in Gaia', step='triceratops')
            T = tr.target(ID=int(tic), sectors=np.array(sectors), search_radius=10)
            if apertures is None:
                apertures = []
                for i in range(len(sectors)):
                    tx, ty = T.pix_coords[i][0]
                    cx, cy = int(np.floor(tx + 0.5)), int(np.floor(ty + 0.5))
                    apertures.append(np.array([[cx + dx, cy + dy] for dx in range(-2, 3) for dy in range(-2, 3)
                                               if np.hypot(cx + dx - tx, cy + dy - ty) < 1.5]))
            note('measuring how much light each nearby star adds', step='triceratops')
            T.calc_depths(tdepth=float(depth), all_ap_pixels=apertures)
            for k in range(int(n_runs)):
                so_far = f' (FPP so far {100 * np.mean([r[0] for r in runs]):.2g}%)' if runs else ''
                note(f'run {k + 1} of {int(n_runs)}{so_far}', done=k / int(n_runs), step='triceratops')
                T.calc_probs(time=np.asarray(phase), flux_0=np.asarray(flux), flux_err_0=float(flux_err), P_orb=float(P),
                             parallel=bool(parallel), **kw)
                runs.append((float(T.FPP), float(T.NFPP)))
        return _triceratops_result(runs, log.getvalue(), validate_below, nfpp_below, lab, rec,
                                   T.probs.sort_values('prob', ascending=False).head(5)[['ID', 'scenario', 'prob']].values.tolist())
    except Exception as ex:
        from .outcome import outage_in
        bad = outage_in(log.getvalue())     # e.g. ESA's Gaia archive answering "Archive down for maintenance"
        why = f'not measured: an archive the tool needs was down ("{bad}"); ' if bad else ''
        return Check('fpp.triceratops', UNMEASURED, None, lab, (why + f'{type(ex).__name__}: {ex}')[:300], extra=dict(inputs=rec))


def _triceratops_result(runs, log, validate_below, nfpp_below, lab, rec, top):
    """Turn the per-run (FPP, NFPP) pairs and the captured log into one Check. Split out so tests can reach it."""
    from .outcome import outage_in
    bad = outage_in(log, extra=TRICERATOPS_DEGRADED)
    if bad:
        return Check('fpp.triceratops', UNMEASURED, None, lab,
                     f'not measured: the tool\'s log says a service was down or a star list was missing ("{bad}")',
                     extra=dict(inputs=rec, runs=runs, log_tail=log[-400:]))
    a = np.array(runs, float).reshape(-1, 2)
    if not len(a) or not np.all(np.isfinite(a)):
        return Check('fpp.triceratops', UNMEASURED, None, lab, 'FPP or NFPP not finite', extra=dict(inputs=rec, runs=runs))
    fpp, nfpp = float(a[:, 0].mean()), float(a[:, 1].mean())
    sd = lambda v: float(np.std(v, ddof=1)) if len(v) > 1 else None
    good = fpp < validate_below and (nfpp_below is None or nfpp < nfpp_below)
    why = f'NFPP {nfpp:.2g}'
    if len(a) > 1:
        why = (f'mean of {len(a)} runs: FPP {fpp:.3g} (range {a[:, 0].min():.3g} to {a[:, 0].max():.3g}), '
               f'NFPP {nfpp:.2g} (range {a[:, 1].min():.2g} to {a[:, 1].max():.2g})')
    if not good:
        need = f'< {validate_below}' + ('' if nfpp_below is None else f' and NFPP < {nfpp_below}')
        why += f'; not validated (needs {need}); not a rejection'
    return Check('fpp.triceratops', PASS if good else INFO, fpp, lab, why,
                 extra=dict(NFPP=nfpp, top=top, runs=runs, FPP_sd=sd(a[:, 0]), NFPP_sd=sd(a[:, 1]),
                            FPP_range=[float(a[:, 0].min()), float(a[:, 0].max())],
                            NFPP_range=[float(a[:, 1].min()), float(a[:, 1].max())], inputs=rec))
