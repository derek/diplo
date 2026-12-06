"""The whole chain, cheapest steps first: search -> cheap gates -> deep tests -> verdicts -> report.

    python3 -m transit.pipeline search  --tics tics.csv --out run/ [--invert]   # stage 1, resumable
    python3 -m transit.pipeline triage  --out run/ --gates 3                    # stage 2: vet + cheap gates
    python3 -m transit.pipeline deep    --out run/ --tic 38699429               # stage 3: survivors only

Each stage writes JSON lines into the run folder and never overwrites earlier output. A star whose
data could not be fetched is written with error=... and becomes UNMEASURED in the verdicts table.
"""
import argparse, json, os, sys, time, traceback

import numpy as np

from . import data, periodic, vet as _vet, known as _known
from .outcome import jsonable

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import gates  # noqa: E402  (tools/gates.py)


def _done(path):
    out = set()
    if os.path.exists(path):
        for line in open(path):
            try:
                out.add(int(json.loads(line)['tic']))
            except Exception:
                pass
    return out


def search_star(tic, invert=False, mask_above=None):
    try:
        L = data.load(tic); st = data.star(tic, gaia=False)
        r = periodic.search(L, st, invert=invert, mask_above=mask_above)
        r['tic'] = int(tic)
        return r
    except data.Unavailable as e:
        return dict(tic=int(tic), error=f'unavailable: {e}')
    except Exception as e:
        return dict(tic=int(tic), error=f'{type(e).__name__}: {e}', tb=traceback.format_exc()[-800:])


def search_many(tics, out_path, invert=False, mask_above=None, log_every=25):
    done = _done(out_path)
    todo = [int(t) for t in tics if int(t) not in done]
    t0 = time.time()
    with open(out_path, 'a') as fh:
        for i, tic in enumerate(todo):
            fh.write(json.dumps(jsonable(search_star(tic, invert, mask_above))) + '\n'); fh.flush()
            if (i + 1) % log_every == 0:
                print(f'{i + 1}/{len(todo)} {time.time() - t0:.0f}s', flush=True)
    return out_path


def vet_peak(tic, peak, invert=False, L=None, st=None, prepped=None):
    L = L if L is not None else data.load(tic)
    st = st if st is not None else data.star(tic)
    return _vet.measure(L, st, peak, prepped=prepped, invert=invert)


def shared_transit_frac(V, K, t):
    """Share of V's transits (those with data in times `t`) that fall on one of K's transits. A strong planet's
    dips also line up, by chance, with long periods that catch 3-4 of them (periodic_gates_v5 lets 3-transit
    signals through, so these must be caught as copies, not counted as new signals)."""
    t = np.asarray(t)
    if not len(t) or not all(np.isfinite([V['P'], V['t0'], K['P'], K['t0']])):
        return np.nan
    w = max(V.get('dur_h', 2), K.get('dur_h', 2)) / 24
    n0, n1 = np.floor((t.min() - V['t0']) / V['P']), np.ceil((t.max() - V['t0']) / V['P'])
    tc = V['t0'] + V['P'] * np.arange(n0, n1 + 1)
    idx = np.clip(np.searchsorted(t, tc), 1, len(t) - 1)
    has = np.minimum(np.abs(t[idx] - tc), np.abs(t[idx - 1] - tc)) < w / 2
    tc = tc[has]
    if not len(tc):
        return np.nan
    dk = ((tc - K['t0']) / K['P'] + 0.5) % 1 - 0.5
    return float(np.mean(np.abs(dk * K['P']) < w))


def duplicate_of(V, kept, tol=0.003, t=None, max_shared=0.5):
    """Period of an already-kept signal this one repeats (same period within tol, or n/m <= 3 of it, and
    transits at the same times), else None. Stops one signal from getting two sets of deep tests.
    With the data times `t`, also a signal whose transits are mostly (>= max_shared) another signal's transits."""
    for K in kept:
        for n in (1, 2, 3):
            for m in (1, 2, 3):
                if abs(V['P'] * m / (K['P'] * n) - 1) < tol:
                    Pm = min(V['P'], K['P'])
                    dt = ((V['t0'] - K['t0']) / Pm + 0.5) % 1 - 0.5
                    if abs(dt * Pm) < max(V.get('dur_h', 2), K.get('dur_h', 2)) / 24:
                        return K['P']
        if t is not None and shared_transit_frac(V, K, t) >= max_shared:
            return K['P']
    return None


def mark_duplicates(rows, t):
    """rows: dicts with 'vet'. Sets row['dup_of'] to the period of a stronger (higher SNR) signal whose dips it
    re-uses (passing or not). A copy is never a separate signal: if the original fails, the copy fails with it
    (e.g. 3 of a weak 23-day planet's dips refolded at 73.6 days must not pass where the full signal failed)."""
    order = sorted(range(len(rows)), key=lambda i: -(rows[i]['vet'].get('snr') or 0))
    for j, i in enumerate(order):
        rows[i]['dup_of'] = duplicate_of(rows[i]['vet'], [rows[k]['vet'] for k in order[:j]], t=t)
    return rows


def same_signal(V, K, tol=0.003):
    """True when two measured rows are one signal: the same period (ratio 1) and dips at the same times. The
    search has two scores (per season, all data together), so one real signal often comes back twice."""
    if not all(np.isfinite([V['P'], V['t0'], K['P'], K['t0']])) or abs(V['P'] / K['P'] - 1) >= tol:
        return False
    dt = ((V['t0'] - K['t0']) / K['P'] + 0.5) % 1 - 0.5
    return bool(abs(dt * K['P']) < max(V.get('dur_h', 2), K.get('dur_h', 2)) / 24)


def candidate_rows(rows):
    """The rows of ONE star that count as separate signals, for real and upside-down runs alike.

    In plain words: every run has to decide which rows are signals in their own right. Run scripts used to do
    this themselves and did it differently for real and upside-down data, which makes the null cutoff
    meaningless (docs/METHOD_AUDIT.md finding 4). This is the one shared rule:
    - rows that are the same signal seen by both search scores are merged into one. Each score has its own
      null cutoff, so the signal passes if either row passes; the passing row with the highest score stands
      for it (else the row with the highest S/N);
    - a row that re-uses a different, stronger signal's dips (`dup_of` set by mark_duplicates to another
      period) is a copy and is dropped: it is judged with that signal, never on its own;
    - rows with no measurement (errors) are dropped.
    Returns new dicts with 'n_modes' (how many rows were merged) added. Call it on triage_star's output."""
    rows = [r for r in rows if 'vet' in r]
    order = sorted(range(len(rows)), key=lambda i: -(rows[i]['vet'].get('snr') or 0))
    groups = []
    for i in order:
        for g in groups:
            if same_signal(rows[i]['vet'], rows[g[0]]['vet']):
                g.append(i); break
        else:
            groups.append([i])
    out = []
    for g in groups:
        members = [rows[i] for i in g]
        if any(m.get('dup_of') is not None and not any(abs(m['dup_of'] / k['vet']['P'] - 1) < 0.003 for k in members)
               for m in members):                     # some row re-uses a different signal's dips: a copy
            continue
        ok = [m for m in members if m.get('verdict') == 'PASS']
        best = max(ok, key=lambda m: m['vet'].get('sde') or 0) if ok else members[0]
        out.append(dict(best, dup_of=None, n_modes=len(members)))
    return out


def null_cutoffs(inv_rows_by_star, cal):
    """Per-score search cutoffs from an upside-down run: the frozen cutoff, or the highest score of an
    upside-down signal that passes every other gate where that is higher. `inv_rows_by_star` is a list of
    triage_star(..., invert=True) outputs, one per star. Copies and merged rows are handled by candidate_rows,
    exactly as for the real run. Returns ({score: cutoff}, [the null signals that passed every other gate])."""
    g0 = next(g for g in cal['gates'] if g['id'] == 'G0_stat')
    cuts = dict(g0['cut_by']['cuts'])
    passers = []
    for rows in inv_rows_by_star:
        for r in candidate_rows(rows):
            others = [o for o in r.get('outcomes', []) if o[0] != 'G0_stat']
            if others and all(o[1] == 'pass' for o in others):
                passers.append(r)
                mode = r['vet'].get('search_mode')
                if mode in cuts and (r['vet'].get('sde') or 0) > cuts[mode]:
                    cuts[mode] = float(r['vet']['sde'])
    return cuts, passers


def triage_star(rec, cal, invert=False, sde_floor=None, kn=None):
    """Vet every peak above sde_floor and run the periodic gates. Returns a list of dicts."""
    tic = rec['tic']
    out = []
    if 'error' in rec:
        return [dict(tic=tic, error=rec['error'], verdict='UNMEASURED')]
    pk = [p for p in rec['peaks'] if sde_floor is None or p['sde'] > sde_floor]
    if not pk:
        return out
    L = data.load(tic); st = data.star(tic)
    base = periodic.prep_base(L, invert=invert, star=st)     # cleaned once per star, reused for every signal
    prepped = periodic.prep(L, invert=invert, star=st, base=base)
    mirror = None
    if any(g['id'] == 'G1_mirror' for g in cal['gates']):   # v9: the same light curve the other way up, once per star
        try:
            mirror = periodic.prep(L, invert=not invert, star=st)
        except data.Unavailable:
            mirror = None                                    # mirror_sde missing: G1_mirror says not measured
    kn = kn if kn is not None else _known.for_star(tic)
    for p in pk:
        V = _vet.measure(L, st, p, prepped=prepped, invert=invert, base=base, mirror=mirror)
        known_p = [] if invert else kn['known_periods']       # the null can't match real catalogues
        tce_p = [] if invert else kn['tce_periods']
        res = gates.evaluate(V, st, tce_p, known_p, cal)
        out.append(dict(tic=tic, invert=invert, peak=p, vet=V, verdict=res.verdict,
                        outcomes=[list(o) for o in res.outcomes], star=dict(rad=st['rad'], mass=st['mass'])))
    return mark_duplicates(out, prepped[0])          # dup_of: copies of a stronger signal in this star


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['search'])
    ap.add_argument('--tics', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--invert', action='store_true')
    ap.add_argument('--mask-above', default=None, help='per-mode cutoffs, e.g. semi=20,coherent=22')
    a = ap.parse_args(argv)
    import pandas as pd
    tics = pd.read_csv(a.tics).iloc[:, 0].astype(int).tolist()
    os.makedirs(a.out, exist_ok=True)
    name = 'search_inv.jsonl' if a.invert else 'search.jsonl'
    mask = {k: float(v) for k, v in (x.split('=') for x in a.mask_above.split(','))} if a.mask_above else None
    search_many(tics, os.path.join(a.out, name), a.invert, mask)


if __name__ == '__main__':
    main()


# ---------------------------------------------------------------------------------------------
# Stage 3: deep tests for one surviving signal
# ---------------------------------------------------------------------------------------------
def _sectors_for(L, tb):
    i = np.clip(np.searchsorted(L['t'], tb), 0, len(L['t']) - 1)
    return L['s'][i]


def record_only(check, cal_deep):
    """A test listed in the cutoff file's record_only_tests is shown but never judged: its outcome becomes 'info'
    (reports and the website treat any 'fail' as ruled out and any 'unmeasured' as a lead), and what it would
    have said is kept in the reason and in extra['recorded_outcome']."""
    from .outcome import Check, INFO, UNMEASURED
    if check.test not in (cal_deep.get('record_only_tests') or []) or check.outcome == INFO:
        return check
    word = 'not measured' if check.outcome == UNMEASURED else check.outcome
    return Check(check.test, INFO, check.value, check.cut,
                 f'Recorded only, not part of the verdict. Result: {word}. {check.reason}'.strip(),
                 extra=dict(check.extra or {}, recorded_outcome=check.outcome))


def rule_out(check, cal_deep, star_mass=None):
    """A test listed in the cutoff file's rule_out_tests (deep_tests_v4 on) can rule a candidate out but never holds
    one back: a clear warning turns its 'info' outcome into 'fail'; no warning, or no data, leaves it 'info'.
    Kinds:
      'flag'            extra['flag'] is True;
      'heavy_companion' a Gaia DR3 orbit at the transit period (extra['matched']) whose companion is heavier than
                        rule_out_min_companion_mjup even at its minimum mass (gaia_checks.companion_min_mass_mjup,
                        star_mass in solar masses). A planet-mass or unknown-mass orbit stays information only."""
    from .outcome import Check, FAIL, INFO
    from .gaia_checks import companion_min_mass_mjup
    kind = (cal_deep.get('rule_out_tests') or {}).get(check.test)
    ex = check.extra if isinstance(check.extra, dict) else {}
    if kind is None or check.outcome != INFO or ex.get('flag') is not True:
        return check
    why = check.reason[len('FLAGGED: '):] if check.reason.startswith('FLAGGED: ') else check.reason
    if kind == 'heavy_companion':
        lim = cal_deep['rule_out_min_companion_mjup']
        m = [companion_min_mass_mjup(o, star_mass) for o in ex.get('matched') or []]
        m = [x for x in m if x == x]                      # drop NaN (mass unknown)
        if not ex.get('period_match') or not m or max(m) <= lim:
            return check
        mm = max(m)
        why += ('; the companion shows its own light (double-lined), so it is a star' if mm == float('inf') else
                f'; companion at least {mm:.0f} Jupiter masses (limit {lim})')
        ex = dict(ex, companion_min_mjup=mm)
    elif kind != 'flag':
        raise ValueError(f'rule_out_tests: unknown kind {kind!r} for {check.test}')
    return Check(check.test, FAIL, check.value, check.cut, f'Ruled out by Gaia: {why}', extra=dict(ex, rule_out=kind))


def _mass(sm, st):
    """Star mass (solar) for the Gaia companion-mass check: ours (transit/star.py), else the TIC's, else None."""
    from .outcome import num, ok
    for v in ((sm or {}).get('M'), (st or {}).get('mass')):
        if ok(num(v)) and num(v) > 0:
            return num(v)
    return None


def _gaia_flags(st, P, depth):
    """Gaia DR3 companion / variability flags for a survivor (transit.gaia_checks). Outcome always 'info'."""
    from . import gaia_checks, pma
    from .outcome import Check, INFO
    out = []
    for name, fn, test in (('Gaia flags', lambda: gaia_checks.run(st, P=P, depth=depth), 'gaia.companion'),
                           ('Hipparcos-Gaia motion', lambda: pma.run(st), 'gaia.pm_anomaly')):
        try:
            out += fn()
        except Exception as e:                   # never let an information-only step break the deep stage
            out.append(Check(test, INFO, None, '', f'not measured: {name} step failed ({type(e).__name__}: {e})'[:300],
                             extra=dict(flag=None)))
    return out


def _star_params(st, sm):
    """Second opinions on the star: Gaia DR3's own radius and temperature (transit.star_params) and LAMOST
    spectra (transit.lamost). Outcome always 'info'."""
    from . import star_params, lamost
    from .outcome import Check, INFO
    out = []
    for mod, test in ((star_params, 'stellar.gaia_radius'), (lamost, 'stellar.lamost_teff')):
        try:
            out += mod.run(st, sm)
        except Exception as e:                   # never let an information-only step break the deep stage
            out.append(Check(test, INFO, None, '', f'not measured: {mod.__name__} step failed ({type(e).__name__}: {e})'[:300],
                             extra=dict(flag=None)))
    return out


def _kepler(tic, P, t0, dur, depth):
    """Kepler/K2 light curves as a second look (transit.kepler, kepler_v1). Outcome always 'info'."""
    from . import kepler
    from .outcome import Check, INFO
    try:
        return kepler.run(tic, P=P, t0=t0, dur=dur, depth=depth)
    except Exception as e:                       # never let an information-only step break the deep stage
        return [Check('kepler.transit', INFO, None, '', f'not measured: Kepler/K2 step failed ({type(e).__name__}: {e})'[:300],
                      extra=dict(flag=None))]


def _triceratops_inputs(t, f, s, sd, V, fr, depth, exposure=None):
    """(phase, flux, flux_err, P, depth, kwargs) for vetters.triceratops, tied to the final transit fit.

    Period, mid-time and depth come from the fit when there is one (depth = k^2), else from the vetting
    record. TRICERATOPS takes one exposure time, so only the cadence with the most points near transit is
    given to it, with that cadence's own scatter (measured outside the transit), not the all-data scatter.
    Everything chosen is returned in kwargs['inputs'] and ends up next to the score."""
    from . import fit as _fit
    P, t0, dur = V['P'], V['t0'], V['dur_h'] / 24
    src = 'vetting record'
    if fr and all(np.isfinite(float(fr.get(k, np.nan))) for k in ('P', 't0', 'k')) and fr['k'] > 0:
        P, t0, depth, src = float(fr['P']), float(fr['t0']), float(fr['k']) ** 2, 'final fit (depth = k^2)'
    ph = (((t - t0) / P + 0.5) % 1 - 0.5) * P
    m = np.abs(ph) < 3 * dur
    texp = np.round(np.asarray(_fit.texp_of_sector(s, exposure or _fit.LEGACY_FFI_EXPOSURE), float) * 86400).astype(int)
    vals, counts = np.unique(texp[m], return_counts=True)
    use = int(vals[np.argmax(counts)])
    g = m & (texp == use)
    oot = g & (np.abs(ph) > dur)
    err = float(1.4826 * np.median(np.abs(f[oot] - np.median(f[oot])))) if oot.sum() >= 20 else float(sd)
    inputs = dict(source=src, t0=float(t0), exposure_seconds=use, points_by_exposure_seconds={int(v): int(c) for v, c in zip(vals, counts)},
                  flux_err_source='scatter outside transit, this cadence' if oot.sum() >= 20 else 'all-data scatter',
                  depth_vetting_record=float(V.get('depth') or float('nan')))
    return ph[g], f[g], err, P, depth, dict(exptime=use / 86400.0, inputs=inputs)


def deep_periodic(tic, V, cal_deep, run_triceratops='survivors', L=None, st=None, progress=None):
    """All expensive tests for a periodic signal (V = vet record). Returns (checks, details).

    run_triceratops: 'survivors' (default) runs TRICERATOPS whenever no kill test (star density, fit shape,
    pixels, LEO-Vetter) has failed, i.e. every candidate not already ruled out (PROCESS_GUIDE step 7);
    True always runs it; False never does. A skip is noted in details['triceratops_skipped'].
    progress: optional callable, given each step's name and the checks it added as it finishes (display only;
    changes no result)."""
    from . import star as _star, fit as _fit, pixels as _pix, vetters as _vt, aperture as _ap
    from .outcome import Check, UNMEASURED, INFO
    L = L if L is not None else data.load(tic)
    st = st if st is not None else data.star(tic)
    t, f, sd, _ = periodic.prep(L, star=st)
    s = _sectors_for(L, t)
    P, t0, dur = V['P'], V['t0'], V['dur_h'] / 24
    checks, det = [], {}
    tm = det['seconds'] = {}
    clock = time.time()

    shown = 0

    def lap(name):
        nonlocal clock, shown
        now = time.time(); tm[name] = round(now - clock, 1); clock = now
        if progress is not None:
            progress(name, checks[shown:]); shown = len(checks)
    sm = _star.measure(st, dust=cal_deep.get('star_dust'))   # deep_tests_v12: dust-corrected size
    det['star'] = sm
    exposure = _fit.exposure_table(cal_deep)     # legacy times unless the cutoff file lists corrected ones
    fr = _fit.fit_periodic(t, f, s, sd, P, t0, dur, exposure=exposure)
    det['fit'] = {k: v for k, v in (fr or {}).items() if not k.startswith('_')}
    checks.append(_star.density_check(fr, sm, cal_deep))
    if 'eccentricity' in cal_deep:              # deep_tests_v5 on: say how oval an orbit would explain the density
        checks.append(_star.eccentricity_needed(fr, sm, cal_deep['eccentricity']['flag_e_min']))
    sh = _fit.shape_test(fr) if fr else None
    det['shape'] = sh
    checks.append(_fit.shape_check(sh, cal_deep))
    lap('star_fit_shape')
    depth = max(V.get('depth', 0) or 0, 1e-6)
    host, cen, pd_ = _pix.run(tic, dict(kind='periodic', P=P, t0=t0, dur=dur), depth, st, cal_deep)
    det['pixels'] = pd_
    checks += [host, cen]
    lap('pixels')
    if 'aperture' in cal_deep:                  # deep_tests_v3 on: our own photometry in a small and a large circle
        ap, nbr, det['aperture'] = _ap.run(tic, dict(kind='periodic', P=P, t0=t0, dur=dur), depth, st, cal_deep)
        checks += [record_only(ap, cal_deep), nbr]
        lap('aperture')
    if pd_:
        notex = [x for x in pd_.get('inside_limit', []) if not x['excluded']]
        checks.append(Check('pixel.faint_neighbour', INFO, len(notex), '0',
                            f"{len(pd_.get('inside_limit', []))} catalogued stars within dmag {pd_['dmag_max']:.1f}; "
                            f"{len(notex)} not excluded by the pixels", extra=dict(not_excluded=notex[:10])))
    checks.append(_vt.leo(tic, t, f, np.full(len(t), sd), P, t0, dur, sm, st))
    lap('leo')
    if 'holdout' in cal_deep:                   # deep_tests_v6 on: is the dip seen again in data that did not set its timing?
        from . import holdout as _ho
        try:
            hc, det['holdout'] = _ho.run(t, f, sd, V, cal_deep['holdout'])
        except Exception as e:                  # a check that cannot run is not measured, never a pass
            hc = Check(_ho.TEST, UNMEASURED, None, '', f'not measured: held-out step failed ({type(e).__name__}: {e})'[:300])
        checks.append(record_only(hc, cal_deep))
        lap('holdout')
    checks += [rule_out(c, cal_deep, _mass(sm, st)) for c in _gaia_flags(st, P, depth)]   # deep_tests_v4: rule-out only
    checks += _star_params(st, sm)                     # information only (star_params_v1, lamost_v1): no verdict change
    lap('gaia_flags')
    checks += _kepler(tic, P, t0, dur, depth)          # information only (kepler_v1): no verdict change
    lap('kepler')
    if 'ffi_tce' in cal_deep:                   # deep_tests_v5 on: NASA's full-frame detection reports (information only)
        checks.append(_known.ffi_check(tic, P, match=cal_deep['ffi_tce']))
        lap('ffi_tce')
    if run_triceratops == 'survivors':
        verdict, why = overall(checks, cal_deep)
        run_triceratops = verdict != 'fail'
        if not run_triceratops:
            det['triceratops_skipped'] = f'already ruled out: {why}'
    elif run_triceratops not in (True, False):
        raise ValueError(f"run_triceratops must be 'survivors', True or False, not {run_triceratops!r}")
    if run_triceratops:
        ph = (((t - t0) / P + 0.5) % 1 - 0.5) * P
        m = np.abs(ph) < 3 * dur
        secs = sorted(set(int(x) for x in L['s']))[-3:]
        ct = cal_deep['triceratops']
        px = {}
        # deep_tests_v10 on (ct['degenerate']): a placeholder answer from missing inputs is not measured
        if ct.get('drop_pixel_excluded'):       # deep_tests_v7 on: neighbours our pixel test excluded are left out
            px = dict(pixel_exclusion=dict(ct['drop_pixel_excluded'], host=host.outcome, pixels=pd_))
        if ct.get('use_final_fit'):             # deep_tests_v5 on: score the final fit, one cadence, many runs
            *args, kw = _triceratops_inputs(t, f, s, sd, V, fr, depth, exposure)
            checks.append(_vt.triceratops(tic, secs, *args, validate_below=ct['validate_below'],
                                          nfpp_below=ct.get('nfpp_below'), n_runs=ct.get('n_runs', 1),
                                          parallel=bool(ct.get('parallel', False)), guard=ct.get('degenerate'),
                                          **kw, **px))
        else:
            checks.append(_vt.triceratops(tic, secs, ph[m], f[m], sd, P, depth,
                                          validate_below=ct['validate_below'], guard=ct.get('degenerate'), **px))
        lap('triceratops')
    return checks, det


def deep_single(tic, m, ev, cal_deep, L=None, st=None):
    """Expensive tests for a single dip: pixels and the star. Density/LEO need >= 2 transits."""
    from . import star as _star, pixels as _pix, aperture as _ap
    from .outcome import Check, INFO
    st = st if st is not None else data.star(tic)
    t0_ = time.time()
    sm = _star.measure(st, dust=cal_deep.get('star_dust'))   # deep_tests_v12: dust-corrected size
    depth = max(m.get('depth', 0) or 0, 1e-6)
    host, cen, pd_ = _pix.run(tic, dict(kind='single', tc=m['tc'], dur=ev[1] / 24), depth, st, cal_deep)
    checks = [host, cen]
    if pd_:
        notex = [x for x in pd_.get('inside_limit', []) if not x['excluded']]
        checks.append(Check('pixel.faint_neighbour', INFO, len(notex), '0',
                            f"{len(pd_.get('inside_limit', []))} catalogued stars within dmag {pd_['dmag_max']:.1f}; "
                            f"{len(notex)} not excluded by the pixels", extra=dict(not_excluded=notex[:10])))
    det = dict(star=sm, pixels=pd_, seconds=dict(pixels=round(time.time() - t0_, 1)))
    if 'aperture' in cal_deep:
        ap, nbr, det['aperture'] = _ap.run(tic, dict(kind='single', tc=m['tc'], dur=ev[1] / 24), depth, st, cal_deep)
        checks += [record_only(ap, cal_deep), nbr]
    checks += [rule_out(c, cal_deep, _mass(sm, st)) for c in _gaia_flags(st, None, depth)]   # deep_tests_v4: rule-out only
    checks += _star_params(st, sm)                     # information only (star_params_v1, lamost_v1): no verdict change
    checks += _kepler(tic, None, m['tc'], ev[1] / 24, depth)   # information only (kepler_v1): single dips not yet checked
    if 'ffi_tce' in cal_deep:                   # any NASA full-frame detection on the star (a single dip has no period)
        checks.append(_known.ffi_check(tic, None, match=cal_deep['ffi_tce']))
    return checks, det


def overall(checks, cal_deep):
    """'fail' if any kill test or rule-out test failed, 'unmeasured' if a kill test could not be run, else 'pass'.
    Rule-out tests (deep_tests_v4) only ever fail or stay 'info', so they never make a verdict 'unmeasured'."""
    kill = set(cal_deep['kill_tests']) | set(cal_deep.get('rule_out_tests') or {})
    k = [c for c in checks if (c.extra.get('test', c.test) if isinstance(c.extra, dict) else c.test) in kill or c.test in kill]
    if any(c.outcome == 'fail' for c in k):
        return 'fail', '; '.join(c.reason or c.test for c in k if c.outcome == 'fail')
    if any(c.outcome == 'unmeasured' for c in k):
        return 'unmeasured', 'not measured: ' + ', '.join(c.test for c in k if c.outcome == 'unmeasured')
    return 'pass', 'survives every deep test'
