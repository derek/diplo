"""Held-out check: does a repeating signal come back in data that had no say in its timing?

In plain words: every other deep test (pixels, density, shape, false-positive probability) takes the dip as real
and asks what causes it. Only one kind of test asks whether the dip is real at all: fix the period and timing
from part of the data, then look where the next dips must fall in the rest. Noise that happened to line up in
one half has no reason to line up in the other (docs/METHOD_AUDIT.md finding 6; PROCESS_GUIDE gate G7).

    check, detail = holdout.run(t, f, sd, V, cfg)       # t, f, sd from periodic.prep; V = vet record

How: the observed dips are split in time into an earlier and a later half. The period, mid-time and length are
re-fitted on one half only (vet.refine), the dips are predicted into the other half, and the depth there is
measured in units of the scatter of the same measurement at transit-free phases of that half (so red noise is
counted). Then the halves swap roles. The weaker direction is reported.

Outcome (deep_tests_v6 lists it under record_only_tests, so it is shown and never part of the verdict yet):
  pass        both directions see the dip (S/N >= min_snr) at a depth within depth_ratio of the fitted half;
  fail        a direction where the dip should have been plain (expected S/N >= expect_snr) shows nothing (S/N < absent_snr);
  unmeasured  anything else: too few dips to hold any back, too little data, or a weak signal that could go either way.
"""
import numpy as np

from . import vet as _vet
from .outcome import Check, PASS, FAIL, UNMEASURED

TEST = 'holdout.split_half'


def _epochs(t, P, t0, dur):
    ep = np.round((t - t0) / P).astype(int)
    intr = np.abs(t - t0 - ep * P) < dur / 2
    e, n = np.unique(ep[intr], return_counts=True)
    return e[n >= 2]


def _depth_at(t, f, P, t0, dur):
    ep = np.round((t - t0) / P)
    m = np.abs(t - t0 - ep * P) < dur / 2
    return (float(1 - np.mean(f[m])), int(m.sum()), int(len(np.unique(ep[m])))) if m.sum() else (np.nan, 0, 0)


def _one_way(tf, ff, th, fh, sd, V, cfg):
    """Fit on (tf, ff), predict into (th, fh). Returns a dict of what was seen there."""
    P0, dur0 = V['P'], V['dur_h'] / 24
    if len(tf) < 50 or len(th) < 50:
        return dict(ok=False, why='too little data in one half')
    try:
        P1, t01, dur1, dep1, snr1 = _vet.refine(tf, ff, sd, P0, dur0, pmax=max(P0 * 1.01, 1.0))
    except Exception as e:                                   # a fit that cannot run is unmeasured, never a pass
        return dict(ok=False, why=f'fit on the kept half failed ({type(e).__name__})')
    if not np.isfinite([P1, t01, dur1, dep1]).all() or abs(P1 / P0 - 1) > cfg['max_period_drift'] or dep1 <= 0:
        return dict(ok=False, why='the kept half alone does not give this signal back', P_fit=float(P1), depth_fit=float(dep1))
    dep2, npts, ntr = _depth_at(th, fh, P1, t01, dur1)
    nulls = []
    for ph in cfg['null_phases']:
        d, n, _ = _depth_at(th, fh, P1, t01 + ph * P1, dur1)
        if n >= max(3, 0.5 * npts):
            nulls.append(d)
    if ntr < cfg['min_transits_each'] or len(nulls) < cfg['min_null_points']:
        return dict(ok=False, why='too few predicted dips or transit-free phases in the held-out half', n_transits=ntr)
    nulls = np.array(nulls)
    sig = float(1.4826 * np.median(np.abs(nulls - np.median(nulls))))
    sig = max(sig, sd / np.sqrt(max(npts, 1)))               # never smaller than white noise
    return dict(ok=True, P_fit=float(P1), t0_fit=float(t01), depth_fit=float(dep1), depth_heldout=float(dep2),
                snr_heldout=float(dep2 / sig), snr_expected=float(dep1 / sig), n_transits=int(ntr),
                ratio=float(dep2 / dep1), n_null=int(len(nulls)))


def run(t, f, sd, V, cfg):
    t = np.asarray(t, float); f = np.asarray(f, float)
    cut = (f"both halves: S/N >= {cfg['min_snr']} and depth within x{cfg['depth_ratio'][0]}-{cfg['depth_ratio'][1]} "
           f"of the other half's fit")
    if not all(np.isfinite([V.get('P', np.nan), V.get('t0', np.nan), V.get('dur_h', np.nan)])):
        return Check(TEST, UNMEASURED, None, cut, 'no period, mid-time or length to predict from'), {}
    P, t0, dur = V['P'], V['t0'], V['dur_h'] / 24
    ep = _epochs(t, P, t0, dur)
    if len(ep) < 2 * cfg['min_transits_each']:
        return Check(TEST, UNMEASURED, int(len(ep)), cut,
                     f"only {len(ep)} dips observed: at least {2 * cfg['min_transits_each']} are needed to hold half back"), {}
    k = len(ep) // 2
    t_split = t0 + P * (ep[k - 1] + ep[k]) / 2
    a, b = t < t_split, t >= t_split
    fwd = _one_way(t[a], f[a], t[b], f[b], sd, V, cfg)       # earlier half predicts the later half
    bwd = _one_way(t[b], f[b], t[a], f[a], sd, V, cfg)       # and the reverse
    det = dict(split_btjd=float(t_split), n_transits=int(len(ep)), earlier_predicts_later=fwd, later_predicts_earlier=bwd)
    ways = [w for w in (fwd, bwd) if w.get('ok')]
    lo, hi = cfg['depth_ratio']
    absent = [w for w in ways if w['snr_expected'] >= cfg['expect_snr'] and w['snr_heldout'] < cfg['absent_snr']]
    if absent:
        w = absent[0]
        return Check(TEST, FAIL, round(w['snr_heldout'], 2), cut,
                     f"the dip is missing from held-out data: expected at S/N {w['snr_expected']:.1f} over "
                     f"{w['n_transits']} predicted dips, measured {w['snr_heldout']:.1f}", extra=det), det
    if len(ways) < 2:
        why = next((w.get('why') for w in (fwd, bwd) if not w.get('ok')), 'not measurable')
        return Check(TEST, UNMEASURED, None, cut, f'not measured: {why}', extra=det), det
    worst = min(ways, key=lambda w: w['snr_heldout'])
    if all(w['snr_heldout'] >= cfg['min_snr'] and lo <= w['ratio'] <= hi for w in ways):
        return Check(TEST, PASS, round(worst['snr_heldout'], 2), cut,
                     f"seen again in held-out data in both directions: weaker direction S/N {worst['snr_heldout']:.1f} "
                     f"over {worst['n_transits']} predicted dips, depth {worst['ratio']:.2f} of the fitted half", extra=det), det
    return Check(TEST, UNMEASURED, round(worst['snr_heldout'], 2), cut,
                 f"not decisive: weaker direction S/N {worst['snr_heldout']:.1f}, depth {worst['ratio']:.2f} of the fitted half "
                 f"(a pass needs S/N {cfg['min_snr']} and a ratio of {lo}-{hi})", extra=det), det
