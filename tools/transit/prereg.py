"""Noise test for a signal predicted in advance (calibration/prereg_null_v1.yaml). Test id: null.prereg.

In plain words: someone published a period and transit times before the data existed. Take only the data that came
afterwards, and measure the dip at exactly the predicted times. Then measure the same box, same period and duration,
at every other phase of the real light curve (away from the dips) and at every phase of the same light curve turned
upside down. The real dip must be stronger than all of them. Real and upside-down copies get identical treatment;
the caller must clean both the same way before passing them in (AGENTS.md).

This complements the whole-range null (best fake dip at any period). It applies only when a dated public record
of the ephemeris exists from before the first data point used.
"""
import math, os

import numpy as np
import yaml

from .outcome import Check, PASS, FAIL, UNMEASURED

HERE = os.path.dirname(os.path.abspath(__file__))
from .paths import CAL_DIR
TEST = 'null.prereg'


def load(version=1):
    path = os.path.join(CAL_DIR, f'prereg_null_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def _snr(t, f, sd, P, t0, dur, phase):
    ph = (((t - t0) / P - phase) + 0.5) % 1 - 0.5
    m = np.abs(ph * P) < dur / 2
    n = int(m.sum())
    if n == 0:
        return math.nan, 0
    return float((1 - np.mean(f[m])) / (sd / math.sqrt(n))), n


def run(t, f, P, t0, dur, predicted_before, record=None, cal=None):
    """t (BTJD), f (normalised, detrended, clipped), ephemeris P/t0/dur in days.
    predicted_before: BTJD of the public record; only points after it are used.
    record: the public record (DOI or URL); without it the test is not measured."""
    cal = cal or load()
    c = cal['cutoffs']
    cut = f"S/N > max(null) and >= {c['min_snr']}"
    if cal['eligibility']['requires_public_record'] and not record:
        return Check(TEST, UNMEASURED, None, cut, 'no dated public record of the prediction')
    t = np.asarray(t, float); f = np.asarray(f, float)
    if predicted_before is None or not np.isfinite(predicted_before):
        return Check(TEST, UNMEASURED, None, cut, 'prediction date unknown')
    ok = np.isfinite(t) & np.isfinite(f) & (t > predicted_before)
    t, f = t[ok], f[ok]
    if len(t) < 2 or not all(np.isfinite(x) and x > 0 for x in (P, dur)) or not np.isfinite(t0):
        return Check(TEST, UNMEASURED, None, cut, 'no data after the prediction, or no ephemeris')
    sd = 1.4826 * float(np.median(np.abs(f - np.median(f))))
    if not sd > 0:
        return Check(TEST, UNMEASURED, None, cut, 'zero scatter')
    ph0 = (((t - t0) / P) + 0.5) % 1 - 0.5
    intr = np.abs(ph0 * P) < dur / 2
    n_tr = len(np.unique(np.round((t[intr] - t0) / P)))
    real, n_in = _snr(t, f, sd, P, t0, dur, 0.0)
    if n_tr < c['min_transits'] or n_in < c['min_points_in_transit'] or not np.isfinite(real):
        return Check(TEST, UNMEASURED, real, cut, f'{n_tr} predicted dips, {n_in} points in them',
                     extra=dict(n_transits=n_tr, n_in=n_in))
    st = cal['statistic']
    step = st['phase_step_durations'] * dur / P
    excl = st['exclude_durations'] * dur / P
    phases = np.arange(step, 1.0, step)
    draws_real, draws_flip = [], []
    fl = 2 - f
    for p in phases:
        d = min(p, 1 - p)
        # The upside-down copy turns the real dip into a bump, so it is skipped at the same phases as the real
        # copy: both copies are scanned over exactly the same boxes.
        if d < excl:
            continue
        for arr, out in ((f, draws_real), (fl, draws_flip)):
            s, n = _snr(t, arr, sd, P, t0, dur, p)
            if n >= c['min_points_in_transit'] and np.isfinite(s):
                out.append(s)
    draws = draws_real + draws_flip
    extra = dict(n_transits=n_tr, n_in=n_in, n_null=len(draws), null_max=max(draws) if draws else None,
                 null_max_real=max(draws_real) if draws_real else None,
                 null_max_flipped=max(draws_flip) if draws_flip else None,
                 null_p99=float(np.percentile(draws, 99)) if draws else None, data_after=float(predicted_before),
                 record=record, calibration=os.path.basename(cal.get('_path', '')))
    if len(draws) < c['min_null_draws']:
        return Check(TEST, UNMEASURED, real, cut, f'only {len(draws)} null boxes', extra=extra)
    mx = max(draws)
    good = real > mx and real >= c['min_snr']
    reason = (f'predicted-time dip S/N {real:.1f} vs strongest of {len(draws)} fake dips at the same period '
              f'{mx:.1f}; {n_tr} dips after the prediction')
    return Check(TEST, PASS if good else FAIL, real, cut, reason, extra=extra)
