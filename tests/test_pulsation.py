"""Pre-whitening of pulsating stars (DIPLO 0.2 design, docs/PULSATION.md).

- Go-red: a small planted dip on a star with three steady waves is lost under the waves without pre-whitening and
  found with it (the test fails if pre-whitening is switched off).
- A quiet star is left exactly as it was (no wave stands out, nothing is removed, the same numbers).
- Shape guard: a row of deep box dips (a planet or eclipse) is never fitted away as a wave.
- The upside-down run goes through the same steps (it removes the same waves).
- Off unless the periodic cutoff file switches it on: periodic_gates_v7 and earlier never pre-whiten.
"""
import numpy as np
import pytest

import gates
from transit import periodic

SETTINGS = dict(snr=4.0, fmin=1 / 3, fmax=48.0, nmax=20, chunk=27.0, noise_window=2.0)
STAR = dict(rad=1.6, mass=1.5, teff=7200)          # an F star
P, T0, DEPTH, DUR_H = 3.71, 0.9, 3e-4, 3.5


def _lc(waves=True, depth=DEPTH, seed=5, noise=1.5e-4, sectors=3):
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(s * 27.4, s * 27.4 + 12.6, 2 / 1440.) for s in range(sectors)] +
                       [np.arange(s * 27.4 + 13.6, s * 27.4 + 26.4, 2 / 1440.) for s in range(sectors)])
    t.sort()
    f = 1 + rng.normal(0, noise, len(t))
    if waves:   # a gamma Dor / delta Scuti mix: 1.2 mmag-class waves at 1.31, 2.07 and 11.4 cycles per day
        f += 2.0e-3 * np.sin(2 * np.pi * 1.31 * t) + 1.1e-3 * np.sin(2 * np.pi * 2.07 * t + 0.7) \
            + 6e-4 * np.sin(2 * np.pi * 11.4 * t + 2.1)
    ph = ((t - T0) / P + 0.5) % 1 - 0.5
    f = f * (1 - depth * (np.abs(ph * P) < DUR_H / 48))
    return dict(t=t, f=f, q=np.zeros(len(t), int))


@pytest.fixture(autouse=True)
def _off_after():
    yield
    periodic.use_prewhitening(None)


def _found(res, tol=0.003):
    return [p for p in res['peaks'] if abs(p['P'] / P - 1) < tol]


def _best_sde(res):
    return max((p['sde'] for p in _found(res)), default=0.0)


def test_go_red_dip_on_a_pulsator_found_only_with_prewhitening():
    L = _lc()
    periodic.use_prewhitening(None)
    before = periodic.search(L, STAR)
    periodic.use_prewhitening(SETTINGS)
    after = periodic.search(L, STAR)
    assert after['pulsation']['waves'] >= 3
    assert _found(after) and after['peaks'][0] is _found(after)[0], 'the planted dip is the strongest peak'
    assert _best_sde(after) > 2 * max(_best_sde(before), 1.0)


def test_quiet_star_is_left_exactly_as_it_was():
    L = _lc(waves=False)
    off = periodic.prep(L, star=STAR, prewhiten_with=False)
    on = periodic.prep(L, star=STAR, prewhiten_with=SETTINGS)
    assert not (on[3]['pulsation'] or {}).get('waves')      # the planted dip's own peak may be guarded; nothing removed
    np.testing.assert_array_equal(off[0], on[0])
    np.testing.assert_array_equal(off[1], on[1])


def test_shape_guard_keeps_deep_box_dips():
    """A 0.1% dip every 3.71 d on a quiet star: its periodogram peaks (the orbit's rhythm and its multiples) are far
    above S/N 4, but they fold into a narrow dip, so nothing is removed and the dip keeps its depth."""
    L = _lc(waves=False, depth=1e-3, noise=5e-4)
    t, f, _, info = periodic.prep(L, star=STAR, prewhiten_with=SETTINGS)
    assert info['pulsation'] is not None and info['pulsation'].get('waves', 0) == 0 and info['pulsation']['guarded'] > 0
    ph = ((t - T0) / P + 0.5) % 1 - 0.5
    assert 1 - np.median(f[np.abs(ph * P) < 0.3 * DUR_H / 24]) == pytest.approx(1e-3, rel=0.15)


def test_upside_down_goes_through_the_same_steps():
    L = _lc()
    real = periodic.prep(L, star=STAR, prewhiten_with=SETTINGS)[3]['pulsation']
    null = periodic.prep(L, star=STAR, invert=True, prewhiten_with=SETTINGS)[3]['pulsation']
    assert real['waves'] == null['waves'] and real['strongest_P'] == pytest.approx(null['strongest_P'])


def test_masked_transits_are_left_out_of_the_wave_fit():
    L = _lc(depth=2e-3, noise=5e-4)
    t, f, _, info = periodic.prep(L, star=STAR, prewhiten_with=SETTINGS, mask=(P, T0, DUR_H / 24))
    assert info['pulsation']['waves'] >= 3
    ph = ((t - T0) / P + 0.5) % 1 - 0.5
    assert 1 - np.median(f[np.abs(ph * P) < 0.3 * DUR_H / 24]) == pytest.approx(2e-3, rel=0.2)


def test_only_a_cutoff_file_with_a_prewhiten_block_switches_it_on():
    gates.load('periodic_gates', 7)
    assert periodic.prewhitening() is None
    assert 'pulsation' not in periodic.prep(_lc(), star=STAR)[3]
    gates.load('periodic_gates', 6)
    assert periodic.prewhitening() is None
