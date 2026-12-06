"""DIPLO 0.2 (Derek, 30 Nov 2026): reports are neutral by default (what was measured, against which cutoff, no
verdict); a config that names a rule file adds a tier (Transit Trials keeps its own rules, gauntlet.yaml; a copy
is tests/data/gauntlet.yaml). The measurements never depend on it."""
import io
import json
import os

import pytest

from transit import cli, progress, config
from transit.outcome import Check, PASS, FAIL, UNMEASURED, INFO

CHECKS = [Check('vet.odd_even', PASS, 0.5, '<3', ''), Check('vet.secondary', FAIL, 9.0, '<3', 'deep second dip'),
          Check('vet.leo', UNMEASURED, None, '', 'not installed'), Check('novelty.known_object', INFO, None, '', 'x')]
GAUNTLET = os.path.join(os.path.dirname(__file__), 'data', 'gauntlet.yaml')


def tiered_config(tmp_path, reporters=('plain-english', 'json')):
    p = tmp_path / 'tiered.yaml'
    p.write_text(f'format: 1\nname: tiered\nversion: 1\nextends: quick@1\nrules: {GAUNTLET}\n'
                 f'reporters: [{", ".join(reporters)}]\n')
    return config.load(str(p))
TIER_WORDS = ('Strong candidate', 'Vetted', 'Weak candidate', 'Unconfirmed signal', 'Ruled out', 'automatic tier')


def test_neutral_is_the_default_and_a_config_adds_rules(tmp_path):
    a = cli.parse_args(['TIC1'])
    assert a.cfg.name == 'quick' and a.cfg.rules is None      # the command line skips TRICERATOPS by default (5 Dec 2026)
    assert cli.parse_args(['TIC1', '--config', 'full']).cfg.rules is None
    assert cli.parse_args(['TIC1', '--config', 'quick']).cfg.rules is None
    assert tiered_config(tmp_path).rules.name == 'gauntlet'
    with pytest.raises(SystemExit):
        cli.parse_args(['TIC1', '--config', 'something-else'])


def test_neutral_summary_counts_without_judging():
    s = cli.neutral_summary(CHECKS)
    assert (s['within'], s['outside'], s['not_measured'], s['info']) == (1, 1, 1, 1)
    assert 'outside' in s['line'] and 'second' in s['line'].lower()
    assert not any(w in s['line'] for w in TIER_WORDS)


def _sig():
    V = dict(P=5.66, t0=0.0, dur_h=2.0, depth=1e-3, ntr=10, sde=20.0, search_mode='box')
    return dict(vet=V, cut=9.0, above_cut=True, tier='ruled_out', why='it failed Second dip', checks=CHECKS,
                size_earth=2.5, plots=[])


def _report(tmp_path, cfg):
    cli._report(str(tmp_path), 1, _sig(), [], dict(sectors=[1], fetched={}), cfg)
    return open(os.path.join(tmp_path, 'REPORT.md')).read()


def test_neutral_report_has_no_tier_and_says_how_to_get_one(tmp_path):
    text = _report(tmp_path, config.load('quick'))
    assert not any(w in text for w in TIER_WORDS), [w for w in TIER_WORDS if w in text]
    assert 'rules:' in text and 'gauntlet.yaml' in text
    assert 'config `quick@8`' in text and 'ships with DIPLO' in text
    assert 'outside the cutoff' in text and 'within the cutoff' in text


def test_gauntlet_report_keeps_the_tier_and_names_its_rules(tmp_path):
    text = _report(tmp_path, tiered_config(tmp_path))
    assert text.startswith('# TIC 1: Ruled out (automatic tier, gauntlet rules)')
    assert 'version 1' in text and 'gauntlet.yaml' in text
    assert 'does not ship with DIPLO' in text.split('##')[0]          # a hand-made config says so near the top


def test_neutral_progress_line_counts_instead_of_tiers():
    out = io.StringIO()
    bar = progress.Progress(stream=out, enabled=True, rules=None)
    bar.seen = CHECKS
    oc, words = bar.so_far()
    assert not any(w in words for w in TIER_WORDS)
    assert '1 outside' in words and '1 not measured' in words
    bar2 = progress.Progress(stream=io.StringIO(), enabled=True, rules=True)
    bar2.seen = CHECKS
    words2 = bar2.so_far()[1]                  # with rules: still counts while running; the tier comes at the end
    assert '1 failed' in words2 and not any(w in words2 for w in TIER_WORDS)
