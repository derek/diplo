"""Single-dip gates v3/v4 (calibration/single_transit_gates_v3.yaml, v4 = v3 rules with two more pooled searches): cutoff sized by the number of stars searched,
C10 quiet-star cut 5.0, and the scorecard replay of stored single-dip measurements (tools/transit/sreplay.py).

go-red: every v3 gate stops its broken case; the sized cutoff never drops below the search's own null; the replay
reproduces what the searches recorded under v2; without the own-null rule the replay sees false alarms."""
import copy
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # DIPLO: the transit package is the installed one
from transit import sgates, sreplay  # noqa: E402
from transit.outcome import first_failure, all_pass  # noqa: E402
import test_toolkit_single_gates as v2t  # noqa: E402

V2, V3, V4 = sgates.load(2), sgates.load(3), sgates.load(4)
CUTS = {'short': 25.0, 'long': 16.0}


def ev3(m, ev, kn=v2t.KNOWN, ast=v2t.AST, cm=0.5, cuts=CUTS, disabled=()):
    return sgates.evaluate(m, ev, v2t.STAR, cm, kn, ast, V3, disabled, ses_cuts=cuts)


def test_v3_has_the_same_gates_as_v2():
    assert [g['id'] for g in V3['gates']] == [g['id'] for g in V2['gates']]


@pytest.mark.parametrize('gid', sorted(v2t.BREAK))
def test_v3_gate_goes_red(gid):
    mod, ev, p, kn, ast = v2t.BREAK[gid]
    m = copy.deepcopy(v2t.GOOD_M); m.update(mod)
    if gid == 'C10':
        m['var_ratio'] = 6.0                      # v3 allows up to 5
    f = first_failure(ev3(m, ev, kn, ast, p))
    want = 'unmeasured' if gid == 'C0' else 'fail'
    assert f is not None and f.test == gid and f.outcome == want, (gid, f)
    assert all_pass(ev3(m, ev, kn, ast, p, disabled={gid})), f'switching off {gid} must let its case through'


def test_clean_dip_passes_v3():
    assert all_pass(ev3(v2t.GOOD_M, v2t.GOOD_EV))


def test_c10_spotty_star_passes_v3_not_v2():
    m = dict(v2t.GOOD_M, var_ratio=4.0)
    assert first_failure(sgates.evaluate(m, v2t.GOOD_EV, v2t.STAR, 0.5, v2t.KNOWN, v2t.AST, V2)).test == 'C10'
    assert all_pass(ev3(m, v2t.GOOD_EV))


def test_ses_without_cutoffs_is_unmeasured_never_pass():
    r = sgates.evaluate(v2t.GOOD_M, v2t.GOOD_EV, v2t.STAR, 0.5, v2t.KNOWN, v2t.AST, V3)
    f = first_failure(r)
    assert f.test == 'SES' and f.outcome == 'unmeasured'
    nodur = (2000.0, None, 0.004, 80.0, 30)
    assert first_failure(ev3(v2t.GOOD_M, nodur)).outcome == 'unmeasured'


def test_floor_grows_with_search_size():
    fl = [sgates.ses_floor(V3, n, 'short') for n in (100, 400, 640, 650, 1280, 1290, 12820, 10 ** 6)]
    assert fl == sorted(fl)
    assert sgates.ses_floor(V3, 400, 'short') == pytest.approx(23.04)
    assert sgates.ses_floor(V3, 12820, 'short') == pytest.approx(30.93)        # = v2 for the big Sun-like search
    assert sgates.ses_floor(V3, 400, 'long') == pytest.approx(15.82)
    with pytest.raises(ValueError):
        sgates.ses_floor(V3, 0, 'short')


def test_own_null_is_never_skipped():
    c = sgates.ses_cutoffs(V3, 400, {'short': [7.0, 26.5], 'long': []})
    assert c['short'] == pytest.approx(26.5) and c['long'] == pytest.approx(15.82)
    with pytest.raises(ValueError):
        sgates.ses_cutoffs(V3, 400, {'short': []})                          # no long-dip null given


@pytest.fixture(scope='module')
def D():
    return sreplay.load(os.path.join(ROOT, 'tests', 'data', 'single_dip', 'replay.csv.gz'))   # DIPLO: from the checkout


def test_replay_reproduces_the_v2_searches(D):
    r = sreplay.replay(V2, D)
    # numbers recorded by the searches themselves (searches/TTS-0072, TTS-0081 numbers.json; TTS-0013 report)
    assert r['fakes_pass_by_sample'] == {'TTS-0072': 53, 'TTS-0081': 40, 'TTS-0084': 53, 'TTS-0089': 32}
    assert r['null_survivors']['TTS-0084']['short'][-1] == 24.5
    assert r['null_survivors']['TTS-0072']['short'][-1] == 23.04 and r['null_survivors']['TTS-0081']['short'][-1] == 11.68
    assert r['null_survivors']['TTS-0013']['short'][-1] == 30.93
    assert {x['tic'] for x in r['real_above_cut']} >= {193980106, 66692069, 92026919}
    assert r['null_false_alarms'] == 0


def test_v3_v4_replay_no_worse_than_v2(D):
    a, b, c = sreplay.replay(V2, D), sreplay.replay(V3, D), sreplay.replay(V4, D)
    assert b['null_false_alarms'] == 0 and c['null_false_alarms'] == 0
    assert c['fakes_pass'] >= a['fakes_pass'] and b['fakes_pass'] >= c['fakes_pass']    # v4's higher floor costs a few
    assert b['cuts']['TTS-0072']['short'] == pytest.approx(23.04)
    assert c['cuts']['TTS-0072']['short'] == pytest.approx(24.5)


def test_v4_rules_equal_v3_except_the_pool():
    for g3, g4 in zip(V3['gates'], V4['gates']):
        if g3['id'] == 'SES':
            assert {k: v for k, v in g3.items() if k != 'pool'} == {k: v for k, v in g4.items() if k != 'pool'}
            assert [p['name'] for p in g4['pool']][:4] == [p['name'] for p in g3['pool']]
        else:
            assert g3 == g4
    assert sgates.ses_floor(V4, 400, 'short') == pytest.approx(24.5)
    assert sgates.ses_floor(V4, 12820, 'short') == pytest.approx(30.93)


def test_go_red_without_own_null_the_replay_sees_false_alarms(D):
    c = copy.deepcopy(V3)
    g = next(g for g in c['gates'] if g['id'] == 'SES')
    g['pool'] = [p for p in g['pool'] if p['name'] == 'TTS-0013']          # floor from the quiet Sun-like run only
    assert sreplay.replay(c, D, use_own_null=False)['null_false_alarms'] > 0
    assert sreplay.replay(c, D)['null_false_alarms'] == 0
