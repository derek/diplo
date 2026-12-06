"""The first-time hunter's experience (Derek, 5 Dec 2026): `diplo` alone says what DIPLO is at once and where to
start, `diplo guide` prints the AI helpers' guide shipped in the package, `diplo suggest` lists starting stars,
the command line skips TRICERATOPS unless asked, and every step can explain itself in plain words. Display only:
none of this may change a measurement. Each rule is also made to fail once on purpose."""
import io
import os
import subprocess
import sys
import time

from transit import cli, config, progress, welcome
from transit.outcome import Check, PASS, FAIL, UNMEASURED, INFO


def test_diplo_alone_welcomes_at_once(capsys):
    t = time.time()
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert 'TESS' in out and 'diplo TIC259377017' in out and 'diplo guide' in out and 'diplo suggest' in out
    assert time.time() - t < 1.0


def test_the_welcome_imports_nothing_heavy():
    # go red: if the welcome pulled in numpy, the first thing a new user sees would wait on it
    code = "import sys; from transit import welcome; welcome.welcome(); print('numpy' in sys.modules)"
    out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True).stdout
    assert out.strip().endswith('False')


def test_the_guide_ships_inside_the_package(capsys):
    assert os.path.exists(welcome.GUIDE)
    assert cli.main(['guide']) == 0
    out = capsys.readouterr().out
    assert 'AI helpers' in out and 'candidate' in out and '--config full' in out


def test_suggest_lists_starting_stars_with_known_answers(capsys):
    assert cli.main(['suggest']) == 0
    out = capsys.readouterr().out
    for _, tic, name, *_ in welcome.STARTERS:
        assert f'diplo TIC{tic}' in out and name in out
    groups = [s[0] for s in welcome.STARTERS]
    assert groups[:3] == ['Confirmed planets'] * 3          # confirmed planets first; our own candidate is not a starter
    ember = next(s for s in welcome.STARTERS if s[2] == 'Ember')
    assert 'unconfirmed' in ember[0] and 'not a planet' in ember[3] and groups.index(ember[0]) == len(groups) - 1


def test_command_line_skips_triceratops_but_python_callers_keep_full():
    assert not cli.parse_args(['TIC1']).cfg.triceratops
    assert cli.parse_args(['TIC1', '--config', 'full']).cfg.triceratops
    assert config.DEFAULT == 'full' and config.load(config.DEFAULT).triceratops     # run() unchanged for scripts


def _bar(explain):
    s = io.StringIO()
    p = progress.Progress(stream=s, explain=explain, steps=progress.SEARCH)
    p.done('quick', checks=[Check('vet.odd_even', PASS, 0.5, '<3', '')])
    p.done('quick', checks=[Check('vet.odd_even', PASS, 0.5, '<3', '')])     # a step explains itself once
    return s.getvalue()


def test_steps_explain_themselves_in_plain_words():
    out = _bar(True)
    assert out.count(progress.EXPLAIN['quick']) == 1
    assert progress.EXPLAIN['quick'] not in _bar(False)        # go red: --brief turns it off
    assert set(progress.EXPLAIN) >= set(progress.SEARCH + progress.DEEP + ['triceratops'])


def _res(checks, above=True, P=5.66):
    return dict(result='measured', signals=[dict(vet=dict(P=P, depth=0.0035, dur_h=1.45), above_cut=above,
                                                 size_earth=2.4, checks=checks)])


def test_what_this_means():
    quick, full = config.load('quick'), config.load('full')
    ok = [Check('vet.odd_even', PASS, 0.5, '<3', '')]
    w = cli.meaning(_res(ok + [Check('novelty.known_object', INFO, None, '', 'already known: matches a catalogued signal')]), 1, quick)
    assert 'every 5.66 days' in w and 're-find' in w and '--config full' not in w
    w = cli.meaning(_res(ok), 1, quick)
    assert '--config full' in w and 'not a planet' not in w.lower().replace('a signal, not a planet', '')
    assert '--config full' not in cli.meaning(_res(ok), 1, full)
    w = cli.meaning(_res(ok + [Check('vet.secondary', FAIL, 9, '<3', '')]), 1, quick)
    assert 'fails 1 test' in w and '--config full' not in w
    w = cli.meaning(_res(ok + [Check('pixel.offset', UNMEASURED, None, '', 'archive down')]), 1, quick)
    assert 'never counted as a pass' in w and 'passes every test' not in w
    assert 'Most stars' in cli.meaning(dict(result='no signal'), 1, quick)
    w = cli.meaning(dict(result='not measured', why='no data: no light curve in the archive'), 1, quick)
    assert 'no light curve DIPLO can read' in w and 'later' not in w        # waiting will not help: say so
    assert 'Try again later' in cli.meaning(dict(result='not measured', why='no data: archive error: timeout'), 1, quick)
    two = _res(ok); two['signals'].append(dict(two['signals'][0]))
    assert '1 weaker signal' in cli.meaning(two, 1, quick)
    assert 'unconfirmed signal' not in cli.meaning(_res(ok, above=False), 1, quick).lower()   # a tier name: not ours to give


def test_async_network_errors_fall_through_to_the_next_copy(monkeypatch):
    import lccache, requests, pytest

    def boom(*a, **k):
        raise requests.ConnectionError('no route')
    monkeypatch.setattr(lccache, '_tap_async_job', boom)
    with pytest.raises(lccache.FetchError):
        lccache._tap_async(lccache.ESA_ASYNC, 'SELECT 1', 5)


def test_what_this_means_goes_under_the_reports_first_paragraph(tmp_path):
    p = tmp_path / 'REPORT.md'
    p.write_text('# TIC 1: a dip\n\n**Measured:** 3 tests.\n\n## The signal\n')
    cli._add_meaning(str(tmp_path), 'It passes.')
    L = p.read_text().split('\n')
    assert L[2].startswith('**Measured') and L[4] == '**What this means:** It passes.' and '## The signal' in L
