"""Transit fit with the star's density left free, and the shape test.

fit_periodic: batman model, exposure-integrated per sector (30 min to S13, 10 min to S55, 200 s after),
free T0, P, Rp/R* (k), impact parameter b, log density, limb darkening (q1, q2), jitter. No density
prior, so the fitted density can be compared with the measured star (star.density_check). A short
emcee run gives the errors.

shape_test: could a bigger object (k >= 0.3: brown dwarf or star) at any grazing angle and any dilution
fit as well? Profile chi2 over fixed k with b, density and a dilution factor free. Plus a V-versus-
flat-bottom trapezoid comparison. Bigger, diluted, grazing objects give V shapes.
"""
import numpy as np
import batman
from scipy.optimize import minimize

G_CGS = 6.674e-8
RHO_SUN = 1.408


def texp_of_sector(s):
    s = np.asarray(s)
    return np.where(s <= 13, 30 / 1440., np.where(s <= 55, 10 / 1440., 200 / 86400.))


class Model:
    def __init__(self, t, sectors, P, t0):
        self.t = t
        te = texp_of_sector(sectors)
        self.groups = []
        pm = batman.TransitParams()
        pm.per, pm.t0, pm.rp, pm.a, pm.inc, pm.ecc, pm.w, pm.u, pm.limb_dark = P, t0, 0.1, 20, 89.9, 0., 90., [0.3, 0.2], 'quadratic'
        self.pm = pm
        for e in np.unique(te):
            m = te == e
            ss = max(1, int(round(e / (2 / 1440.))))
            self.groups.append((m, batman.TransitModel(pm, t[m], supersample_factor=ss, exp_time=float(e))))

    def __call__(self, t0, P, k, b, logrho, q1, q2):
        ar = (10 ** logrho * RHO_SUN * G_CGS * (P * 86400) ** 2 / (3 * np.pi)) ** (1 / 3)
        if not (ar > 1 + k and b < ar):
            return None
        pm = self.pm
        pm.t0, pm.per, pm.rp, pm.a = t0, P, k, ar
        pm.inc = np.degrees(np.arccos(b / ar))
        sq = np.sqrt(q1); pm.u = [2 * sq * q2, sq * (1 - 2 * q2)]
        out = np.ones(len(self.t))
        for m, M in self.groups:
            out[m] = M.light_curve(pm)
        return out


def _window(t, f, s, P, t0, dur, width=3.0):
    ph = ((t - t0) / P + 0.5) % 1 - 0.5
    m = np.abs(ph * P) < width * max(dur, 0.02)
    return t[m], f[m], s[m]


def fit_periodic(t, f, sectors, sd, P, t0, dur, steps=1500, walkers=24, seed=3):
    """Returns dict with k, b, rho (solar) +- errors, T14, grazing fraction, chi2, n; or None."""
    t, f, s = _window(t, f, sectors, P, t0, dur)
    if len(t) < 30:
        return None
    M = Model(t, s, P, t0)
    depth0 = max(1 - np.median(f[np.abs((((t - t0) / P + 0.5) % 1 - 0.5) * P) < dur / 3]), 1e-5)

    def lnl(p):
        t0_, P_, k, b, lr, q1, q2, lj = p
        if not (0 < k < 0.7 and 0 <= b < 1 + k and 0 < q1 < 1 and 0 < q2 < 1 and -2 < lr < 3 and -12 < lj < -2):
            return -np.inf
        mod = M(t0_, P_, k, b, lr, q1, q2)
        if mod is None:
            return -np.inf
        s2 = sd ** 2 + np.exp(2 * lj)
        return -0.5 * np.sum((f - mod) ** 2 / s2 + np.log(s2))

    best = None
    for b0 in (0.2, 0.5, 0.8):
        for lr0 in (-0.3, 0.5, 1.2):
            p0 = np.array([t0, P, np.sqrt(depth0), b0, lr0, 0.4, 0.3, np.log(sd * 0.1)])
            r = minimize(lambda p: -lnl(p), p0, method='Nelder-Mead', options=dict(maxiter=4000, xatol=1e-7, fatol=1e-3))
            if np.isfinite(r.fun) and (best is None or r.fun < best.fun):
                best = r
    if best is None:
        return None
    out = dict(ml=best.x.tolist(), lnl=float(-best.fun), n=int(len(t)))
    if steps:
        import emcee
        rng = np.random.default_rng(seed)
        sc = np.array([dur * 0.01, P * 1e-6, 0.003, 0.03, 0.03, 0.03, 0.03, 0.1])
        pos = best.x + sc * rng.standard_normal((walkers, 8))
        pos[:, 3] = np.abs(pos[:, 3])
        pos = np.array([p if np.isfinite(lnl(p)) else best.x for p in pos])
        S = emcee.EnsembleSampler(walkers, 8, lnl)
        S.random_state = np.random.RandomState(seed).get_state()   # emcee otherwise draws from numpy's global
        # random state, so the same star gave a different shape fit on every run (29 Nov 2026)
        S.run_mcmc(pos, steps, progress=False)
        ch = S.get_chain(discard=steps // 2, flat=True)
    else:
        ch = best.x[None, :]
    q = lambda v: (float(np.median(v)), float(0.5 * (np.percentile(v, 84) - np.percentile(v, 16))))
    k, b, lr = ch[:, 2], ch[:, 3], ch[:, 4]
    out['k'], out['k_e'] = q(k); out['b'], out['b_e'] = q(b)
    out['rho'], out['rho_e'] = q(10 ** lr)
    out['t0'], out['P'] = float(np.median(ch[:, 0])), float(np.median(ch[:, 1]))
    out['frac_grazing'] = float(np.mean(b > 1 - k))
    ar = (10 ** lr * RHO_SUN * G_CGS * (ch[:, 1] * 86400) ** 2 / (3 * np.pi)) ** (1 / 3)
    inc = np.arccos(np.clip(b / ar, 0, 1))
    out['T14_h'] = q(ch[:, 1] / np.pi * np.arcsin(np.clip(np.sqrt(np.clip((1 + k) ** 2 - b ** 2, 0, None)) / ar / np.sin(inc), 0, 1)) * 24)[0]
    out['_model'] = (M, best.x, t, f, sd)
    return out


def shape_test(fitres, ks=(0.3, 0.4, 0.5, 0.6, 0.8)):
    """dchi2 of the best fit at fixed large k (dilution, b, density free) relative to the free fit,
    and V-shape minus flat-bottom dchi2 (positive = flat bottom preferred)."""
    M, x, t, f, sd = fitres['_model']
    s2 = sd ** 2 + np.exp(2 * x[7])
    base = M(*x[:7])
    chi_best = np.sum((f - base) ** 2 / s2)
    out = {}
    for k in ks:
        def nl(z):
            b, lr, d = z
            if not (0 <= b < 1 + k and 0 < d <= 1 and -2 < lr < 3):
                return 1e30
            m = M(x[0], x[1], k, b, lr, x[5], x[6])
            if m is None:
                return 1e30
            return np.sum((f - (1 - (1 - m) * d)) ** 2 / s2)
        d0 = min(1.0, max(1e-4, (1 - base.min()) / k ** 2))
        starts = [(b0, lr0, d0) for b0 in (0.0, 0.5, 0.9, 1.0 + 0.5 * k) for lr0 in (-0.5, 0.5, 1.5) if b0 < 1 + k]
        r = min((minimize(nl, s_, method='Nelder-Mead', options=dict(maxiter=2000, xatol=1e-5, fatol=1e-3)) for s_ in starts),
                key=lambda r: r.fun)
        out[float(k)] = float(r.fun - chi_best)
    ph = ((t - x[0]) / x[1] + 0.5) % 1 - 0.5
    ax = np.abs(ph * x[1])

    def trap(dep, T, fr):
        Tf = T * fr
        y = np.where(ax < Tf / 2, dep, np.where(ax < T / 2, dep * (T / 2 - ax) / max(T / 2 - Tf / 2, 1e-6), 0))
        return 1 - y
    dep0 = 1 - base.min(); T0 = max(fitres.get('T14_h', 2) / 24, 0.02)
    nl = lambda qq: np.sum((f - trap(qq[0], abs(qq[1]), np.clip(qq[2], 0, 0.999))) ** 2 / s2)
    r1 = min((minimize(nl, [dep0, T0, fr], method='Nelder-Mead') for fr in (0.3, 0.6, 0.8)), key=lambda r: r.fun)
    r0 = minimize(lambda qq: nl([qq[0], qq[1], 0.0]), [dep0 * 1.3, T0 * 1.1], method='Nelder-Mead')
    return dict(dchi2_large_k=out, min_dchi2_large_k=float(min(out.values())),
                V_minus_flat_dchi2=float(r0.fun - r1.fun), flat_fraction=float(np.clip(r1.x[2], 0, 1)))


def shape_check(sh, cal):
    from .outcome import Check, PASS, FAIL, UNMEASURED
    c = cal['shape']
    lab = f"min dchi2(k>=0.3) > {c['min_dchi2_large_k']}; V-flat dchi2 > {c['min_v_minus_flat']}"
    if not sh:
        return Check('shape.radius_ratio', UNMEASURED, None, lab, 'no transit fit')
    lk, vf = sh['min_dchi2_large_k'], sh['V_minus_flat_dchi2']
    if not (np.isfinite(lk) and np.isfinite(vf)):
        return Check('shape.radius_ratio', UNMEASURED, None, lab, 'shape fit did not converge', extra=dict(sh))
    if 'fail_large_k_below' in c:            # v2: fail only on evidence
        bad = lk < c['fail_large_k_below'] or vf < c['fail_v_minus_flat_below']
    else:                                    # v1 rule, kept so v1 results reproduce
        bad = vf <= c['min_v_minus_flat'] or lk <= c['fail_large_k_at_or_below']
    if bad:
        out, why = FAIL, 'shape fits a V or a large body better'
    elif lk > c['min_dchi2_large_k']:
        out, why = PASS, 'large body ruled out'
    else:
        out, why = UNMEASURED, 'light curve too noisy to rule out a large body'
    return Check('shape.radius_ratio', out, lk, lab, f"{why} (large-k dchi2 {lk:.1f}, V-minus-flat {vf:.1f})", extra=dict(sh))
