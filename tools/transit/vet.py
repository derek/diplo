"""Measure one periodic signal: the numbers the triage gates (tools/gates.py) need.

Ported from run 1-3's vet.py, plus the fields periodic_gates_v2/v3 use:
- oe_sig_scatter: odd vs even depth, with errors from the scatter of the individual transit depths
  (with only 2-3 transits, from the per-transit white-noise errors instead: stricter, never looser)
  (white-noise errors made odd/even fail on real planets around active stars);
- depth_med_over_mean: median / mean single-transit depth (a "signal" built from a few glitches
  gives 0.1-0.46, real planets give similar dips);
- oot_chi2_red: out-of-transit flatness with red-noise-aware errors (the white-noise version
  rejected about a third of known planets in run 3).

    V = vet.measure(L, star, peak)            # peak from periodic.search
    gates.evaluate(V, star, tce_periods, known_periods, gates.load('periodic_gates', 3))
"""
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from astropy.timeseries import BoxLeastSquares, LombScargle

from . import periodic, data as _data


def refine_threads():
    """How many BLS look-ups refine() runs side by side: DIPLO_REFINE_THREADS if set, else NUMBA_NUM_THREADS when
    the caller limited it (a scorecard or TRICERATOPS worker that already runs one star per core), else every core
    this job may use."""
    for k in ('DIPLO_REFINE_THREADS', 'NUMBA_NUM_THREADS'):
        v = os.environ.get(k)
        if v:
            return max(1, int(v))
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except AttributeError:
        return max(1, os.cpu_count() or 1)


_POOL = {}             # {(pid, threads): ThreadPoolExecutor}; a forked child makes its own


def _pool(n):
    key = (os.getpid(), n)
    if key not in _POOL:
        _POOL[key] = ThreadPoolExecutor(max_workers=n, thread_name_prefix='diplo-refine')
    return _POOL[key]


def refine(t, f, sd, P0, dur0, dP=None, pmax=None):
    """Best period, epoch, duration near P0 (search over +-max(6 phase-drift steps, 3 search-grid steps)),
    then every alias P0 x n/m (n, m <= 10): an alias with a clearly higher SNR (> 1.15x) wins. Searches
    often lock on to 2-5x the true period (TOI 6245.01 at 3x), and with few transits to n/m aliases.

    Speed (DIPLO 0.8.1): the ~60 alias look-ups are independent, and astropy's BLS lets go of Python's lock
    while it works, so they run side by side on refine_threads() cores. They are then compared in the same
    order as before, so the answer is exactly the same; only the wall time changes (this step was ~85-90%
    of vetting time)."""
    B = t.max() - t.min()
    t = np.ascontiguousarray(t, dtype=float)
    f = np.ascontiguousarray(f, dtype=float)
    dy = np.full(len(t), sd)

    def one(Pc, span):
        step = 0.2 * dur0 * Pc / B
        P = np.arange(Pc - span, Pc + span + step, step)
        durs = np.unique(np.clip(np.array([0.5, 0.7, 1.0, 1.4, 2.0]) * dur0, 0.01, 0.9 * Pc / 4))
        r = BoxLeastSquares(t, f, dy=dy).power(P, durs, objective='snr', oversample=20)
        j = int(np.argmax(r.power))
        return float(r.period[j]), float(r.transit_time[j]), float(r.duration[j]), float(r.depth[j]), float(r.depth_snr[j])
    span = max(dur0 * P0 / B * 6, 3 * (dP or 0), P0 * 2e-5)
    best = one(P0, span)
    base = best[0]
    pmax = periodic.max_period(np.sort(t), periodic.PMAX if pmax is None else pmax)
    todo = []
    for r in sorted({a / b for a in range(1, 11) for b in range(1, 11)} - {1.0}):
        Pr = base * r
        if Pr < 0.5 or Pr > pmax:     # same range as the search
            continue
        todo.append((Pr, max(dur0 * Pr / B * 6, Pr * 2e-5)))
    n = min(refine_threads(), len(todo))
    alts = list(_pool(n).map(lambda a: one(*a), todo)) if n > 1 else [one(*a) for a in todo]
    for alt in alts:                  # same order and rule as the one-at-a-time loop
        if alt[4] > 1.15 * best[4] and alt[3] > 0:
            best = alt
    return best


def _beta(t, f, sd, D):
    """Red-noise factor: scatter of D-long averages relative to the white-noise expectation."""
    k = np.floor((t - t[0]) / D).astype(np.int64)
    _, inv, cnt = np.unique(k, return_inverse=True, return_counts=True)
    mb = np.bincount(inv, f) / cnt
    okb = cnt >= max(3, 0.5 * np.median(cnt))
    if okb.sum() < 10:
        return np.nan
    res = (mb[okb] - 1) * np.sqrt(cnt[okb])
    return max(1.0, 1.4826 * np.median(np.abs(res - np.median(res))) / sd)


def stats(t, f, sd, P, t0, D):
    ph = ((t - t0) / P + 0.5) % 1 - 0.5
    x = ph * P
    intr = np.abs(x) < D / 2
    ep = np.round((t - t0) / P).astype(int)
    out = {}

    def dep(m):
        n = int(m.sum())
        return (1 - np.mean(f[m]), sd / np.sqrt(n)) if n > 0 else (np.nan, np.nan)

    out['depth'], out['depth_e'] = dep(intr)
    out['odd'], out['odd_e'] = dep(intr & (ep % 2 == 1))
    out['even'], out['even_e'] = dep(intr & (ep % 2 == 0))
    xs = ((t - t0) / P) % 1
    m5 = np.abs(xs - 0.5) < D / 2 / P
    out['sec05'], out['sec05_e'] = dep(m5)
    evs = []
    for e in np.unique(ep[intr]):
        m = intr & (ep == e)
        if m.sum() >= 2:
            d_ = 1 - np.mean(f[m])
            evs.append((int(e), d_ / (sd / np.sqrt(m.sum())), d_, sd / np.sqrt(m.sum())))
    ev = np.array([v[1] for v in evs]) if evs else np.array([0.])
    out['ntr'] = len(evs)
    out['max_ev_frac'] = float(np.max(ev) ** 2 / np.sum(np.clip(ev, 0, None) ** 2)) if np.sum(ev > 0) else 1.0
    d_i = np.array([v[2] for v in evs]); e_i = np.array([v[0] for v in evs])
    if len(d_i) >= 3 and np.mean(d_i) > 0:
        out['depth_med_over_mean'] = float(np.median(d_i) / np.mean(d_i))
    else:
        out['depth_med_over_mean'] = np.nan
    odd, even = d_i[e_i % 2 == 1], d_i[e_i % 2 == 0]
    if len(odd) >= 2 and len(even) >= 2:
        s_all = np.std(d_i - np.where(e_i % 2 == 1, np.mean(odd), np.mean(even)), ddof=2)
        err = s_all * np.sqrt(1 / len(odd) + 1 / len(even))
        out['oe_sig_scatter'] = float(abs(np.mean(odd) - np.mean(even)) / err) if err > 0 else np.nan
    elif len(odd) >= 1 and len(even) >= 1:
        # 2-3 transits: no scatter to measure within a group, so fall back to the per-transit white-noise
        # errors. Stricter than the scatter errors (more likely to fail), never looser.
        ee = np.array([v[3] for v in evs]); eo, eev = ee[e_i % 2 == 1], ee[e_i % 2 == 0]
        err = np.sqrt(np.sum(eo ** 2) / len(eo) ** 2 + np.sum(eev ** 2) / len(eev) ** 2)
        out['oe_sig_scatter'] = float(abs(np.mean(odd) - np.mean(even)) / err) if err > 0 else np.nan
    else:
        out['oe_sig_scatter'] = np.nan
    sz = []
    for i in periodic.seasons(t):
        m = intr[i]
        if m.sum() > 3:
            sz.append(round(float((1 - np.mean(f[i][m])) / (sd / np.sqrt(m.sum()))), 2))
    out['season_snr'] = sz
    nb = max(int(P / D), 10)
    b = np.floor(xs * nb).astype(int)
    S = np.bincount(b, 1 - f, nb); C = np.bincount(b, None, nb); g = C > 3
    v = np.where(g, S / np.maximum(C, 1), 0); e = sd / np.sqrt(np.maximum(C, 1))
    ph_c = (np.arange(nb) + 0.5) / nb
    away = g & (np.abs(((ph_c + 0.5) % 1) - 0.5) > 1.5 * D / P)
    out['oot_chi2'] = float(np.mean((v[away] / e[away]) ** 2)) if away.sum() else np.nan
    beta = _beta(t[~intr], f[~intr], sd, D)
    out['red_beta'] = beta
    out['oot_chi2_red'] = out['oot_chi2'] / beta ** 2 if beta == beta else np.nan
    return out


def rotation(L, mask=None):
    """Strongest spin-like period (Lomb-Scargle, 1/15 to 12 cycles per day) and its power.

    `mask` = (P, t0, D): drop the candidate's own transit windows first. Without that, the planted or real
    dips themselves put power at P, P/2, P/3, ... (strongest for sub-day orbits, where the dips repeat fast),
    so the spin gates G1_rot / G1_echo could reject a planet as "its own spin" (USP slice 1: 15 of 60 fakes)."""
    g = _data.good(L)
    t, f = L['t'][g], L['f'][g]
    if mask is not None:
        P, t0, D = mask
        if P == P and t0 == t0 and D == D and P > 0 and D > 0:
            keep = periodic.mask_transits(t, P, t0, D)
            t, f = t[keep], f[keep]
    tb, fb, _ = periodic.binlc(t, f, 1 / 24.)
    if len(tb) < 50:
        return np.nan, np.nan
    fr, pw = periodic.lomb_scargle(tb, fb, 1 / 15, 12, 3)
    k = int(np.argmax(pw))
    # polish the peak on a fine grid: the coarse grid alone is only good to ~1/(6 x data span) in frequency,
    # too coarse for the echo gate, which compares P with n x spin to 0.05%
    step = fr[1] - fr[0] if len(fr) > 1 else 0.0
    if step > 0:
        if periodic.exact_math():
            from . import exact
            f0 = max(fr[k] - step, step / 20)          # the same 41-point grid, as start + k x step / 20
            ff = f0 + (step / 20) * np.arange(41)
            ff = ff[ff <= fr[k] + step * (1 + 1e-9)]
            pf = exact.ls_power(np.ascontiguousarray(tb, float), np.ascontiguousarray(fb, float), f0, step / 20, len(ff))
        else:
            ff = np.linspace(fr[k] - step, fr[k] + step, 41)
            ff = ff[ff > 0]
            pf = LombScargle(tb, fb).power(ff)
        if pf.max() >= pw[k]:
            return float(1 / ff[np.argmax(pf)]), float(pf.max())
    return float(1 / fr[k]), float(pw[k])


def measure(L, star, peak, prepped=None, invert=False, base=None, mirror=None, mirror_kw=None):
    """Vetting record for one search peak. Missing pieces come back NaN, so the gates say unmeasured.
    `base`: periodic.prep_base() of this light curve (made once per star; same result, faster).
    `mirror`: periodic.prep() output of the same light curve the OTHER way up (for gate G1_mirror, periodic_gates
    v9 on): adds `mirror_sde`, the strength of this peak's period and score in it. Without it, no `mirror_sde`, and
    G1_mirror says not measured. `mirror_kw`: the search's own pmin / pmax when it was not run with the defaults."""
    t, f, sd, _ = prepped if prepped is not None else periodic.prep(L, invert=invert, star=star, base=base)
    for Pm, t0m, dm in peak.get('masked', []):          # a later-pass peak is vetted with the earlier signals removed
        keep = periodic.mask_transits(t, Pm, t0m, dm)
        t, f = t[keep], f[keep]
    P, t0, D, d, snr = refine(t, f, sd, peak['P'], max(peak['dur'], 0.02), peak.get('dP'))
    o = dict(P=P, t0=t0, dur_h=D * 24, depth_ppm=d * 1e6, snr=snr, sd=sd, sde=peak.get('sde'),
             search_mode=peak.get('mode'), search_iter=peak.get('iter'))
    # measure on a light curve detrended with this signal's transits bridged over: a deep transit otherwise
    # drags the running-median baseline down around itself, which shrank depths and made the out-of-transit
    # flatness gate (G1_oot) reject most strong short-period planets on long-baseline stars (43 of 49 fakes)
    try:
        t2, f2, _, _ = periodic.prep(L, invert=invert, star=star, mask=(P, t0, D), base=base)
        for Pm, t0m, dm in peak.get('masked', []):
            keep = periodic.mask_transits(t2, Pm, t0m, dm)
            t2, f2 = t2[keep], f2[keep]
    except _data.Unavailable:
        t2, f2 = t, f
    o.update(stats(t2, f2, sd, P, t0, D))
    o['rotP'], o['rotPow'] = rotation(L, mask=(P, t0, D))
    if mirror is None and os.environ.get('DIPLO_MIRROR') == '1':   # set by gates.load for a cutoff file with G1_mirror
        mirror = _mirror_of(L, invert, star)
    if mirror is not None:
        o['mirror_sde'] = mirror_sde(mirror, star, peak, exclude=mirror_exclude(mirror, star, t0, D), **(mirror_kw or {}))
    return o


_LAST_MIRROR = []      # [(L, invert, star, prep output)]: the last light curve's other-way-up copy


def _same(a, b):
    if a is b:
        return True
    try:
        return bool(a == b)
    except Exception:                   # e.g. a value that is an array: treat as different, make a fresh copy
        return False


def _mirror_of(L, invert, star):
    """periodic.prep() of L the other way up, or None when it can't be made (G1_mirror then says not measured).
    Every signal of one star asks for the same copy, so the last one is kept (DIPLO 0.7.2; same result: prep() is a
    pure function of the light curve and star, and nothing changes its output in place)."""
    if _LAST_MIRROR and _LAST_MIRROR[0][0] is L and _LAST_MIRROR[0][1] == bool(invert) and _same(_LAST_MIRROR[0][2], star):
        return _LAST_MIRROR[0][3]
    try:
        m = periodic.prep(L, invert=not invert, star=star)
    except _data.Unavailable:
        m = None
    _LAST_MIRROR[:] = [(L, bool(invert), star, m)]
    return m


def mirror_exclude(mirror, star, t0, D):
    """Which mirror boxes the mirror test skips: on a light curve cleaned with the notch cleaner (young, strongly
    spotted stars), the cleaner's baseline around a real dip is fitted to points up to NOTCH_WIN x D0 away, so it
    leaves small bumps there; turned over they are dips at the signal's period (TOI-451 c, docs/MIRROR.md). Boxes
    centred within that reach of the signal's own dips (plus half the dip) are not tried. On other cleaning, None."""
    if not (isinstance(mirror, tuple) and len(mirror) > 3 and (mirror[3] or {}).get('cleaning') == 'notch'):
        return None
    return (t0, periodic.NOTCH_WIN * periodic.ref_duration(star or {}) + D / 2)


def mirror_sde(mirror, star, peak, **kw):
    """Strength of the search peak's own period and score ('semi'/'coherent') in the light curve the other way up
    (`mirror` = periodic.prep() output). NaN when it can't be measured (the gate then says not measured)."""
    try:
        t, f, sd, _ = mirror
        return periodic.mirror_strength(t, f, sd, periodic.ref_duration(star or {}), float(peak['P']), peak.get('mode'), **kw)
    except (KeyError, TypeError, ValueError):
        return float('nan')
