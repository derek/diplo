"""DIPLO 0.2 (Derek, 30 Nov 2026): reports are neutral by default (what was measured, against which cutoff, no
verdict); `--rules transit-trials` adds the Transit Trials tier ladder. The measurements never depend on it."""
import io
import json
import os

import pytest

from transit import cli, progress
from transit.outcome import Check, PASS, FAIL, UNMEASURED, INFO

CHECKS = [Check('vet.odd_even', PASS, 0.5, '<3', ''), Check('vet.secondary', FAIL, 9.0, '<3', 'deep second dip'),
          Check('vet.leo', UNMEASURED, None, '', 'not installed'), Check('novelty.known_object', INFO, None, '', 'x')]
TIER_WORDS = ('Strong candidate', 'Vetted', 'Weak candidate', 'Unconfirmed signal', 'Ruled out', 'automatic tier')


def test_neutral_is_the_default_and_transit_trials_is_the_only_rule_set():
    ap_default = cli.parse_args(['TIC1'])
    assert ap_default.rules is None
    assert cli.parse_args(['TIC1', '--rules', 'transit-trials']).rules == 'transit-trials'
    with pytest.raises(SystemExit):
        cli.parse_args(['TIC1', '--rules', 'something-else'])


def test_neutral_summary_counts_without_judging():
    s = cli.neutral_summary(CHECKS)
    assert (s['within'], s['outside'], s['not_measured'], s['info']) == (1, 1, 1, 1)
    assert 'outside' in s['line'] and 'second' in s['line'].lower()
    assert not any(w in s['line'] for w in TIER_WORDS)


def _sig():
    V = dict(P=5.66, t0=0.0, dur_h=2.0, depth=1e-3, ntr=10, sde=20.0, search_mode='box')
    return dict(vet=V, cut=9.0, above_cut=True, tier='ruled_out', why='it failed Second dip', checks=CHECKS,
                size_earth=2.5, plots=[])


def _report(tmp_path, rules):
    cli._report(str(tmp_path), 1, _sig(), [], dict(sectors=[1], fetched={}), rules=rules)
    return open(os.path.join(tmp_path, 'REPORT.md')).read()


def test_neutral_report_has_no_tier_and_says_how_to_get_one(tmp_path):
    text = _report(tmp_path, None)
    assert not any(w in text for w in TIER_WORDS), [w for w in TIER_WORDS if w in text]
    assert '--rules transit-trials' in text
    assert 'outside the cutoff' in text and 'within the cutoff' in text


def test_transit_trials_report_keeps_the_tier(tmp_path):
    text = _report(tmp_path, 'transit-trials')
    assert text.startswith('# TIC 1: Ruled out (automatic tier, Transit Trials rules)')


def test_neutral_progress_line_counts_instead_of_tiers():
    out = io.StringIO()
    bar = progress.Progress(stream=out, enabled=True, rules=None)
    bar.seen = CHECKS
    oc, words = bar.so_far()
    assert not any(w in words for w in TIER_WORDS)
    assert '1 outside' in words and '1 not measured' in words
    bar2 = progress.Progress(stream=io.StringIO(), enabled=True, rules='transit-trials')
    bar2.seen = CHECKS
    assert 'Ruled out' in bar2.so_far()[1]
