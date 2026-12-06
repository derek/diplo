"""DIPLO 0.8.1: vet.refine() runs its alias look-ups side by side. The answer must be exactly the one-at-a-time
answer (same numbers to the last bit), on a real dip, on an alias the search locked on to, and on pure noise."""
import numpy as np
import pytest

from transit import vet


def _lc(dip=0.0, P=3.4, seed=5):
    rng = np.random.default_rng(seed)
    t = np.concatenate([np.arange(a, a + 26, 10 / 1440) for a in (0, 28)])
    f = 1 + 5e-4 * rng.standard_normal(len(t))
    if dip:
        ph = ((t - 1.3) / P + 0.5) % 1 - 0.5
        f[np.abs(ph * P) < 0.06] -= dip
    return t, f, 5e-4


@pytest.mark.parametrize('dip,P0', [(2e-3, 3.4), (2e-3, 6.8), (0.0, 2.2)])
def test_threads_give_the_same_answer(monkeypatch, dip, P0):
    t, f, sd = _lc(dip)
    monkeypatch.setenv('DIPLO_REFINE_THREADS', '1')
    one = vet.refine(t, f, sd, P0, 0.12)
    monkeypatch.setenv('DIPLO_REFINE_THREADS', '4')
    many = vet.refine(t, f, sd, P0, 0.12)
    assert one == many
    if dip:
        assert abs(many[0] - 3.4) < 0.01          # the alias at 2x is still caught and the true period wins


def test_thread_count(monkeypatch):
    monkeypatch.setenv('DIPLO_REFINE_THREADS', '3')
    assert vet.refine_threads() == 3
    monkeypatch.delenv('DIPLO_REFINE_THREADS')
    monkeypatch.setenv('NUMBA_NUM_THREADS', '1')      # a worker already limited to one core stays on one
    assert vet.refine_threads() == 1
