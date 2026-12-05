"""TRICERATOPS runs are saved one by one, so a lost machine's retry continues instead of starting over
(5 Dec 2026: every long TRICERATOPS job on GitHub's runners was lost; docs/TRICERATOPS_GUARD.md, ROADMAP speed batch 2).
Uses a stand-in for the TRICERATOPS tool; nothing here talks to an archive."""
import sys
import types

import numpy as np
import pandas as pd
import pytest

from transit import vetters
from transit.outcome import PASS


class FakeTarget:
    calls = 0
    die_after = None                                     # raise on this call number, to play a lost machine

    def __init__(self, ID, sectors, search_radius):
        self.stars = pd.DataFrame(dict(ID=['1'], mass=[1.0], rad=[1.0], Teff=[5000.], plx=[10.], tdepth=[0.01]))

    def calc_depths(self, tdepth, all_ap_pixels):
        pass

    def calc_probs(self, **kw):
        type(self).calls += 1
        if type(self).die_after is not None and type(self).calls == type(self).die_after:
            raise KeyboardInterrupt('machine lost')
        self.FPP, self.NFPP = 0.001 * type(self).calls, 0.0001
        self.probs = pd.DataFrame(dict(ID=['1', '1'], scenario=['TP', 'EB'], prob=[0.999, 0.001]))


@pytest.fixture
def fake_tool(monkeypatch, tmp_path):
    pkg = types.ModuleType('triceratops'); mod = types.ModuleType('triceratops.triceratops'); mod.target = FakeTarget
    monkeypatch.setitem(sys.modules, 'triceratops', pkg); monkeypatch.setitem(sys.modules, 'triceratops.triceratops', mod)
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)
    monkeypatch.setenv('DIPLO_TRICERATOPS_CHECKPOINT', str(tmp_path / 'ck'))
    FakeTarget.calls, FakeTarget.die_after = 0, None
    return tmp_path


def _run(n=6, flux=None):
    ph = np.linspace(-0.1, 0.1, 50)
    return vetters.triceratops(1, [1], ph, np.ones(50) if flux is None else flux, 0.001, 3.0, 0.01, apertures=[np.array([[1, 1]])], n_runs=n)


def test_a_retry_only_runs_what_is_missing(fake_tool):
    FakeTarget.die_after = 4                              # the machine is lost during run 4
    with pytest.raises(KeyboardInterrupt):
        _run()
    assert FakeTarget.calls == 4
    FakeTarget.die_after = None
    c = _run()
    assert FakeTarget.calls == 4 + 3                      # runs 1-3 were saved; 4, 5, 6 are new
    assert len(c.extra['runs']) == 6


def test_the_judged_answer_is_the_same_as_a_run_that_was_never_lost(fake_tool, monkeypatch, tmp_path):
    FakeTarget.die_after = 4
    with pytest.raises(KeyboardInterrupt):
        _run()
    FakeTarget.die_after = None; FakeTarget.calls = 3     # the fake's answer depends on the call number: replay the same draws
    resumed = _run()
    monkeypatch.setenv('DIPLO_TRICERATOPS_CHECKPOINT', str(tmp_path / 'other')); FakeTarget.calls = 0
    clean = _run()
    assert resumed.value == clean.value and resumed.outcome == clean.outcome


def test_off_by_default(fake_tool, monkeypatch):
    monkeypatch.delenv('DIPLO_TRICERATOPS_CHECKPOINT')
    _run(); _run()
    assert FakeTarget.calls == 12 and not (fake_tool / 'ck').exists()


def test_saved_runs_are_never_reused_for_a_different_question(fake_tool):
    _run()
    FakeTarget.calls = 0
    _run(flux=np.ones(50) * 0.999)                        # another light curve: nothing may be reused
    assert FakeTarget.calls == 6


def test_a_damaged_file_means_start_again_never_a_pass(fake_tool):
    _run()
    for f in (fake_tool / 'ck').iterdir():
        f.write_text('{"key": ')
    FakeTarget.calls = 0
    c = _run()
    assert FakeTarget.calls == 6 and len(c.extra['runs']) == 6


def test_run_many_hands_each_result_over_as_it_arrives(fake_tool):
    seen = []
    T = FakeTarget(1, [1], 10)
    out = vetters.run_many(T, dict(time=np.zeros(3), flux_0=np.ones(3), flux_err_0=0.001, P_orb=3.0, parallel=False), 4, 1,
                           on_done=lambda r: seen.append(r[0]))
    assert [r[0] for r in out] == seen and len(seen) == 4        # same results, same order, one call each
