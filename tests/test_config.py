"""--config (docs/CONFIG.md, Derek 30 Nov 2026): one file says what a run does, how it is judged and how it is
reported. The shipped configs load, versions and fingerprints are recorded, extends needs an exact version, and a
config can never hold a cutoff number, name an unfrozen file, or make TRICERATOPS run without the deep tests."""
import os

import pytest

from transit import cli, config

GAUNTLET = os.path.join(os.path.dirname(__file__), 'data', 'gauntlet.yaml')


def write(tmp_path, text, name='mine.yaml'):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


BASE = 'format: 1\nname: mine\nversion: 1\n'


def test_shipped_configs_quick_and_full():
    assert set(config.shipped()) >= {'quick', 'full'}
    q, f = config.load('quick'), config.load('full')
    assert q.steps == ('search', 'quick_tests', 'deep_tests') and not q.triceratops
    assert f.steps == ('search', 'quick_tests', 'deep_tests', 'triceratops') and f.triceratops
    assert f.parent.label() == 'quick@8'                          # full extends quick at an exact version
    assert q.cutoff_files == f.cutoff_files == {'periodic': 'periodic_gates_v11.yaml', 'deep': 'deep_tests_v12.yaml'}
    assert (q.cutoff_files['deep'], q.periodic_cutoffs) == (cli.DEEP, cli.PERIODIC_GATES)
    # the quick@7 / full@7 configs stay shipped, unchanged (periodic_gates_v10: astropy's machine-dependent Lomb-Scargle)
    q7, f7 = config.load('quick@7'), config.load('full@7')
    assert f7.parent.label() == 'quick@7'
    assert q7.cutoff_files == f7.cutoff_files == {'periodic': 'periodic_gates_v10.yaml', 'deep': 'deep_tests_v12.yaml'}
    # the 0.8 configs stay shipped, unchanged (deep_tests_v10: the star's size ignores dust)
    q6, f6 = config.load('quick@6'), config.load('full@6')
    assert f6.parent.label() == 'quick@6'
    assert q6.cutoff_files == f6.cutoff_files == {'periodic': 'periodic_gates_v10.yaml', 'deep': 'deep_tests_v10.yaml'}
    # the 0.7 configs stay shipped, unchanged (periodic_gates_v9: the 3% flatness size bar)
    q5, f5 = config.load('quick@5'), config.load('full@5')
    assert f5.parent.label() == 'quick@5'
    assert q5.cutoff_files == f5.cutoff_files == {'periodic': 'periodic_gates_v9.yaml', 'deep': 'deep_tests_v10.yaml'}
    # the 0.6 configs stay shipped, unchanged (deep_tests_v9: no TRICERATOPS placeholder guard)
    q4, f4 = config.load('quick@4'), config.load('full@4')
    assert f4.parent.label() == 'quick@4'
    assert q4.cutoff_files == f4.cutoff_files == {'periodic': 'periodic_gates_v9.yaml', 'deep': 'deep_tests_v9.yaml'}
    # the 0.4 configs stay shipped, unchanged
    q3, f3 = config.load('quick@3'), config.load('full@3')
    assert f3.parent.label() == 'quick@3'
    assert q3.cutoff_files == f3.cutoff_files == {'periodic': 'periodic_gates_v8.yaml', 'deep': 'deep_tests_v9.yaml'}
    # the 0.2 configs stay shipped, unchanged, so an older result can be reproduced exactly
    q2, f2 = config.load('quick@2'), config.load('full@2')
    assert f2.parent.label() == 'quick@2'
    assert q2.cutoff_files == f2.cutoff_files == {'periodic': 'periodic_gates_v8.yaml', 'deep': 'deep_tests_v8.yaml'}
    q1, f1 = config.load('quick@1'), config.load('full@1')
    assert f1.parent.label() == 'quick@1'
    assert q1.cutoff_files == f1.cutoff_files == {'periodic': 'periodic_gates_v7.yaml', 'deep': 'deep_tests_v8.yaml'}
    assert q.rules is None and q.reporters == ('plain-english', 'json')
    assert q.shipped and f.shipped and q.sha256 != f.sha256
    assert config.load().name == config.DEFAULT == 'full'


def test_the_record_says_which_config_made_a_result():
    r = config.load('full').record()
    assert (r['name'], r['version'], r['extends'], r['shipped']) == ('full', 8, 'quick@8', True)
    assert len(r['sha256']) == 64 and r['files'] == ['shipped: full_v8.yaml', 'shipped: quick_v8.yaml']


def test_your_own_config_with_rules(tmp_path):
    rules = tmp_path / 'r'
    rules.mkdir()
    (rules / 'g.yaml').write_text(open(GAUNTLET).read())
    c = config.load(write(tmp_path, BASE + 'extends: full@1\nrules: r/g.yaml\nreporters: [plain-english, case-yaml]\n'))
    assert c.rules.name == 'gauntlet' and c.triceratops and not c.shipped
    assert c.reporters == ('plain-english', 'case-yaml', 'json')        # json is always written
    assert c.record()['rules']['name'] == 'gauntlet'
    before = c.sha256
    (rules / 'g.yaml').write_text(open(GAUNTLET).read() + '\n# an edit\n')
    assert config.load(c.path).sha256 != before                         # editing the rule file changes the fingerprint


@pytest.mark.parametrize('text, says', [
    (BASE + 'extends: quick@1\ncutoffs: {deep: 2.5}\n', 'never a number'),
    (BASE + 'extends: quick@1\ncutoffs: {deep: deep_tests_v99}\n', 'not one of the frozen cutoff files'),
    (BASE + 'extends: quick@1\ncutoffs: {deep: periodic_gates_v7}\n', 'frozen deep_tests file'),
    (BASE + 'extends: quick@1\nthreshold: 3\n', 'unknown key'),
    ('format: 2\nname: mine\nversion: 1\nextends: quick@1\n', 'format 2'),
    (BASE + 'extends: quick\n', 'exact version'),
    (BASE + 'extends: quick@9\n', 'no version 9'),
    (BASE + 'extends: quick@1\nsteps: [search, quick_tests, triceratops]\n', 'needs deep_tests'),
    (BASE + 'extends: quick@1\nsteps: [search, deep_tests]\n', 'needs the steps'),
    (BASE + 'extends: quick@1\nsteps: [search, quick_tests, telepathy]\n', 'unknown step'),
    (BASE + 'extends: quick@1\nreporters: [case-yaml]\n', 'needs rules'),
    (BASE + 'extends: quick@1\nreporters: [poem]\n', 'unknown reporter'),
    (BASE + 'extends: quick@1\nrules: missing.yaml\n', 'no rule file'),
    ('name: mine\nversion: 1\n', 'format'),
])
def test_bad_configs_are_refused_with_a_reason(tmp_path, text, says):
    with pytest.raises(config.ConfigError, match=says):
        config.load(write(tmp_path, text))


def test_a_config_cannot_extend_itself(tmp_path):
    with pytest.raises(config.ConfigError, match='extends itself'):
        config.load(write(tmp_path, BASE + 'extends: mine.yaml\n'))


def test_unknown_name_and_bad_command_line_are_refused():
    with pytest.raises(config.ConfigError, match='no config called'):
        config.load('fastest')
    with pytest.raises(SystemExit):
        cli.parse_args(['TIC1', '--quick'])                 # gone: --config quick
    with pytest.raises(SystemExit):
        cli.parse_args(['TIC1', '--rules', GAUNTLET])       # gone: rules: in a config


def test_the_transit_trials_configs_used_by_the_checks_load():
    here = os.path.join(os.path.dirname(__file__), 'data')
    for f, triceratops in (('tt-quick.yaml', False), ('tt-full.yaml', True)):
        c = config.load(os.path.join(here, f))
        assert c.rules.name == 'gauntlet' and c.triceratops == triceratops and 'case-yaml' in c.reporters
