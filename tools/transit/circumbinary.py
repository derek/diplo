"""Search an eclipsing binary's light curve for a planet that orbits BOTH stars (circumbinary).

In plain words: a planet circling two stars does not cross in front of its star at a steady rhythm.
The star it crosses is itself swinging around its partner, so each crossing comes up to a day or
more early or late, and lasts longer or shorter, depending on where the star is in its own orbit.
An ordinary repeating-dip search stacks dips that arrive on a fixed beat, so it cannot add these up
(TOI-1338 b's ten dips scatter by 15 hours around the best fixed beat), and searching for each dip
on its own leaves each one too weak to stand out (the 2026-11-26 hunt missed TOI-1338 b that way).

The fix used here is a change of clock. We know exactly when the star is where, from the binary's
own eclipses. For a trial "swing size" A (how many days the star's swing shifts the crossing, at
most), every timestamp is moved by the star's position at that moment:

    u = t - A * s(t)            s(t) = the star's sideways position, from -1 to +1

On the corrected clock u the planet's crossings are evenly spaced again AND all the same length, so
the toolkit's ordinary box search (`periodic._bls`) can stack them. We try a grid of swing sizes and
keep, at every trial period, the best one. For TOI-1338 b this takes the scatter of the dip times
from 15 hours to 1.5 hours (searches/TTS-0028/).

What the star's swing can be is limited by physics: A <= Pb^(2/3) Pp^(1/3) / (2 pi) for a star that
carries the whole swing, half that for equal stars, so the grid is bounded and no free dip-by-dip
shifts are allowed. That bound is what keeps the false-alarm level low.

    from transit import data, circumbinary as cb
    L = data.load(260128333, 'spoc2min')
    B = cb.Binary(P=14.608557, T0=1585.169)             # the binary's own period and primary-eclipse time
    res = cb.search(L, B)                                # {'peaks': [{P, A, t0u, dur, depth, sde, ...}]}
    null = cb.search(L, B, invert=True)                  # same search, upside-down light curve
    V = cb.vet(res['prepped'], B, res['peaks'][0])       # per-dip numbers for the gates
    cb.transit_times(B, P, A, t0u, tmin, tmax)           # when the dips are, in ordinary time

Limits (also in docs/TOOLKIT.md): the planet's orbit is taken as a steady circle around the pair's
centre of mass, in the same plane and direction as the binary. A strongly eccentric or precessing
planet orbit drifts off this model over years; a planet whose period is an exact multiple of the
binary's is rejected with the binary's own eclipse leftovers.
"""
import math
from dataclasses import dataclass

import numpy as np

from . import data as _data
from . import periodic as _per

BIN_MIN = 30.0           # minutes: circumbinary transits last hours
WIN = 1.5                # days: running-median window for the slow trend
PMIN_OVER_PB = 4.0       # planets closer than ~4 binary periods are unstable (Holman & Wiegert 1999)
PMAX = 300.0
A_FRAC = 0.6             # swing sizes searched, as a share of the largest possible, both signs. The heavier star
                         # swings at most 0.5; 0.5-0.6 with the opposite sign is the lighter star of a pair with
                         # mass ratio > 0.67 (a fainter partner dilutes the dip too much to matter); the opposite
                         # sign also covers a T0 that marks the other star's eclipse, and backwards orbits
D0_REF = 0.2             # days at P = 10 d: trial durations are 0.33-1.5 x D0_REF (P/10)^(1/3)
ECL_SIGMA = 5.0          # phase bins this far below the out-of-eclipse level are eclipse
ECL_MIN_DEPTH = 5e-4
DEPTH_MAX = 0.05         # deeper dips are stars, not planets
ECL_PAD = 0.02           # days added on each side of the eclipse mask


@dataclass
class Binary:
    """The eclipsing pair. P (days), T0 = a time of primary eclipse (BTJD: the deeper eclipse, i.e. the
    star being crossed is BEHIND its partner). ecc and omega (radians, of the star eclipsed at T0) if
    known; 0 and pi/2 otherwise (a circular orbit)."""
    P: float
    T0: float
    ecc: float = 0.0
    omega: float = math.pi / 2


def _kepler(M, e):
    E = M + e * np.sin(M)
    for _ in range(30):
        E = E - (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
    return E


def star_track(t, B):
    """Sideways position s(t) of the star eclipsed at T0, in units of its orbit's size (-1..+1 for a
    circle). Zero at T0, when that star is exactly behind its partner; sign chosen so that a planet
    going round the same way as the binary has a positive swing size A."""
    t = np.asarray(t, float)
    if B.ecc <= 0:
        return -np.sin(2 * np.pi * (t - B.T0) / B.P)
    e, w = B.ecc, B.omega
    f0 = np.pi / 2 - w                       # true anomaly at the T0 eclipse
    E0 = 2 * np.arctan2(np.sqrt(1 - e) * np.sin(f0 / 2), np.sqrt(1 + e) * np.cos(f0 / 2))
    M = 2 * np.pi * (t - B.T0) / B.P + (E0 - e * np.sin(E0))
    E = _kepler(np.mod(M, 2 * np.pi), e)
    f = 2 * np.arctan2(np.sqrt(1 + e) * np.sin(E / 2), np.sqrt(1 - e) * np.cos(E / 2))
    return (1 - e * np.cos(E)) * np.cos(w + f)


def warp(t, A, B):
    """The corrected clock: u = t - A s(t)."""
    return np.asarray(t, float) - A * star_track(t, B)


def full_swing(Pb, Pp):
    """Largest possible swing size (days) for a planet of period Pp: the star's orbit radius divided
    by the planet's speed, for a star carrying all of the pair's motion (Kepler's third law; the
    masses cancel)."""
    return Pb ** (2 / 3.) * Pp ** (1 / 3.) / (2 * np.pi)


def _crossings(B, P, A, t0u, tmin, tmax):
    """(times, duration factors, passage numbers) of every crossing between tmin and tmax.
    A passage is one trip of the planet across our line of sight (one n in t - A s(t) = t0u + n P).
    Around a fast binary the star can come round again before the planet has moved on, so one passage
    can hold several crossings."""
    n = np.arange(np.floor((tmin - abs(A) * 1.5 - t0u) / P), np.ceil((tmax + abs(A) * 1.5 - t0u) / P) + 1)
    tt, stretch, npass = [], [], []
    for k in n:
        u0 = t0u + k * P
        # the clock can fold back on itself when the star outruns the planet: scan for every root
        npt = int(np.clip(40 * (3.2 * abs(A) + 0.02) / B.P, 400, 20000))
        x = np.linspace(u0 - 1.6 * abs(A) - 0.01, u0 + 1.6 * abs(A) + 0.01, npt)
        g = warp(x, A, B) - u0
        last = None
        for i in np.where(np.sign(g[:-1]) * np.sign(g[1:]) <= 0)[0]:
            a, b = x[i], x[i + 1]
            ga = g[i]
            for _ in range(40):
                m = 0.5 * (a + b); gm = float(warp(m, A, B) - u0)
                if ga * gm <= 0:
                    b = m
                else:
                    a, ga = m, gm
            tc = 0.5 * (a + b)
            if last is not None and abs(tc - last) < 1e-6:
                continue
            last = tc
            h = 1e-3
            du = float(warp(tc + h, A, B) - warp(tc - h, A, B)) / (2 * h)
            tt.append(tc); stretch.append(1.0 / max(abs(du), 0.05)); npass.append(int(k))
    tt, stretch, npass = np.array(tt), np.array(stretch), np.array(npass, dtype=int)
    m = (tt >= tmin) & (tt <= tmax)
    return tt[m], stretch[m], npass[m]


def transit_times(B, P, A, t0u, tmin, tmax):
    """Mid-times (ordinary clock) of every crossing between tmin and tmax, with the factor by which
    each one's duration differs from the corrected-clock duration. Solves t - A s(t) = t0u + n P."""
    tt, stretch, _ = _crossings(B, P, A, t0u, tmin, tmax)
    return tt, stretch


# ---------------------------------------------------------------- the binary's own signal

def _phase_median(t, f, P, nb):
    k = np.minimum((((t / P) % 1) * nb).astype(int), nb - 1)
    order = np.argsort(k, kind='stable'); ks = k[order]; fs = f[order]
    edges = np.searchsorted(ks, np.arange(nb + 1))
    med = np.full(nb, np.nan)
    for i in range(nb):
        if edges[i + 1] - edges[i] >= 5:
            med[i] = np.median(fs[edges[i]:edges[i + 1]])
    return k, med


def _smooth_phase_curve(med, ok, nharm=3):
    """The binary's smooth out-of-eclipse pattern (egg-shaped stars, reflection, spots that keep step):
    a 3-harmonic wave fitted to the folded light curve, with points far BELOW the fit dropped and the
    fit repeated, so the eclipses do not drag it down."""
    nb = len(med)
    ph = 2 * np.pi * (np.arange(nb) + 0.5) / nb
    X = np.column_stack([np.ones(nb)] + [g(k * ph) for k in range(1, nharm + 1) for g in (np.cos, np.sin)])
    keep = ok.copy()
    fit = np.full(nb, np.nanmedian(med))
    for _ in range(10):
        if keep.sum() < 4 * X.shape[1]:
            break
        c, *_ = np.linalg.lstsq(X[keep], med[keep], rcond=None)
        fit = X @ c
        r = med - fit
        sig = 1.4826 * np.median(np.abs(r[keep] - np.median(r[keep])))
        new = ok & (r > -3 * max(sig, 1e-6))
        if (new == keep).all():
            break
        keep = new
    return fit


def _eclipse_bins(t, f, P, pad):
    """Phase bins (10 min wide) that sit below the binary's smooth out-of-eclipse pattern, padded.
    (The 2026-11-26 hunt compared with a flat level instead, so the low half of every egg-shape or spot
    wave was cut out as "eclipse": a median 23% of each light curve.)"""
    nb = int(np.clip(P / (10 / 1440.), 100, 4000))
    k, med = _phase_median(t, f, P, nb)
    ok = np.isfinite(med)
    if ok.sum() < 30:
        return np.zeros(len(t), bool), k, med
    base = _smooth_phase_curve(med, ok)
    dif = np.diff(med[ok])
    sig = 1.4826 * np.nanmedian(np.abs(dif - np.nanmedian(dif))) / np.sqrt(2)
    low = ok & (med < base - max(ECL_SIGMA * sig, ECL_MIN_DEPTH))
    padb = int(np.ceil(pad / P * nb)) + 1
    m = np.zeros(nb, bool)
    for i in np.where(low)[0]:
        m[np.arange(i - padb, i + padb + 1) % nb] = True
    return m[k], k, med


def refine_period(t, f, P, frac=0.01):
    """Re-fit the binary's period from its own eclipses (the deepest repeating dip within +-frac of
    the catalogue period). A catalogue period off by 0.3% (TIC 396720998) puts the eclipse cut-outs
    in the wrong place after a few years. Returns (P, T0 of the deepest eclipse)."""
    B = t[-1] - t[0]
    b = 10 / 1440.
    tb, fb, _ = _per.binlc(t, f, b)
    y = 1.0 - fb / np.median(fb)
    step = 0.01 * P / max(B / P, 1.0)                  # 1% of a cycle of drift over the baseline
    Pg = np.arange(P * (1 - frac), P * (1 + frac) + step, step)
    D0 = max(0.02 * P, 0.02) / (P / 10) ** (1 / 3.)    # box ~ 0.7-3% of the period
    best, bt0, bk, bdep = _per._bls(tb, y, Pg, _per.KD, D0 / 6.0, tb[0])
    i = int(np.argmax(best))
    return float(Pg[i]), float(bt0[i])


def _ecc_for_secondary(phi2):
    """Eccentricity (with the long axis taken sideways-on, omega = 0 or pi) that puts the other eclipse
    at phase phi2 after T0. The part of the eccentricity along the line of sight does not move the
    eclipse and cannot be read off the timing, so it is left at zero."""
    d = phi2 - 0.5
    if abs(d) < 0.003:
        return 0.0, math.pi / 2
    w = 0.0 if d > 0 else math.pi
    lo, hi = 0.0, 0.95
    for _ in range(40):
        e = 0.5 * (lo + hi)
        B = Binary(1.0, 0.0, e, w)
        x = np.linspace(0.02, 0.98, 4000); s = star_track(x, B)
        i = np.where(np.sign(s[:-1]) != np.sign(s[1:]))[0]
        z = x[i[0]] if len(i) else 0.5
        if abs(z - 0.5) < abs(d):
            lo = e
        else:
            hi = e
    return float(0.5 * (lo + hi)), w


def binary_from_lightcurve(L, P_cat, refine=0.01):
    """Measure the binary from its own light curve: period re-fitted around the catalogue value, T0 of
    the deeper eclipse, and (if the other eclipse is seen away from phase 0.5) the eccentricity that
    its timing implies. Returns (Binary, info)."""
    g = _data.good(L)
    t, f = L['t'][g], L['f'][g].astype(float)
    P, T0 = refine_period(t, f, P_cat, refine)
    nb = int(np.clip(P / (10 / 1440.), 100, 4000))
    k, med = _phase_median(t - T0 + 0.5 * P / nb, f, P, nb)       # bin 0 centred on T0
    ok = np.isfinite(med)
    info = dict(P_cat=float(P_cat), P=P, T0=T0, secondary_phase=None)
    ecc, w = 0.0, math.pi / 2
    if ok.sum() > 0.5 * nb:
        base = np.nanmedian(med)
        dif = np.diff(med[ok])
        sig = 1.4826 * np.nanmedian(np.abs(dif - np.nanmedian(dif))) / np.sqrt(2)
        ph = np.arange(nb) / nb
        depth = np.where(ok, base - med, 0.0)
        info['primary_depth'] = float(np.max(depth[(ph < 0.02) | (ph > 0.98)], initial=0.0))
        away = (ph > 0.1) & (ph < 0.9)
        j = int(np.argmax(np.where(away, depth, 0.0)))
        if depth[j] > max(ECL_SIGMA * sig, ECL_MIN_DEPTH):
            lo = j
            while lo > 0 and depth[lo - 1] > 0.5 * depth[j]:
                lo -= 1
            hi = j
            while hi < nb - 1 and depth[hi + 1] > 0.5 * depth[j]:
                hi += 1
            phi2 = float(0.5 * (ph[lo] + ph[hi]))
            info.update(secondary_phase=phi2, secondary_depth=float(depth[j]))
            ecc, w = _ecc_for_secondary(phi2)
    info.update(ecc=ecc, omega=w)
    return Binary(P, T0, ecc, w), info


def remove_binary(t, f, sec, B, invert=False):
    """Cut out the eclipses and divide out the rest of the binary's regular brightness pattern.
    Returns (keep mask, cleaned flux, info). The eclipse mask is the union of the fold of all data and
    the fold of each observing season on its own (eclipse times that drift by hours over years, e.g.
    TIC 55652896, smear out of the all-data fold but are sharp within a season)."""
    emask, k, med = _eclipse_bins(t, f, B.P, ECL_PAD)
    for idx in _per.seasons(t):
        if len(idx) < 2000 or (t[idx[-1]] - t[idx[0]]) < 3 * B.P:
            continue
        m2, _, _ = _eclipse_bins(t[idx], f[idx], B.P, ECL_PAD)
        emask[idx] |= m2
    f = f.copy()
    ok = np.isfinite(med)
    if ok.sum() >= 20:
        nb = len(med)
        f = f / np.interp(np.arange(nb), np.where(ok)[0], med[ok], period=nb)[k]
    persec = 0
    if B.P < 6.5:                                # >= 4 binary cycles in a sector: refit the pattern per sector
        nb2 = int(np.clip(B.P / (20 / 1440.), 40, 400))
        for s in np.unique(sec):
            m = (sec == s) & ~emask
            if m.sum() < 5 * nb2:
                continue
            k2, med2 = _phase_median(t[m], f[m], B.P, nb2)
            g2 = np.isfinite(med2)
            if g2.sum() < 0.5 * nb2:
                continue
            mod2 = np.interp(np.arange(nb2), np.where(g2)[0], med2[g2], period=nb2)
            ms = sec == s
            ks = np.minimum((((t[ms] / B.P) % 1) * nb2).astype(int), nb2 - 1)
            f[ms] = f[ms] / mod2[ks]
            persec += 1
    return ~emask, f, dict(eclipse_frac=float(emask.mean()), per_sector_fits=persec)


def prep(L, B, invert=False, bin_min=BIN_MIN, win=WIN):
    """Good cadences -> binary removed -> (flipped for the null) -> 30-min bins -> slow trend removed ->
    clipped. Returns (t, flux, scatter, info) like periodic.prep; times are on the ordinary clock."""
    g = _data.good(L)
    if g.sum() < 500:
        raise _data.Unavailable('fewer than 500 good cadences')
    t, f, sec = L['t'][g], L['f'][g].astype(float), L['s'][g]
    keep, f, info = remove_binary(t, f, sec, B)
    if keep.sum() < 500:
        raise _data.Unavailable('all data inside the eclipse cut-outs')
    t, f, sec = t[keep], f[keep], sec[keep]
    if invert:
        f = 2.0 - f
    b = bin_min / 1440.
    tb, fb, cnt = _per.binlc(t, f, b)
    # half-empty bins (cut-out edges) are noisy. "Half" is judged against that sector's own cadence:
    # sectors come at 30, 10 or 2 minutes per point
    _, sb, _ = _per.binlc(t, sec.astype(float), b)
    full = np.zeros(len(tb), bool)
    for s_ in np.unique(sec):
        m = np.round(sb) == s_
        if m.any():
            full[m] = cnt[m] >= 0.5 * np.median(cnt[m])
    tb, fb = tb[full], fb[full]
    fl = _per.detrend(tb, fb, win, b)
    ok = np.isfinite(fl)
    tb, fl = tb[ok], fl[ok]
    if len(tb) < 200:
        raise _data.Unavailable('too little data after detrending')
    sd = 1.4826 * np.median(np.abs(fl - np.median(fl)))
    if not sd > 0:
        raise _data.Unavailable('zero scatter after detrending')
    # flares up; wild points down, but never anything shallower than DEPTH_MAX (Kepler-16 b's 1.7% dips are
    # 40x the scatter and were being thrown out as wild points)
    keep = (fl < 1 + 4 * sd) & (fl > 1 - max(20 * sd, DEPTH_MAX))
    info.update(win=win, bin_min=bin_min, invert=invert)
    return tb[keep], fl[keep], float(sd), info


# ---------------------------------------------------------------- the search

def swing_grid(B, pmax, step):
    n = int(np.floor(A_FRAC * full_swing(B.P, pmax) / step))
    return step * np.arange(-n, n + 1)


def search(L, B, invert=False, pmin=None, pmax=PMAX, npeaks=5, swing=True, prepped=None, d0=D0_REF, bin_min=BIN_MIN):
    """Box search on the corrected clock for every trial swing size. `swing=False` searches the ordinary
    clock only (A = 0): the comparison that shows what the correction buys.
    Returns dict(peaks=[...], prepped=(t, f, sd, info), ...). Peaks are sorted by SDE: how far the peak
    stands above the period spectrum's own running median, in robust sigmas (periodic.sde), where the
    spectrum is, at each period, the best score over all swing sizes."""
    t, f, sd, info = prepped if prepped is not None else prep(L, B, invert=invert, bin_min=bin_min)
    D0 = d0
    span = t[-1] - t[0]
    pmin = max(PMIN_OVER_PB * B.P, 2.0) if pmin is None else pmin
    pmax = min(pmax, span / 2.0)
    if not pmax > pmin * 1.2:
        raise _data.Unavailable('baseline too short for a planet beyond 4 binary periods')
    P = _per.grid(span, D0, pmin, pmax)
    y = 1.0 - f
    step = D0 * (pmin / 10) ** (1 / 3.) / 3.0                 # a third of the typical duration at pmin
    As = swing_grid(B, pmax, step) if swing else np.array([0.0])
    best = np.zeros(len(P)); bA = np.zeros(len(P)); bt0 = np.zeros(len(P)); bk = np.zeros(len(P), np.int64)
    bdep = np.zeros(len(P))
    fs = full_swing(B.P, P)
    for A in As:
        i0 = int(np.searchsorted(A_FRAC * fs, abs(A)))            # periods where this swing size is possible
        if i0 >= len(P):
            continue
        u = warp(t, A, B)
        b, t0, k, dep = _per._bls(u, y, P[i0:], _per.KD, D0 / 6.0, t[0])
        b = b / sd ** 2
        better = b > best[i0:]
        sl = np.arange(i0, len(P))[better]
        best[sl] = b[better]; bA[sl] = A; bt0[sl] = t0[better]; bk[sl] = k[better]; bdep[sl] = dep[better]
    z = _per.sde(best)
    med = float(np.median(best)); mad = float(1.4826 * np.median(np.abs(best - med)))
    peaks, taken = [], []
    for j in np.argsort(-z)[:5000]:
        if len(peaks) >= npeaks:
            break
        if any(_per._is_harmonic(P[j], P[i]) for i in taken):
            continue
        taken.append(j)
        peaks.append(dict(P=float(P[j]), A=float(bA[j]), t0u=float(bt0[j]),
                          dur=float(bk[j] * D0 / 6 * (P[j] / 10) ** (1 / 3.)), depth=float(bdep[j]),
                          sde=float(z[j]), power=float(best[j]), snr_stack=float(math.sqrt(best[j])),
                          zglob=float((best[j] - med) / mad) if mad > 0 else 0.0, pratio=float(best[j] / med) if med > 0 else 0.0, mode='circumbinary' if swing else 'fixed-beat',
                          P_over_Pb=float(P[j] / B.P)))
    return dict(n=int(len(t)), sd=sd, D0=D0, invert=invert, pmin=float(pmin), pmax=float(pmax),
                n_periods=int(len(P)), n_swings=int(len(As)), swing_step=float(step), peaks=peaks,
                prepped=(t, f, sd, info), **{k: v for k, v in info.items() if k != 'invert'})


# ---------------------------------------------------------------- per-dip numbers for the gates

def _box_scatter(t, f, i0, n, dur, tc, span=20.0):
    """Measured scatter of n-point averages near time tc (within +-span days, the dip itself left out).
    Averages of real data scatter more than single points divided by sqrt(n) would suggest (spots,
    leftover binary signal), and by a different amount in each sector; this is the honest error bar."""
    lo, hi = np.searchsorted(t, [tc - span, tc + span])
    if hi - lo < 6 * n:
        return math.nan
    x = f[lo:hi]; tx = t[lo:hi]
    c = np.concatenate([[0.0], np.cumsum(x)])
    m = (c[n:] - c[:-n]) / n
    ok = (tx[n - 1:] - tx[:len(m)] < 1.5 * dur + 0.05) & (np.abs(tx[:len(m)] + 0.5 * dur - tc) > 1.5 * dur)
    if ok.sum() < 20:
        return math.nan
    v = m[ok]
    return float(1.4826 * np.median(np.abs(v - np.median(v))))


def vet(prepped, B, pk):
    """Measure every predicted crossing of one peak on the ordinary clock. Returns a dict the
    circumbinary gates read (calibration/circumbinary_gates_v*.yaml). The unit of evidence is the
    PASSAGE (one trip of the planet across the line of sight), not the crossing: around a fast binary
    one passage holds several crossings a few hours apart, and a single flare or glitch can fill all of
    them (the first null run of the 282 binaries: one event counted as "3 crossings").
      ntr            passages with at least one crossing half covered by data
      ncross         crossings measured (overlapping ones in a passage merged into one window)
      snr            combined signal-to-noise for one common depth, with each crossing's error bar
                     taken from the measured scatter of same-length averages nearby
      max_ev_frac    largest share of the signal carried by a single passage
      max_ev_excess  largest amount by which one passage's share exceeds the share its length and
                     noise entitle it to. Crossings differ in length by a factor of 2-3 (slow and fast
                     passes), so a long one rightly carries more; a glitch carries more than its due
      depth_med_over_mean   median / mean passage depth (glitch piles give < 0.5)
      phase_spread   how widely the crossings are spread over the binary's cycle (0 = all at the same
                     binary phase, which is what leftovers of the binary's own eclipses do; 1 = even)
      frac_missing   share of passages in good data that show no dip (< 1 sigma)
      n_seen         passages whose own dip is at least 3 sigma (two big events plus an empty third
                     passage is not three sightings: most strong null signals looked like that)
    """
    t, f, sd, _ = prepped
    cad = float(np.median(np.diff(t)))
    tt, st, npass = _crossings(B, pk['P'], pk['A'], pk['t0u'], t[0], t[-1])
    wins = []                                             # [passage, start, end], overlaps within a passage merged
    for tc, s, k in sorted(zip(tt, st, npass)):
        lo, hi = tc - 0.5 * pk['dur'] * s, tc + 0.5 * pk['dur'] * s
        if wins and wins[-1][0] == k and lo <= wins[-1][2]:
            wins[-1][2] = max(wins[-1][2], hi)
        else:
            wins.append([int(k), lo, hi])
    rows = []
    for k, lo, hi in wins:
        d = hi - lo; tc = 0.5 * (lo + hi)
        i0, i1 = np.searchsorted(t, [lo, hi])
        n = i1 - i0
        if n < max(2, 0.5 * d / cad):
            continue
        dep = 1.0 - float(np.mean(f[i0:i1]))
        err = _box_scatter(t, f, i0, n, d, tc)
        if not err == err:
            continue
        err = max(err, sd / math.sqrt(n))                 # never better than uncorrelated noise
        rows.append(dict(tc=float(tc), dur=float(d), depth=dep, err=err, n=int(n), passage=k,
                         bphase=float(((tc - B.T0) / B.P) % 1)))
    out = dict(P=pk['P'], A=pk['A'], t0u=pk['t0u'], dur=pk['dur'], sde=pk.get('sde'), power=pk.get('power'),
               P_over_Pb=pk['P'] / B.P, events=rows, ncross=len(rows), ntr=len({r['passage'] for r in rows}))
    if not rows:
        out.update(snr=math.nan, max_ev_frac=math.nan, max_ev_excess=math.nan, depth_med_over_mean=math.nan,
                   phase_spread=math.nan, frac_missing=math.nan, depth=math.nan, n_seen=0)
        return out
    dep = np.array([r['depth'] for r in rows]); err = np.array([r['err'] for r in rows])
    pas = np.array([r['passage'] for r in rows])
    w = 1 / err ** 2
    d0 = float(np.sum(w * dep) / np.sum(w))
    share = w * dep * d0                                  # each crossing's share of snr^2 = d0^2 sum(w)
    tot = float(np.sum(share))
    up = np.unique(pas)
    pw = np.array([w[pas == k].sum() for k in up])                       # per passage: weight,
    pdep = np.array([np.sum(w[pas == k] * dep[pas == k]) for k in up]) / pw   # depth,
    pshare = np.array([share[pas == k].sum() for k in up])               # share of the signal
    ph = 2 * np.pi * np.array([r['bphase'] for r in rows])
    out.update(depth=d0, snr=float(d0 * math.sqrt(np.sum(w))),
               max_ev_frac=float(np.max(pshare) / tot) if tot > 0 else math.nan,
               max_ev_excess=float(np.max(pshare / tot - pw / np.sum(w))) if tot > 0 else math.nan,
               depth_med_over_mean=float(np.median(pdep) / np.mean(pdep)) if np.mean(pdep) > 0 else math.nan,
               phase_spread=float(1 - np.hypot(np.mean(np.cos(ph)), np.mean(np.sin(ph)))),
               frac_missing=float(np.mean(pdep * np.sqrt(pw) < 1.0)),
               n_seen=int(np.sum(pdep * np.sqrt(pw) >= 3.0)))
    return out


# ---------------------------------------------------------------- gates

def load_gates(version):
    import os, yaml
    from .paths import CAL_DIR
    path = os.path.join(CAL_DIR, f'circumbinary_gates_v{version}.yaml')
    with open(path) as fh:
        cal = yaml.safe_load(fh)
    cal['_path'] = path
    return cal


def gate(V, cal, known=None, disabled=()):
    """Cheap gates on one vetted peak, in calibration order. Fail-closed: a missing or non-finite number
    is 'unmeasured' and never passes. `known`: dict(host=bool|None, tce_periods=list|None) from the
    TOI/CTOI lists and the SPOC TCE list (transit.known.for_star; None = list unavailable = unmeasured). Returns a list of outcome.Check."""
    from .outcome import Check, PASS, FAIL, UNMEASURED, compare, num, ok
    out = []
    for g in cal['gates']:
        gid = g['id']
        if gid in disabled:
            out.append(Check(gid, PASS, None, 'DISABLED')); continue
        kind = g.get('kind', 'numeric')
        if kind == 'not_known':
            v = (known or {}).get(g['field'])
            out.append(Check(gid, UNMEASURED, None, 'not known', 'catalogue unavailable') if v is None else
                       Check(gid, FAIL if v else PASS, bool(v), 'not known'))
            continue
        if kind == 'not_tce_multiple':              # a strictly periodic signal (found with no clock correction)
            tp = (known or {}).get(g['field'])      # at a whole multiple of a SPOC TCE period is that TCE again
            P, A = num(V.get('P')), num(V.get('A'))
            if tp is None or not (ok(P) and ok(A)):
                out.append(Check(gid, UNMEASURED, None, 'not a TCE multiple',
                                 'TCE list unavailable' if tp is None else 'period or swing not measured')); continue
            hit = None
            if A == 0:
                st = g.get('step', 1.0)                # 0.5: an eclipsing binary listed as a TCE also dips halfway
                for pt in tp:
                    k = round(P / pt / st) * st if pt > 0 else 0
                    if st <= k <= g['max_multiple'] and abs(P / (k * pt) - 1) < g['tolerance']:
                        hit = (k, pt); break
            out.append(Check(gid, FAIL if hit else PASS, None if hit is None else float(hit[1]), 'not a TCE multiple',
                             '' if hit is None else f'{hit[0]:g} x the {hit[1]:.4f} d TCE'))
            continue
        x = num(V.get(g['field']))
        cut = g.get('cut')
        if 'cut_by_ntr' in g:                       # one null cutoff per class of crossing count: [[min ntr, cut], ...]
            n = num(V.get('ntr'))
            cls = [c for m, c in g['cut_by_ntr'] if ok(n) and n >= m]
            if not cls:
                out.append(Check(gid, UNMEASURED, None, g['op'], 'no crossings measured')); continue
            cut = cls[-1]
        out.append(compare(gid, x, g['op'], cut))
    return out


# ---------------------------------------------------------------- fake circumbinary planets

def inject(L, B, P, depth, dur_h, t_conj, q=0.3, ecc_p=0.0, omega_p=0.0, star='primary', ing=0.15):
    """Plant a fake circumbinary planet. NOT made with the search's own shortcut: the planet moves on
    its own (possibly eccentric) Kepler orbit around the centre of mass, the star on the binary orbit,
    and a dip is drawn wherever the two line up, as long as the planet is on the near side, with a
    length set by their relative speed at that moment.
      P, t_conj   planet period and a time it passes the near side of the centre of mass
      depth       fractional dip depth;  dur_h  duration (hours) of a crossing of a star at rest
      q           mass ratio M2/M1 (sets how far the crossed star swings);  star  'primary' or 'secondary'
    Returns (L2, list of crossing times)."""
    t = L['t']
    lim = q / (1 + q) if star == 'primary' else -1 / (1 + q)
    # units: planet semi-major axis = 1. Star orbit radius in those units, from Kepler's third law.
    a_star = lim * (B.P / P) ** (2 / 3.)
    tg = np.arange(t[0] - 1, t[-1] + 1, 2 / 1440.)
    e = ecc_p
    f0 = np.pi / 2 - omega_p
    E0 = 2 * np.arctan2(np.sqrt(1 - e) * np.sin(f0 / 2), np.sqrt(1 + e) * np.cos(f0 / 2))
    M = 2 * np.pi * (tg - t_conj) / P + (E0 - e * np.sin(E0))
    E = _kepler(np.mod(M, 2 * np.pi), e) if e > 0 else np.mod(M, 2 * np.pi)
    fp = 2 * np.arctan2(np.sqrt(1 + e) * np.sin(E / 2), np.sqrt(1 - e) * np.cos(E / 2))
    r = 1 - e * np.cos(E)
    xp = -r * np.cos(omega_p + fp)                 # planet in front (near side) moves in +x
    near = r * np.sin(omega_p + fp) > 0
    xs = a_star * star_track(tg, B)
    R = (dur_h / 24.) * np.pi / P                  # star radius in the same units: dur = 2R / speed, speed = 2 pi / P
    x = np.abs(xp - xs) / R
    prof = np.where(near, np.clip((1 - x) / (2 * ing), 0, 1), 0.0)
    L2 = dict(L)
    L2['f'] = L['f'] * (1 - depth * np.interp(t, tg, prof))
    inside = prof > 0
    edges = np.flatnonzero(np.diff(inside.astype(int)))
    starts, ends = edges[::2], edges[1::2]
    times = [float(0.5 * (tg[a] + tg[b])) for a, b in zip(starts, ends)]
    return L2, times
