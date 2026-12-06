"""Release checks must not depend on outside archives (Derek, 1 Dec 2026): the archive check never blocks a
release, the real star, the full star and the known answers replay the nightly run's saved archive data with the network
off, and only the nightly run saves it."""
import os

import pytest
import yaml

WF = os.path.join(os.path.dirname(__file__), '..', '.github', 'workflows')
pytestmark = pytest.mark.skipif(not os.path.isdir(WF), reason='run from a checkout, not the installed package')


def _load(name):
    return yaml.safe_load(open(os.path.join(WF, name)))


def test_the_archive_check_never_blocks_a_release():
    jobs = _load('tests.yml')['jobs']
    assert jobs['archives'].get('continue-on-error') is True
    for name, job in jobs.items():
        assert 'archives' not in (job.get('needs') or []), name
    install = ' '.join(s.get('run', '') for s in jobs['install']['steps'])
    assert 'diplo check --local' in install and 'diplo check\n' not in install


def test_release_checks_replay_saved_data_with_the_network_off_and_never_go_live():
    # Derek, 3 Dec 2026: "Can we not have dependencies on external services in CI?" (diplo #58)
    jobs = _load('tests.yml')['jobs']
    for name, artifact in (('real-star', 'archive-data-real-star'), ('full-star', 'archive-data-full-star'),
                           ('known-answers', 'archive-data-known-answer-')):
        steps = jobs[name]['steps']
        get = next(s for s in steps if 'saved_archive_data.sh' in s.get('run', ''))
        assert get['if'] == '${{ !inputs.live_data }}' and artifact in get['run']
        check = next(s for s in steps if 'HTTPS_PROXY' in (s.get('env') or {}))
        assert "!inputs.live_data && 'http://127.0.0.1:9'" in check['env']['HTTPS_PROXY']   # network off
        save = next(s for s in steps if str(s.get('uses', '')).startswith('actions/upload-artifact')
                    and artifact in str(s['with']['name']))
        assert 'inputs.live_data' in save['if']                         # only the live (nightly) run saves
        assert not any(str(s.get('uses', '')).startswith('actions/cache') for s in steps)


def test_only_the_nightly_run_saves_archive_answers():
    nightly = _load('nightly.yml')['jobs']['slow-checks']['with']
    assert nightly.get('live_data') is True
    release = _load('workflow.yml')['jobs']['tests'].get('with') or {}
    assert not release.get('live_data')


def test_real_star_compares_the_project_config_with_the_quick_version_it_extends():
    # 0.6.0-rc1 (4 Dec 2026): the project config extends quick@1, the newest quick (@4) adds G1_mirror, and the check
    # compared the two as if they were the same version. Like is compared with like; the newest only may add tests.
    steps = _load('tests.yml')['jobs']['real-star']['steps']
    run = next(s['run'] for s in steps if 'TIC269424395' in s.get('run', ''))
    assert "['extends']" in run and '--config "$base"' in run and '--config quick --out newest' in run
    assert 'dropped' in run


def test_full_star_check_is_offline_except_github():
    # 0.8.1: the online exception for the full star (then Ember) (Derek, 4 Dec 2026, diplo #70) is gone. TRICERATOPS's look-ups come from the
    # saved star setup; only GitHub (helpers, their logs, the diplo-store branch) may be reached, never an archive.
    steps = _load('tests.yml')['jobs']['full-star']['steps']
    check = next(s for s in steps if 'TIC259377017' in s.get('run', ''))
    env = check['env']
    assert "!inputs.live_data && 'http://127.0.0.1:9'" in env['HTTPS_PROXY'] and env['HTTP_PROXY'] == env['HTTPS_PROXY']
    hosts = env['NO_PROXY'].split("'")[1].split(',')
    assert hosts and all('github' in h or h == '.blob.core.windows.net' for h in hosts)
    for archive in ('stsci.edu', 'esac.esa.int', 'uni-heidelberg.de', 'inaf.it'):
        assert archive not in env['NO_PROXY']
