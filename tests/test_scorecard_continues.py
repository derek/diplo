"""The deep scorecard workflow continues in a new run instead of being cancelled at GitHub's 6-hour job limit
(3 Dec 2026: four scorecards cancelled with nothing written blocked #60, #61 and #62)."""
import os

import pytest
import yaml

WF = os.path.join(os.path.dirname(__file__), '..', '.github', 'workflows', 'scorecard.yml')
pytestmark = pytest.mark.skipif(not os.path.exists(WF), reason='run from a checkout, not the installed package')


def _wf():
    return yaml.safe_load(open(WF))


def test_the_scorecard_stops_itself_before_the_job_limit():
    job = _wf()['jobs']['scorecard']
    run = next(s for s in job['steps'] if s.get('id') == 'sc')['run']
    assert 'JOB_START + 330*60' in run and job['timeout-minutes'] > 330      # stops itself first
    assert '--resume-dir' in run and 'continue=true' in run


def test_a_continuation_picks_up_the_finished_parts_and_stops_after_three():
    wf = _wf()
    inputs = wf.get('on', wf.get(True))['workflow_dispatch']['inputs']
    assert {'part', 'resume_from'} <= set(inputs)
    steps = wf['jobs']['scorecard']['steps']
    cont = next(s for s in steps if s.get('name') == 'Continue in a new run')
    assert 'inputs.part < 3' in cont['if'] and 'resume_from=' in cont['run'] and 'state=pending' in cont['run']
    status = next(s for s in steps if s.get('name') == 'Status and pull request comment')
    assert 'inputs.part >= 3' in status['if'] and 'state=failure' in status['run']      # never a pass when unfinished
    assert '-part${{ inputs.part }}' in wf['concurrency']['group']                      # a part does not cancel its parent


def test_a_lost_slice_is_retried_and_its_upload_does_not_collide():
    wf = _wf()
    up = next(s for s in wf['jobs']['shard']['steps'] if s.get('uses', '').startswith('actions/upload-artifact'))
    assert 'run_attempt' in up['with']['name']                                   # a re-run uploads under a new name
    n = len(wf['jobs']['shard']['strategy']['matrix']['shard'])
    check = next(s for s in wf['jobs']['scorecard']['steps'] if 'lost' in s.get('name', ''))
    assert f'-lt {n}' in check['run'] and 'run_attempt < 3' in check['if']          # at most twice more, then it runs the rest itself
    retry = yaml.safe_load(open(os.path.join(os.path.dirname(WF), 'retry-lost-runners.yml')))
    assert 'deep scorecard' in retry.get('on', retry.get(True))['workflow_run']['workflows']
