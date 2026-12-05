"""The science fingerprint decides when a deep scorecard may be reused (scripts/science_fingerprint.py,
scripts/scorecard_reuse.py). Every change that can move a number must change it; the release pull request's version
line, docs and workflows must not. Written 5 Dec 2026."""
import importlib.util
import os
import shutil

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, 'scripts', 'science_fingerprint.py')),
                                reason='run from a checkout, not the installed package')


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'scripts', name + '.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


sf, reuse = _load('science_fingerprint'), _load('scorecard_reuse')


def _tree(tmp, name):
    d = tmp / name
    (d / 'tools' / 'transit').mkdir(parents=True)
    (d / 'calibration').mkdir()
    (d / 'tests' / 'data' / 'single_dip').mkdir(parents=True)
    (d / 'docs').mkdir()
    (d / 'tools' / 'transit' / '__init__.py').write_text("__version__ = '0.7.0'  # x-release-please-version\nX = 1\n")
    (d / 'tools' / 'transit' / 'periodic.py').write_text('def search(): return 1\n')
    (d / 'calibration' / 'periodic_gates_v1.yaml').write_text('a: 1\n')
    (d / 'tests' / 'data' / 'single_dip' / 'ctrl.csv').write_text('1,2\n')
    (d / 'pyproject.toml').write_text('[project]\nname="diplo"\n')
    (d / 'docs' / 'x.md').write_text('hi')
    (d / 'CHANGELOG.md').write_text('# c')
    return d


def _tt(tmp, name='tt'):
    d = tmp / name
    for p in ('tools', 'tests/data', 'calibration', 'searches/TTS-0013/data', 'searches/TTS-0053/data', 'searches/TTS-0055/data'):
        (d / p).mkdir(parents=True)
    (d / 'tools' / 'scorecard.py').write_text('x=1\n'); (d / 'tools' / 'gates.py').write_text('y=1\n')
    (d / 'tests' / 'scorecard_baseline.json').write_text('{"a": 1}')
    (d / 'requirements.lock').write_text('# comment\nnumpy==2.0 \\\n    --hash=sha256:aa\ndiplo==0.7.0 \\\n    --hash=sha256:bb\n    # via -r requirements.in\n')
    return d


def test_same_tree_same_fingerprint_and_a_copy_too(tmp_path):
    a = _tree(tmp_path, 'a'); b = tmp_path / 'b'; shutil.copytree(a, b)
    t = _tt(tmp_path)
    assert sf.fingerprint(str(a), str(t))[0] == sf.fingerprint(str(b), str(t))[0]


@pytest.mark.parametrize('rel', ['tools/transit/periodic.py', 'calibration/periodic_gates_v1.yaml',
                                 'tests/data/single_dip/ctrl.csv', 'pyproject.toml'])
def test_any_science_file_changes_it(tmp_path, rel):
    a = _tree(tmp_path, 'a'); t = _tt(tmp_path)
    before = sf.fingerprint(str(a), str(t))[0]
    (a / rel).write_text((a / rel).read_text() + '\n# changed\n')
    assert sf.fingerprint(str(a), str(t))[0] != before


def test_a_new_or_deleted_file_changes_it(tmp_path):
    a = _tree(tmp_path, 'a'); t = _tt(tmp_path)
    before = sf.fingerprint(str(a), str(t))[0]
    (a / 'calibration' / 'periodic_gates_v2.yaml').write_text('a: 2\n')          # a new cutoff file (new science)
    assert sf.fingerprint(str(a), str(t))[0] != before
    (a / 'calibration' / 'periodic_gates_v2.yaml').unlink()
    assert sf.fingerprint(str(a), str(t))[0] == before
    (a / 'tests' / 'data' / 'single_dip' / 'ctrl.csv').unlink()
    assert sf.fingerprint(str(a), str(t))[0] != before


def test_the_release_pull_request_alone_does_not_change_it(tmp_path):
    a = _tree(tmp_path, 'a'); t = _tt(tmp_path)
    before = sf.fingerprint(str(a), str(t))[0]
    init = a / 'tools' / 'transit' / '__init__.py'
    init.write_text(init.read_text().replace("'0.7.0'", "'0.7.1'"))               # the version line
    (a / 'CHANGELOG.md').write_text('# more'); (a / 'docs' / 'x.md').write_text('other')
    (a / '.release-please-manifest.json').write_text('{}')
    assert sf.fingerprint(str(a), str(t))[0] == before
    init.write_text(init.read_text().replace('X = 1', 'X = 2'))                    # but any other line of that file does
    assert sf.fingerprint(str(a), str(t))[0] != before


def test_transit_trials_side(tmp_path):
    a = _tree(tmp_path, 'a'); t = _tt(tmp_path)
    before = sf.fingerprint(str(a), str(t))[0]
    lock = t / 'requirements.lock'
    lock.write_text(lock.read_text().replace('diplo==0.7.0', 'diplo==0.7.1').replace('sha256:bb', 'sha256:cc'))
    assert sf.fingerprint(str(a), str(t))[0] == before                            # only the diplo pin moved
    lock.write_text(lock.read_text().replace('numpy==2.0', 'numpy==2.1'))          # another package moved
    assert sf.fingerprint(str(a), str(t))[0] != before
    base = sf.fingerprint(str(a), str(t))[0]
    (t / 'tests' / 'scorecard_baseline.json').write_text('{"a": 2}')                # the bar moved
    assert sf.fingerprint(str(a), str(t))[0] != base
    assert sf.fingerprint(str(a), None)[0] != sf.fingerprint(str(a), str(t))[0]   # DIPLO alone is never taken for both


def test_status_text_carries_the_fingerprint_and_fits():
    fp = '0123456789abcdef'
    for kind in ('passed', 'reused', 'waiting', 'running', 'looking'):
        t = reuse.status_text(kind, fp, 'abc1234')
        assert len(t) <= 139 and reuse.parse_fp(t) == fp


def test_only_a_passed_or_running_scorecard_of_the_same_science_counts():
    fp, other = '0123456789abcdef', 'fedcba9876543210'
    ok = reuse.status_text('passed', fp)
    assert reuse.classify(ok, 'success', True, fp) == 'done'
    assert reuse.classify(ok, 'success', True, other) is None                       # other science
    assert reuse.classify(ok, 'failure', True, fp) is None                          # a red scorecard is never reused
    assert reuse.classify(reuse.status_text('running', fp), 'pending', False, fp) == 'running'
    assert reuse.classify(reuse.status_text('running', fp), 'pending', True, fp) is None      # died: not waited for
    assert reuse.classify(reuse.status_text('waiting', fp, 'abc1234'), 'pending', False, fp) is None   # waiters never wait on waiters
    assert reuse.classify('queued (about 3 hours)', 'pending', False, fp) is None   # no fingerprint: unknown, never matched
    assert reuse.classify(None, 'success', True, fp) is None
