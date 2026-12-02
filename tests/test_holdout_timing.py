"""Held-out check, timing guard (deep_tests_v9, DIPLO 0.4; docs/HOLDOUT.md).

The held-out check fixes a signal's timing from half of its dips and looks for the dip where the other half must
fall. Scored on 135 settled TOIs it called 15% of real signals "missing" (Transit Trials TTS-0056): a period fitted
on one sector, carried across a two-year gap, put the predicted dips beside the real ones. These made-up light
curves reproduce that, show v9 calls it "not measured" instead, and show v9 still calls a dip that really vanished
"missing" (the go-red case) and still passes a dip that is there.
"""
import numpy as np
import pytest
import gates
from transit import holdout
from transit.outcome import PASS, FAIL, UNMEASURED

V8 = gates.load('deep_tests', 8)['holdout']
V9 = gates.load('deep_tests', 9)['holdout']
P, DUR, T0 = 4.05, 0.104, 1.3          # TOI-442.01-like: 4.05-day period, 2.5-hour dips


def lc(starts, depth=1500e-6, sd=1e-3, seed=1, dip_until=None):
    """27-day sectors starting at `starts`, 10-minute cadence, white noise, box dips (only before dip_until if set)."""
    r = np.random.default_rng(seed)
    t = np.concatenate([np.arange(s, s + 27, 10 / 1440) for s in starts])
    f = 1 + r.normal(0, sd, len(t))
    intr = np.abs((((t - T0) / P + 0.5) % 1 - 0.5) * P) < DUR / 2
    if dip_until is not None:
        intr &= t < dip_until
    f[intr] -= depth
    return t, f, sd


def signal(span):
    """The signal as a search reports it: right timing, period half a refit grid step off (refine's grid is
    0.2 x duration x P / span of the kept half), so the refit on one half lands a little off, as on real stars."""
    return dict(P=P + 0.5 * 0.2 * DUR * P / span, t0=T0, dur_h=DUR * 24)


def test_v9_is_v8_plus_timing_only():
    a, b = gates.load('deep_tests', 8), gates.load('deep_tests', 9)
    assert {k: v for k, v in b['holdout'].items() if k != 'timing'} == a['holdout']
    for k in a:
        if k not in ('version', 'status', 'motivated_by', 'changes_from_v7', 'holdout', '_path'):
            assert a[k] == b[k], k
    assert b['holdout']['timing'] == dict(max_sigma_frac=0.25)
    assert 'holdout.split_half' in b['record_only_tests']          # still shown only, never part of a verdict


def test_two_year_gap_misplaced_dips_v8_missing_v9_not_measured():
    t, f, sd = lc([0, 730])                                          # one sector, then one two years later
    c8, _ = holdout.run(t, f, sd, signal(27), V8)
    c9, det = holdout.run(t, f, sd, signal(27), V9)
    assert c8.outcome == FAIL                                        # the old behaviour: a real dip called missing
    assert c9.outcome == UNMEASURED and 'beside the prediction' in c9.reason
    w = det['earlier_predicts_later']
    assert w['timing_ok'] is False and w['timing_sigma_h'] > w['timing_limit_h']


def test_dip_that_vanished_is_still_missing_go_red():
    t, f, sd = lc([0, 27.5, 55, 82.5], dip_until=55)                  # four sectors in a row; dips stop half way
    c9, det = holdout.run(t, f, sd, dict(P=P, t0=T0, dur_h=DUR * 24), V9)
    assert c9.outcome == FAIL
    assert det['earlier_predicts_later']['timing_ok'] is True


@pytest.mark.parametrize('starts', [[0, 730], [0, 27.5, 55, 82.5]])
def test_dip_that_is_there_passes_as_before(starts):
    t, f, sd = lc(starts)
    V = dict(P=P, t0=T0, dur_h=DUR * 24)
    c8, _ = holdout.run(t, f, sd, V, V8)
    c9, _ = holdout.run(t, f, sd, V, V9)
    assert c8.outcome == c9.outcome == PASS and c8.value == c9.value


def test_v8_settings_give_v8_results():
    """Without the timing block nothing new is computed or recorded: older configs give exactly older results."""
    t, f, sd = lc([0, 730])
    _, det = holdout.run(t, f, sd, signal(27), V8)
    assert 'timing_ok' not in det['earlier_predicts_later']


def test_timing_sigma_grows_with_distance_and_needs_two_dips():
    t, f, sd = lc([0, 27.5, 55, 82.5, 730])
    keep = t < 27
    near, far = (t > 27) & (t < 55), t > 700
    args = (t[keep], f[keep], sd, P, DUR, P, T0, DUR, 15.0)
    s_near = holdout.timing_sigma(*args, t[near])
    s_far = holdout.timing_sigma(*args, t[far])
    assert 0 < s_near < s_far
    one = t < 4.0                                                    # a single kept dip: no period from it
    assert holdout.timing_sigma(t[one], f[one], sd, P, DUR, P, T0, DUR, 15.0, t[near]) is None
    assert holdout.timing_sigma(*args[:-1], float('nan'), t[near]) is None   # no S/N: unknown, never "precise"
