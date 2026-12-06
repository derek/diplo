"""Search a light curve for repeating box-shaped dips (BLS), and the upside-down null.

In plain words: fold the light curve at many trial periods and look for a dip that repeats.
Two scores are computed and the stronger one is kept:
- semi-coherent: each observing season is folded on its own and the seasons' scores are added.
  Tolerant of small period errors, good for stars watched for long continuous stretches;
- coherent: all data folded together on a fine period grid, over the whole period range. Needed for
  stars seen only one or two sectors per season, where a 15-40 day planet gives <= 2 transits per season
  and the semi-coherent score loses it (the main cause of run 2's 12-of-24 recovery), and for stars
  with unequal seasons, where the short seasons add noise but little signal (TOI-7709.01).
Each score spectrum is turned into an SDE (how far a peak stands above the spectrum's own running
median, in robust standard deviations). Unlike run 2 (srch3.sde), no fixed number of grid points is
blanked at the long-period end, which had made periods above ~28 d invisible on short-baseline stars.
Up to 6 peaks per mode at periods to 100 d plus 3 beyond (LONG_PEAKS) are kept, harmonics excluded, and after a strong detection its transits are
masked and the search is repeated so a second planet is not hidden by the first.

    from transit import data, periodic
    L = data.load(tic); st = data.star(tic)
    res = periodic.search(L, st)             # dict with 'peaks': [{P, t0, dur, depth, sde, mode, iter}]
    null = periodic.search(L, st, invert=True)   # same search on the flipped light curve
"""
import math
import os

import numpy as np
from numba import njit, prange
from scipy.ndimage import median_filter

from . import data as _data

SEASON_GAP = 60.0        # days without data that separate observing seasons
PMAX = 400.0             # days: longest trial period (all-data score). Until 27 Nov this was 100 d for both scores
SEMI_PMAX = 100.0        # days: longest trial period of the per-season score (unchanged: above ~100 d a season
                         # holds at most one or two dips, so that score only adds up single bumps)
LONG_FROM = 100.0        # days: peaks beyond this get their own slots (see _peaks)
LONG_PEAKS = 3           # ...at most this many per score
MIN_TRANSITS = 3         # a period is tried only if the data span can hold this many dips (gate G2_ntr asks for 3)
HARMONICS = tuple(sorted({a / b for a in range(1, 6) for b in range(1, 6)}))   # n/m <= 5: aliases of one signal
KD = np.array([2, 4, 6, 9])          # trial durations in phase bins of D0/6: 0.33-1.5 x D0(P)


def ref_duration(star):
    """Typical transit duration (days) at P = 10 d for this star: 0.85 x the central-transit duration
    from the star's density, falling back to run 1/3 values (M dwarfs 0.065 d, K dwarfs 0.13 d)."""
    R, M = _num(star.get('rad')), _num(star.get('mass'))
    if not (M == M and M > 0):
        M = R
    if R == R and R > 0 and M == M and M > 0:
        rho = M / R ** 3
        return 0.85 * 13.0 / 24 * (10 / 365.25) ** (1 / 3) * rho ** (-1 / 3)
    T = _num(star.get('teff'))
    return 0.065 if T == T and T < 3900 else 0.13


def _num(x):
    try:
        return float(x) if x is not None else math.nan
    except (TypeError, ValueError):
        return math.nan


def binlc(t, f, b):
    k = np.floor((t - t[0]) / b).astype(np.int64)
    u, inv, c = np.unique(k, return_inverse=True, return_counts=True)
    return np.bincount(inv, t) / c, np.bincount(inv, f) / c, c


def detrend(t, f, win, cad, mask=None):
    """Two-pass running median per data segment; pass 2 ignores points > 3 sigma from pass 1.
    mask (bool, True = in a known transit): those points are bridged by straight lines between their
    neighbours before both passes, so a deep transit can't pull the baseline down around itself."""
    if mask is not None and mask.any() and (~mask).sum() > 10:
        f_in = f
        f = f.copy()
        f[mask] = np.interp(t[mask], t[~mask], f[~mask])
    else:
        f_in = None
    out = np.full_like(f, np.nan)
    br = np.where(np.diff(t) > 0.3)[0]
    n = int(win / cad) | 1
    for seg in np.split(np.arange(len(t)), br + 1):
        if len(seg) < n // 2:
            continue
        m1 = median_filter(f[seg], size=n, mode='nearest')
        r = f[seg] - m1
        s = 1.4826 * np.median(np.abs(r))
        x = f[seg].copy(); bad = np.abs(r) > 3 * s; x[bad] = m1[bad]
        out[seg] = (f if f_in is None else f_in)[seg] / median_filter(x, size=n, mode='nearest')
    return out


YOUNG_SD_RATIO = 0.8     # the notch cleaning (below) replaces the running median only where it leaves this much less scatter
NOTCH_GAP = 0.5          # x ref_duration: half-width of the gap left around each point (keeps a transit out of its own baseline)
NOTCH_WIN = 2.0          # x ref_duration: half-width of the stretch the local curve is fitted to
NOTCH_PASSES = 3         # fits; points more than 3 sigma from the previous fit are left out of the next


@njit(cache=True)
def _notch_fit(t, f, w, gap_half, win_half):
    """For each point: a weighted quadratic fitted to the points between gap_half and win_half away from it
    (both sides), evaluated at the point. Fewer than 3 points on a side (the ends of a stretch of data): NaN, and
    the point is dropped; a one-sided fit on a star whose light is changing fast is far off (DS Tuc A)."""
    n = len(t)
    out = np.full(n, np.nan)
    lo = 0
    hi = 0
    for i in range(n):
        while lo < n and t[lo] < t[i] - win_half:
            lo += 1
        while hi < n and t[hi] <= t[i] + win_half:
            hi += 1
        S = np.zeros(5)
        Y = np.zeros(3)
        nl = 0
        nr = 0
        for j in range(lo, hi):
            x = t[j] - t[i]
            if abs(x) <= gap_half or w[j] == 0:
                continue
            if x < 0:
                nl += 1
            else:
                nr += 1
            p = 1.0
            for k in range(5):
                S[k] += w[j] * p
                if k < 3:
                    Y[k] += w[j] * p * f[j]
                p *= x
        if nl >= 3 and nr >= 3:
            A = np.empty((3, 3))
            for a in range(3):
                for b in range(3):
                    A[a, b] = S[a + b]
            out[i] = np.linalg.solve(A, Y)[0]
    return out


def detrend_notch(t, f, gap_half, win_half, mask=None, passes=NOTCH_PASSES):
    """Cleaning for strongly spotted (young) stars. The running median assumes the star's light is roughly level
    over its window; on a young star whose light swings by percents within a day it is not, and the median
    either leaves big leftovers (long window) or eats the dip (short window). TTS-0077: DS Tuc A b kept ~20% of
    its depth, HIP 94235 b ~20%. Here the baseline at each point is a local curve (quadratic) through the points
    on both sides, with a gap of +-gap_half left out around the point itself, so a dip up to about 2 x gap_half long
    does not pull its own baseline down (the "notch" idea of Rizzuto et al. 2017, AJ 154, 224, for young K2 stars).
    `mask` (True = in a known transit) is bridged first, as in detrend()."""
    if mask is not None and mask.any() and (~mask).sum() > 10:
        f_in = f
        f = f.copy()
        f[mask] = np.interp(t[mask], t[~mask], f[~mask])
    else:
        f_in = None
    out = np.full_like(f, np.nan)
    br = np.where(np.diff(t) > 0.3)[0]
    for seg in np.split(np.arange(len(t)), br + 1):
        if len(seg) < 20:
            continue
        ts, fs = t[seg], f[seg]
        w = np.ones(len(seg))
        base = None
        for _ in range(passes):
            base = _notch_fit(ts, fs, w, gap_half, win_half)
            r = fs - base
            if not np.isfinite(r).any():                   # stretch too short for a fit on both sides
                break
            s = 1.4826 * np.nanmedian(np.abs(r - np.nanmedian(r)))
            w = (np.abs(r) < 3 * s).astype(np.float64)
        out[seg] = (f if f_in is None else f_in)[seg] / base
    return out


ROT_MAX_P = 3.0          # days: slower spot signals are already removed by the running median
ROT_MIN_POWER = 0.2      # Lomb-Scargle power: only a dominant, clean rotation signal is removed
ROT_BINS = 40
ROT_PASSES = 3           # spot patterns removed per stretch at most (a binary has two spot clocks, plus one spare)
ROT_WIN_SCALE = 0.5      # on a star whose spot pattern was removed, the running-median window is this much shorter...
ROT_WIN_FRAC = 0.5       # ...only when a pattern was removed in at least this share of the stretches
ROT_WIN_MIN = 0.25       # ...but never below this (days), so it follows the faster leftover wobble


def _profile(t, f, Pr, t_ref):
    ph = ((t - t_ref) / Pr) % 1
    k = np.minimum((ph * ROT_BINS).astype(int), ROT_BINS - 1)
    prof = np.array([np.median(f[k == j]) if np.any(k == j) else np.nan for j in range(ROT_BINS)])
    return ph, prof


def remove_rotation(t, f, chunk=7.0, passes=None):
    """Divide out a fast rotator's spot pattern (rotation period < ROT_MAX_P days).

    Done separately in every ~7-day stretch (about 10 turns of a 0.7-day star), because spots evolve and the wobble drifts out of step over
    years (TOI-2267's 0.70-day spots: power 0.16 over all sectors, 0.21-0.76 in each). In each stretch the
    pattern is the median flux at each rotation phase. A transit falls at a different rotation phase each
    time, so the median ignores it; a stretch whose folded pattern is a narrow dip (a short-period transit
    or eclipse, not spots) is left alone.

    Up to ROT_PASSES patterns are removed from each stretch, one after the other, each only if it is still a
    dominant signal (same power cut) in what is left. One light curve can hold more than one spot clock:
    TOI-2267 is two red dwarfs, spinning in 0.70 and 0.49 days, and with only the stronger wobble removed
    the other one (power up to 0.35 per sector) stayed in and kept hiding the planets.

    Returns (flux, info), info None when nothing was removed.
    Applied the same way to the upside-down null (prep flips the flux first)."""
    from astropy.timeseries import LombScargle
    passes = ROT_PASSES if passes is None else passes
    out = f.copy()
    done, skipped, nsig, tried = [], 0, 0, 0
    c = (np.arange(ROT_BINS) + 0.5) / ROT_BINS
    for a in np.arange(t[0], t[-1], chunk):
        m = (t >= a) & (t < a + chunk)
        if m.sum() < 3 * ROT_BINS or np.ptp(t[m]) < 0.6 * chunk:
            continue
        tm, fm = t[m], f[m]
        tried += 1
        for k in range(passes):
            fr, pw = LombScargle(tm, fm).autopower(minimum_frequency=1 / ROT_MAX_P, maximum_frequency=12, samples_per_peak=5)
            i = int(np.argmax(pw))
            if pw[i] < ROT_MIN_POWER:
                break
            Pr = 1 / fr[i]
            ph, prof = _profile(tm, fm, Pr, tm[0])
            if np.isnan(prof).any():
                break
            amp = prof.max() - prof.min()
            if np.mean(prof < prof.max() - 0.5 * amp) < 0.3:       # narrow dip: a transit or eclipse, never removed
                skipped += 1
                break
            model = np.interp(ph, np.r_[c - 1, c, c + 1], np.r_[prof, prof, prof])
            fm = fm / model * np.median(fm)
            nsig += 1
            if k == 0:
                done.append(Pr)
        out[m] = fm
    if not done:
        return f, (dict(skipped_narrow_dips=skipped) if skipped else None)
    return out, dict(P=float(np.median(done)), chunks=len(done), stretches=tried, patterns=nsig,
                     skipped_narrow_dips=skipped)


def _rsd(x):
    x = x[np.isfinite(x)]
    return 1.4826 * float(np.median(np.abs(x - np.median(x)))) if len(x) else np.nan


KEEP_DEEP_DIPS_ENV = 'DIPLO_KEEP_DEEP_DIPS'


NOTCH_CHOICE_ENV = 'DIPLO_NOTCH_CHOICE'      # 'dip_scale:<r>' (0.9 candidate B1); unset = the 15-minute rule
SCORE_RED_ENV = 'DIPLO_SCORE_RED'            # '1' (0.9 candidate A1): each box scored against the noise at its own length


def notch_choice():
    """None (today's rule: 15-minute scatter, ratio YOUNG_SD_RATIO), or the ratio r of the dip-scale rule (B1)."""
    v = os.environ.get(NOTCH_CHOICE_ENV, '')
    if v.startswith('dip_scale:'):
        return float(v.split(':', 1)[1])
    return None


def score_red():
    return os.environ.get(SCORE_RED_ENV) == '1'


def _binned_rsd(t, f, width):
    """Robust scatter of the means of `width`-day bins (bins with at least half the usual count), per stretch."""
    k = np.floor((t - t[0]) / width).astype(np.int64)
    u, inv, c = np.unique(k, return_inverse=True, return_counts=True)
    m = np.bincount(inv, f) / c
    good = c >= 0.5 * np.median(c)
    return _rsd(m[good]) if good.sum() >= 8 else np.nan


def keep_deep_dips():
    """True when the cutoff file in use (periodic_gates v8 on) keeps dips deeper than 20 x the scatter; set by
    gates.load in the environment, so worker processes started by a search see it too. Off by default: older
    cutoff files give exactly their old results."""
    return os.environ.get(KEEP_DEEP_DIPS_ENV) == '1'


def prep_base(L, invert=False, bin_min=15.0, win=None, star=None, derotate=True, notch=None):
    """The part of prep() that does not depend on `mask`: good cadences, flipping for the null, 15-min bins,
    spot-pattern removal, the running-median window, and the choice between the running median and the notch
    cleaning (that choice is always made without the mask). The vetting step cleans one star's light curve
    again for every signal, each time with that signal's dips masked; it computes this once per star and passes
    it to prep(base=...), which then gives exactly the same result as prep() without it (a speed-up only:
    spot-pattern removal was most of the cleaning time)."""
    g = _data.good(L)
    if g.sum() < 100:
        raise _data.Unavailable('fewer than 100 good cadences')
    t, f = L['t'][g], L['f'][g].astype(float)
    if invert:
        f = 2.0 - f
    auto_win = win is None
    if auto_win:
        win = max(0.5, 5 * ref_duration(star or {}) * 1.6)   # >= ~5x the longest trial duration at 10 d
    win0 = win
    b = bin_min / 1440.
    tb, fb, _ = binlc(t, f, b)
    fb0 = fb
    rot = None
    if derotate:
        fb, rot = remove_rotation(tb, fb)
        if auto_win and rot and rot.get('chunks', 0) >= ROT_WIN_FRAC * rot.get('stretches', np.inf):
            # A star that is spotted most of the time. The phase pattern can't follow spots that change within
            # a stretch, or a wobble too weak in some sector to be removed there. A shorter running median mops
            # that up (TOI-2267: leftovers that a 0.5-day window cannot follow kept two of three planets hidden).
            # Only when the shorter window is still at most half a spin: a running median can only follow
            # changes slower than itself, and on faster spinners (0.2-0.3 d) it gained nothing and cost planted
            # planets. Cost where it applies: a 1.5-hour transit loses about a tenth of its depth.
            short = max(ROT_WIN_MIN, ROT_WIN_SCALE * win)
            if short <= 0.5 * rot['P']:
                win = short
    if notch is None:
        notch = auto_win and derotate
    use_notch, fn, D0 = False, None, None
    if notch:
        D0 = ref_duration(star or {})
        fn = detrend_notch(tb, fb0, NOTCH_GAP * D0, NOTCH_WIN * D0)
        # compared with the running median at its full window: the shortened window (above) lowers the scatter
        # partly by eating dips, which is the very thing the notch cleaning avoids
        fm = detrend(tb, fb, win0, b)
        r = notch_choice()
        if r is None:
            use_notch = bool(_rsd(fn) < YOUNG_SD_RATIO * _rsd(fm))
        else:
            # 0.9 candidate B1: compare the two cleanings at the dip's own time scale (bins as long as the reference
            # dip), where the wander that hides a dip lives; the 15-minute scatter is mostly white noise on a faint star
            ok = np.isfinite(fn) & np.isfinite(fm)
            a, c = _binned_rsd(tb[ok], fn[ok], D0), _binned_rsd(tb[ok], fm[ok], D0)
            use_notch = bool(a == a and c == c and a < r * c)
    return dict(tb=tb, fb=fb, fb0=fb0, rot=rot, win=win, b=b, use_notch=use_notch, fn=fn, D0=D0,
                key=(id(L), bool(invert), bin_min, None if auto_win else win0, derotate, notch))


def prep(L, invert=False, bin_min=15.0, win=None, star=None, derotate=True, mask=None, notch=None, base=None):
    """Good cadences -> 15-min bins -> detrended -> clipped (flares up, wild points down).
    For the null, the flux is flipped FIRST, so clipping treats both runs the same way.

    Cleaning: the running median (after removing a fast spinner's spot pattern), except on strongly variable stars,
    where the notch cleaning (detrend_notch, no spot-pattern removal) leaves less than YOUNG_SD_RATIO of the running
    median's scatter: then the notch cleaning is used. The choice is made on the light curve without `mask`, so the
    search and the vetting of its signals use the same cleaning, and the upside-down null is treated the same way.
    `notch`: None = automatic (only when the window and spot removal are left at their defaults), False = never.
    `base`: prep_base() of the same light curve with the same settings, to skip recomputing it (same result)."""
    if base is None:
        base = prep_base(L, invert=invert, bin_min=bin_min, win=win, star=star, derotate=derotate, notch=notch)
    elif base['key'] != (id(L), bool(invert), bin_min, win, derotate,
                         (win is None and derotate) if notch is None else notch):
        raise ValueError('prep: base was made from another light curve or with other settings')
    tb, fb, fb0, b = base['tb'], base['fb'], base['fb0'], base['b']
    win, rot = base['win'], base['rot']
    mk = None
    if mask is not None:                                  # (P, t0, dur): keep this transit out of the baseline
        mP, mt0, md = mask
        mk = np.abs((((tb - mt0) / mP + 0.5) % 1 - 0.5) * mP) < 0.75 * md
    if base['use_notch']:
        D0 = base['D0']
        fl = base['fn'] if mk is None else detrend_notch(tb, fb0, NOTCH_GAP * D0, NOTCH_WIN * D0, mask=mk)
        method = 'notch'
    else:
        fl = detrend(tb, fb, win, b, mask=mk)
        method = 'median'
    ok = np.isfinite(fl)
    # a stretch whose detrended scatter is 0 (flat-lined or repeated values: the running median then returns
    # the point itself) is broken data; left in, it pulls the noise estimate to 0 and the clipping below then
    # throws away the real data (TIC 176873028). Drop such stretches, in the null run the same way.
    dead = np.zeros(len(tb), bool)
    for seg in np.split(np.arange(len(tb)), np.where(np.diff(tb) > 0.3)[0] + 1):
        x = fl[seg][ok[seg]]
        if len(x) and np.median(np.abs(x - np.median(x))) == 0:
            dead[seg] = True
    ok &= ~dead
    tb, fl = tb[ok], fl[ok]
    if len(tb) < 100:
        raise _data.Unavailable('too little data after detrending')
    sd = 1.4826 * np.median(np.abs(fl - np.median(fl)))
    if not sd > 0:
        raise _data.Unavailable('zero scatter after detrending')
    low = fl <= 1 - 20 * sd
    if keep_deep_dips():
        # Keep a low point when the 15-minute bin next to it (same stretch of data) is low too: a glitch is one
        # bin, a dip deeper than 20 x the scatter (a giant planet on a bright star, an eclipse) is several.
        # The old rule deleted the middle of such dips and left their edges (WASP-18: 4 of ~314 bins kept,
        # depth a third of the real one, flatness 124). Applied the same way to the upside-down null.
        near = np.diff(tb) < 1.5 * b
        run = np.zeros(len(tb), bool)
        run[1:] |= low[:-1] & near
        run[:-1] |= low[1:] & near
        low &= ~run
    keep = (fl < 1 + 4 * sd) & ~low
    return tb[keep], fl[keep], float(sd), dict(win=win, bin_min=bin_min, invert=invert, rotation=rot, dead_points=int(dead.sum()),
                                              cleaning=method)


@njit(cache=True, fastmath=True, parallel=True)
def _bls(t, y, P, KD, DB0, tref):
    """Box search: for each period, the best (sum in box)^2 / count over phases and durations."""
    nP = len(P)
    best = np.zeros(nP); bt0 = np.zeros(nP); bk = np.zeros(nP, np.int64); bdep = np.zeros(nP)
    for ip in prange(nP):
        p = P[ip]
        DB = DB0 * (p / 10.0) ** (1 / 3.)
        nb = int(p / DB) + 1
        S = np.zeros(nb); C = np.zeros(nb)
        ip_ = 1.0 / p
        for i in range(len(t)):
            x = (t[i] - tref) * ip_
            b = int((x - np.floor(x)) * nb)
            if b >= nb:
                b = nb - 1
            S[b] += y[i]; C[b] += 1
        for kk in range(len(KD)):
            k = KD[kk]
            s = 0.0; c = 0.0
            for j in range(k):
                s += S[j % nb]; c += C[j % nb]
            for j in range(nb):
                if c >= 3 and s > 0:
                    v = s * s / c
                    if v > best[ip]:
                        best[ip] = v; bt0[ip] = tref + (j + k / 2.0) / nb * p; bk[ip] = k; bdep[ip] = s / c
                jj = (j + k) % nb
                s += S[jj] - S[j]; c += C[jj] - C[j]
    return best, bt0, bk, bdep


@njit(cache=True, fastmath=True, parallel=True)
def _bls_ex(t, y, P, KD, DB0, tref, tex, hw):
    """_bls, except that boxes centred within hw days of tex (folded at each trial period) are not tried. Used by
    the mirror test to leave out the mirror light curve's dips that sit on the signal's own dips."""
    nP = len(P)
    best = np.zeros(nP)
    for ip in prange(nP):
        p = P[ip]
        DB = DB0 * (p / 10.0) ** (1 / 3.)
        nb = int(p / DB) + 1
        S = np.zeros(nb); C = np.zeros(nb)
        ip_ = 1.0 / p
        for i in range(len(t)):
            x = (t[i] - tref) * ip_
            b = int((x - np.floor(x)) * nb)
            if b >= nb:
                b = nb - 1
            S[b] += y[i]; C[b] += 1
        for kk in range(len(KD)):
            k = KD[kk]
            s = 0.0; c = 0.0
            for j in range(k):
                s += S[j % nb]; c += C[j % nb]
            for j in range(nb):
                if c >= 3 and s > 0:
                    cen = tref + (j + k / 2.0) / nb * p
                    dph = (cen - tex) * ip_ + 0.5
                    dph = (dph - np.floor(dph) - 0.5) * p
                    if abs(dph) >= hw:
                        v = s * s / c
                        if v > best[ip]:
                            best[ip] = v
                jj = (j + k) % nb
                s += S[jj] - S[j]; c += C[jj] - C[j]
    return best


@njit(cache=True, fastmath=True, parallel=True)
def _bls_w(t, y, P, KD, DB0, tref, lgd, iw, tex, hw):
    """_bls (hw <= 0) or _bls_ex (hw > 0), with each box's score multiplied by iw (1 / red-noise factor squared) at the box's
    length in days, interpolated in log length on the grid lgd. 0.9 candidate A1. Returns the four arrays of _bls."""
    nP = len(P)
    best = np.zeros(nP); bt0 = np.zeros(nP); bk = np.zeros(nP, np.int64); bdep = np.zeros(nP)
    for ip in prange(nP):
        p = P[ip]
        DB = DB0 * (p / 10.0) ** (1 / 3.)
        nb = int(p / DB) + 1
        S = np.zeros(nb); C = np.zeros(nb)
        ip_ = 1.0 / p
        for i in range(len(t)):
            x = (t[i] - tref) * ip_
            b = int((x - np.floor(x)) * nb)
            if b >= nb:
                b = nb - 1
            S[b] += y[i]; C[b] += 1
        for kk in range(len(KD)):
            k = KD[kk]
            wk = np.interp(np.log(k * p / nb), lgd, iw)
            s = 0.0; c = 0.0
            for j in range(k):
                s += S[j % nb]; c += C[j % nb]
            for j in range(nb):
                if c >= 3 and s > 0:
                    cen = tref + (j + k / 2.0) / nb * p
                    use = True
                    if hw > 0:          # (fastmath: a NaN test is unreliable, so hw <= 0 means "no exclusion")
                        dph = (cen - tex) * ip_ + 0.5
                        dph = (dph - np.floor(dph) - 0.5) * p
                        use = abs(dph) >= hw
                    if use:
                        v = s * s / c * wk
                        if v > best[ip]:
                            best[ip] = v; bt0[ip] = cen; bk[ip] = k; bdep[ip] = s / c
                jj = (j + k) % nb
                s += S[jj] - S[j]; c += C[jj] - C[j]
    return best, bt0, bk, bdep


def red_weights(t, f, sd, D0, pmin=0.5, pmax=PMAX, n=16):
    """(log length grid, 1 / beta^2): beta = scatter of the light curve averaged over each length, over what white
    noise of 15-minute scatter `sd` gives for that many points; never below 1. 0.9 candidate A1."""
    cad = float(np.median(np.diff(t))) if len(t) > 1 else 15 / 1440.
    # one fixed grid of lengths (shortest box at 0.5 d to longest at PMAX), whatever range a caller searches, so the
    # search and the mirror test's re-scoring use identical weights
    lo = D0 / 6.0 * KD.min() * (0.5 / 10.0) ** (1 / 3.)
    hi = D0 / 6.0 * KD.max() * (PMAX / 10.0) ** (1 / 3.)
    d = np.exp(np.linspace(np.log(lo), np.log(hi), n))
    iw = np.ones(n)
    for i, w in enumerate(d):
        r = _binned_rsd(t, f, w)
        npts = max(w / cad, 1.0)
        if r == r and sd > 0:
            beta = r / (sd / np.sqrt(npts))
            iw[i] = 1.0 / max(beta, 1.0) ** 2
    return np.log(d), iw


def grid(baseline, D0, pmin, pmax, os_=1.5):
    """Trial periods: step so the phase drifts by < 1/os of a duration over the baseline.
    The same arguments always give the same periods, so the last few grids are kept and a copy is handed out
    (DIPLO 0.7.2: the mirror test asked for the same grid once per signal, and a long grid takes ~0.4 s to build)."""
    key = (float(baseline), float(D0), float(pmin), float(pmax), float(os_))
    P = _GRIDS.get(key)
    if P is None:
        P = _grid(*key)
        if len(_GRIDS) >= 16:
            _GRIDS.pop(next(iter(_GRIDS)))
        _GRIDS[key] = P
    return P.copy()


_GRIDS = {}


def _grid(baseline, D0, pmin, pmax, os_):
    P = [pmin]
    while P[-1] < pmax:
        D = D0 * (P[-1] / 10) ** (1 / 3) * 0.5
        P.append(P[-1] * (1 + D / (os_ * baseline)))
    return np.array(P)


def seasons(t, gap=SEASON_GAP):
    return np.split(np.arange(len(t)), np.where(np.diff(t) > gap)[0] + 1)


def _pad_linear(x, n):
    """Extend both ends by n points along a robust straight line through the last n points (medians of
    each half, so a peak at the very end does not tilt it). A running median near the ends then follows
    the trend instead of flattening, which made fake peaks at the edges."""
    def line(seg):
        h = len(seg) // 2
        m0, m1 = np.median(seg[:h]), np.median(seg[h:])
        slope = (m1 - m0) / max(h, 1)
        return m0 - slope * (h / 2 - 0.5), slope          # value at index 0, per-point slope
    a0, s0 = line(x[:n]); a1, s1 = line(x[-n:])
    left = a0 + s0 * np.arange(-n, 0)
    right = a1 + s1 * np.arange(n, 2 * n)
    return np.concatenate([left, x, right])


def sde(power, frac=0.02, wmax=2001):
    """Peak strength in robust sigmas above a running median. The window is a fixed FRACTION of the
    spectrum (capped); the ends are extended linearly, so no part of the period range is blanked
    (run 2's srch3.sde blanked the last 300 points: blind above ~28 d on short-baseline stars)."""
    n = len(power)
    if n < 200:
        return np.zeros(n)
    w = int(min(wmax, max(51, frac * n))) | 1
    h = w // 2
    pp = _pad_linear(power, h)
    m = median_filter(pp, size=w, mode='nearest')[h:-h]
    r = power - m
    rp = _pad_linear(np.abs(r), h)
    s = 1.4826 * median_filter(rp, size=w, mode='nearest')[h:-h]
    floor = 0.5 * np.median(s[s > 0]) if (s > 0).any() else 1.0   # a locally flat spectrum can't give infinite SDE
    return np.nan_to_num(r / np.maximum(s, floor))


def coherent_pmin(t, pmin):
    """Shortest period the coherent (all data folded together) score is computed for: the whole range.
    Until 26 Nov it started at a third of the MEDIAN season length, on the idea that the per-season score
    covers shorter periods. It does not when the seasons are unequal: TOI-7709.01 (20.92 d; seasons of 352,
    26 and 78 days, so coherent started at 26 d) scored 4 per season but 16 with all data together, because
    each season adds its own best noise bump to the per-season score while the dip only adds up coherently."""
    return pmin


def max_period(t, pmax=PMAX):
    """Longest trial period: pmax, and no longer than the data span allows MIN_TRANSITS dips
    (P <= span / (MIN_TRANSITS - 1)). Until 27 Nov: min(100, span / 1.5). The 100-day cap made every planet
    above 100 days invisible, however deep (planted fakes at 104-196 days, 5-10x deeper than the noise, with
    3-4 dips in the data: 0 of 7 found), and span / 1.5 tried periods that can only show 2 dips, which gate
    G2_ntr rejects anyway."""
    return float(min(pmax, (t[-1] - t[0]) / (MIN_TRANSITS - 1)))


def _spectra(t, f, sd, D0, pmin, pmax):
    y = 1.0 - f
    DB0 = D0 / 6.0
    out = []
    idx = [i for i in seasons(t) if len(i) > 200]
    if idx:
        Bs = max(t[i[-1]] - t[i[0]] for i in idx)
        P = grid(max(Bs, 27.0), D0, pmin, min(pmax, SEMI_PMAX))
        tot = np.zeros(len(P)); t0 = None; k = None; dep = None; bestseason = np.full(len(P), -1.0)
        for i in idx:
            if score_red():
                lgd, iw = red_weights(t[i], f[i], sd, D0, pmin, min(pmax, SEMI_PMAX))
                b, bt, bk, bd = _bls_w(t[i], y[i], P, KD, DB0, t[0], lgd, iw, 0.0, 0.0)
            else:
                b, bt, bk, bd = _bls(t[i], y[i], P, KD, DB0, t[0])
            tot += b / sd ** 2
            better = b > bestseason
            if t0 is None:
                t0, k, dep = bt.copy(), bk.copy(), bd.copy()
            else:
                t0[better], k[better], dep[better] = bt[better], bk[better], bd[better]
            bestseason = np.maximum(bestseason, b)
        out.append(('semi', P, tot, t0, k, dep))
    # coherent: all data folded together, over the whole period range (see coherent_pmin)
    Pc = coherent_pmin(t, pmin)
    B = t[-1] - t[0]
    if Pc < pmax and len(seasons(t)) > 1:
        P = grid(B, D0, Pc, pmax)
        if score_red():
            lgd, iw = red_weights(t, f, sd, D0, Pc, pmax)
            b, bt, bk, bd = _bls_w(t, y, P, KD, DB0, t[0], lgd, iw, 0.0, 0.0)
        else:
            b, bt, bk, bd = _bls(t, y, P, KD, DB0, t[0])
        out.append(('coherent', P, b / sd ** 2, bt, bk, bd))
    return out


def mirror_strength(t, f, sd, D0, P0, mode, steps=3, pmin=0.5, pmax=PMAX, span_limit=True, exclude=None):
    """Search strength (SDE) of one score `mode` ('semi' or 'coherent') at period P0, for the light curve (t, f, sd)
    as prepared by prep(). Used by the mirror test (gate G1_mirror, periodic_gates v9): (t, f, sd) is then the
    OTHER way up from the signal being judged. A smooth wave (pulsation, a turning spot) is about as strong both
    ways up; a dip is not.

    Same trial periods and the same arithmetic as _spectra and sde, but the box search is run only over the
    window of trial periods that sde() uses to judge the point at P0 (its running-median window), so the value
    equals the full spectrum's SDE there without searching every period. Near either end of the period range the
    full spectrum is computed instead (sde pads the ends). Returns the highest strength within `steps` trial
    periods either side of P0, or NaN when it can't be measured (no such score for this light curve, P0 outside
    its periods, too few trial periods). A period up to 1% past either end of the range counts as the end (a refined
    period can step just outside the search's last trial period). `span_limit=False` lets the range go past what
    the data span allows a search to try (for signals measured at a catalogue period, not found by a search).
    `exclude=(t0, hw)`: boxes centred within hw days of t0 (folded at each trial period) are not tried: the signal's
    own dips, so that cleaning bumps right beside a real dip don't count as a wave (docs/MIRROR.md, refinement)."""
    y = 1.0 - f
    DB0 = D0 / 6.0
    pmax = max_period(t, pmax) if span_limit else float(pmax)
    if mode == 'semi':
        idx = [i for i in seasons(t) if len(i) > 200]
        if not idx:
            return math.nan
        Bs = max(t[i[-1]] - t[i[0]] for i in idx)
        P = grid(max(Bs, 27.0), D0, pmin, min(pmax, SEMI_PMAX))
    elif mode == 'coherent':
        Pc = coherent_pmin(t, pmin)
        if not (Pc < pmax and len(seasons(t)) > 1):
            return math.nan
        idx = None
        P = grid(t[-1] - t[0], D0, Pc, pmax)
    else:
        return math.nan
    n = len(P)
    if n < 200 or not (P[0] / 1.01 <= P0 <= P[-1] * 1.01):
        return math.nan
    j = int(np.argmin(np.abs(P - P0)))
    w = int(min(2001, max(51, 0.02 * n))) | 1        # sde()'s window (frac 0.02, wmax 2001), kept in step with it
    h = w // 2
    lo, hi = j - steps - 2 * h, j + steps + 2 * h + 1
    if lo < 0 or hi > n:                             # near an end: the full spectrum, as the search has it
        lo, hi = 0, n
    Pw = P[lo:hi]

    red = score_red()
    if red:      # same weights as _spectra: per season (semi) or all data (coherent), same length grid
        if idx is None:
            wts = [red_weights(t, f, sd, D0, Pc, pmax)]
        else:
            wts = [red_weights(t[i], f[i], sd, D0, pmin, min(pmax, SEMI_PMAX)) for i in idx]

    def bls_w(tt, yy, Pg, wt):
        tex, hw = (float(exclude[0]), float(exclude[1])) if exclude is not None else (0.0, 0.0)
        return _bls_w(tt, yy, Pg, KD, DB0, t[0], wt[0], wt[1], tex, hw)[0]

    def bls(tt, yy, Pg):
        if exclude is None:
            return _bls(tt, yy, Pg, KD, DB0, t[0])[0]
        return _bls_ex(tt, yy, Pg, KD, DB0, t[0], float(exclude[0]), float(exclude[1]))

    def power(Pg):
        if idx is None:
            return (bls_w(t, y, Pg, wts[0]) if red else bls(t, y, Pg)) / sd ** 2
        tot = np.zeros(len(Pg))
        for n_, i in enumerate(idx):
            tot += (bls_w(t[i], y[i], Pg, wts[n_]) if red else bls(t[i], y[i], Pg)) / sd ** 2
        return tot

    pw = power(Pw)
    if lo == 0 and hi == n:
        z = sde(pw)
    else:                                            # the running median/MAD at the middle points need only the window
        m = median_filter(pw, size=w, mode='nearest')
        r = pw - m
        s = 1.4826 * median_filter(np.abs(r), size=w, mode='nearest')
        # sde() floors the scale at half the median scale over the WHOLE spectrum; that needs the whole spectrum,
        # so it is approximated by the window's own (the floor only matters on a locally flat spectrum)
        floor = 0.5 * np.median(s[s > 0]) if (s > 0).any() else 1.0
        z = np.nan_to_num(r / np.maximum(s, floor))
    k = j - lo
    a, b = max(k - steps, 0), min(k + steps + 1, len(z))
    return float(np.max(z[a:b])) if b > a else math.nan


def _is_harmonic(P, Q, tol=0.002):
    return any(abs(P / (Q * h) - 1) < tol for h in HARMONICS)


def _peaks(specs, D0, n, n_long=None):
    """Top peaks of EACH spectrum separately (each mode has its own null cutoff, so their SDEs are
    not compared with each other), harmonics of a stronger peak in the same mode excluded.
    Up to n peaks at periods up to LONG_FROM days (as before 27 Nov, when the search stopped at 100 d), plus up
    to n_long (default LONG_PEAKS, never more than n) beyond it, so the longer range adds candidates without
    taking slots from shorter periods: a broad noise hump at ~150 d took all 6 slots on one calibration star
    and pushed out a planted 14-day planet. Long peaks within 2% of a stronger long peak are the same hump."""
    n_long = min(n, LONG_PEAKS if n_long is None else n_long)
    cands = []
    for mode, P, pw, t0, k, dep in specs:
        z = sde(pw)
        order = np.argsort(-z)
        short, long_ = [], []
        for j in order[:5000]:
            if len(short) >= n and (len(long_) >= n_long or P[-1] <= LONG_FROM):
                break
            if P[j] <= LONG_FROM:
                if len(short) >= n or any(_is_harmonic(P[j], P[i]) for i in short):
                    continue
                short.append(j)
            else:
                if len(long_) >= n_long or any(_is_harmonic(P[j], P[i]) for i in short + long_) \
                        or any(abs(P[j] / P[i] - 1) < 0.02 for i in long_):
                    continue
                long_.append(j)
            step = P[min(j + 1, len(P) - 1)] - P[max(j - 1, 0)]
            cands.append(dict(P=float(P[j]), t0=float(t0[j]), dur=float(k[j] * D0 / 6 * (P[j] / 10) ** (1 / 3)),
                              depth=float(dep[j]), sde=float(z[j]), power=float(pw[j]), mode=mode, dP=float(step)))
    return cands


def mask_transits(t, P, t0, dur, width=1.0):
    ph = ((t - t0) / P + 0.5) % 1 - 0.5
    return np.abs(ph * P) > width * dur


def search(L, star=None, invert=False, pmin=0.5, pmax=PMAX, npeaks=6, mask_above=None, max_iter=3,
           prepped=None):
    """Run the search; up to `npeaks` peaks per mode (semi, coherent). `mask_above`: {mode: SDE cutoff};
    after a peak above its mode's cutoff, mask it and search again (up to max_iter passes).
    Periods from pmin to max_period(t, pmax); the per-season score stops at SEMI_PMAX."""
    star = star or {}
    t, f, sd, info = prepped if prepped is not None else prep(L, invert=invert, star=star)
    D0 = ref_duration(star)
    pmax = max_period(t, pmax)
    peaks = []
    masked = []
    for it in range(max_iter):
        specs = _spectra(t, f, sd, D0, pmin, pmax)
        pk = _peaks(specs, D0, npeaks if it == 0 else 3)
        for p in pk:
            p['iter'] = it
            p['masked'] = list(masked)          # signals masked before this pass (vet masks them too)
            if not any(p['mode'] == q['mode'] and _is_harmonic(p['P'], q['P']) for q in peaks):
                peaks.append(p)
        if not pk or not mask_above:
            break
        above = [p for p in pk if p['sde'] > mask_above.get(p['mode'], np.inf)]
        if not above:
            break
        top = max(above, key=lambda p: p['sde'] / mask_above[p['mode']])
        m = mask_transits(t, top['P'], top['t0'], top['dur'])
        t, f = t[m], f[m]
        masked.append((top['P'], top['t0'], top['dur']))
    peaks.sort(key=lambda c: -c['sde'])
    return dict(n=int(len(t)), sd=sd, D0=D0, invert=invert, pmax=float(pmax), peaks=peaks,
                **{k: v for k, v in info.items() if k != 'invert'})
