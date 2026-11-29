"""Plant fake transits in real light curves, to measure what the search + gates recover.

    L2 = inject.single(L, tc, dur_h, depth)          # one trapezoid dip (15% ingress/egress per side)
    L2 = inject.periodic(L, P, t0, dur_h, depth)      # repeating trapezoid dips
    inject.random_good_time(L, rng)                   # a time with good data, for planting

    L2 = inject.transit(L, P, t0, rp_rs, a_rs, b)     # physical: limb-darkened, off-centre or grazing (batman)

single and periodic are flat-bottomed boxes with no limb darkening; transit is the realistic one. All multiply the
flux. Rows go in the verdicts table with data_kind='injected'.
"""
import numpy as np

from . import data as _data


def _profile(x, ing=0.15):
    """x = |t - tc| / (dur/2). 1 inside, linear ingress/egress over `ing` of the duration on each side."""
    return np.clip((1 - x) / (2 * ing), 0, 1)


def single(L, tc, dur_h, depth):
    L2 = dict(L)
    x = np.abs(L['t'] - tc) / (dur_h / 48.)
    L2['f'] = L['f'] * (1 - depth * _profile(x))
    return L2


def periodic(L, P, t0, dur_h, depth):
    L2 = dict(L)
    ph = ((L['t'] - t0) / P + 0.5) % 1 - 0.5
    x = np.abs(ph * P) / (dur_h / 48.)
    L2['f'] = L['f'] * (1 - depth * _profile(x))
    return L2


def transit(L, P, t0, rp_rs, a_rs, b, u=(0.4, 0.25)):
    """A physical transit instead of a flat-bottomed box: limb-darkened (quadratic, `u`), crossing the star at
    impact parameter `b` (0 = across the middle, 1 = the planet's centre skims the edge), averaged over each
    exposure. Off-centre and grazing crossings are shorter and rounder, which is what the shape, duration and
    flatness gates penalise; box fakes never test that (docs/METHOD_AUDIT.md finding 8). Circular orbit."""
    import batman
    L2 = dict(L)
    t = np.asarray(L['t'], float)
    exp = float(np.nanmedian(np.diff(t)))
    m = batman.TransitParams()
    m.t0, m.per, m.rp, m.a, m.ecc, m.w = float(t0), float(P), float(rp_rs), float(a_rs), 0.0, 90.0
    m.inc = float(np.degrees(np.arccos(min(1.0, b / a_rs))))
    m.u, m.limb_dark = list(u), 'quadratic'
    model = batman.TransitModel(m, t, supersample_factor=7, exp_time=exp).light_curve(m)
    L2['f'] = L['f'] * model
    return L2


def physical_draw(rng, R_star, M_star, pmin=1.0, pmax=50.0, rp_re=(1.0, 4.0), bmax=1.0):
    """Draw one fake planet for a star of R_star, M_star (solar units): period log-uniform, size log-uniform in
    Earth radii, impact parameter uniform 0-bmax, orbit size from Kepler's third law. Returns the keyword
    arguments of `transit` (without t0) plus the expected depth and duration, for the record."""
    P = float(np.exp(rng.uniform(np.log(pmin), np.log(pmax))))
    rp = float(np.exp(rng.uniform(np.log(rp_re[0]), np.log(rp_re[1]))))
    b = float(rng.uniform(0, bmax))
    a_rs = float(4.2066 * P ** (2 / 3) * M_star ** (1 / 3) / R_star)
    k = rp / 109.1 / R_star
    chord = np.sqrt(max((1 + k) ** 2 - b ** 2, 0.0))
    dur_h = float(P * 24 / np.pi * np.arcsin(min(1.0, chord / a_rs))) if a_rs > 1 else float('nan')
    return dict(P=P, rp_rs=float(k), a_rs=a_rs, b=b), dict(rp_re=rp, depth=float(k * k), dur_h=dur_h)


def random_good_time(L, rng, edge=0.0):
    g = np.where(_data.good(L))[0]
    return float(L['t'][rng.choice(g)])
