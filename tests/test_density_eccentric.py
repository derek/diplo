"""stellar.density_match v8 (deep_tests_v8): density judged from the fit's profile.

For a Gaussian profile v8 is v7's test; a lopsided profile is judged as it is; a far mismatch and a grazing path
fail (go-red). The oval-orbit allowance (density_match.eccentric) is not switched on in v8; its code is tested here
with the block added (OVAL): a mismatch an oval orbit explains is 'not measured' (never a pass), one no oval orbit
explains still fails. Offline; the last test fits a small synthetic light curve.
"""
import copy
import os

import numpy as np
import yaml

from transit import star, fit
from transit.outcome import PASS, FAIL, UNMEASURED

from transit.paths import CAL_DIR                                    # the installed package's copy
V7 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v7.yaml')))
V8 = yaml.safe_load(open(os.path.join(CAL_DIR, 'deep_tests_v8.yaml')))
NO_OVAL = V8
OVAL = copy.deepcopy(V8)
OVAL['density_match']['eccentric'] = dict(quantile=0.00135, n_draws=200000,
                                         prior=dict(split_days=382.3, short=[1.12, 3.09], long=[0.697, 3.27]))
SM = dict(rho=1.0, rho_e=0.05)                                    # a Sun-like star, density known to 5%
FIT = dict(rho=1.0, rho_e=0.08, b=0.3, k=0.03, P=10.0)


def test_v8_only_adds_the_profile_block():
    a, b = copy.deepcopy(V7), copy.deepcopy(V8)
    for c in (a, b):
        for k in ('version', 'motivated_by', 'changes_from_v6', 'changes_from_v7'):
            c.pop(k, None)
    assert 'eccentric' not in b['density_match']                   # oval orbits stay information only
    assert b['density_match'].pop('profile')['grid_points'] == 25
    assert a == b                                                  # every other cutoff unchanged


def test_circular_match_still_passes():
    assert star.density_check(FIT, SM, V8).outcome == PASS
    assert star.density_check(FIT, SM, OVAL).outcome == PASS


def test_gaussian_profile_is_v7s_test():
    """With a Gaussian profile, v8's circular step gives v7's answer on either side of 3 sigma."""
    e = np.hypot(0.08, 0.05)
    for z, want in ((2.7, PASS), (3.3, FAIL)):
        f = dict(FIT, rho=1.0 + z * e)
        assert star.density_check(f, SM, V7).outcome == want
        assert star.density_check(f, SM, NO_OVAL).outcome == want, z


def test_moderate_mismatch_becomes_not_measured_not_pass():
    f = dict(FIT, rho=3.0, rho_e=0.24)                             # reads the star 3x too dense: e ~ 0.35 explains it
    assert star.density_check(f, SM, V7).outcome == FAIL
    assert star.density_check(f, SM, V8).outcome == FAIL          # v8 itself: still ruled out
    c = star.density_check(f, SM, OVAL)
    assert c.outcome == UNMEASURED, c.reason
    lo, hi = c.extra['oval_ratio_range']
    assert lo < 1 < 3 < hi


def test_extreme_mismatch_still_fails():
    """Go-red: a diluted eclipse read 1,000 times too dense (or 1,000 times too thin) is beyond any plausible oval orbit."""
    for r in (1000.0, 0.001):
        for cal in (V8, OVAL):
            c = star.density_check(dict(FIT, rho=r, rho_e=0.08 * r), SM, cal)
            assert c.outcome == FAIL, (r, c.reason)


def test_grazing_still_fails_without_oval_check():
    c = star.density_check(dict(FIT, rho=3.0, rho_e=0.24, b=0.95), SM, OVAL)
    assert c.outcome == FAIL and 'oval_rho_range' not in c.extra


def test_missing_errors_or_period_never_pass():
    assert star.density_check(dict(FIT, rho_e=float('nan')), SM, V8).outcome == UNMEASURED
    f = dict(FIT, rho=3.0, rho_e=0.24); f.pop('P')
    assert star.density_check(f, SM, OVAL).outcome == UNMEASURED


def test_oval_range_is_seeded_and_brackets_one():
    p = OVAL['density_match']['eccentric']['prior']
    a = star.oval_range(1.0, 0.05, 10.0, 0.03, p)
    assert a == star.oval_range(1.0, 0.05, 10.0, 0.03, p)
    (rlo, rhi), (plo, phi) = a
    assert plo < 0.3 and phi > 5 and rlo < 1 < rhi


def test_lopsided_profile_is_judged_as_it_is(monkeypatch):
    """A profile flat from 0.6 to 1.5 (the b-density valley) and steep outside: the star at 0.72 is allowed even
    though a narrow +- error around 1.37 says 3.6 sigma (pi Men c's v7 numbers, used here only as a shape)."""
    f = dict(rho=1.37, rho_e=0.145, b=0.21, k=0.016, P=6.27)
    sm = dict(rho=0.72, rho_e=0.105)
    assert star.density_check(f, sm, V7).outcome == FAIL
    monkeypatch.setattr(star, '_profile', lambda fr, lr: np.where((10 ** np.asarray(lr) > 0.6) & (10 ** np.asarray(lr) < 1.5), 0.0, 50.0))
    c = star.density_check(f, sm, NO_OVAL)
    assert c.outcome == PASS and c.extra['allowed_rho'][0] < 0.72


def test_profile_of_a_real_fit_is_lowest_near_the_truth():
    """Fit a synthetic transit of a Sun-like star (density 1.0): the profile's minimum is near 1, a star of
    density 1.0 passes and one of density 10 does not (go-red)."""
    rng = np.random.default_rng(3)
    t = np.arange(0, 27, 10 / 1440.)
    s = np.full(len(t), 40)
    f = fit.Model(t, s, 5.0, 1.0)(1.0, 5.0, 0.05, 0.3, 0.0, 0.4, 0.3) + rng.normal(0, 3e-4, len(t))
    fr = fit.fit_periodic(t, f, s, 3e-4, 5.0, 1.0, 0.12, steps=300)
    grid = np.linspace(-1, 1, 9)
    d = fit.density_profile(fr, grid)
    assert abs(grid[np.argmin(d)]) <= 0.25 and d.max() > 9
    assert star.density_check(fr, dict(rho=1.0, rho_e=0.05), NO_OVAL).outcome == PASS
    assert star.density_check(fr, dict(rho=10.0, rho_e=0.5), NO_OVAL).outcome == FAIL
