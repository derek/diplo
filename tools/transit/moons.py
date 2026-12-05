"""Fake moons: simulated light curves of a planet with a moon, to grade moon searches (DIPLO 0.15 groundwork).

A planet and its moon circle their shared centre of mass. Seen as a transit, that does three things, and the
generator makes all three, with the moon's size, distance, tilt and phase set by the caller:

  1. each planet dip comes a little early or late (the planet is pulled off the straight path),
  2. each planet dip gets a little longer or shorter (the planet's speed across the star wobbles),
  3. the moon adds its own small dip, in a different place each transit.

    case = moons.Case(host='jupiter', moon_re=2.0, sep_hill=0.25, noise='typical', seed=7)
    L, truth = moons.simulate(case)            # L: the usual light-curve dict (t, f, e, q); truth: the answer key
    cases = moons.grid(seed=2026)              # the seeded grid used for the sensitivity map (docs/MOON_SENSITIVITY.md)

Controls (`kind`): 'moon' (planet + moon), 'none' (planet alone, the null), 'neighbour' (timing shifts from
another planet, no moon), 'spot' (a starspot bump inside each dip, no moon).

Simplifications, on purpose, so the answer key stays checkable: circular orbits, one moon, the moon stays put
during one transit, planet and moon dips multiply when they overlap, a Sun-like star with Kepler-like noise
(white noise plus slow red noise), 29.4-minute exposures, quarterly gaps. Only cadences near each transit are
made (`window_only`), which changes nothing the detectors can see. Exposures are averaged over (batman, 3x
supersampled). Not for real light curves: those wait for the Kepler release (ROADMAP 0.13).
"""
import hashlib
from dataclasses import dataclass, asdict

import numpy as np

AU_RSUN = 215.032            # solar radii in one AU
REARTH_RSUN = 1 / 109.076    # Earth radii in solar radii
MEARTH_MSUN = 3.0035e-6
CAD_D = 29.4244 / 1440.      # Kepler long cadence, days
DAYS = 1400.                 # four years of data

# Planet hosts the search would target (long-period, Neptune to Jupiter size). rp in Earth radii, mass in Earth masses.
HOSTS = {
    'neptune': dict(rp_re=3.9, mp_me=17.1, P=100.0),
    'saturn': dict(rp_re=9.1, mp_me=95.2, P=200.0),
    'jupiter': dict(rp_re=11.2, mp_me=317.8, P=300.0),
}
# Noise: 6-hour combined noise (ppm, "CDPP"), slow red noise (rms ppm, correlation time hours). Kepler median ~ 110 ppm.
NOISE = {
    'quiet': dict(cdpp6=30., red_ppm=10., tau_h=8.),
    'typical': dict(cdpp6=80., red_ppm=30., tau_h=8.),
    'noisy': dict(cdpp6=150., red_ppm=60., tau_h=8.),
}
MAX_MASS_RATIO = 0.1         # a moon heavier than a tenth of its planet is not a moon: cases above it are not physical


@dataclass
class Case:
    kind: str = 'moon'                 # 'moon' | 'none' | 'neighbour' | 'spot'
    host: str = 'jupiter'              # key of HOSTS
    noise: str = 'typical'             # key of NOISE
    moon_re: float = 2.0               # moon radius, Earth radii
    moon_density: float = 0.8          # relative to Earth: mass = density * radius^3 Earth masses
    sep_hill: float = 0.25             # moon distance as a fraction of the planet's Hill radius (stable moons: < ~0.5)
    sep_bin: float = 0.0               # the grid's nominal distance this case belongs to (sep_hill is jittered around it)
    phase0: float = 0.0                # moon orbital phase at t0, radians
    incl_deg: float = 0.0              # moon orbit tilt out of the planet's orbit plane (moves the moon dip up/down)
    b: float = 0.3                     # planet impact parameter
    t0: float = 40.0                   # first transit, days from the start
    r_star: float = 1.0
    m_star: float = 1.0
    u: tuple = (0.40, 0.26)            # limb darkening
    ttv_amp_min: float = 8.0           # 'neighbour': timing swing, minutes
    ttv_period_d: float = 700.0        # 'neighbour': its period
    spot_frac: float = 0.15            # 'spot': bump height as a fraction of the planet's depth
    seed: int = 0
    window_only: bool = True

    # derived
    def planet(self):
        return HOSTS[self.host]


def _geometry(c):
    h = HOSTS[c.host]
    P = h['P']
    a_au = (P / 365.25) ** (2 / 3) * c.m_star ** (1 / 3)
    a_rs = a_au * AU_RSUN / c.r_star
    k = h['rp_re'] * REARTH_RSUN / c.r_star
    chord = np.sqrt(max((1 + k) ** 2 - c.b ** 2, 0.0))
    dur_d = float(P / np.pi * np.arcsin(min(1.0, chord / a_rs)))
    r_hill_au = a_au * (h['mp_me'] * MEARTH_MSUN / (3 * c.m_star)) ** (1 / 3)
    mm_me = c.moon_density * c.moon_re ** 3
    q = mm_me / h['mp_me']
    a_m_au = c.sep_hill * r_hill_au
    t_m = 365.25 * np.sqrt(a_m_au ** 3 / ((h['mp_me'] + mm_me) * MEARTH_MSUN))   # moon period, days
    v_p = 2 * np.pi * a_rs / P                                                     # planet speed, stellar radii / day
    return dict(P=P, a_au=a_au, a_rs=a_rs, k=k, dur_d=dur_d, r_hill_au=r_hill_au, mm_me=mm_me, q=q,
                a_m_rs=a_m_au * AU_RSUN / c.r_star, t_m=float(t_m), v_p=float(v_p),
                hill_half_d=float(0.5 * r_hill_au * AU_RSUN / c.r_star / v_p))   # latest a moon dip can be from the planet's


def physical(c):
    """False when the moon would outweigh a tenth of its planet (not a moon), or the orbit is not inside the Hill sphere."""
    return c.kind != 'moon' or _geometry(c)['q'] <= MAX_MASS_RATIO


def window_half_days(c):
    """Half-width of the stretch searched around each transit: where a moon dip could be, plus a duration each side."""
    g = _geometry(c)
    return g['hill_half_d'] + g['dur_d']


def _body(t, tc, per_eff, rp_rs, a_rs, b, u):
    import batman
    m = batman.TransitParams()
    m.t0, m.per, m.rp, m.a, m.ecc, m.w = float(tc), float(per_eff), float(rp_rs), float(a_rs), 0.0, 90.0
    m.inc = float(np.degrees(np.arccos(min(1.0, abs(b) / a_rs))))
    m.u, m.limb_dark = list(u), 'quadratic'
    return batman.TransitModel(m, t, supersample_factor=3, exp_time=CAD_D).light_curve(m)


def planet_template(c, half_d=None, step_d=1 / 1440.):
    """The planet-only dip, centred on 0, on a fine time grid: (tau, flux). What a searcher knows from the catalogue."""
    g = _geometry(c)
    half = half_d if half_d else 2.0 * g['dur_d']
    tau = np.arange(-half, half + step_d, step_d)
    f = _body(tau, 0.0, g['P'], g['k'], g['a_rs'], c.b, c.u)
    return tau, f


def _ou(n, rng, rms, tau_d):
    """Slow noise: an Ornstein-Uhlenbeck (AR1) series with rms `rms` and correlation time tau_d, on the 29.4 min cadence."""
    from scipy.signal import lfilter
    phi = np.exp(-CAD_D / tau_d)
    e = rng.normal(0, rms * np.sqrt(1 - phi ** 2), n)
    e[0] = rng.normal(0, rms)
    return lfilter([1.0], [1.0, -phi], e)


def _transit_times(c):
    P = HOSTS[c.host]['P']
    n = int((DAYS - c.t0) // P) + 1
    return c.t0 + P * np.arange(n)


def simulate(c):
    """One fake light curve. Returns (L, truth): L = dict(t, f, e, q) like a real one; truth = the answer key."""
    rng = np.random.default_rng(np.random.SeedSequence([c.seed, 17]))
    g = _geometry(c)
    P, nz = g['P'], NOISE[c.noise]
    tc = _transit_times(c)
    t = np.arange(0, DAYS, CAD_D)
    keep = np.ones(len(t), bool)
    for gap0 in np.arange(60.0, DAYS, 91.3):                        # one-and-a-half-day gaps once a quarter
        keep &= ~((t > gap0) & (t < gap0 + 1.5))
    if c.window_only:
        H = window_half_days(c) + max(1.0, 1.5 * g['dur_d'])        # data span: search window plus a baseline stretch
        near = np.zeros(len(t), bool)
        for x in tc:
            near |= np.abs(t - x) < H
        keep &= near
    t = t[keep]
    flux = np.ones(len(t))

    # --- the planet (and moon) at each transit
    n = len(tc)
    ph = c.phase0 + 2 * np.pi * (tc - c.t0) / g['t_m']
    w = 2 * np.pi / g['t_m']
    q = g['q'] if c.kind == 'moon' else 0.0
    rel_x = g['a_m_rs'] * np.cos(ph)
    rel_y = g['a_m_rs'] * np.sin(ph) * np.sin(np.radians(c.incl_deg))
    vrel_x = -g['a_m_rs'] * w * np.sin(ph)
    dt_p = (q / (1 + q)) * rel_x / g['v_p']                         # planet dip early (+) or late
    s_p = np.clip(1 - (q / (1 + q)) * vrel_x / g['v_p'], 0.2, 5)    # planet speed factor: >1 = shorter dip
    b_p = np.abs(c.b - (q / (1 + q)) * rel_y)
    dt_m = -rel_x / ((1 + q) * g['v_p'])
    s_m = np.clip(1 + vrel_x / ((1 + q) * g['v_p']), 0.2, 5)
    b_m = np.abs(c.b + rel_y / (1 + q))
    if c.kind == 'neighbour':
        dt_p = c.ttv_amp_min / 1440. * np.sin(2 * np.pi * (tc - c.t0) / c.ttv_period_d + c.phase0)
    k_m = c.moon_re * REARTH_RSUN / c.r_star
    Hs = window_half_days(c) + 1.5
    moon_depth = np.zeros(n)
    for i in range(n):
        sel = np.abs(t - tc[i]) < Hs + 0.5
        if not sel.any():
            continue
        ts = t[sel]
        fp = _body(ts, tc[i] + dt_p[i], P / s_p[i] if c.kind == 'moon' else P, g['k'], g['a_rs'], b_p[i] if c.kind == 'moon' else c.b, c.u)
        fm = 1.0
        if c.kind == 'moon' and b_m[i] < 1 + k_m:
            fm = _body(ts, tc[i] + dt_m[i], P / s_m[i], k_m, g['a_rs'], b_m[i], c.u)
            moon_depth[i] = 1 - float(np.min(fm))
        fs = 0.0
        if c.kind == 'spot':                                         # a bright spot the planet crosses; moves with the star's spin
            pos = ((i * 0.37 + c.phase0 / (2 * np.pi)) % 1.0 - 0.5) * 0.9 * g['dur_d']
            fs = c.spot_frac * g['k'] ** 2 * np.exp(-0.5 * ((ts - tc[i] - pos) / (0.04 * g['dur_d'])) ** 2)
        flux[sel] = flux[sel] * fp * fm + fs

    # --- noise: white at the 6-hour level, plus slow red noise per stretch around each transit
    sigma = nz['cdpp6'] * 1e-6 * np.sqrt(6 / 24 / CAD_D)
    noise = rng.normal(0, sigma, len(t))
    if nz['red_ppm'] > 0:
        seg = np.concatenate([[0], np.where(np.diff(t) > 3 * CAD_D)[0] + 1, [len(t)]])
        for a, bb in zip(seg[:-1], seg[1:]):
            noise[a:bb] += _ou(bb - a, rng, nz['red_ppm'] * 1e-6, nz['tau_h'] / 24.)
    L = dict(t=t, f=flux + noise, e=np.full(len(t), sigma), q=np.zeros(len(t), np.int64))
    truth = dict(case=asdict(c), kind=c.kind, n_transits=n, dur_h=g['dur_d'] * 24, depth_planet=g['k'] ** 2,
                 mass_ratio=q, moon_dur_ratio=1.0, moon_period_d=g['t_m'], hill_half_d=g['hill_half_d'],
                 window_half_d=window_half_days(c), sigma_cad=sigma, tc=tc,
                 ttv_rms_min=float(np.std(dt_p) * 1440), ttv_amp_min=float(np.max(np.abs(dt_p)) * 1440),
                 dur_change_rms=float(np.std(s_p)), moon_depth=float(np.max(moon_depth)),
                 moon_dip_offset_h=float(np.max(np.abs(dt_m)) * 24) if c.kind == 'moon' else 0.0,
                 physical=bool(physical(c)))
    return L, truth


# ----------------------------------------------------------------------------------------- the seeded grid

MOON_RADII = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0)       # Earth radii
SEPARATIONS = (0.10, 0.25, 0.40)                   # fraction of the Hill radius
HOST_NOISE = [(h, n) for h in HOSTS for n in NOISE]


def grid(seed=2026, reps=30, nulls=400, controls=100, radii=MOON_RADII, seps=SEPARATIONS, density=0.8):
    """The seeded case list. Every case has its own seed, so any one can be re-made alone. Phase, tilt and impact
    parameter are drawn at random per case (phase 0-360, tilt 0-30 degrees, b 0-0.7); the grid never looks at a result.
    The moon's distance is jittered by up to +-25% around each grid value: with one fixed distance the moon's period
    can land on a whole multiple of the planet's, every transit then sees the moon at the same phase, the timing shift
    is constant, and no timing screen can see it (an alias, real but accidental to one grid point)."""
    cases, idx = [], 0

    def make(**kw):
        nonlocal idx
        r = np.random.default_rng(np.random.SeedSequence([seed, idx]))
        c = Case(phase0=float(r.uniform(0, 2 * np.pi)), incl_deg=float(r.uniform(0, 30)), b=float(r.uniform(0, 0.7)),
                 t0=float(r.uniform(20, 120)), seed=int(r.integers(1, 2 ** 31)), **kw)
        idx += 1
        return c

    for host, noise in HOST_NOISE:
        for _ in range(nulls):
            cases.append(make(kind='none', host=host, noise=noise))
        for kind in ('neighbour', 'spot'):
            for _ in range(controls):
                cases.append(make(kind=kind, host=host, noise=noise))
        for rad in radii:
            for sep in seps:
                for _ in range(reps):
                    jit = float(np.exp(np.random.default_rng(np.random.SeedSequence([seed, idx, 5])).uniform(-0.25, 0.25)))
                    cases.append(make(kind='moon', host=host, noise=noise, moon_re=rad, sep_hill=sep * jit, sep_bin=sep,
                                      moon_density=density))
    return cases


def key_csv(cases):
    """The answer key as CSV text (what was planted where), plus its sha256. Written and sealed before any grading."""
    cols = ['index', 'kind', 'host', 'noise', 'moon_re', 'moon_density', 'sep_hill', 'sep_bin', 'phase0', 'incl_deg', 'b', 't0', 'seed', 'physical']
    rows = [','.join(cols)]
    for i, c in enumerate(cases):
        rows.append(','.join(str(x) for x in [i, c.kind, c.host, c.noise, c.moon_re, c.moon_density, round(c.sep_hill, 6), c.sep_bin,
                                              round(c.phase0, 6), round(c.incl_deg, 4), round(c.b, 6), round(c.t0, 4),
                                              c.seed, physical(c)]))
    text = '\n'.join(rows) + '\n'
    return text, hashlib.sha256(text.encode()).hexdigest()
