"""Release checks must not depend on outside archives (Derek, 1 Dec 2026): the archive check never blocks a
release, the real star, Ember and the known answers replay the nightly run's saved archive data with the network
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
