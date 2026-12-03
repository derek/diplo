"""Release checks must not depend on outside archives (Derek, 1 Dec 2026): the archive check never blocks a
release, the real star replays the nightly run's saved archive answers, and only the nightly run saves them."""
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
    # the auto-release job was replaced by the release bot (#50), which reads the release-status job's result
    assert 'auto-release' not in jobs
    assert 'archives' not in jobs['release-status']['needs']
    install = ' '.join(s.get('run', '') for s in jobs['install']['steps'])
    assert 'diplo check --local' in install and 'diplo check\n' not in install


def test_the_real_star_replays_saved_answers_and_falls_back_to_live():
    steps = _load('tests.yml')['jobs']['real-star']['steps']
    restore = next(s for s in steps if str(s.get('uses', '')).startswith('actions/cache/restore'))
    save = next(s for s in steps if str(s.get('uses', '')).startswith('actions/cache/save'))
    assert restore['if'] == '${{ !inputs.live_data }}' and 'live_data' in save['if']
    run = next(s for s in steps if 'SAVED' in (s.get('env') or {}))['run']
    assert 'HTTPS_PROXY=http://127.0.0.1:9' in run          # the replay really has no network
    assert run.rstrip().endswith('check')                  # anything short of the expected answer runs it live


def test_only_the_nightly_run_saves_archive_answers():
    nightly = _load('nightly.yml')['jobs']['slow-checks']['with']
    assert nightly.get('live_data') is True
    release = _load('workflow.yml')['jobs']['tests'].get('with') or {}
    assert not release.get('live_data')
