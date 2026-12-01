"""periodic_gates_v8: the cleaning keeps dips deeper than 20 x the scatter (it deleted their middles before), still
removes one-bin glitches, and older cutoff files give exactly their old cleaning."""
import os

import numpy as np
import pytest

import gates
from transit import periodic

STAR = dict(rad=1.0, mass=1.0)
P, T0, DUR = 3.0, 1.0, 0.12


def _lc(depth=0.01, glitch=False, seed=0):
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(a, a + 26, 2 / 1440) for a in (0, 28)])
    f = 1 + 3e-4 * rng.standard_normal(len(t))
    x = np.abs((((t - T0) / P + 0.5) % 1 - 0.5) * P)
    f -= depth * np.clip((DUR / 2 - x) / (0.15 * DUR), 0, 1)
    if glitch:                       # one 15-minute bin far below normal, away from any dip
        f[(t > 20.25) & (t < 20.25 + 14 / 1440)] -= 0.05
    return dict(t=t, f=f, q=np.zeros(len(t), int), s=(t // 28).astype(int) + 1)


def _in_dip(t):
    return np.abs((((t - T0) / P + 0.5) % 1 - 0.5) * P) < 0.3 * DUR


@pytest.fixture(autouse=True)
def _clean_env():
    yield
    os.environ.pop(periodic.KEEP_DEEP_DIPS_ENV, None)


def test_v8_keeps_a_deep_dip_and_v7_deletes_it():
    L = _lc()
    gates.load('periodic_gates', 7)
    t7, f7, sd, _ = periodic.prep(L, star=STAR)
    assert 0.01 > 20 * sd                                   # deep enough to be hit by the old rule
    gates.load('periodic_gates', 8)
    assert periodic.keep_deep_dips()
    t8, f8, _, _ = periodic.prep(L, star=STAR)
    assert _in_dip(t7).sum() < 0.2 * _in_dip(t8).sum()      # go-red: the old rule loses the middle of the dip
    assert 1 - np.mean(f8[_in_dip(t8)]) > 0.008


def test_v8_still_removes_a_one_bin_glitch():
    gates.load('periodic_gates', 8)
    t, f, sd, _ = periodic.prep(_lc(depth=0.0, glitch=True), star=STAR)
    assert f.min() > 1 - 20 * sd


def test_null_run_treated_the_same():
    """The upside-down run uses the same rule: a deep upside-down dip (a flipped flare that lasts) is kept too."""
    gates.load('periodic_gates', 8)
    L = _lc(depth=-0.01)                                     # a brightening; upside down it is a deep dip
    t, f, sd, _ = periodic.prep(L, invert=True, star=STAR)
    assert 1 - np.mean(f[_in_dip(t)]) > 0.008


def test_older_files_switch_it_off():
    gates.load('periodic_gates', 8)
    gates.load('periodic_gates', 7)
    assert not periodic.keep_deep_dips()
