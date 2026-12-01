"""The PyPI upload (workflow.yml) calls tests.yml. GitHub refuses to start the whole run ("startup_failure") when any
job in tests.yml asks for a permission the caller did not grant: 0.2.0-rc3 (29 Nov 2026) and 0.2.1 (1 Dec 2026) were
never uploaded because of it. The caller must grant every write permission tests.yml asks for."""
import os
import pytest
import yaml

WF = os.path.join(os.path.dirname(__file__), '..', '.github', 'workflows')


def _writes(perms):
    return {k for k, v in (perms or {}).items() if v == 'write'} if isinstance(perms, dict) else set()


@pytest.mark.skipif(not os.path.isdir(WF), reason='run from a checkout, not the installed package')
def test_publish_grants_every_permission_tests_asks_for():
    tests = yaml.safe_load(open(os.path.join(WF, 'tests.yml')))
    publish = yaml.safe_load(open(os.path.join(WF, 'workflow.yml')))
    asked = _writes(tests.get('permissions')).union(*(_writes(j.get('permissions')) for j in tests['jobs'].values()))
    granted = _writes(publish['jobs']['tests'].get('permissions'))
    assert asked <= granted, f'workflow.yml must also grant: {sorted(asked - granted)}'
