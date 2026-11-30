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
import json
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
PW_NARROW = 0.3         # pre-whitening shape guard: a fold with under 30% of its phase in the lower (upper) half is a dip (bump), as in remove_rotation
PW_RESOLVE = 1.5         # frequencies closer than this / span are not separate waves (Loumos & Deeming 1978)
PW_MIN_SPAN = 5.0        # days: a stretch with less data than this is left alone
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


PREWHITEN_ENV = 'DIPLO_PREWHITEN'   # the pre-whitening settings of the periodic cutoff file in use (gates.load sets it)


def use_prewhitening(settings):
    """Switch pre-whitening on (a dict of prewhiten() settings) or off (None) for every prep() in this process and
    in any worker it starts. gates.load('periodic_gates', N) calls this with the file's `prewhiten:` block, so the
    frozen cutoff file decides it, and the real and upside-down runs always get the same setting."""
    if settings:
        os.environ[PREWHITEN_ENV] = json.dumps(settings, sort_keys=True)
    else:
        os.environ.pop(PREWHITEN_ENV, None)


def prewhitening():
    """The pre-whitening settings in force (a dict), or None when it is off (every cutoff file up to v7)."""
    s = os.environ.get(PREWHITEN_ENV)
    return json.loads(s) if s else None


def _wave_shape(t, y, freq, bins=ROT_BINS):
    """'dip', 'bump' or 'wave': the light folded at 1/freq (mean in each phase bin). A pulsation is a smooth wave;
    a row of transits or eclipses (or, upside down, the same flipped) folds into a narrow dip (bump). None if a
    phase bin is empty."""
    k = np.minimum((((t - t[0]) * freq) % 1 * bins).astype(int), bins - 1)
    c = np.bincount(k, minlength=bins)
    if (c == 0).any():
        return None
    prof = np.bincount(k, y, minlength=bins) / c
    amp = prof.max() - prof.min()
    if not amp > 0:
        return 'wave'
    if np.mean(prof < prof.max() - 0.5 * amp) < PW_NARROW:
        return 'dip'
    if np.mean(prof > prof.min() + 0.5 * amp) < PW_NARROW:
        return 'bump'
    return 'wave'


def prewhiten(t, f, snr=4.0, fmin=1 / 3, fmax=48.0, nmax=20, chunk=27.0, noise_window=2.0, mask=None, oversample=5):
    """Remove a pulsating star's steady waves: in each ~27-day stretch, find the strongest wave in the amplitude
    spectrum (fmin-fmax cycles/day), and if it stands at least `snr` times above the mean amplitude within
    +-noise_window/2 c/d of it, fit sine waves at every frequency found so far together and subtract them;
    repeat up to `nmax` times. Shape guard: a frequency whose fold is a narrow dip or bump (a row of transits or
    eclipses, not a wave) is never removed, and pre-whitening stops for that stretch. `mask` (True = in a known
    transit) is left out of the fit but the waves are subtracted there too.

    Returns (flux, info); info is None when nothing was removed. The upside-down run flips the flux first (prep), so
    both runs go through exactly the same steps."""
    from astropy.timeseries import LombScargle
    out = f.copy()
    waves, stretches, guarded, tried, strongest = 0, 0, 0, 0, None
    for a in np.arange(t[0], t[-1], chunk):
        m = (t >= a) & (t < a + chunk)
        w = m & (~mask if mask is not None else True)
        if w.sum() < 3 * ROT_BINS or np.ptp(t[w]) < PW_MIN_SPAN:
            continue
        tried += 1
        tm, fm, ww = t[m], f[m], w[m]
        span = np.ptp(tm[ww])
        grid = np.arange(fmin, fmax, 1.0 / (oversample * span))
        freqs, model = [], np.zeros(len(tm))
        for _ in range(nmax):
            r = (fm - model)[ww]
            ls = LombScargle(tm[ww], r, fit_mean=True, center_data=True)
            amp = np.sqrt(4 * np.maximum(ls.power(grid, normalization='psd'), 0) / len(r))
            noise = amp.copy()
            for q in freqs:       # a wave closer than 1.5 / span to one already fitted can't be told apart from it
                amp[np.abs(grid - q) < PW_RESOLVE / span] = 0
            i = int(np.argmax(amp))
            near = np.abs(grid - grid[i]) <= noise_window / 2
            if not amp[i] >= snr * float(np.mean(noise[near])):
                break
            # the grid step is 1 / (oversample x span): polish the peak on a 50x finer grid, so the fitted wave
            # matches the star's and does not leave a neighbour behind
            fine = np.linspace(grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)], 101)
            fq = float(fine[int(np.argmax(ls.power(fine, normalization='psd')))])
            shape = _wave_shape(tm[ww], r, fq)
            if shape != 'wave':
                guarded += 1
                break
            i_amp = float(amp[i])
            freqs.append(fq)
            X = [np.ones(len(tm))]
            for q in freqs:
                X += [np.sin(2 * np.pi * q * tm), np.cos(2 * np.pi * q * tm)]
            X = np.array(X).T
            coef, *_ = np.linalg.lstsq(X[ww], fm[ww], rcond=None)
            model = X[:, 1:] @ coef[1:]
            if strongest is None or i_amp > strongest[1]:
                strongest = (1 / fq, i_amp)
        if freqs:
            out[m] = fm - model
            waves += len(freqs)
            stretches += 1
    if not waves:
        return f, (dict(guarded=guarded, stretches=tried) if guarded else None)
    return out, dict(waves=waves, stretches_changed=stretches, stretches=tried, guarded=guarded,
                     strongest_P=strongest[0], strongest_amp_ppm=round(1e6 * strongest[1], 1))


def _rsd(x):
    x = x[np.isfinite(x)]
    return 1.4826 * float(np.median(np.abs(x - np.median(x)))) if len(x) else np.nan


def prep(L, invert=False, bin_min=15.0, win=None, star=None, derotate=True, mask=None, notch=None, prewhiten_with=None):
    """Good cadences -> 15-min bins -> detrended -> clipped (flares up, wild points down).
    For the null, the flux is flipped FIRST, so clipping treats both runs the same way.

    Cleaning: the running median (after removing a fast spinner's spot pattern), except on strongly variable stars,
    where the notch cleaning (detrend_notch, no spot-pattern removal) leaves less than YOUNG_SD_RATIO of the running
    median's scatter: then the notch cleaning is used. The choice is made on the light curve without `mask`, so the
    search and the vetting of its signals use the same cleaning, and the upside-down null is treated the same way.
    `notch`: None = automatic (only when the window and spot removal are left at their defaults), False = never.
    Pre-whitening (a pulsating star's steady waves removed, prewhiten()) runs first, right after binning, when the
    periodic cutoff file in use switches it on (periodic_gates_v8 and later; see prewhitening()), or when
    `prewhiten_with` gives settings (False = never). The spot-pattern removal (one wave shape per 7-day stretch)
    can't follow several waves at once, so it then works on what the waves leave."""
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
    mk = None
    if mask is not None:                                  # (P, t0, dur): keep this transit out of the baseline
        mP, mt0, md = mask
        mk = np.abs((((tb - mt0) / mP + 0.5) % 1 - 0.5) * mP) < 0.75 * md
    pw_cfg = prewhitening() if prewhiten_with is None else (prewhiten_with or None)
    pul = None
    if pw_cfg:             # first, so the spot-pattern removal and the notch cleaning see the star without its waves
        fb, pul = prewhiten(tb, fb, mask=mk, **pw_cfg)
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
    fl = detrend(tb, fb, win, b, mask=mk)
    method = 'median'
    if notch is None:
        notch = auto_win and derotate
    if notch:
        D0 = ref_duration(star or {})
        gh, wh = NOTCH_GAP * D0, NOTCH_WIN * D0
        fn = detrend_notch(tb, fb0, gh, wh)
        # compared with the running median at its full window: the shortened window (above) lowers the scatter
        # partly by eating dips, which is the very thing the notch cleaning avoids
        fm = fl if (mk is None and win == win0) else detrend(tb, fb, win0, b)
        if _rsd(fn) < YOUNG_SD_RATIO * _rsd(fm):
            fl = fn if mk is None else detrend_notch(tb, fb0, gh, wh, mask=mk)
            method = 'notch'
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
    keep = (fl < 1 + 4 * sd) & (fl > 1 - 20 * sd)
    return tb[keep], fl[keep], float(sd), dict(win=win, bin_min=bin_min, invert=invert, rotation=rot, dead_points=int(dead.sum()),
                                              cleaning=method, **({'pulsation': pul} if pw_cfg else {}))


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


def grid(baseline, D0, pmin, pmax, os_=1.5):
    """Trial periods: step so the phase drifts by < 1/os of a duration over the baseline."""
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
        b, bt, bk, bd = _bls(t, y, P, KD, DB0, t[0])
        out.append(('coherent', P, b / sd ** 2, bt, bk, bd))
    return out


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
