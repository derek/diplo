"""Math that gives the same answer, to the last digit, on every processor.

Ordinary numerical libraries pick their code by processor: the linear-algebra library (OpenBLAS on Linux,
Accelerate on Macs) has a different kernel for each chip family, and each kernel adds numbers up in a different order,
so the last digits differ. Usually harmless, but a search picks the best of many nearly tied candidates, and a
change in the 15th digit can pick a different one. Trackway saw two stars change result with the GitHub machine they
ran on (DIPLO 0.5-0.7.2); scripts/same_numbers.py traced one cause to astropy's Lomb-Scargle, whose fast method
runs on the linear-algebra library.

Everything here uses only +, -, x, / in a fixed order (compiled without "fast math", which would let the compiler
reorder them), so it is identical on any processor that follows the IEEE 754 standard: every Intel, AMD and Apple chip.
Even sine and cosine are computed here, from a short polynomial, rather than taken from the system's maths library,
which is not the same on Linux and macOS.
"""
import math

import numpy as np
from numba import njit, prange

_TWO_PI = 6.283185307179586
_PI_HALF = 1.5707963267948966

# Taylor coefficients, enough for |x| <= pi/4 to well below one part in 10^16
_S = (-1.0 / 6, 1.0 / 120, -1.0 / 5040, 1.0 / 362880, -1.0 / 39916800, 1.0 / 6227020800, -1.0 / 1307674368000)
_C = (-1.0 / 2, 1.0 / 24, -1.0 / 720, 1.0 / 40320, -1.0 / 3628800, 1.0 / 479001600, -1.0 / 87178291200)


@njit(cache=True)
def sincos_turns(u):
    """sin and cos of 2 pi u (u in turns, so the reduction to one turn is exact): (sin, cos)."""
    r = u - math.floor(u + 0.5)                 # -0.5 .. 0.5 turn, exact
    q = math.floor(4.0 * r + 0.5)               # quarter turn nearest: -2 .. 2
    x = (r - 0.25 * q) * _TWO_PI                # |x| <= pi/4
    x2 = x * x
    s = _S[6]
    for k in range(5, -1, -1):
        s = s * x2 + _S[k]
    s = x + x * x2 * s
    c = _C[6]
    for k in range(5, -1, -1):
        c = c * x2 + _C[k]
    c = 1.0 + x2 * c
    qi = int(q) % 4
    if qi == 0:
        return s, c
    if qi == 1:
        return c, -s
    if qi == 2:
        return -s, -c
    return -c, s


_BLOCK = 512        # frequencies per block: each block starts its rotation afresh, so rounding cannot build up


@njit(cache=True, parallel=True)
def ls_power(t, y, f0, df, nf):
    """Lomb-Scargle power ("standard" normalisation, floating mean: what astropy's LombScargle(t, y).power gives
    by default) at the frequencies f0 + k df, k = 0 .. nf-1, computed exactly rather than approximated.
    Blocks of frequencies run in parallel; each block adds its points in the same order whatever the number of
    cores, so the answer never depends on the machine."""
    n = len(t)
    out = np.zeros(nf)
    ym = 0.0
    for i in range(n):
        ym += y[i]
    ym /= n
    yc = np.empty(n)
    yy = 0.0
    for i in range(n):
        yc[i] = y[i] - ym
        yy += yc[i] * yc[i]
    yy /= n
    nb = (nf + _BLOCK - 1) // _BLOCK
    for b in prange(nb):
        k0 = b * _BLOCK
        k1 = min(nf, k0 + _BLOCK)
        m = k1 - k0
        C = np.zeros(m); S = np.zeros(m); CC = np.zeros(m); SS = np.zeros(m); CS = np.zeros(m)
        YC = np.zeros(m); YS = np.zeros(m)
        fs = f0 + k0 * df
        for i in range(n):
            s, c = sincos_turns(fs * t[i])
            sd, cd = sincos_turns(df * t[i])
            yi = yc[i]
            for j in range(m):
                C[j] += c; S[j] += s
                CC[j] += c * c; SS[j] += s * s; CS[j] += c * s
                YC[j] += yi * c; YS[j] += yi * s
                c, s = c * cd - s * sd, s * cd + c * sd
        for j in range(m):
            cm = C[j] / n; sm = S[j] / n
            cc = CC[j] / n - cm * cm
            ss = SS[j] / n - sm * sm
            cs = CS[j] / n - cm * sm
            yc_ = YC[j] / n; ys_ = YS[j] / n
            d = cc * ss - cs * cs
            if d > 0 and yy > 0:
                out[k0 + j] = (ss * yc_ * yc_ + cc * ys_ * ys_ - 2.0 * cs * yc_ * ys_) / (yy * d)
    return out


def autofrequency(t, minimum_frequency, maximum_frequency, samples_per_peak=5, nyquist_factor=5):
    """The frequency grid astropy's LombScargle.autofrequency gives for these settings: (first, step, count)."""
    baseline = float(t.max() - t.min())
    df = 1.0 / baseline / samples_per_peak
    f0 = float(minimum_frequency) if minimum_frequency is not None else 0.5 * df
    if maximum_frequency is not None:
        nf = 1 + int(round((maximum_frequency - f0) / df))
    else:
        nf = int(0.5 * samples_per_peak * nyquist_factor * len(t))
    return f0, df, nf


def autopower(t, y, minimum_frequency, maximum_frequency, samples_per_peak=5):
    """Like astropy's LombScargle(t, y).autopower(...) with these settings (same grid; power the same to about
    one part in 10^11), but the same to the last digit on every machine: (frequencies, power)."""
    t = np.ascontiguousarray(t, dtype=np.float64); y = np.ascontiguousarray(y, dtype=np.float64)
    f0, df, nf = autofrequency(t, minimum_frequency, maximum_frequency, samples_per_peak=samples_per_peak)
    return f0 + df * np.arange(nf), ls_power(t, y, f0, df, max(nf, 0))


# The box search (transit.periodic._bls_fast and _bls_ex_fast), compiled without "fast math" so every processor adds
# in the written order. Keep the code the same as there (tests/test_exact_math.py checks).
@njit(cache=True, parallel=True)
def bls(t, y, P, KD, DB0, tref):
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


@njit(cache=True, parallel=True)
def bls_ex(t, y, P, KD, DB0, tref, tex, hw):
    """bls, except that boxes centred within hw days of tex (folded at each trial period) are not tried. Used by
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
