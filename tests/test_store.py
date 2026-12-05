"""DIPLO 0.7.2: files that outlive a lost GitHub runner (transit.ghstore), used for TRICERATOPS checkpoints and for
sharing the main machine's star setup with helper machines; plus the mirror-test reuse. None of it may change a
result. Offline: the store is a dictionary standing in for the GitHub branch."""
import json
import os
import shutil
import sys
import urllib.error

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from transit import fanout, ghstore, periodic, vetters                   # noqa: E402
from transit.outcome import UNMEASURED                                    # noqa: E402
import test_triceratops_speed as speed                                     # noqa: E402
from test_triceratops_speed import Tool, FakeHelpers, tool, _score, _count  # noqa: E402,F401


class FakeStore:
    def __init__(self, broken=False):
        self.files, self.broken, self.puts = {}, broken, 0

    def get(self, name):
        if self.broken:
            raise urllib.error.URLError('down')
        return self.files.get(name)

    def put(self, name, data, message=None):
        if self.broken:
            raise urllib.error.URLError('down')
        self.puts += 1
        self.files[name] = bytes(data)
        return True


def _use(monkeypatch, store):
    monkeypatch.setattr(ghstore, 'backend', lambda: store)


def _helpers(monkeypatch, fake):
    monkeypatch.setattr(fanout, 'backend', lambda: (fake, fake.helpers))


def _other_star_on(k):
    def tweak(i):
        if i == k:
            Tool.mass = 0.9                         # this helper's own setup would see a different star mass
    return tweak


# ---- helpers use the main machine's setup ----

def test_helpers_use_the_shared_setup_so_none_is_refused(tool, monkeypatch):
    _use(monkeypatch, FakeStore())
    fake = FakeHelpers(3, tweak=_other_star_on(1))
    _helpers(monkeypatch, fake)
    c = _score(n_runs=8)
    h = c.extra['inputs']['helpers']
    assert h['answered'] == 3 and h['runs_from_helpers'] == 6 and h['refused'] == {}
    assert h['setups'] == {'shared': 3} and h['setup_shared']
    assert _count('setups') == 1                      # only the main machine set the star up
    assert _count('runs') == 8 and len(c.extra['runs']) == 8


def test_go_red_without_a_store_a_differently_set_up_helper_is_still_refused(tool, monkeypatch):
    _use(monkeypatch, None)
    _helpers(monkeypatch, FakeHelpers(3, tweak=_other_star_on(1)))
    h = _score(n_runs=8).extra['inputs']['helpers']
    assert h['answered'] == 2 and h['refused'] == {'different setup': 1} and h['setups'] == {'own': 3}


def test_go_red_a_changed_setup_file_is_not_used(tool, monkeypatch):
    """A setup file that is not byte for byte the one the main machine named: the helper sets up on its own, and
    the fingerprint check still refuses an answer from a different star."""
    store = FakeStore()
    real_put = store.put

    def tampered(name, data, message=None):
        return real_put(name, data[:-1] + bytes([data[-1] ^ 1]) if 'setups/' in name else data)
    store.put = tampered
    _use(monkeypatch, store)
    _helpers(monkeypatch, FakeHelpers(3, tweak=_other_star_on(2)))
    h = _score(n_runs=8).extra['inputs']['helpers']
    assert h['setups'] == {'own': 3} and h['answered'] == 2 and h['refused'] == {'different setup': 1}


def test_a_store_that_is_down_costs_nothing(tool, monkeypatch):
    _use(monkeypatch, FakeStore(broken=True))
    _helpers(monkeypatch, FakeHelpers(3))
    c = _score(n_runs=8)
    h = c.extra['inputs']['helpers']
    assert not h['setup_shared'] and h['setups'] == {'own': 3} and h['answered'] == 3 and len(c.extra['runs']) == 8


def test_go_red_shared_setup_still_hands_back_the_placeholder(tool, monkeypatch):
    tool.mass = float('nan')
    _use(monkeypatch, FakeStore())
    fake = FakeHelpers(3)
    monkeypatch.setattr(FakeHelpers, 'collect', lambda self, h, d: [
        (setattr(Tool, 'mass', float('nan')), speed._helper_answer(self, i))[1] for i in range(self.helpers)])
    _helpers(monkeypatch, fake)
    c = _score(n_runs=8, guard=dict(speed.GUARD, require_star=[]))
    assert c.outcome == UNMEASURED and 'Insufficient information' in c.reason


# ---- checkpoints that outlive the machine ----

class Lost(KeyboardInterrupt):                       # like a runner taken away: not caught as an outage
    pass


def test_a_new_machine_continues_from_the_lost_ones_runs(tool, monkeypatch, tmp_path):
    store = FakeStore()
    _use(monkeypatch, store)
    monkeypatch.setenv('DIPLO_TRICERATOPS_CHECKPOINT', str(tmp_path / 'ck'))
    monkeypatch.setenv('DIPLO_TRICERATOPS_WORKERS', '1')           # one after another, so the loss is in this process
    real = Tool.calc_probs

    def dies_on_run_4(self, **kw):
        if _count('runs') == 3:
            raise Lost('runner lost')
        return real(self, **kw)
    monkeypatch.setattr(Tool, 'calc_probs', dies_on_run_4)
    with pytest.raises(Lost):
        _score(n_runs=6)
    assert any(n.startswith('triceratops/checkpoints/') for n in store.files)
    shutil.rmtree(tmp_path / 'ck')                    # the new machine has an empty disk
    shutil.rmtree(tmp_path / 'cache', ignore_errors=True)
    monkeypatch.setattr(Tool, 'calc_probs', real)
    c = _score(n_runs=6)
    assert _count('runs') == 3 + 3 and len(c.extra['runs']) == 6      # runs 1-3 came back from the store


def test_the_store_alone_switches_checkpoints_on(tool, monkeypatch):
    store = FakeStore()
    _use(monkeypatch, store)
    monkeypatch.delenv('DIPLO_TRICERATOPS_CHECKPOINT', raising=False)
    _score(n_runs=3)
    saved = [json.loads(v) for k, v in store.files.items() if k.startswith('triceratops/checkpoints/')]
    assert len(saved) == 1 and len(saved[0]['judged']) == 3


def test_go_red_a_saved_file_for_another_question_is_not_used(tool, monkeypatch, tmp_path):
    store = FakeStore()
    _use(monkeypatch, store)
    monkeypatch.setenv('DIPLO_TRICERATOPS_CHECKPOINT', str(tmp_path / 'ck'))
    _score(n_runs=3)
    name = next(k for k in store.files if k.startswith('triceratops/checkpoints/'))
    d = json.loads(store.files[name]); d['key']['P'] = 99.0          # the file says it answers another question
    store.files[name] = json.dumps(d).encode()
    shutil.rmtree(tmp_path / 'ck')
    before = _count('runs')
    _score(n_runs=3)
    assert _count('runs') == before + 3


def test_store_is_off_unless_asked(monkeypatch):
    monkeypatch.delenv('DIPLO_STORE', raising=False)
    assert ghstore.backend() is None
    monkeypatch.setenv('DIPLO_STORE', 'github')
    monkeypatch.delenv('GH_TOKEN', raising=False); monkeypatch.delenv('GITHUB_TOKEN', raising=False)
    assert ghstore.backend() is None                  # no token: off, nothing breaks
    monkeypatch.setenv('GITHUB_TOKEN', 'x'); monkeypatch.setenv('GITHUB_REPOSITORY', 'o/r')
    assert isinstance(ghstore.backend(), ghstore.GitHubStore)


def test_github_store_makes_its_branch_and_retries_a_moved_branch(monkeypatch):
    st = ghstore.GitHubStore(repo='o/r', token='t', branch='diplo-store')
    calls, state = [], dict(ref=False, conflicts=1)

    def call(method, path, body=None, accept=None):
        calls.append((method, path.split('?')[0]))
        if path.endswith('/git/ref/heads/diplo-store'):
            if not state['ref']:
                raise urllib.error.HTTPError(path, 404, 'nf', {}, None)
            return b'{}'
        if path.endswith('/git/trees'):
            return b'{"sha": "tree1"}'
        if path.endswith('/git/commits'):
            assert body['parents'] == []                 # an orphan branch: no code history
            return b'{"sha": "c1"}'
        if path.endswith('/git/refs'):
            state['ref'] = True
            return b'{}'
        if method == 'GET':
            raise urllib.error.HTTPError(path, 404, 'nf', {}, None)
        if method == 'PUT':
            assert body['branch'] == 'diplo-store'
            if state['conflicts']:
                state['conflicts'] -= 1
                raise urllib.error.HTTPError(path, 409, 'conflict', {}, None)
            return b'{}'
    monkeypatch.setattr(st, '_call', call)
    monkeypatch.setattr(ghstore.time, 'sleep', lambda s: None)
    assert st.put('a/b.json', b'{}')
    assert ('POST', '/repos/o/r/git/refs') in calls and sum(m == 'PUT' for m, _ in calls) == 2
    assert st.get('a/b.json') is None                 # not there: None, not an error


# ---- mirror-test reuse (same numbers, less work) ----

def test_grid_is_reused_and_handed_out_as_a_copy():
    a = periodic.grid(80.0, 0.12, 0.5, 40.0)
    b = periodic.grid(80.0, 0.12, 0.5, 40.0)
    assert np.array_equal(a, periodic._grid(80.0, 0.12, 0.5, 40.0, 1.5)) and np.array_equal(a, b)
    a[0] = -1
    assert periodic.grid(80.0, 0.12, 0.5, 40.0)[0] == 0.5       # a caller changing its copy changes nothing else


def test_mirror_copy_is_made_once_per_light_curve(monkeypatch):
    from transit import vet
    made = []
    monkeypatch.setattr(vet.periodic, 'prep', lambda L, invert, star: made.append(invert) or ('m', invert))
    vet._LAST_MIRROR[:] = []
    L, L2, st = dict(t=1), dict(t=1), dict(rad=1.0, mass=1.0)
    assert vet._mirror_of(L, False, st) == vet._mirror_of(L, False, dict(st)) == ('m', True)
    assert made == [True]
    vet._mirror_of(L, True, st); vet._mirror_of(L2, True, st)           # other way up / another light curve: fresh
    assert made == [True, False, False]


WF = os.path.join(os.path.dirname(__file__), '..', '.github', 'workflows')


@pytest.mark.skipif(not os.path.isdir(WF), reason='run from a checkout, not the installed package')
def test_ember_check_and_helpers_use_the_store():
    import yaml
    full = yaml.safe_load(open(os.path.join(WF, 'tests.yml')))['jobs']['full-star']
    assert full['env']['DIPLO_STORE'] == 'github' and full['permissions']['contents'] == 'write'
    step = yaml.safe_load(open(os.path.join(WF, 'triceratops-helpers.yml')))['jobs']['helper']['steps'][-1]
    assert step['env']['DIPLO_STORE'] == 'github' and 'GH_TOKEN' in step['env']
