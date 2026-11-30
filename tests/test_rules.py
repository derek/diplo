"""The Transit Trials project's rule file (gauntlet.yaml; a copy is tests/data/gauntlet.yaml) gives exactly the tiers and reasons the tier code gave before rule files existed (DIPLO
0.1.0's cli.tier, copied below unchanged as the reference), on every combination of outcomes tried. Also: a rule
file of your own works, bad ones are refused with a plain reason, and something not measured never counts as a pass."""
import itertools
import random

import pytest
import yaml

from transit import cli, ruleset
from transit.outcome import Check, PASS, FAIL, UNMEASURED, INFO
from transit.paths import cal_path
import os

from transit.pipeline import overall

DCAL = yaml.safe_load(open(cal_path(cli.DEEP)))
GAUNTLET = ruleset.load(os.path.join(os.path.dirname(__file__), 'data', 'gauntlet.yaml'))
QUICK = ['search.sde', 'vet.odd_even', 'vet.secondary', 'vet.shape', 'novelty.known_object']
DEEP = sorted(set(DCAL['kill_tests']) | set(DCAL.get('rule_out_tests') or {})) + ['deep.info_only', 'fpp.triceratops']


def reference_tier(cheap, deep, above_cut, deep_cal):
    """(tier key, one-line reason) from the quick and deep Checks. See the module docstring for the rule."""
    fails = [c for c in cheap if c.outcome == FAIL and c.test != 'search.sde']
    if fails:
        return 'ruled_out', 'it failed ' + cli.plain_list([c.test for c in fails])
    if deep is not None:            # a deep test that rules a signal out does so however weak the signal is
        verdict, why = overall(deep, deep_cal)
        if verdict == 'fail':
            out = set(deep_cal['kill_tests']) | set(deep_cal.get('rule_out_tests') or {})
            failed = [c.test for c in deep if c.outcome == FAIL and c.test in out]
            return 'ruled_out', ('it failed ' + cli.plain_list(failed) + ' (details in the table below)') if failed else why
    if any(c.outcome == FAIL for c in cheap) or not above_cut:   # too weak to tell, not ruled out
        return 'unconfirmed', "the dip is not stronger than what this star's upside-down light curve produces by chance"
    if any(c.outcome == UNMEASURED for c in cheap):
        return 'unconfirmed', 'some quick tests could not be measured: ' + cli.plain_list([c.test for c in cheap if c.outcome == UNMEASURED])
    if deep is None:
        return 'unconfirmed', 'deep tests not run'
    kill = set(deep_cal['kill_tests'])
    k = [c for c in deep if c.test in kill]
    unm = [c for c in k if c.outcome == UNMEASURED]
    if unm:
        if len(unm) * 2 > len(k):
            return 'unconfirmed', 'most deep tests could not be measured: ' + cli.plain_list([c.test for c in unm])
        return 'weak', 'nothing failed, but these could not be measured: ' + cli.plain_list([c.test for c in unm])
    tri = next((c for c in deep if c.test == 'fpp.triceratops'), None)
    line = deep_cal['triceratops']['validate_below']
    if tri is None or tri.outcome == UNMEASURED or tri.value is None:
        return 'vetted', 'passed every vetting test; false-positive score not computed'
    runs = len((tri.extra or {}).get('runs') or [])
    if runs >= 5 and float(tri.value) < line:
        return 'strong', f'passed every vetting test, and the false-positive score ({100 * tri.value:.2g}%) is under {100 * line:g}%'
    return 'vetted', f'passed every vetting test; the false-positive score ({100 * float(tri.value):.2g}%) is not under {100 * line:g}%'




def _random_case(rng):
    cheap = [Check(t, rng.choice([PASS, PASS, PASS, FAIL, UNMEASURED, INFO]), 1.0, '<3', f'why {t}') for t in QUICK]
    above = rng.random() < 0.8
    if rng.random() < 0.15:
        return cheap, None, above
    deep = []
    for t in DEEP:
        if t == 'fpp.triceratops':
            kind = rng.choice(['missing', 'unmeasured', 'none', 'low', 'high', 'edge'])
            if kind == 'missing':
                continue
            n = rng.choice([1, 4, 5, 20])
            v = dict(unmeasured=None, none=None, low=0.001, high=0.2,
                     edge=DCAL['triceratops']['validate_below'])[kind]
            deep.append(Check(t, UNMEASURED if kind == 'unmeasured' else (PASS if v is not None and v < 0.015 else FAIL),
                              v, '', 'r', extra=dict(runs=[[v, 0]] * n)))
        else:
            deep.append(Check(t, rng.choice([PASS, PASS, PASS, FAIL, UNMEASURED, INFO]), 1.0, '', f'why {t}'))
    return cheap, deep, above


def test_gauntlet_gives_the_same_tier_and_reason_as_before_on_20000_cases():
    rng = random.Random(20261130)
    seen = set()
    for _ in range(20000):
        cheap, deep, above = _random_case(rng)
        want = reference_tier(cheap, deep, above, DCAL)
        assert GAUNTLET.apply(cheap, deep, above, DCAL) == want
        assert cli.tier(cheap, deep, above, DCAL, GAUNTLET) == want
        seen.add(want[0])
    assert seen == set(GAUNTLET.tiers)          # every tier was reached at least once


def test_every_outcome_combination_of_the_quick_tests():
    for outs in itertools.product([PASS, FAIL, UNMEASURED, INFO], repeat=len(QUICK)):
        cheap = [Check(t, o, 1.0, '', '') for t, o in zip(QUICK, outs)]
        for above in (True, False):
            assert GAUNTLET.apply(cheap, None, above, DCAL) == reference_tier(cheap, None, above, DCAL)


def test_the_report_records_which_rules_made_the_tier():
    r = GAUNTLET.record()
    assert r['name'] == 'gauntlet' and r['version'] == 1 and len(r['sha256']) == 64 and r['file'] == 'gauntlet.yaml'


def _write(tmp_path, d):
    p = tmp_path / 'mine.yaml'
    p.write_text(yaml.safe_dump(d))
    return str(p)


def test_your_own_rule_file(tmp_path):
    d = dict(name='lenient', version=2, tiers=dict(good=dict(name='Looks good', counts_as_pass=True, outcome='pass'),
                                                   meh=dict(name='Not sure', counts_as_pass=False)),
             rules=[dict(tier='good', when='quick_failed <= 1', why='at most one quick test outside ({quick_failed})'),
                    dict(tier='meh', when=True, why='more than one outside')])
    rs = ruleset.load(_write(tmp_path, d))
    deep = [Check(t, PASS, 1.0, '', '') for t in DCAL['kill_tests']]
    one = [Check('vet.odd_even', FAIL, 1.0, '', '')]
    assert rs.apply(one, deep, True, DCAL) == ('good', 'at most one quick test outside (' + cli.plain('vet.odd_even') + ')')
    assert rs.record()['name'] == 'lenient' and rs.record()['file'].endswith('mine.yaml')


def test_not_measured_never_counts_as_a_pass_whatever_the_rules_say(tmp_path):
    d = dict(name='careless', version=1, tiers=dict(good=dict(name='Looks good', counts_as_pass=True),
                                                    meh=dict(name='Not sure', counts_as_pass=False)),
             rules=[dict(tier='good', when=True, why='always'), dict(tier='meh', when=True, why='fallback')])
    rs = ruleset.load(_write(tmp_path, d))
    deep = [Check(t, PASS, 1.0, '', '') for t in DCAL['kill_tests']]
    assert rs.apply([], deep, True, DCAL)[0] == 'good'
    assert rs.apply([Check('vet.shape', UNMEASURED, None, '', '')], deep, True, DCAL)[0] == 'meh'
    deep[0] = Check(deep[0].test, UNMEASURED, None, '', '')
    assert rs.apply([], deep, True, DCAL)[0] == 'meh'
    assert rs.apply([], None, True, DCAL)[0] == 'meh'           # deep tests not run


@pytest.mark.parametrize('bad, says', [
    (dict(name='x', version=1, tiers={}, rules=[]), 'at least one tier'),
    (dict(name='x', version=1, tiers=dict(a=dict(name='A')), rules=[dict(tier='b', when=True)]), 'must name one of'),
    (dict(name='x', version=1, tiers=dict(a=dict(name='A')), rules=[dict(tier='a', when='planet_size > 2')]), 'unknown measurement'),
    (dict(name='x', version=1, tiers=dict(a=dict(name='A')), rules=[dict(tier='a', when='__import__("os")')]), 'may only use'),
    (dict(name='x', tiers=dict(a=dict(name='A')), rules=[dict(tier='a', when=True)]), "missing 'version'"),
])
def test_bad_rule_files_are_refused_with_a_reason(tmp_path, bad, says):
    with pytest.raises(ruleset.RulesError, match=says):
        ruleset.load(_write(tmp_path, bad))


def test_missing_file_is_refused():
    with pytest.raises(ruleset.RulesError, match='no rule file'):
        ruleset.load('no-such-rules.yaml')
