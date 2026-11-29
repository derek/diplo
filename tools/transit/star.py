"""The star's own radius, mass and density, measured from Gaia DR3 + 2MASS (not the TIC's values).

- M and K dwarfs (4.6 < M_Ks < 9.8): radius from M_Ks (Mann et al. 2015, 2.89% scatter), mass from M_Ks
  (Mann et al. 2019, 2.2% scatter), with the Gaia parallax (zero-point +0.02 mas, Lindegren+2021 approx.).
- Hotter stars: luminosity from Gaia G with the Andrae et al. 2018 bolometric correction, radius from
  L and Teff (TIC Teff, at least +-100 K); mass from the TIC with 10% error (a density from the radius
  alone would be circular).
Errors by Monte Carlo. Anything missing (no parallax, no Ks) -> None, and the density test is unmeasured.
Extinction is ignored: fine within ~150 pc, flagged beyond.
"""
import numpy as np

from .outcome import Check, PASS, FAIL, UNMEASURED, INFO, num, ok

RSUN_CM, MSUN_G = 6.957e10, 1.989e33
RHO_SUN = MSUN_G / (4 / 3 * np.pi * RSUN_CM ** 3)        # 1.41 g/cm3


def _bc_g(teff):
    """Andrae et al. 2018 (Gaia DR2 Apsis) bolometric correction in G."""
    x = teff - 5772.0
    hot = [6.000e-02, 6.731e-05, -6.647e-08, 2.859e-11, -7.197e-15]
    cool = [1.749e+00, 1.977e-03, 3.737e-07, -8.966e-11, -4.183e-14]
    a = np.where(teff >= 4000, 1, 0)
    bc_h = sum(c * x ** i for i, c in enumerate(hot)); bc_c = sum(c * x ** i for i, c in enumerate(cool))
    return np.where(a == 1, bc_h, bc_c)


def measure(st, n=20000, seed=1):
    """st: data.star(tic) dict. Returns dict(R, R_e, M, M_e, rho, rho_e (solar units), method, dist_pc) or None."""
    g = st.get('gaia') or {}
    plx, plx_e = num(g.get('parallax')), num(g.get('parallax_error'))
    if not (ok(plx) and plx > 0 and ok(plx_e)):
        return None
    rng = np.random.default_rng(seed)
    p = rng.normal(plx + 0.02, plx_e, n)
    p = p[p > 0]
    d = 1000 / p
    K, Ke = num(st.get('kmag')), num(st.get('e_kmag'))
    out = dict(dist_pc=float(np.median(d)))
    if ok(K):
        MK = rng.normal(K, Ke if ok(Ke) else 0.03, len(d)) - 5 * np.log10(d / 10)
        mk = float(np.median(MK))
    else:
        mk = float('nan')
    if ok(mk) and 4.6 < mk < 9.8:
        R = (1.9515 - 0.3520 * MK + 0.01680 * MK ** 2) * rng.normal(1, 0.0289, len(MK))
        x = MK - 7.5; a = [-0.642, -0.208, -8.43e-4, 7.87e-3, 1.42e-4, -2.13e-4]
        M = 10 ** sum(c * x ** i for i, c in enumerate(a)) * rng.normal(1, 0.022, len(MK))
        out['method'] = 'Mann2015 R(MKs) + Mann2019 M(MKs), Gaia DR3 parallax'
        out['MKs'] = mk
    else:
        G = num(g.get('phot_g_mean_mag')); T = num(st.get('teff')); Mt = num(st.get('mass'))
        if not (ok(G) and ok(T) and ok(Mt)):
            return None
        Tm = rng.normal(T, 100.0, len(d))
        Mbol = G - 5 * np.log10(d / 10) + _bc_g(Tm)
        Lum = 10 ** (-0.4 * (Mbol - 4.74))
        R = np.sqrt(Lum) / (Tm / 5772.0) ** 2
        M = rng.normal(Mt, 0.1 * Mt, len(d))
        out['method'] = 'Gaia G + Andrae2018 BC(Teff), TIC Teff +-100 K, TIC mass +-10%'
    good = (R > 0) & (M > 0)
    R, M = R[good], M[good]
    rho = M / R ** 3
    q = lambda v: (float(np.median(v)), float(0.5 * (np.percentile(v, 84) - np.percentile(v, 16))))
    out['R'], out['R_e'] = q(R); out['M'], out['M_e'] = q(M); out['rho'], out['rho_e'] = q(rho)
    out['extinction_ignored'] = bool(out['dist_pc'] > 150)
    return out


def density_check(fit, sm, cal):
    """stellar.density_match: transit-fit density vs the measured star, and not grazing."""
    c = cal['density_match']
    if not fit or not sm or not ok(fit.get('rho')) or not ok(sm.get('rho')):
        return Check('stellar.density_match', UNMEASURED, None, f"< {c['max_sigma']} sigma; b < {c['max_b']}",
                     'transit fit or star parameters missing')
    e = np.hypot(num(fit.get('rho_e')), num(sm.get('rho_e')))
    z = abs(fit['rho'] - sm['rho']) / e if e > 0 else np.nan
    b = num(fit.get('b'))
    if not (ok(z) and ok(b)):
        return Check('stellar.density_match', UNMEASURED, None, '', 'non-finite fit values')
    res = PASS if (z < c['max_sigma'] and b < c['max_b']) else FAIL
    return Check('stellar.density_match', res, float(z), f"< {c['max_sigma']} sigma; b < {c['max_b']}",
                 f"fit rho {fit['rho']:.2f}, star rho {sm['rho']:.2f} (solar), b {b:.2f}", extra=dict(b=b))


def eccentricity_needed(fit, sm, flag_e_min=0.3):
    """stellar.density_eccentric (information only): how oval the orbit would have to be for the transit to
    fit this star.

    The density test assumes a circular orbit. On an oval orbit the planet crosses faster or slower, and the
    density read from the transit shape is the star's true density times (1 + e sin w)^3 / (1 - e^2)^1.5
    (e.g. Kipping 2014; Dawson & Johnson 2012). So a mismatch may be an oval orbit, not a wrong host,
    and a match is only as strong as the assumption. The value is the smallest eccentricity that brings the
    two densities together (transit at closest or farthest approach); the 1-sigma range comes from both errors.
    Never changes a verdict."""
    name, cut = 'stellar.density_eccentric', 'information only'
    if not fit or not sm or not ok(fit.get('rho')) or not ok(sm.get('rho')) or not (num(fit['rho']) > 0 and num(sm['rho']) > 0):
        return Check(name, INFO, None, cut, 'not measured: transit fit or star parameters missing', extra=dict(flag=None))

    def emin(ratio):
        g2 = ratio ** (2.0 / 3.0)            # sqrt((1+e)/(1-e)) = ratio^(1/3) at the extreme
        return abs(g2 - 1.0) / (g2 + 1.0)
    r = fit['rho'] / sm['rho']
    fe, se = num(fit.get('rho_e')), num(sm.get('rho_e'))
    if ok(fe) and ok(se):
        rel = float(np.hypot(fe / fit['rho'], se / sm['rho']))
        lo, hi = r * max(1 - rel, 1e-3), r * (1 + rel)
        near = 0.0 if lo <= 1.0 <= hi else min(emin(lo), emin(hi))
        far = max(emin(lo), emin(hi))
    else:
        rel, near, far = float('nan'), float('nan'), float('nan')
    e = float(emin(r))
    side = 'denser' if r > 1 else 'less dense'
    txt = (f'the transit reads the star as {r:.2f} times its measured density ({side}); an orbit with eccentricity '
           f'of at least {e:.2f} would explain that')
    if ok(near):
        txt += f' (1-sigma range {near:.2f} to {far:.2f})'
    txt += '. The density test assumes a circle.'
    return Check(name, INFO, e, cut, txt, extra=dict(density_ratio=float(r), e_min=e, e_min_lo=near, e_min_hi=far,
                                                       flag=bool(ok(near) and near > flag_e_min)))
