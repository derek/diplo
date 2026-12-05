"""Fake-moon generator and cheap screens (tools/transit/moons.py, moon_screens.py): the answer key must be right,
the screens must fail on purpose where they should, and "not measured" must never be a pass."""
import numpy as np
import pytest

from transit import moons, moon_screens as ms


def _run(c):
    L, tr = moons.simulate(c)
    g = moons._geometry(c)
    return L, tr, ms.screens(L, tr['tc'], g['dur_d'], moons.planet_template(c), moons.window_half_days(c))


def test_timing_shift_matches_hand_formula():
    # planet dip shifts by (q/(1+q)) * (moon distance) / (planet speed); the key must say the same thing
    c = moons.Case(host='jupiter', moon_re=3.0, sep_hill=0.25, noise='quiet', seed=3)
    _, tr = moons.simulate(c)
    g = moons._geometry(c)
    expect_max = g['q'] / (1 + g['q']) * g['a_m_rs'] / g['v_p'] * 1440
    assert 0.2 * expect_max < tr['ttv_amp_min'] <= expect_max * 1.0001   # phases sample the cosine, so not always the peak


def test_moon_dip_depth_is_radius_ratio_squared():
    c = moons.Case(host='jupiter', moon_re=3.0, sep_hill=0.4, noise='quiet', seed=3, b=0.0)
    _, tr = moons.simulate(c)
    k2 = (3.0 / 109.076) ** 2
    assert 0.9 * k2 < tr['moon_depth'] < 1.35 * k2     # limb darkening makes a dip across the middle about 1.2x deeper


def test_same_seed_same_curve_and_key_hash():
    cs = moons.grid(seed=1, reps=1, nulls=1, controls=1)
    a, _ = moons.simulate(cs[0])
    b, _ = moons.simulate(cs[0])
    assert np.array_equal(a['f'], b['f'])
    assert moons.key_csv(cs)[1] == moons.key_csv(moons.grid(seed=1, reps=1, nulls=1, controls=1))[1]
    assert moons.key_csv(cs)[1] != moons.key_csv(moons.grid(seed=2, reps=1, nulls=1, controls=1))[1]


def test_heavy_moons_are_marked_not_physical():
    assert not moons.physical(moons.Case(host='neptune', moon_re=4.0))      # 51 Earth masses around a 17-Earth-mass planet
    assert moons.physical(moons.Case(host='jupiter', moon_re=3.0))
    assert moons.physical(moons.Case(host='jupiter', moon_re=4.0, moon_density=0.2))   # a puffy moon can be bigger


def test_big_moon_is_seen_and_no_moon_is_quiet():
    quiet = [_run(moons.Case(kind='none', host='jupiter', noise='quiet', seed=s))[2] for s in range(30)]
    big = _run(moons.Case(host='jupiter', noise='quiet', moon_re=4.0, sep_hill=0.4, seed=5, phase0=0.7))[2]
    cut = {k: np.quantile([q[k] for q in quiet], 0.97) for k in ('timing', 'duration', 'extra_stack', 'extra_single')}
    assert all(big[k] > cut[k] for k in cut), (big, cut)


def test_go_red_screens_fire_on_neighbour_but_not_moon_dips():
    # the timing screen cannot tell a neighbour planet from a moon: it must fire here (that is why the neighbour gate exists),
    # while the extra-dip screens see nothing because there is no second dip
    r = _run(moons.Case(kind='neighbour', host='saturn', noise='quiet', ttv_amp_min=20.0, seed=9))[2]
    assert r['timing'] > 10
    assert r['extra_single'] < 6


def test_too_few_transits_is_not_measured_never_a_pass():
    c = moons.Case(kind='none', host='jupiter', noise='quiet', seed=1, t0=1100.0)    # only two transits fit in the data
    L, tr, r = _run(c)
    assert tr['n_transits'] < 4
    assert r['timing'] is None and r['extra_stack'] is None and r['n_used'] < 4


def test_screens_return_none_on_empty_input():
    L = dict(t=np.array([]), f=np.array([]), e=np.array([]), q=np.array([]))
    r = ms.screens(L, np.array([10., 20., 30., 40.]), 0.3, (np.array([-1., 1.]), np.array([1., 1.])), 0.5)
    assert r['timing'] is None and r['n_used'] == 0


def test_commensurate_moon_period_gives_a_constant_shift_not_a_timing_signal():
    # a moon whose period is a whole number of planet periods sits at the same phase every transit: the planet is shifted
    # the same way each time, which a fitted period absorbs. The grid jitters moon distances so no cell is built on this alias.
    c = moons.Case(host='jupiter', moon_re=2.0, sep_hill=0.25, noise='quiet', seed=2)
    g = moons._geometry(c)
    assert abs(g['P'] / g['t_m'] - round(g['P'] / g['t_m'])) < 0.02       # the accident at this distance
    r = _run(c)[2]
    assert abs(r['timing']) < 5
    seps = {round(x.sep_hill / x.sep_bin, 3) for x in moons.grid(seed=1, reps=3, nulls=0, controls=0) if x.kind == 'moon'}
    assert len(seps) > 5 and max(seps) <= 1.29 and min(seps) >= 0.77
