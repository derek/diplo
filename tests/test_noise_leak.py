"""A real planet must not leak into the noise estimate (validation audit, 5 Dec 2026, gap 3).

The upside-down run sets the detection cutoff, and the noise level (`sd`) scales every score. If a strong real signal
raised either one, the cutoff for that very star would drift up with the planet's depth (hiding it) or down (letting
noise through). Synthetic stars: white noise, a flat-bottomed planet planted at 0, 0.4%, 1% and 3% depth.
Measured when written: the noise level rose about 3% between no planet and a 3% planet and stopped rising; the
upside-down top score stayed in the same 6-9 range as with no planet. The limits below are set well above that so
the test only fails on a real leak. Never edit them to make a failure go away.
"""
import numpy as np
import pytest

from transit import inject, periodic

CAD = 10 / 1440.
STAR = dict(rad=0.5, mass=0.5, teff=3700)
DEPTHS = (0.004, 0.01, 0.03)


def _lc(seed, sd=6e-4):
    t = np.concatenate([t0 + np.arange(0, 26, CAD) for t0 in (1700., 1727.)])
    n = len(t); z = np.zeros(n)
    rng = np.random.default_rng(seed)
    return dict(t=t, f=1 + rng.normal(0, sd, n), e=np.full(n, sd), q=np.zeros(n, np.int64), b=1e-3 + z, c1=z.copy(),
                c2=z.copy(), s=np.where(t < 1727, 14, 15).astype(np.int16), cam=np.ones(n, np.int16),
                ccd=np.ones(n, np.int16))


@pytest.mark.parametrize('seed', [0, 1, 2])
def test_a_planet_does_not_raise_the_noise_level_much(seed):
    L = _lc(seed)
    base = periodic.search(L, STAR)['sd']
    for depth in DEPTHS:
        sd = periodic.search(inject.periodic(L, 3.3, 1701.0, 2.0, depth), STAR)['sd']
        assert sd < base * 1.10, f'noise level rose {sd / base - 1:.0%} with a {depth:.1%} planet'


@pytest.mark.parametrize('seed', [0, 1, 2])
def test_a_planet_does_not_raise_the_upside_down_cutoff(seed):
    L = _lc(seed)
    base = periodic.search(L, STAR, invert=True)['peaks'][0]['sde']
    for depth in DEPTHS:
        inv = periodic.search(inject.periodic(L, 3.3, 1701.0, 2.0, depth), STAR, invert=True)['peaks'][0]
        assert inv['sde'] < base + 3.0, f'upside-down top score {inv["sde"]:.1f} vs {base:.1f} without the planet'
        assert abs(inv['P'] / 3.3 - round(inv['P'] / 3.3)) > 0.02 or inv['sde'] < 9.5, 'upside-down peak sits on the planet'


def test_the_test_can_fail():
    """Go-red: the noise-level check is sensitive enough to see a real change (25% more scatter fails the 10% limit)."""
    base = periodic.search(_lc(0, sd=6e-4), STAR)['sd']
    noisier = periodic.search(_lc(0, sd=7.5e-4), STAR)['sd']
    assert noisier >= base * 1.10
