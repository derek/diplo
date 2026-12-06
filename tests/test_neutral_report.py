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
    assert 'config `quick@7`' in text and 'ships with DIPLO' in text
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


def test_report_puts_pictures_and_plain_words_before_the_technical_details(tmp_path):
    """Derek, 6 Dec 2026: pictures and plain words at the top for everyone; numbers, cutoffs and test ids lower down
    for astronomers. Both the neutral report and a tiered one keep that order."""
    for cfg in (config.load('quick'), tiered_config(tmp_path)):
        s = _sig()
        s['plots'] = ['lightcurve.png', 'fold.png']
        s['_chart_data'] = ['lightcurve.csv', 'dip.csv']
        cli._report(str(tmp_path), 1, s, [], dict(sectors=[1], fetched={}), cfg)
        text = open(os.path.join(tmp_path, 'REPORT.md')).read()
        order = [text.index(h) for h in ('![lightcurve.png]', '## The signal in plain words', '## What a person should still check',
                                         '## For astronomers', '### Every test', '### How this was made')]
        assert order == sorted(order), order
        assert 'about 2.5 times Earth' in text and 'dip.csv' in text and 'ppm' not in text.split('## For astronomers')[0]


def test_chart_data_writes_small_files_for_interactive_charts(tmp_path):
    import numpy as np
    t = np.arange(0, 20, 2 / 1440)
    f = 1 - 1e-3 * (np.abs(((t - 1.0) / 5.66 + 0.5) % 1 - 0.5) * 5.66 * 24 < 1)
    names = cli._chart_data(str(tmp_path), t, f, dict(P=5.66, t0=1.0, dur_h=2.0))
    assert names == ['lightcurve.csv', 'dip.csv']
    rows = open(tmp_path / 'lightcurve.csv').read().splitlines()
    assert rows[0] == 'time_btjd,brightness,points' and len(rows) - 1 < t.size / 10    # binned to 30 minutes
    assert open(tmp_path / 'dip.csv').read().startswith('hours_from_mid_dip,brightness,dip_number')
