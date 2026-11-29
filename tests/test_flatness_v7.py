"""periodic_gates_v7 flatness gate and the notch cleaning for strongly variable (young) stars (29 Nov 2026).

- G1_oot v7: a signal that is not flat by the white-noise measure still passes only when BOTH the red-noise version is
  under the cut AND the leftovers are under rel_cut of the dip (sqrt(oot_chi2) / snr). pi Men c's numbers pass; each
  half alone, or a missing number, fails.
- periodic.prep: a young star whose light swings by percents within days is cleaned with the notch filter, which keeps
  a 3-hour dip; a quiet star keeps the running median, unchanged; the upside-down run makes its choice the same way.
"""
import copy, math
import numpy as np
import pytest
import gates
from transit import periodic

V7 = gates.load('periodic_gates', 7)
V6 = gates.load('periodic_gates', 6)
GOOD = dict(P=6.2678, depth=3.2e-4, snr=102., odd=3.2e-4, odd_e=1e-5, even=3.2e-4, even_e=1e-5, sec05=0., sec05_e=1e-5,
            oot_chi2=3.86, oot_chi2_red=2.33, rotP=9.5, rotPow=0.04, max_ev_frac=0.05, season_snr=[25., 36.], ntr=72,
            dur_h=2.9, sde=250., search_mode='coherent', oe_sig_scatter=1.3, depth_med_over_mean=0.95)
STAR = dict(rad=1.15, mass=1.1)                        # pi Men-like


def oot(V, cal=V7):
    return next(o for o in gates.evaluate(V, STAR, [], [], cal).outcomes if o[0] == 'G1_oot')[1]


def test_pi_men_like_signal_passes_v7_and_failed_v6():
    assert oot(GOOD, V6) == 'fail'
    assert oot(GOOD) == 'pass'
    assert gates.evaluate(GOOD, STAR, [], [], V7).passed


@pytest.mark.parametrize('change', [dict(oot_chi2_red=3.2),          # leftovers real even allowing for red noise
                                    dict(snr=40.),                     # leftovers 4.9% of the dip
                                    dict(oot_chi2=30., snr=15.),       # a spotted star's wave: leftovers 37% of the dip
                                    dict(oot_chi2_red=None), dict(oot_chi2_red=math.nan),
                                    dict(snr=None), dict(snr=0.)])
def test_way_through_needs_both_numbers(change):
    V = copy.deepcopy(GOOD); V.update(change)
    assert oot(V) == 'fail', change


def test_missing_white_number_is_unmeasured_never_pass():
    V = copy.deepcopy(GOOD); V['oot_chi2'] = None
    assert oot(V) == 'unmeasured'


def test_flat_signal_passes_without_the_other_numbers():
    V = copy.deepcopy(GOOD); V.update(oot_chi2=1.2, oot_chi2_red=None, snr=8.)
    assert oot(V) == 'pass'


def _young_lc(seed=3, amp=0.02, prot=2.85, P=8.138, t0=1.3, depth=4.5e-3, dur_h=3.2, invert=False):
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(0, 12.5, 2 / 1440.), np.arange(13.5, 26.5, 2 / 1440.)])
    f = 1 + amp * np.sin(2 * np.pi * t / prot) + 0.4 * amp * np.sin(4 * np.pi * t / prot + 1.0) + rng.normal(0, 1.5e-3, len(t))
    ph = ((t - t0) / P + 0.5) % 1 - 0.5
    f = f * (1 - depth * (np.abs(ph * P) < dur_h / 48))
    return dict(t=t, f=f, q=np.zeros(len(t), int))


STAR_G = dict(rad=0.96, mass=1.0, teff=5400)


def _kept(tb, fb, P=8.138, t0=1.3, dur_h=3.2, depth=4.5e-3):
    ph = ((tb - t0) / P + 0.5) % 1 - 0.5
    return (1 - np.median(fb[np.abs(ph * P) < 0.4 * dur_h / 24])) / depth


def test_young_star_gets_notch_cleaning_and_keeps_the_dip():
    L = _young_lc()
    t, f, sd, info = periodic.prep(L, star=STAR_G)
    assert info['cleaning'] == 'notch'
    assert _kept(t, f) > 0.7
    t2, f2, _, info2 = periodic.prep(L, star=STAR_G, notch=False)       # the old cleaning, for comparison
    assert info2['cleaning'] == 'median'
    assert _kept(t2, f2) < _kept(t, f)


def test_quiet_star_keeps_the_running_median():
    L = _young_lc(amp=0.0)
    _, _, _, info = periodic.prep(L, star=STAR_G)
    assert info['cleaning'] == 'median'


def test_null_chooses_its_cleaning_the_same_way():
    L = _young_lc()
    assert periodic.prep(L, star=STAR_G, invert=True)[3]['cleaning'] == 'notch'
    Lq = _young_lc(amp=0.0)
    assert periodic.prep(Lq, star=STAR_G, invert=True)[3]['cleaning'] == 'median'


def test_vetting_uses_the_search_cleaning_with_the_transit_bridged():
    L = _young_lc()
    t, f, sd, info = periodic.prep(L, star=STAR_G, mask=(8.138, 1.3, 3.2 / 24))
    assert info['cleaning'] == 'notch'
    assert _kept(t, f) > 0.7


def test_young_star_planet_is_found():
    L = _young_lc()
    res = periodic.search(L, STAR_G)
    assert any(abs(p['P'] / 8.138 - 1) < 0.003 and p['sde'] > 12 for p in res['peaks'])
