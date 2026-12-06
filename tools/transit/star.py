"""The star's own radius, mass and density, measured from Gaia DR3 + 2MASS (not the TIC's values).

- M and K dwarfs (4.6 < M_Ks < 9.8): radius from M_Ks (Mann et al. 2015, 2.89% scatter), mass from M_Ks
  (Mann et al. 2019, 2.2% scatter), with the Gaia parallax (zero-point +0.02 mas, Lindegren+2021 approx.).
- Hotter stars: luminosity from Gaia G with the Andrae et al. 2018 bolometric correction, radius from
  L and Teff (TIC Teff, at least +-100 K); mass from the TIC with 10% error (a density from the radius
  alone would be circular).
Errors by Monte Carlo. Anything missing (no parallax, no Ks) -> None, and the density test is unmeasured.

Dust (interstellar extinction). Without `dust` (deep_tests_v10 and earlier) it is ignored: fine within ~150 pc,
flagged beyond. Dust makes a far star look fainter, so a size read from its brightness comes out too small and its
density too high; a real planet then fails the density test (seen on 4 stars at 560-890 pc in Transit Trials
TTS-0198 and TTS-0204: our radius 30-47% below Gaia FLAME's and the TIC's). With `dust` (deep_tests_v12, the
`star_dust` block) the brightness is corrected with the TIC's own reddening E(B-V) (column `ebv`, the same value
the TIC used to deredden its temperature, so the two stay consistent): A_G = R_G * E(B-V) and
A_Ks = R_Ks * E(B-V). Its error is the TIC's e_ebv plus a fractional allowance for the dust map itself (`sys_frac`),
drawn in its own Monte Carlo stream (so zero dust gives exactly the old answer); a draw below zero is set to zero.
v12 also checks the TIC's E(B-V) against the reddening the star's own Gaia BP-RP colour implies at its temperature
(`colour_check`); when they disagree, or the colour can't be read, the dust is not trusted and is handled as
missing (within `needed_beyond_pc` it is ignored, as before). A TIC E(B-V) with no error takes the colour
estimate's error. Beyond `needed_beyond_pc` a star with no E(B-V) cannot be corrected: a size from G is then not measured (None)
rather than measured too small; a red-dwarf size from Ks is kept (Ks feels about a ninth of the dust G does), and
says so in `method`.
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


def colour_ebv(st, teff, cc):
    """(E(B-V) from the star's own Gaia BP-RP at this temperature, its 1-sigma error), or None when it can't be
    read (no colour, no temperature, or a temperature outside the dust-free colour table)."""
    g = st.get('gaia') or {}
    c, T = num(g.get('bp_rp')), num(teff)
    tab = np.array(sorted(cc['bprp0']), float)
    if not (ok(c) and ok(T)) or not (tab[0, 0] <= T <= tab[-1, 0]):
        return None
    c0 = float(np.interp(T, tab[:, 0], tab[:, 1]))
    dT = float(cc['teff_err'])
    slope = abs(float(np.interp(T + dT, tab[:, 0], tab[:, 1])) - float(np.interp(T - dT, tab[:, 0], tab[:, 1]))) / 2
    r = float(cc['r_bprp'])
    return (c - c0) / r, float(np.hypot(slope, float(cc['intrinsic']))) / r


def gaia_ebv(st, gc, frac):
    """(E(B-V) from Gaia DR3's own GSP-Phot reddening E(BP-RP), its 1-sigma error), or None when Gaia lists none.
    GSP-Phot fits the star's Gaia BP/RP spectrum and parallax by itself, so it does not use the TIC's dust or
    temperature. Its published intervals are far too narrow, so the error has a floor (gc['floor']) and the same
    fractional allowance as the TIC value."""
    g = st.get('gaia') or {}
    e = num(g.get('ebpminrp_gspphot'))
    if not ok(e):
        return None
    r = float(gc['r_bprp'])
    lo, hi = num(g.get('ebpminrp_gspphot_lower')), num(g.get('ebpminrp_gspphot_upper'))
    half = 0.5 * (hi - lo) / r if ok(lo) and ok(hi) and hi > lo else 0.0
    v = max(e, 0.0) / r
    return v, float(np.sqrt(float(gc['floor']) ** 2 + (frac * v) ** 2 + half ** 2))


def _dust_trusted(st, dust):
    """deep_tests_v12 colour_check: (True/False/None, text). False when the TIC's E(B-V) and a second estimate
    disagree by more than max_sigma; None when no second estimate can be made.

    The second estimate must not lean on the TIC's E(B-V) itself. When the TIC temperature came from a spectrum
    (TIC column TeffFlag 'spect') it is the star's Gaia BP-RP colour read against that temperature. Otherwise the
    TIC temperature was itself worked out from the colour after removing the TIC's E(B-V), so the colour would
    hand the same E(B-V) back (Fable review 3 of diplo #131); then it is Gaia DR3's own GSP-Phot reddening
    (gaia_check)."""
    cc = dust.get('colour_check')
    if not cc:
        return True, ''
    ebv, e_ebv = num(st.get('ebv')), num(st.get('e_ebv'))
    gc = cc.get('gaia_check')
    if gc and str(st.get('teff_src') or '').strip().lower() != 'spect':
        ce, what = gaia_ebv(st, gc, float(dust['sys_frac'])), 'Gaia DR3 GSP-Phot (TIC temperature not from a spectrum)'
        if ce is None:
            return None, 'TIC temperature not from a spectrum and no Gaia GSP-Phot reddening to check the dust against'
    else:
        ce, what = colour_ebv(st, st.get('teff'), cc), 'the Gaia colour'
        if ce is None:
            return None, 'no Gaia colour or temperature to check the dust against'
    e_tic = float(np.hypot(e_ebv if ok(e_ebv) and e_ebv >= 0 else ce[1], float(dust['sys_frac']) * ebv))
    z = abs(ebv - ce[0]) / float(np.hypot(e_tic, ce[1]))
    txt = f'TIC E(B-V) {ebv:.2f} vs {ce[0]:.2f} +- {ce[1]:.2f} from {what} ({z:.1f} sigma)'
    return bool(z <= float(cc['max_sigma'])), txt


def _check_err(st, dust):
    cc = dust.get('colour_check')
    if not cc:
        return 0.0
    gc = cc.get('gaia_check')
    if gc and str(st.get('teff_src') or '').strip().lower() != 'spect':
        ce = gaia_ebv(st, gc, float(dust['sys_frac']))
    else:
        ce = colour_ebv(st, st.get('teff'), cc)
    return ce[1] if ce else 0.0


def _dust_draws(st, dist_pc, dust, rng, n):
    """(E(B-V) draws, why): why is 'tic' (the TIC's value), 'near' (no value, close enough to ignore dust, as
    before), 'near_untrusted' (a value the check rules out, close enough to ignore dust), 'far' (no value beyond needed_beyond_pc) or 'untrusted' (a value the colour check or a missing error
    rules out, beyond needed_beyond_pc); for the last two the draws are zero and the caller decides."""
    ebv, e_ebv = num(st.get('ebv')), num(st.get('e_ebv'))
    far = dist_pc > float(dust['needed_beyond_pc'])     # within it, dust that can't be used is ignored, as before
    if not (ok(ebv) and ebv >= 0):
        return np.zeros(n), ('far' if far else 'near')
    trusted, _ = _dust_trusted(st, dust)
    if trusted is not True:
        return np.zeros(n), ('untrusted' if far else 'near_untrusted')   # TIC dust and the second estimate disagree (or can't be compared)
    if not (ok(e_ebv) and e_ebv >= 0):
        e_ebv = _check_err(st, dust)             # v12: no TIC error -> the second estimate's error, never zero
    sig = float(np.hypot(e_ebv, float(dust['sys_frac']) * ebv))
    return np.clip(rng.normal(ebv, sig, n), 0, None), 'tic'


def measure(st, n=20000, seed=1, dust=None):
    """st: data.star(tic) dict. Returns dict(R, R_e, M, M_e, rho, rho_e (solar units), method, dist_pc) or None.
    dust: the `star_dust` block of deep_tests_v12+ (correct for interstellar dust), or None (ignore it, as before)."""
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
    if dust:
        E, dust_src = _dust_draws(st, out['dist_pc'], dust, np.random.default_rng(seed + 7919), len(d))   # own stream
        no_ebv = dust_src in ('far', 'untrusted')   # no usable E(B-V): only the G-band size needs it (below)
        out['dust_check'] = _dust_trusted(st, dust)[1] if ok(num(st.get('ebv'))) else ''
        A_G, A_K = float(dust['r_g']) * E, float(dust['r_ks']) * E
        out['ebv'] = None if dust_src != 'tic' else float(np.median(E))
        out['A_G'] = None if dust_src != 'tic' else float(np.median(A_G))
    else:
        A_G = A_K = np.zeros(len(d))
    if ok(K):
        MK = rng.normal(K, Ke if ok(Ke) else 0.03, len(d)) - 5 * np.log10(d / 10) - A_K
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
        if dust and no_ebv:
            return None                          # a G-band size without the dust is too small: not measured
        G = num(g.get('phot_g_mean_mag')); T = num(st.get('teff')); Mt = num(st.get('mass'))
        if not (ok(G) and ok(T) and ok(Mt)):
            return None
        Tm = rng.normal(T, 100.0, len(d))
        Mbol = G - A_G - 5 * np.log10(d / 10) + _bc_g(Tm)
        Lum = 10 ** (-0.4 * (Mbol - 4.74))
        R = np.sqrt(Lum) / (Tm / 5772.0) ** 2
        M = rng.normal(Mt, 0.1 * Mt, len(d))
        out['method'] = 'Gaia G + Andrae2018 BC(Teff), TIC Teff +-100 K, TIC mass +-10%'
    good = (R > 0) & (M > 0)
    R, M = R[good], M[good]
    rho = M / R ** 3
    q = lambda v: (float(np.median(v)), float(0.5 * (np.percentile(v, 84) - np.percentile(v, 16))))
    out['R'], out['R_e'] = q(R); out['M'], out['M_e'] = q(M); out['rho'], out['rho_e'] = q(rho)
    out['logrho'], out['logrho_e'] = q(np.log10(rho))   # the same draws as a ratio (deep_tests_v12 judges on this)
    if dust and no_ebv:                          # red dwarf: Ks barely feels dust (A_Ks = 0.11 A_G), so it is kept
        why = 'TIC E(B-V) not trusted' if dust_src == 'untrusted' else 'no TIC E(B-V)'
        out['method'] += f', {why}: dust in Ks not corrected (Ks feels about a ninth of the dust G does)'
        out['extinction_ignored'] = True
    elif dust and dust_src in ('near', 'near_untrusted'):
        why = 'TIC E(B-V) not trusted' if dust_src == 'near_untrusted' else 'no TIC E(B-V)'
        out['method'] += f', {why}: dust ignored (within 150 pc)'
        out['extinction_ignored'] = False
    elif dust:
        out['method'] += f", dust-corrected (TIC E(B-V) {out['ebv']:.3f}, A_G {out['A_G']:.2f})"
        out['extinction_ignored'] = False
    else:
        out['extinction_ignored'] = bool(out['dist_pc'] > 150)
    return out


def oval_range(rho_star, rho_star_e, P, k, prior, n=200000, seed=11, q=0.00135):
    """Range of densities a transit fitted with a circular orbit can read for this star if the orbit may be oval
    (deep_tests_v8). A circular fit reads the density as rho_true * psi, psi = ((1 + e sin w) / sqrt(1 - e^2))^3
    (Kipping 2010, 2014; Dawson & Johnson 2012). Draws: rho_true from the star's measurement; e from a published
    Beta distribution of measured planet eccentricities (Kipping 2013; one for periods below prior['split_days'],
    one above); w uniform; each draw weighted by how much likelier a transit is on that orbit,
    (1 + e sin w) / (1 - e^2) (Barnes 2007; Kipping 2014); orbits whose closest approach would touch the star
    (a (1 - e) < 1 + k stellar radii) get weight 0. Returns the q and 1 - q weighted quantiles of rho_true * psi
    (solar units; q = 0.135%, the two-sided 3-sigma level) and of psi alone. Seeded: same inputs, same answer."""
    rng = np.random.default_rng(seed)
    a_, b_ = prior['short'] if P < prior['split_days'] else prior['long']
    e = rng.beta(a_, b_, n)
    w = rng.uniform(0, 2 * np.pi, n)
    rt = rng.normal(rho_star, rho_star_e, n)
    good = rt > 0
    ar = np.where(good, (np.clip(rt, 1e-9, None) * RHO_SUN * 6.674e-8 * (P * 86400) ** 2 / (3 * np.pi)) ** (1 / 3), 0)
    wt = (1 + e * np.sin(w)) / (1 - e ** 2) * good * (ar * (1 - e) > 1 + k)
    if wt.sum() <= 0:
        return (float('nan'), float('nan')), (float('nan'), float('nan'))
    psi = ((1 + e * np.sin(w)) / np.sqrt(1 - e ** 2)) ** 3

    def wq(v):
        o = np.argsort(v); cw = np.cumsum(wt[o]) / wt.sum()
        return float(v[o][np.searchsorted(cw, q)]), float(v[o][min(np.searchsorted(cw, 1 - q), n - 1)])
    return wq(rt * psi), wq(psi)


def _profile(fit, logrho):
    """delta chi2 of the transit fit at each log10 density: the fit's own profile when it carries its model
    (fit.density_profile), else the Gaussian rho +- rho_e it reports (tests, stored results)."""
    if fit.get('_model') is not None:
        from . import fit as _fit
        return _fit.density_profile(fit, logrho)
    return ((10 ** np.asarray(logrho) - fit['rho']) / fit['rho_e']) ** 2


def density_check(fit, sm, cal):
    """stellar.density_match: transit-fit density vs the measured star, and not grazing.

    v7 and earlier: |fit - star| / combined error < max_sigma, and b < max_b.
    deep_tests_v8 (`profile` and `eccentric` blocks under density_match):
    - the transit's density is judged from the fit's profile (delta chi2 at each density with everything else
      refitted), not a +- error from a sampler run that may not have crossed the b-density valley. The star matches
      when some density is acceptable to both: min over rho of [profile(rho) + ((rho - star) / star_err)^2] is below
      max_sigma^2 (9: the same 3-sigma level as before);
    - a circular mismatch that a plausible oval orbit explains (densities the profile allows, delta chi2 < 9,
      overlap oval_range) is not measured (inconclusive: at best a Weak candidate), and still fails when none does.
      A grazing path (b >= max_b) still fails. The oval-orbit step can only move a fail to not measured, never to
      a pass.
    deep_tests_v12 (`star_log: true`): the star's side is judged as a ratio, on log10 density with the error of
      the same Monte Carlo draws (star.measure's logrho, logrho_e), not as rho +- rho_e. With the dust correction a
      far star's density can be uncertain by tens of percent; a plain +- error then reaches zero, and no density
      however low could fail (Fable review of diplo #131). A ratio error can't reach zero."""
    c = cal['density_match']
    name = 'stellar.density_match'
    if not fit or not sm or not ok(fit.get('rho')) or not ok(sm.get('rho')):
        return Check(name, UNMEASURED, None, f"< {c['max_sigma']} sigma; b < {c['max_b']}",
                     'transit fit or star parameters missing')
    e = np.hypot(num(fit.get('rho_e')), num(sm.get('rho_e')))
    z = abs(fit['rho'] - sm['rho']) / e if e > 0 else np.nan
    b = num(fit.get('b'))
    if not (ok(z) and ok(b)):
        return Check(name, UNMEASURED, None, '', 'non-finite fit values')
    cut = f"< {c['max_sigma']} sigma; b < {c['max_b']}"
    why = f"fit rho {fit['rho']:.2f}, star rho {sm['rho']:.2f} (solar), b {b:.2f}"
    extra = dict(b=b)
    pc, ec = c.get('profile'), c.get('eccentric')
    lim = c['max_sigma'] ** 2
    if pc:
        rs, rse = sm['rho'], num(sm.get('rho_e'))
        if not (ok(rse) and rse > 0 and ok(num(fit.get('rho_e'))) and num(fit['rho_e']) > 0):
            return Check(name, UNMEASURED, float(z), cut, why + '; density errors missing', extra=extra)
        star_log = bool(c.get('star_log'))      # deep_tests_v12: the star's density error as a ratio (log10)
        if star_log:
            ls, lse = num(sm.get('logrho')), num(sm.get('logrho_e'))
            if not (ok(ls) and ok(lse) and lse > 0):
                return Check(name, UNMEASURED, float(z), cut, why + '; density errors missing', extra=extra)
        P, k = num(fit.get('P')), num(fit.get('k'))
        k = k if ok(k) else 0.0
        if star_log:
            span = [fit['rho'], 10 ** (ls - c['max_sigma'] * lse), 10 ** (ls + c['max_sigma'] * lse)]
        else:
            span = [fit['rho'], max(rs - c['max_sigma'] * rse, rs * 0.05), rs + c['max_sigma'] * rse]
        if ec and ok(P) and P > 0:
            (olo, ohi), (plo, phi) = oval_range(rs, rse, P, k, ec['prior'], n=int(ec.get('n_draws', 200000)),
                                                q=float(ec.get('quantile', 0.00135)))
            if ok(olo):
                span += [olo, ohi]
        lo = max(np.log10(min(span)) - pc['pad_dex'], pc['min_logrho'])
        hi = min(np.log10(max(span)) + pc['pad_dex'], pc['max_logrho'])
        grid = np.linspace(lo, hi, int(pc['grid_points']))
        d = np.asarray(_profile(fit, grid), float)
        if not np.any(np.isfinite(d)):
            return Check(name, UNMEASURED, float(z), cut, why + '; density profile could not be computed', extra=extra)
        fine = np.linspace(lo, hi, 2000)
        good = np.isfinite(d)
        df = np.interp(fine, grid[good], d[good])
        rho_f = 10 ** fine
        star_term = ((fine - ls) / lse) ** 2 if star_log else ((rho_f - rs) / rse) ** 2
        stat = float(np.min(df + star_term))
        allowed = rho_f[df < lim]
        extra.update(profile_stat=stat, gaussian_z=float(z), profile_grid=[float(x) for x in grid],
                     profile_dchi2=[float(x) for x in d],
                     allowed_rho=[float(allowed.min()), float(allowed.max())] if len(allowed) else None)
        cut = f"best shared density within {c['max_sigma']} sigma (profile + star); b < {c['max_b']}"
        match = stat < lim
        why += (f"; the dip allows {allowed.min():.2f}-{allowed.max():.2f} (3 sigma)" if len(allowed) else '')
        res = PASS if (match and b < c['max_b']) else FAIL
        if ec and res == FAIL and b < c['max_b']:
            if not (ok(P) and P > 0 and ok(olo)):
                return Check(name, UNMEASURED, float(z), cut,
                             why + '; circular orbit does not fit, and the oval-orbit check could not run', extra=extra)
            overlap = len(allowed) and allowed.max() >= olo and allowed.min() <= ohi
            extra.update(oval_rho_range=[olo, ohi], oval_ratio_range=[plo, phi])
            cut += '; or an oval orbit explains it (not measured)'
            if overlap:
                res = UNMEASURED
                why += (f"; a circular orbit does not fit, but an oval orbit could explain it (oval orbits allow "
                        f"{olo:.2f}-{ohi:.2f}). Inconclusive without the orbit's shape from radial speeds")
            else:
                why += f"; even an oval orbit does not explain it (oval orbits allow {olo:.2f}-{ohi:.2f})"
        return Check(name, res, float(z), cut, why, extra=extra)
    res = PASS if (z < c['max_sigma'] and b < c['max_b']) else FAIL
    return Check(name, res, float(z), cut, why, extra=extra)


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
