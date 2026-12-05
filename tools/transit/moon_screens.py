"""Cheap moon screens: three fast looks at a known planet's dips. No moon model is fitted (that is the expensive step).

Each takes the light curve and the planet's catalogue numbers (period and first transit, dip length, dip shape) and
returns a number; a big number means "something besides the planet is in these dips". None of the three says
"moon". They say "look closer", and each can be fooled (a neighbouring planet moves dip times; a starspot adds
bumps). Cutoffs are never set here: they come from the same screen run on planet-only fakes (docs/MOON_SENSITIVITY.md).

    timing    do the dips come early/late by more than the noise allows?    (z-score of the scatter in dip times)
    duration  do the dips get longer/shorter by more than the noise allows?
    extra     is there flux missing near the planet's dip, stacked ("shoulder"), or one extra dip anywhere?

A transit with under 80% of its cadences is skipped. Under 4 usable transits the answer is None: "not measured",
never a pass.
"""
import numpy as np

MIN_TRANSITS = 4


def _fit_dip(tt, ff, sigma, tmpl, dur_d, dmax_d, stretches):
    """Best time shift and stretch of the planet template for one transit. Returns (shift, shift_err, stretch, stretch_err)."""
    tau_t, f_t = tmpl
    shifts = np.linspace(-dmax_d, dmax_d, 49)
    chi = np.empty((len(shifts), len(stretches)))
    for j, s in enumerate(stretches):
        x = (tt[None, :] - shifts[:, None]) * s
        m = np.interp(x, tau_t, f_t, left=1.0, right=1.0)
        chi[:, j] = ((ff[None, :] - m) ** 2).sum(1) / sigma ** 2
    i, j = np.unravel_index(np.argmin(chi), chi.shape)

    def parab(vals, grid, k):
        # curvature at the minimum from a parabola through three points; returns (best, err)
        k = min(max(k, 1), len(vals) - 2)
        a = (vals[k - 1] - 2 * vals[k] + vals[k + 1]) / (grid[1] - grid[0]) ** 2 / 2
        if a <= 0:
            return grid[k], np.inf
        bq = (vals[k + 1] - vals[k - 1]) / (2 * (grid[1] - grid[0]))
        return grid[k] - bq / (2 * a), 1 / np.sqrt(a)
    prof_s = chi.min(1)
    prof_d = chi.min(0)
    d_best, d_err = parab(prof_s, shifts, i)
    s_best, s_err = parab(prof_d, stretches, j)
    return d_best, d_err, s_best, s_err, chi[i, j]


def _boxmax(r, w):
    """Largest deficit of a w-point box average of r, in units where noise has sd 1/sqrt(w): returns mean of the lowest box."""
    if len(r) < w:
        return 0.0
    c = np.concatenate([[0], np.cumsum(r)])
    return float((c[w:] - c[:-w]).min() / w)


def screens(L, tc, dur_d, tmpl, window_half_d, base_extra_d=None):
    """Run the three screens. `tc`: catalogue dip times; `tmpl`: planet-only template (tau, flux).
    Returns dict(timing=z, duration=z, extra_stack=snr, extra_single=snr, n_used=n); each is None if not measured."""
    t, f = np.asarray(L['t'], float), np.asarray(L['f'], float)
    base_extra = base_extra_d if base_extra_d else max(1.0, 1.5 * dur_d)
    H = window_half_d
    stretches = np.linspace(0.8, 1.25, 10)
    dmax = 0.3 * dur_d
    cad = float(np.median(np.diff(t))) if len(t) > 2 else 0.0204
    exp_n = 2 * H / cad
    sel_fit = 0.75 * dur_d + dmax
    rows = []
    # baseline per transit: straight line through the stretch outside the search window
    for x in tc:
        m = np.abs(t - x) <= H + base_extra
        if m.sum() < 0.8 * (2 * (H + base_extra) / cad):
            continue
        tt, ff = t[m] - x, f[m]
        out = np.abs(tt) > H
        if out.sum() < 10 or (tt[out] < 0).sum() < 5 or (tt[out] > 0).sum() < 5:
            continue
        coef = np.polyfit(tt[out], ff[out], 1)
        ff = ff / np.polyval(coef, tt)
        rows.append((tt, ff, out))
    if len(rows) < MIN_TRANSITS:
        return dict(timing=None, duration=None, extra_stack=None, extra_single=None, n_used=len(rows))
    sigma = float(np.sqrt(np.mean([np.var(r[1][r[2]]) for r in rows])))     # noise per cadence, from outside the windows
    d, de, s, se, res_in = [], [], [], [], []
    for tt, ff, out in rows:
        mm = np.abs(tt) < sel_fit
        db, dbe, sb, sbe, _ = _fit_dip(tt[mm], ff[mm], sigma, tmpl, dur_d, dmax, stretches)
        d.append(db); de.append(dbe); s.append(sb); se.append(sbe)
        tau_t, f_t = tmpl
        inside = np.abs(tt) <= H
        model = np.interp((tt[inside] - db) * sb, tau_t, f_t, left=1.0, right=1.0)
        res_in.append(ff[inside] - model)
    d, de, s, se = map(np.array, (d, de, s, se))

    def zscatter(v, e, deg):
        ok = np.isfinite(e) & (e > 0)
        if ok.sum() < MIN_TRANSITS:
            return None
        x = np.arange(len(v))[ok]
        wt = 1 / e[ok] ** 2
        fit = np.polyval(np.polyfit(x, v[ok], deg, w=np.sqrt(wt)), x)
        chi2 = float((wt * (v[ok] - fit) ** 2).sum())
        dof = ok.sum() - (deg + 1)
        return (chi2 - dof) / np.sqrt(2 * dof)
    timing = zscatter(d, de, 1)                       # a straight line (period/phase) is allowed, nothing else
    duration = zscatter(s, se, 0)                     # one constant length is allowed

    allres = np.concatenate(res_in)
    stack = -float(allres.mean()) / (sigma / np.sqrt(len(allres)))
    w = max(3, int(round(dur_d / cad)))
    single = max(-_boxmax(r, w) for r in res_in) / (sigma / np.sqrt(w))
    return dict(timing=timing, duration=duration, extra_stack=float(stack), extra_single=float(single), n_used=len(rows))
