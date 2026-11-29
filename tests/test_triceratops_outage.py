"""TRICERATOPS crashing during an archive outage is 'not measured' and says which outage (28 Nov 2026: ESA's Gaia
archive answered "Archive down for maintenance" and the tool died with a bare IndexError)."""
import pytest

from transit import vetters
from transit.outcome import UNMEASURED


def test_crash_during_outage_names_the_outage(monkeypatch):
    tr = pytest.importorskip('triceratops.triceratops')
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)

    def broken(*a, **k):
        print('Archive down for maintenance')
        raise IndexError('list index out of range')
    monkeypatch.setattr(tr, 'target', broken)
    c = vetters.triceratops(38699429, [1], [0.0], [1.0], 0.001, 11.7, 0.02)
    assert c.outcome == UNMEASURED
    assert 'down for maintenance' in c.reason and 'IndexError' in c.reason


def test_crash_without_outage_keeps_the_plain_error(monkeypatch):
    tr = pytest.importorskip('triceratops.triceratops')
    monkeypatch.setattr(vetters, '_patch_triceratops', lambda: None)

    def broken(*a, **k):
        raise IndexError('list index out of range')
    monkeypatch.setattr(tr, 'target', broken)
    c = vetters.triceratops(38699429, [1], [0.0], [1.0], 0.001, 11.7, 0.02)
    assert c.outcome == UNMEASURED and c.reason.startswith('IndexError')
