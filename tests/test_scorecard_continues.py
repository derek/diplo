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
