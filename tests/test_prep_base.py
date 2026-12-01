"""Cleaning a star's light curve once (periodic.prep_base) and reusing it for every signal must give exactly the
same numbers as cleaning it from scratch each time: it is a speed-up only."""
import numpy as np
import pytest

from transit import periodic, vet

STAR = dict(rad=0.8, mass=0.8)


def _lc(kind, seed=1):
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(a, a + 26, 2 / 1440) for a in (0, 28)])
    t = t[(t % 13.7) > 1.0]
    f = 1 + 4e-4 * rng.standard_normal(len(t))
    if kind == 'spin':      # spot-pattern removal and the shorter window
        f *= 1 + 0.01 * np.sin(2 * np.pi * t / 0.7)
    if kind == 'young':     # the notch cleaning
        f *= 1 + 0.03 * np.sin(2 * np.pi * t / 2.3)
    ph = ((t - 1.3) / 3.4 + 0.5) % 1 - 0.5
    f[np.abs(ph * 3.4) < 0.05] -= 2e-3
    return dict(t=t, f=f, q=np.zeros(len(t), int), s=(t // 27).astype(int) + 1)


def _same(x, y):
    if isinstance(x, (tuple, list)):
        return len(x) == len(y) and all(_same(i, j) for i, j in zip(x, y))
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(_same(x[k], y[k]) for k in x)
    if isinstance(x, np.ndarray):
        return x.shape == y.shape and np.array_equal(x, y, equal_nan=True)
    if isinstance(x, float) and x != x:
        return y != y
    return x == y


@pytest.mark.parametrize('kind,cleaning', [('quiet', 'median'), ('spin', 'median'), ('young', 'notch')])
@pytest.mark.parametrize('invert', [False, True])
def test_prep_base_gives_identical_results(kind, cleaning, invert):
    L = _lc(kind)
    base = periodic.prep_base(L, invert=invert, star=STAR)
    plain = periodic.prep(L, invert=invert, star=STAR)
    assert plain[3]['cleaning'] == cleaning
    assert _same(plain, periodic.prep(L, invert=invert, star=STAR, base=base))
    mask = (3.4, 1.3, 0.1)
    assert _same(periodic.prep(L, invert=invert, star=STAR, mask=mask),
                 periodic.prep(L, invert=invert, star=STAR, mask=mask, base=base))
    pk = dict(P=3.4, dur=0.1, sde=20, mode='semi', iter=0)
    assert _same(vet.measure(L, STAR, pk, prepped=plain, invert=invert),
                 vet.measure(L, STAR, pk, prepped=plain, invert=invert, base=base))


def test_prep_base_refuses_other_settings():
    """Go-red: a base made for the upside-down run, or for another light curve, must never be reused."""
    L = _lc('quiet')
    base = periodic.prep_base(L, invert=False, star=STAR)
    with pytest.raises(ValueError):
        periodic.prep(L, invert=True, star=STAR, base=base)
    with pytest.raises(ValueError):
        periodic.prep(_lc('quiet', seed=2), star=STAR, base=base)
    with pytest.raises(ValueError):
        periodic.prep(L, star=STAR, base=base, notch=False)
