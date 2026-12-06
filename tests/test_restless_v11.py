"""periodic_gates_v11 (DIPLO 0.9, docs/RESTLESS.md): the cleaning is chosen at the dip's own time scale. On a faint
star with hours-long wander the notch cleaning is now chosen (the 15-minute rule missed it, because white noise
dominates the 15-minute scatter); a quiet star keeps the running median; real and upside-down light curves get the
same choice; older cutoff files give exactly their old cleaning."""
import os

import numpy as np
import pytest

import gates
from transit import periodic

STAR = dict(rad=1.0, mass=1.0)


def _lc(wander=1.5e-3, white=3e-3, seed=1):
    """Two 26-day sectors of 2-minute data: white noise plus smooth wander on a ~6-hour scale."""
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(a, a + 26, 2 / 1440) for a in (0, 28)])
    f = 1 + white * rng.standard_normal(len(t))
    if wander:
        # a sum of slow waves with periods of 0.4-1.2 days and random phases: restless, not one clean spin
        for P in rng.uniform(0.4, 1.2, 6):
            f += wander / np.sqrt(6) * np.sin(2 * np.pi * t / P + rng.uniform(0, 2 * np.pi))
    return dict(t=t, f=f, q=np.zeros(len(t), int), s=(t // 28).astype(int) + 1)


@pytest.fixture(autouse=True)
def _clean_env():
    yield
    for k in (periodic.NOTCH_CHOICE_ENV, periodic.KEEP_DEEP_DIPS_ENV, 'DIPLO_MIRROR'):
        os.environ.pop(k, None)


def _cleaning(L, version, invert=False):
    gates.load('periodic_gates', version)
    return periodic.prep(L, star=STAR, invert=invert)[3]['cleaning']


def test_restless_faint_star_gets_the_notch_cleaning_only_from_v11():
    L = _lc()
    assert _cleaning(L, 10) == 'median'          # the 15-minute rule: white noise hides the wander
    assert _cleaning(L, 11) == 'notch'           # the dip-scale rule sees it
    assert _cleaning(L, 11, invert=True) == 'notch'   # the upside-down run gets the same choice


def test_quiet_star_unchanged():
    L = _lc(wander=0.0)
    assert _cleaning(L, 10) == _cleaning(L, 11) == 'median'


def test_older_files_switch_it_off_again():
    gates.load('periodic_gates', 11)
    assert os.environ.get(periodic.NOTCH_CHOICE_ENV) == 'dip_scale:0.9'
    gates.load('periodic_gates', 10)
    assert periodic.notch_choice() is None
    L = _lc()
    t10, f10, sd10, _ = periodic.prep(L, star=STAR)
    os.environ.pop(periodic.NOTCH_CHOICE_ENV, None)
    t, f, sd, _ = periodic.prep(L, star=STAR)
    assert np.array_equal(t10, t) and np.array_equal(f10, f) and sd10 == sd


@pytest.mark.parametrize('ratio', [0.0, 0.3])
def test_goes_red_on_purpose(ratio, monkeypatch):
    """A ratio no cleaning can meet keeps the running median; an unmeasurable scatter never picks the notch."""
    monkeypatch.setenv(periodic.NOTCH_CHOICE_ENV, f'dip_scale:{ratio}')
    assert periodic.prep(_lc(), star=STAR)[3]['cleaning'] == 'median'


def test_unmeasurable_scatter_keeps_the_running_median(monkeypatch):
    monkeypatch.setenv(periodic.NOTCH_CHOICE_ENV, 'dip_scale:0.9')
    monkeypatch.setattr(periodic, '_binned_rsd', lambda t, f, w: np.nan)
    assert periodic.prep(_lc(), star=STAR)[3]['cleaning'] == 'median'
