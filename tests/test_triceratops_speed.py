"""TRICERATOPS speed-ups (DIPLO 0.7.1, ROADMAP "Speed work" batch 2): the runs side by side, and the star setup saved
and replayed. Neither may change a result, so each is checked against the one-after-another, set-up-afresh path on a
fake tool (offline, a few seconds). Linux only for the side-by-side test: it starts the run processes by forking, so
they see the fake tool this test installs."""
import os
import sys
import types

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from transit import vetters                                             # noqa: E402
from transit.outcome import UNMEASURED                            # noqa: E402
from transit.paths import CAL_DIR as CAL                                # noqa: E402

GUARD = yaml.safe_load(open(os.path.join(CAL, 'deep_tests_v10.yaml')))['triceratops']['degenerate']
N = 18                                                  # scenarios the fake tool reports


class Tool:
    """A stand-in for triceratops.target: fresh random probabilities each run (like the real tool, unseeded), or the
    placeholder answer when the star has no mass. Counts its setups and runs in files, so runs in other processes
    are counted too."""
    made = None                                         # folder for the counters
    mass = 1.0
    printed_by_setup = 'Getting TessCut for sector 40\n'

    def __init__(self, ID, sectors, search_radius=10):
        _bump('setups')
        print(self.printed_by_setup, end='')
        self.ID = ID
        self.pix_coords = [np.array([[5.0, 5.0], [7.0, 5.0]]) for _ in sectors]
        self.stars = pd.DataFrame(dict(ID=[str(ID), '2000'], mass=[Tool.mass, 0.5], rad=[1.0, 0.5], Teff=[5800., 3500.],
                                       plx=[10.0, 1.0], Tmag=[9.0, 14.0], ra=[10.0, 10.001], dec=[-5.0, -5.0]))
        self.trilegal_fname = os.path.join(Tool.made, f'{ID}_gaia_background.csv')
        with open(self.trilegal_fname, 'w') as f:
            f.write('Mact,logg\n1.0,4.4\n')

    def calc_depths(self, tdepth, all_ap_pixels):
        self.stars['tdepth'] = [tdepth, 0.3]

    def calc_probs(self, **kw):
        _bump('runs')
        assert open(self.trilegal_fname).read().startswith('Mact')     # the field-star list is where it says
        if np.isnan(self.stars['mass'].values[0]):
            print('Insufficient information to validate 1000.')
            p = np.full(N, 1.0 / N)
        else:
            p = np.random.default_rng().dirichlet(np.ones(N))
        print(f'run in process {os.getpid()}')
        self.probs = pd.DataFrame(dict(ID=[str(self.ID)] * N, scenario=['TP'] * N, prob=p))
        self.FPP, self.NFPP = float(1 - p[0]), float(p[-6:].sum())


def _bump(name):
    with open(os.path.join(Tool.made, name), 'a') as f:
        f.write('x')


def _count(name):
    p = os.path.join(Tool.made, name)
    return len(open(p).read()) if os.path.exists(p) else 0


@pytest.fixture
def tool(monkeypatch, tmp_path):
    Tool.made, Tool.mass = str(tmp_path), 1.0
    pkg = types.ModuleType('triceratops'); mod = types.ModuleType('triceratops.triceratops')
    mod.target = Tool; pkg.triceratops = mod; pkg.__version__ = '9.9-test'
    monkeypatch.setitem(sys.modules, 'triceratops', pkg)
    monkeypatch.setitem(sys.modules, 'triceratops.triceratops', mod)
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)
    monkeypatch.setattr(vetters._data.lc, 'ROOT', str(tmp_path / 'cache'))
    monkeypatch.setenv('DIPLO_MP_START', 'fork')
    return Tool


def _score(n_runs=6, guard=GUARD):
    ph = np.linspace(-0.1, 0.1, 50)
    return vetters.triceratops(1000, [40, 41], ph, np.ones_like(ph), 1e-3, 3.0, 0.002, n_runs=n_runs, nfpp_below=0.001,
                               guard=guard)


needs_fork = pytest.mark.skipif(sys.platform != 'linux', reason='the test forks the run processes (Linux)')


# ---- runs side by side ----

@needs_fork
def test_runs_side_by_side_give_the_same_kind_of_answer(tool, monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_WORKERS', '3')
    c = _score()
    assert c.outcome != UNMEASURED and c.extra['inputs']['workers'] == 3
    assert len(c.extra['runs']) == 6 and _count('runs') == 6
    assert len(set(r[0] for r in c.extra['runs'])) == 6          # independent draws, as one after another
    assert len(c.extra['top']) == 5
    assert os.environ.get('NUMBA_NUM_THREADS') is None           # the caller's setting is put back


@needs_fork
def test_runs_really_went_to_other_processes(tool, monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_WORKERS', '3')
    tool.mass = 1.0
    import io, contextlib
    T, _ = vetters.triceratops_target(sys.modules['triceratops.triceratops'], 1000, [40])
    T.calc_depths(0.002, None)
    with contextlib.redirect_stdout(io.StringIO()) as log:
        out = vetters.run_many(T, {}, 6, 3)
    pids = {line.split()[-1] for line in log.getvalue().splitlines() if line.startswith('run in process')}
    assert len(out) == 6 and str(os.getpid()) not in pids and len(pids) >= 2


@needs_fork
def test_go_red_side_by_side_still_catches_the_placeholder(tool, monkeypatch):
    """The placeholder check reads every run's log and probabilities: both must come back from the other processes."""
    monkeypatch.setenv('DIPLO_TRICERATOPS_WORKERS', '3')
    tool.mass = float('nan')
    c = _score(guard=None)                       # an old cutoff file: the placeholder is reported as a score ...
    assert c.outcome != UNMEASURED
    g = dict(GUARD, require_star=[])             # ... and with 0.7's check (minus the pre-run stop) it is caught
    c = _score(guard=g)
    assert c.outcome == UNMEASURED and 'Insufficient information' in c.reason


def test_one_worker_is_the_old_path(tool):
    c = _score()
    assert c.extra['inputs']['workers'] == 1 and _count('runs') == 6


def test_workers_follow_the_callers_core_limit(monkeypatch):
    monkeypatch.delenv('DIPLO_TRICERATOPS_WORKERS', raising=False)
    monkeypatch.setenv('NUMBA_NUM_THREADS', '1')
    assert vetters.triceratops_workers() == 1
    monkeypatch.setenv('DIPLO_TRICERATOPS_WORKERS', '4')
    assert vetters.triceratops_workers() == 4


# ---- star setup saved and replayed ----

def test_setup_is_saved_once_and_replayed_offline(tool, monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_SETUP_CACHE', '1')
    first = _score()
    assert first.extra['inputs']['setup'] == 'archives' and _count('setups') == 1
    os.remove(os.path.join(tool.made, '1000_gaia_background.csv'))    # the tool's own file is gone, as on a new machine

    def offline(*a, **k):
        raise ConnectionError('network is off')
    monkeypatch.setattr(sys.modules['triceratops.triceratops'], 'target', offline)
    again = _score()
    assert again.extra['inputs']['setup'] == 'saved copy' and _count('setups') == 1
    assert again.outcome != UNMEASURED and first.outcome != UNMEASURED


def test_saved_setup_replays_what_the_setup_printed(tool, monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_SETUP_CACHE', '1')
    import io, contextlib
    mod = sys.modules['triceratops.triceratops']
    for _ in range(2):
        with contextlib.redirect_stdout(io.StringIO()) as log:
            vetters.triceratops_target(mod, 1000, [40])
        assert Tool.printed_by_setup in log.getvalue()
    assert _count('setups') == 1


def test_go_red_a_setup_that_lost_its_star_list_is_not_saved(tool, monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_SETUP_CACHE', '1')
    monkeypatch.setattr(Tool, 'printed_by_setup', 'Gaia DR3 query failed (timeout). The scenarios that need a field-star '
                                                  'population will be skipped.\n')
    mod = sys.modules['triceratops.triceratops']
    vetters.triceratops_target(mod, 1000, [40])
    vetters.triceratops_target(mod, 1000, [40])
    assert _count('setups') == 2                  # set up afresh each time: a failed look-up is never replayed


def test_setup_cache_off(tool):
    mod = sys.modules['triceratops.triceratops']
    vetters.triceratops_target(mod, 1000, [40])
    vetters.triceratops_target(mod, 1000, [40])
    assert _count('setups') == 2 and not os.path.exists(os.path.join(tool.made, 'cache'))


def test_saved_setup_is_per_star_sectors_and_tool_version(tool, monkeypatch):
    monkeypatch.setenv('DIPLO_TRICERATOPS_SETUP_CACHE', '1')
    a = vetters._setup_path(1000, [40, 41], 10)
    assert a != vetters._setup_path(1000, [40], 10) and a != vetters._setup_path(1001, [40, 41], 10)
    monkeypatch.setattr(sys.modules['triceratops'], '__version__', '9.10')
    assert a != vetters._setup_path(1000, [40, 41], 10)
